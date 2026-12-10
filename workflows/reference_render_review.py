"""Compare matched reference and candidate views in their own image coordinates."""
import hashlib
import json
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageCms, ImageDraw, ImageFont, ImageOps
from io import BytesIO

from delivery_tasks import asset


def open_view(path):
    with Image.open(path) as original:
        if getattr(original, "n_frames", 1) != 1:
            raise ValueError("Her açı için tek bir durağan görüntü verin.")
        upright = ImageOps.exif_transpose(original)
        rgba = upright.convert("RGBA")
        profile = upright.info.get("icc_profile")
        if profile:
            color = upright.convert("RGB") if upright.mode not in ("RGB", "CMYK", "L", "LAB") else upright
            rgb = ImageCms.profileToProfile(color, ImageCms.ImageCmsProfile(BytesIO(profile)),
                                            ImageCms.createProfile("sRGB"), outputMode="RGB")
            rgb.putalpha(rgba.getchannel("A"))
            rgba = rgb
        background = Image.new("RGBA", rgba.size, (36, 34, 39, 255))
        background.alpha_composite(rgba)
        return background.convert("RGB")


def values(coords, count, label):
    if not isinstance(coords, list) or len(coords) != count:
        raise ValueError(f"{label} için {count} adet 0–1 koordinatı gerekiyor.")
    if not all(type(n) in (int, float) and math.isfinite(n) and 0 <= n <= 1 for n in coords):
        raise ValueError(f"{label} koordinatları 0–1 aralığında olmalı.")
    if count == 4 and (coords[0] >= coords[2] or coords[1] >= coords[3]):
        raise ValueError(f"{label} kırpımının alanı boş.")
    return coords


def clipped(image, coords):
    x0, y0, x1, y1 = values(coords, 4, "Ayrıntı")
    w, h = image.size
    return image.crop((math.floor(x0*w), math.floor(y0*h), math.ceil(x1*w), math.ceil(y1*h)))


def display_board(left, right, destination):
    # Identical panel size. Fit each full image inside its panel without stretching.
    width, height, header = 640, 640, 44
    board = Image.new("RGB", (2*width + 2, height + header), "#17151b")
    pen = ImageDraw.Draw(board)
    try:
        font = ImageFont.truetype("arial.ttf", 22)
    except OSError:
        font = ImageFont.load_default(size=22)
    for i, (im, heading) in enumerate(((left, "Referans"), (right, "Çıktı"))):
        x = i*(width+2)
        thumb = ImageOps.contain(im, (width, height), method=Image.Resampling.LANCZOS)
        board.paste(thumb, (x+(width-thumb.width)//2, header+(height-thumb.height)//2))
        pen.text((x+16, 8), heading, fill="white", font=font)
    board.save(destination)


def source_info(path, image):
    with path.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    return {"name":path.name, "sha256":sha, "displaySize":list(image.size)}


def compare(job, root, destination):
    views = job.get("views")
    if not isinstance(views, list) or not views:
        raise ValueError("En az bir referans ve çıktı çifti gerekiyor.")
    records = []
    for i, view in enumerate(views, 1):
        if not isinstance(view, dict):
            raise ValueError("Her görünüş için bir nesne gerekiyor.")
        name = view.get("label", str(i))
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Açı için bir ad gerekiyor.")
        ref = asset(root, view.get("reference"))
        candidate = asset(root, view.get("candidate"))
        left, right = open_view(ref), open_view(candidate)
        board_name = f"view-{i:03d}.png"
        display_board(left, right, destination / board_name)
        record = dict(label=name, reference=source_info(ref, left), candidate=source_info(candidate, right),
                      comparison=board_name, regions=[], landmarks=[])
        if record["reference"]["sha256"] == record["candidate"]["sha256"]:
            relation = "IDENTICAL_FILE_BYTES"
        elif left.size == right.size and ImageChops.difference(left, right).getbbox() is None:
            relation = "IDENTICAL_DISPLAY_PIXELS"
        else:
            relation = "DISTINCT_DISPLAY_PIXELS"
        record["imageRelation"] = relation
        for j, region in enumerate(view.get("regions", []), 1):
            label = region["label"]
            box_l = region["reference"]
            box_r = region["candidate"]
            detail = f"view-{i:03d}-detail-{j:03d}.png"
            display_board(clipped(left, box_l), clipped(right, box_r), destination / detail)
            record["regions"].append(dict(label=label, reference=box_l, candidate=box_r, comparison=detail))
        for point in view.get("landmarks", []):
            label = point["label"]
            a = values(point["reference"], 2, label)
            b = values(point["candidate"], 2, label)
            record["landmarks"].append(dict(label=label, reference=a, candidate=b,
                                             deltaFraction=[b[0]-a[0], b[1]-a[1]]))
        records.append(record)
    report = dict(views=records, coordinates="After EXIF orientation, x increases to the right and y downward. Positions and box edges are fractions of each source's width and height.",
                  measurement="Landmarks and detail regions are supplied by the reviewer. Full views preserve aspect ratio. A signed offset includes differences in camera, pose, framing and shape.")
    report["identityCheck"] = ("Pixel identity is checked at normalized full size on the comparison background. "
                               "Matching views need separate evidence of render origin. Different pixels alone "
                               "also do not establish render origin or artistic fidelity.")
    (destination/"comparison.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    identical = sum(view["imageRelation"] != "DISTINCT_DISPLAY_PIXELS" for view in records)
    return dict(viewCount=len(records), detailCount=sum(len(v["regions"]) for v in records),
                landmarkCount=sum(len(v["landmarks"]) for v in records), identicalViewCount=identical,
                review="IDENTICAL_VIEWS_REQUIRE_PROVENANCE" if identical else "VISUAL_REVIEW_REQUIRED")
