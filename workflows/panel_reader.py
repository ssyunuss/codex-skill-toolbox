"""Read a single image using the installed CPU PP-OCRv6 DB and CTC models."""
from functools import lru_cache
from hashlib import sha256
from math import ceil
from pathlib import Path
import os

MODEL_ROOT = Path(os.environ.get("TOOLBOX_OCR_MODELS") or Path.home() / ".paddlex/official_models")
RECOGNIZER = MODEL_ROOT / "PP-OCRv6_small_rec_onnx"

DETECTOR = RECOGNIZER.parent / "PP-OCRv6_small_det_onnx"
MAX_PIXELS = 16_000_000
MAX_SIDE = 16_384
DETECTION_SIDE = 1_920
RECOGNITION_WIDTH = 3_200

# These local exports were measured together. The YAML also binds the vocabulary.
MODEL_HASHES = {
    "det": ("d73e0058b7a8086bbd57f3d10b8bcd4ff95363f67e06e2762b5e814fe9c9410e",
            "193f435274bf9f0b5f71a929bbfbcf148282df7e633b34e7c373e8f44741b516"),
    "rec": ("5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634",
            "ab078671bb49f06228eadccd34f1bb501e157f7a047095ffb943ba81512c77d1"),
}


@lru_cache(maxsize=2)
def _load_model(kind):
    import onnxruntime as ort
    import yaml

    root = DETECTOR if kind == "det" else RECOGNIZER
    model = (root / "inference.onnx").read_bytes()
    config = (root / "inference.yml").read_bytes()
    if (sha256(model).hexdigest(), sha256(config).hexdigest()) != MODEL_HASHES[kind]:
        raise ValueError(f"Yerel OCR model veya yapılandırma özeti uyuşmuyor: {root}")
    options = ort.SessionOptions()
    options.intra_op_num_threads = min(4, os.cpu_count() or 1)
    session = ort.InferenceSession(model, options, providers=["CPUExecutionProvider"])
    return session, yaml.safe_load(config)


def _input_size(width, height):
    scale = min(max(1.0, 736 / min(width, height)), DETECTION_SIDE / max(width, height))
    return tuple(max(32, round(length * scale / 32) * 32) for length in (width, height))


def _linear_axis(source, target):
    import numpy as np

    position = ((np.arange(target) + 0.5) * (source / target) - 0.5).astype(np.float32)
    lower = np.floor(position).astype(np.intp)
    fraction = position - lower.astype(np.float32)
    # INTER_LINEAR on uint8 uses 11 fractional bits for each axis coefficient.
    near = np.rint((1 - fraction) * 2048).astype(np.int32)
    far = np.rint(fraction * 2048).astype(np.int32)
    return np.clip(lower, 0, source-1), np.clip(lower+1, 0, source-1), near, far


def _resize_bgr(image, size):
    import cv2
    import numpy as np

    if image.mode != 'RGB' or min(size) <= 0:
        raise ValueError('OCR için RGB görüntü ve pozitif hedef boyutu gerekli.')
    bgr = np.asarray(image)[:, :, ::-1]
    try:
        return cv2.resize(bgr, size)
    except cv2.error:
        # A native resize exception has occurred on valid invoice and comic inputs.
        # Match its uint8 fixed-point rounding, without changing process thread settings.
        width, height = size
        left, right, near_x, far_x = _linear_axis(image.width, width)
        top, bottom, near_y, far_y = _linear_axis(image.height, height)
        result = np.empty((height, width, 3), dtype=np.uint8)
        def horizontal(row):
            return (row[left] * near_x[:, None] + row[right] * far_x[:, None]) >> 4
        for y in range(height):
            upper = (horizontal(bgr[top[y]]) * near_y[y]) >> 16
            lower = (horizontal(bgr[bottom[y]]) * far_y[y]) >> 16
            result[y] = (upper + lower + 2) >> 2
        return result


def _detect(image):
    import cv2
    import numpy as np

    session, config = _load_model("det")
    options = config["PostProcess"]
    norm = next(op["NormalizeImage"] for op in config["PreProcess"]["transform_ops"] if "NormalizeImage" in op)
    width, height = image.size
    input_size = _input_size(width, height)
    image_array = _resize_bgr(image, input_size).astype(np.float32) / 255
    image_array -= np.asarray(norm["mean"], dtype=np.float32)
    image_array /= np.asarray(norm["std"], dtype=np.float32)
    feed = {session.get_inputs()[0].name: image_array.transpose(2, 0, 1)[None]}
    scores = session.run(None, feed)[0][0, 0]
    contours, _ = cv2.findContours((scores > options["thresh"]).astype("uint8"), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    regions = []
    for contour in contours[:options["max_candidates"]]:
        center, sides, angle = cv2.minAreaRect(contour)
        if min(sides) < 3:
            continue
        quad = cv2.boxPoints((center, sides, angle))
        x, y = np.maximum(0, np.floor(quad.min(axis=0)).astype(int))
        right, bottom = np.minimum(scores.shape[::-1], np.ceil(quad.max(axis=0)).astype(int) + 1)
        roi = scores[y:bottom, x:right]
        if not roi.size:
            continue
        inside = np.zeros(roi.shape, dtype=np.uint8)
        cv2.fillPoly(inside, [(quad - [x, y]).astype(np.int32)], 1)
        score = cv2.mean(roi, inside)[0]
        if score < options["box_thresh"]:
            continue
        # The minimum rectangle of an offset rectangle expands by the offset on each side.
        margin = sides[0] * sides[1] * options["unclip_ratio"] / (2 * sum(sides))
        expanded = cv2.boxPoints((center, (sides[0] + 2*margin, sides[1] + 2*margin), angle))
        expanded *= [width/scores.shape[1], height/scores.shape[0]]
        left, top = np.maximum([0, 0], np.floor(expanded.min(axis=0)).astype(int))
        right, bottom = np.minimum(image.size, np.ceil(expanded.max(axis=0)).astype(int))
        if right > left and bottom > top:
            regions.append(([int(left), int(top), int(right), int(bottom)], round(score, 4)))
    return regions, input_size, len(contours) > options["max_candidates"]


def _vertical_strip(crop):
    import numpy as np
    from PIL import Image, ImageOps

    gray = crop.convert("L")
    if np.median(np.asarray(gray)) < 128:
        gray = ImageOps.invert(gray)
    ink = np.asarray(gray) < 140
    rows = np.flatnonzero(ink.any(axis=1))
    if not len(rows):
        return None, "NO_TEXT_READ"
    # Preserve upright glyphs, including their aspect ratios, while reordering row bands.
    cut = np.flatnonzero(np.diff(rows) > max(3, round(crop.width * 0.11))) + 1
    groups = np.split(rows, cut)
    if len(groups) > RECOGNITION_WIDTH // 48:
        return None, "LINE_TOO_LONG"
    boxes = []
    for group in groups:
        y0, y1 = int(group[0]), int(group[-1]) + 1
        xs = np.flatnonzero(ink[y0:y1].any(axis=0))
        boxes.append((int(xs[0]), y0, int(xs[-1])+1, y1))
    cell = min(128, max(max(r-l, b-t) for l,t,r,b in boxes))
    strip = Image.new("L", (cell*len(boxes) + 12, cell + 12), 255)
    for i, box in enumerate(boxes):
        glyph = gray.crop(box)
        glyph.thumbnail((cell, cell), Image.Resampling.LANCZOS)
        strip.paste(glyph, (6 + i*cell + (cell-glyph.width)//2, 6 + (cell-glyph.height)//2))
    return strip.convert("RGB"), None


@lru_cache(maxsize=1)
def _recognizer():
    session, config = _load_model("rec")
    characters = [""] + config["PostProcess"]["character_dict"] + [" "]
    return session, characters


def _read_line(crop):
    import numpy as np

    width = ceil(48 * crop.width / crop.height)
    if width > RECOGNITION_WIDTH:
        return "", "LINE_TOO_LONG"
    session, characters = _recognizer()
    resized = _resize_bgr(crop, (width, 48)).astype(np.float32) / 127.5 - 1
    batch = np.zeros((1, 3, 48, max(320, width)), dtype=np.float32)
    batch[0, :, :, :width] = resized.transpose(2, 0, 1)
    prediction = session.run(None, {session.get_inputs()[0].name: batch})[0][0]
    if prediction.shape[1] != len(characters):
        raise ValueError("OCR karakter sözlüğü ile model uyuşmuyor")
    sequence = prediction.argmax(axis=-1)
    keep = (sequence != 0) & np.r_[True, sequence[1:] != sequence[:-1]]
    text = "".join(characters[index] for index in sequence[keep]).strip()
    return text, ("READ" if text else "NO_TEXT_READ")


def read_panel(path):
    """Return local OCR boxes in EXIF-oriented pixel coordinates, with no inferred page order.

    A uniform page returns NO_TEXT without loading weights. A nonuniform page with no
    detections returns NO_TEXT_DETECTED. Unknown, unread or overly long regions remain
    visible in PARTIAL results. Multi-frame and oversized inputs raise ValueError.
    Tall regions assume top-to-bottom upright glyphs; touching glyphs, rotated Latin
    text and decorative lettering can produce incorrect readings.
    """
    from PIL import Image, ImageOps

    try:
        with Image.open(Path(path)) as source:
            if source.width * source.height > MAX_PIXELS or max(source.size) > MAX_SIDE:
                raise ValueError(f"Görüntü sınırı {MAX_PIXELS} piksel ve {MAX_SIDE} piksel kenardır.")
            if getattr(source, "n_frames", 1) != 1:
                raise ValueError("Tek görüntü karesi veya tek sayfa gerekli.")
            layer = ImageOps.exif_transpose(source).convert("RGBA")
            image = Image.new("RGB", layer.size, "white")
            image.paste(layer, mask=layer.getchannel("A"))
    except (Image.DecompressionBombError, Image.UnidentifiedImageError) as exc:
        raise ValueError("Görüntü boyutu veya biçimi desteklenmiyor.") from exc
    try:
        return _read_pixels(image)
    except Exception as exc:
        # Blank pages need no native runtime; import OpenCV only when identifying a failure.
        if type(exc).__module__ != "cv2" or "Unknown C++ exception from OpenCV code" not in str(exc):
            raise
        return _recover_native_read(image)


def _recover_native_read(image):
    import json
    import subprocess
    import sys
    import tempfile

    # Retry this exact normalized raster once. The CLI and its other workflow steps keep
    # their native settings. The worker calls _read_pixels directly and cannot retry itself.
    bootstrap = ("import sys; sys.path.insert(0,sys.argv[1]); "
                 "from panel_reader import _single_thread_read; _single_thread_read()")
    with tempfile.TemporaryFile() as raster:
        image.save(raster, "PNG", compress_level=1)
        raster.seek(0)
        child = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", bootstrap,
                                str(Path(__file__).resolve().parent)], stdin=raster, capture_output=True)
    if child.returncode:
        message = child.stderr.decode("utf8", errors="replace").strip().splitlines()
        raise RuntimeError(f"Yerel OCR çalışanı tamamlanamadı ({child.returncode}): "
                           + (message[-1] if message else "yerel süreç sonlandı"))
    return json.loads(child.stdout)


def _single_thread_read():
    import json
    import sys
    import cv2
    from PIL import Image

    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    with Image.open(sys.stdin.buffer) as image:
        image.load()
        result = _read_pixels(image)
    print(json.dumps(result, ensure_ascii=False))


def _read_pixels(image):
    result = dict(status="NO_TEXT", size=list(image.size), regions=[], readingOrder="unspecified",
                  coordinateSpace="exif_oriented_pixels_xyxy_right_bottom_exclusive",
                  downloadEnabled=False, engine="PP-OCRv6_small_det + PP-OCRv6_small_rec",
                  verticalMethod="top_to_bottom_upright_glyph_projection",
                  detectionRun=False, detectionInputSize=None, candidateLimitReached=False)
    if all(low == high for low, high in image.getextrema()):
        return result
    detections, input_size, limited = _detect(image)
    result.update(status="NO_TEXT_DETECTED", detectionRun=True, detectionInputSize=list(input_size),
                  candidateLimitReached=limited)
    for box, confidence in detections:
        crop = image.crop(box)
        tall = crop.height > crop.width * 1.4
        orientation = "vertical" if tall else "horizontal" if crop.width >= crop.height else "uncertain"
        status = None
        if tall:
            crop, status = _vertical_strip(crop)
        elif orientation == "uncertain":
            status = "UNCERTAIN_ORIENTATION"
        text = ""
        if status is None:
            text, status = _read_line(crop)
        result["regions"].append(dict(box=box, detectionScore=confidence, orientation=orientation,
                                      status=status, text=text))
    if result["regions"]:
        result["status"] = "READ" if all(r["status"] == "READ" for r in result["regions"]) else "PARTIAL"
    if limited:
        result["status"] = "PARTIAL"
    return result
