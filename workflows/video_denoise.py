"""Denoise local video while verifying the displayed timeline and every sound track."""
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile


FILTERS = {"hqdn3d": "hqdn3d=14:9:18:14", "nlmeans": "nlmeans=s=8:p=5:r=15"}
DEMUXERS = {".mp4": "mov", ".m4v": "mov", ".mov": "mov", ".mkv": "matroska", ".avi": "avi"}


def _input(path):
    return ["-protocol_whitelist", "file", "-f", DEMUXERS[path.suffix.lower()], "-i", str(path)]


def _capture(command):
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError((result.stderr.strip() or "Medya aracı başarısız")[-2400:])
    return result.stdout


def _streams(path):
    data = json.loads(_capture(["ffprobe", "-v", "error", *_input(path), "-show_streams",
                                "-show_data_hash", "sha256", "-show_chapters", "-of", "json"]))
    streams = data["streams"]
    video = [s for s in streams if s["codec_type"] == "video"]
    if len(video) != 1 or any(s["codec_type"] not in {"video", "audio"} for s in streams) or data.get("chapters"):
        raise ValueError("Tek video ve isteğe bağlı ses izleri gerekli; bölümler veya diğer izler bu teslimde desteklenmiyor.")
    v = video[0]
    if (v.get("disposition", {}).get("attached_pic") or v.get("color_transfer") in {"smpte2084", "arib-std-b67"}
            or v.get("pix_fmt") not in {"yuv420p", "yuv422p", "yuv444p"}
            or v.get("field_order") not in {None, "unknown", "progressive"}
            or v.get("side_data_list")):
        raise ValueError("Desteklenen görüntü 8 bit, progresif SDR YUV'dur. Özel dönüşüm veya yan veri içeren kaynak korunamaz.")
    return v, [s for s in streams if s["codec_type"] == "audio"]


def _frame_rows(path, stream, fields):
    args = ["ffprobe", "-v", "error", *_input(path), "-select_streams", str(stream["index"]),
            "-show_frames", "-show_entries", "frame=" + fields + ":frame_side_data=",
            "-of", "compact=p=0:nk=0"]
    with TemporaryFile() as errors, subprocess.Popen(args, stdout=subprocess.PIPE, stderr=errors,
                                                     text=True, encoding="utf-8") as p:
        try:
            for line in p.stdout:
                row = dict(t.split("=", 1) for t in line.strip().split("|") if "=" in t)
                if row:
                    yield row
        finally:
            p.stdout.close()
            if p.poll() is None:
                p.wait()
        errors.seek(0)
        log = errors.read()
        if p.returncode or log:
            raise ValueError("Kareler açılamadı. " + log.decode("utf-8", "replace")[-1200:])


def _append(digest, *values):
    digest.update((",".join(map(str, values)) + "\n").encode("ascii"))


def _video_timeline(path, stream):
    tb = Fraction(stream["time_base"])
    digest = hashlib.sha256()
    end_digest = hashlib.sha256()
    previous = None
    count = 0
    first = None
    last_duration = None
    min_interval = max_interval = None
    for f in _frame_rows(path, stream, "pts,duration,interlaced_frame"):
        if "pts" not in f or f.get("interlaced_frame") == "1":
            raise ValueError("Taranmış görüntü veya eksik kare zaman damgası saptandı.")
        pts = int(f["pts"]) * tb
        if previous is None:
            first = pts
        else:
            if pts <= previous:
                raise ValueError("Görüntü zamanları kesin artmalı.")
            delta = pts - previous
            min_interval = delta if min_interval is None else min(min_interval, delta)
            max_interval = delta if max_interval is None else max(max_interval, delta)
            _append(digest, previous, pts)
            _append(end_digest, previous, previous + last_duration if last_duration > 0 else pts)
        previous = pts
        count += 1
        last_duration = int(f.get("duration", "0")) * tb
    if not count:
        raise ValueError("Görüntü karesi yok.")
    if stream.get("duration_ts") is not None:
        end = (int(stream.get("start_pts", 0)) + int(stream["duration_ts"])) * tb
    elif last_duration and last_duration > 0:
        end = previous + last_duration
    else:
        raise ValueError("Son karenin bitişi kaynaktan ölçülemedi.")
    if end <= previous:
        raise ValueError("Son karenin süresi pozitif olmalı.")
    _append(digest, previous, end)
    _append(end_digest, previous, previous + last_duration if last_duration > 0 else end)
    return {"frames": count, "firstPTS": str(first), "lastPTS": str(previous), "end": str(end),
            "lastDuration": str(end - previous), "minimumInterval": str(min_interval) if count > 1 else None,
            "maximumInterval": str(max_interval) if count > 1 else None, "timeSHA256": digest.hexdigest(),
            "frameEndsSHA256": end_digest.hexdigest()}


def _audio_proof(path, stream):
    # PCM may be repacketized by a container. Compare the concatenated coded payload, the decoded
    # sample content and contiguous presentation intervals independently of its packet boundaries.
    def content(codec):
        return _capture(["ffmpeg", "-v", "error", "-xerror", "-nostdin", *_input(path), "-map",
                         "0:" + str(stream["index"]), "-c:a", codec, "-f", "hash", "-hash", "sha256", "-"]).strip()
    tb = Fraction(stream["time_base"])
    rate = int(stream["sample_rate"])
    spans = hashlib.sha256()
    start = end = None
    samples = 0
    for frame in _frame_rows(path, stream, "pts,nb_samples"):
        if not {"pts", "nb_samples"} <= frame.keys() or int(frame["nb_samples"]) <= 0:
            raise ValueError("Ses karesinin zaman veya örnek sayısı eksik.")
        pts = int(frame["pts"]) * tb
        n = int(frame["nb_samples"])
        if pts != end:
            if start is not None:
                _append(spans, start, end)
            start = pts
        end = pts + Fraction(n, rate)
        samples += n
    if not samples:
        raise ValueError("Ses izi açılabilir örnek içermiyor.")
    _append(spans, start, end)
    spec = {k: stream.get(k) for k in ("codec_name", "sample_rate", "channels", "channel_layout", "extradata_hash")}
    return dict(spec, sampleFrames=samples, timeSHA256=spans.hexdigest(), bitstream=content("copy"),
                decodedPCM=content("pcm_s32le"))


def _sar(stream):
    value = stream.get("sample_aspect_ratio", "1:1")
    return Fraction(value.replace(":", "/")) if value not in {"N/A", "0:1", "0/1"} else Fraction(1)


def denoise(job, root, dest):
    """Return a receipt after checking the new MOV; source and existing outputs are never overwritten."""
    from delivery_tasks import asset
    source = asset(root, job["video"])
    if source.suffix.lower() not in DEMUXERS:
        raise ValueError("Yerel MP4, M4V, MOV, MKV veya AVI kaynağı gerekli.")
    method = job.get("method", "hqdn3d")
    if not isinstance(method, str) or method not in FILTERS:
        raise ValueError("Yöntem hqdn3d veya nlmeans olmalı.")
    height = job.get("height")
    if height is not None and (type(height) is not int or height < 2 or height > 8192 or height % 2):
        raise ValueError("Yükseklik 2 ile 8192 arasında çift bir tam sayı olmalı.")
    output = Path(dest) / "denoised.mov"
    if os.path.lexists(output):
        raise FileExistsError(output)
    video, audio = _streams(source)
    if height is not None:
        scaled_width = 2 * ((video["width"] * height + video["height"]) // (2 * video["height"]))
        if scaled_width < 2 or scaled_width > 8192 or scaled_width * height > 8192 * 4320:
            raise ValueError("İstenen en-boy oranıyla çıktı 8K DCI yerel işleme bütçesinin dışında.")
    timing = _video_timeline(source, video)
    sound = [_audio_proof(source, s) for s in audio]
    before_ratio = Fraction(video["width"], video["height"]) * _sar(video)
    chain = FILTERS[method]
    if height is not None:
        chain += f",scale=w=-2:h={height}:flags=lanczos"
    timescale = Fraction(video["time_base"]).denominator
    movie_timescale = math.lcm(timescale, *(int(s["sample_rate"]) for s in audio))
    if movie_timescale > 2147483647:
        movie_timescale = timescale
    with TemporaryDirectory(dir=dest) as work:
        temp = Path(work) / "verified.mov"
        _capture(["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-n", "-copyts", "-noautorotate",
                  *_input(source), "-map", "0:v:0", "-map", "0:a?", "-map_metadata", "0", "-vf", chain,
                  "-fps_mode:v", "passthrough", "-enc_time_base:v", "demux", "-c:v", "libx264", "-qp:v", "0",
                  "-preset:v", "veryfast", "-bf:v", "0", "-pix_fmt:v", video["pix_fmt"], "-c:a", "copy",
                  "-video_track_timescale", str(timescale), "-movie_timescale", str(movie_timescale),
                  "-avoid_negative_ts", "disabled", "-f", "mov", str(temp)])
        checked, tracks = _streams(temp)
        after_ratio = Fraction(checked["width"], checked["height"]) * _sar(checked)
        dimensions = [checked["width"], checked["height"]]
        if (after_ratio != before_ratio or (height is not None and checked["height"] != height)
                or (height is None and dimensions != [video["width"], video["height"]])
                or checked["pix_fmt"] != video["pix_fmt"]):
            raise ValueError("Çözünürlük, piksel biçimi veya görüntü en-boy oranı doğrulanamadı.")
        for key in ("color_space", "color_transfer", "color_primaries", "color_range", "chroma_location"):
            if video.get(key) not in (None, "unknown", "unspecified") and checked.get(key) != video[key]:
                raise ValueError("Renk gösterimi değişti: " + key)
        verified_timing = _video_timeline(temp, checked)
        if timing != verified_timing:
            raise ValueError(f"Kare zamanları korunamadı: giriş {timing}, çıktı {verified_timing}")
        if len(tracks) != len(sound) or [_audio_proof(temp, t) for t in tracks] != sound:
            raise ValueError("Ses izlerinin kaynak örnekleri, kodlanmış içeriği veya zamanları değişti.")
        os.link(temp, output)
    return {"input": job["video"], "output": output.name, "method": method, "filter": chain,
            "sourceDimensions": [video["width"], video["height"]], "dimensions": dimensions,
            "displayAspectRatio": str(after_ratio), "sourceSampleAspectRatio": str(_sar(video)),
            "sampleAspectRatio": str(_sar(checked)), "timeline": timing, "audioTracks": sound}
