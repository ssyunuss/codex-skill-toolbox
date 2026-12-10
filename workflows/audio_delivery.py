"""Two-pass local WAV loudness normalization using FFmpeg and a separate output measurement."""
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


def run(arguments):
    return subprocess.run(arguments, check=True, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def wav_info(path):
    result = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "wav",
                  "-i", str(path), "-show_entries",
                  "stream=codec_type,codec_name,channels,sample_rate,duration_ts,time_base", "-of", "json"])
    streams = json.loads(result.stdout)["streams"]
    if len(streams) != 1 or streams[0]["codec_type"] != "audio":
        raise ValueError("Tek ses akışlı WAV gerekli")
    stream = streams[0]
    rate = int(stream["sample_rate"])
    frames = Fraction(stream["time_base"]) * int(stream["duration_ts"]) * rate
    if frames.denominator != 1 or frames <= 0 or int(stream["channels"]) not in (1, 2):
        raise ValueError("Pozitif uzunlukta mono veya stereo WAV gerekli")
    return {"sampleRate": rate, "channels": int(stream["channels"]), "sampleFrames": int(frames),
            "codec": stream["codec_name"]}


def loudness_pass(source, options, destination=None, rate=None):
    args = ["ffmpeg", "-nostdin", "-n", "-hide_banner", "-nostats", "-protocol_whitelist",
            "file", "-f", "wav", "-i", str(source), "-map", "0:a:0", "-af",
            "loudnorm=" + ":".join(f"{key}={value}" for key, value in options.items()) + ":print_format=json"]
    if destination is None:
        args += ["-f", "null", "-"]
    else:
        args += ["-map_metadata", "-1", "-c:a", "pcm_s24le", "-ar", str(rate), "-f", "wav", str(destination)]
    log = run(args).stderr
    candidates = re.findall(r'^\{\s*\n\s*"input_i"\s*:.*?^\}', log, flags=re.MULTILINE | re.DOTALL)
    if len(candidates) != 1:
        raise ValueError("FFmpeg tek bir ses yüksekliği ölçümü döndürmedi")
    return json.loads(candidates[0])


def normalize_wav(source: Path, output: Path, integrated=-16.0, true_peak=-1.5):
    """Write a new 24-bit PCM WAV only after duration, channel count, LUFS and peak checks."""
    targets = (integrated, true_peak)
    if any(type(t) not in (int, float) or not math.isfinite(t) for t in targets):
        raise ValueError("Sonlu sayısal hedefler gerekli")
    if not -70 <= integrated <= -5 or not -9 <= true_peak <= 0:
        raise ValueError("Hedef FFmpeg loudnorm aralığının dışında")
    source, output = Path(source), Path(output)
    if source.suffix.lower() != ".wav" or output.suffix.lower() != ".wav":
        raise ValueError("Girdi ve çıktı dosyasının uzantısı .wav olmalı")
    source = source.resolve(strict=True)
    output = output.absolute()
    if os.path.lexists(output):
        raise FileExistsError(output)
    output = output.parent.resolve(strict=True) / output.name
    if source.drive.startswith(chr(92) * 2) or output.drive.startswith(chr(92) * 2) or not source.is_file():
        raise ValueError("Yerel bir WAV dosyası ve yerel çıktı konumu gerekli")
    before = wav_info(source)
    options = {"I": integrated, "TP": true_peak, "LRA": 7}
    first = loudness_pass(source, options)
    measurements = {key: float(first[raw]) for key, raw in
                    (("measured_I", "input_i"), ("measured_TP", "input_tp"), ("measured_LRA", "input_lra"),
                     ("measured_thresh", "input_thresh"), ("offset", "target_offset"))}
    if not all(math.isfinite(value) for value in measurements.values()):
        raise ValueError("Ölçülebilir ses yok veya ilk ölçüm eksik")
    with TemporaryDirectory(dir=output.parent) as work:
        temporary = Path(work) / "candidate.wav"
        second = loudness_pass(source, dict(options, **measurements, linear="true"), temporary, before["sampleRate"])
        after = wav_info(temporary)
        if any(before[key] != after[key] for key in ("sampleRate", "channels", "sampleFrames")):
            raise ValueError("Örnekleme hızı, kanal sayısı veya süre değişti")
        verified = loudness_pass(temporary, options)
        actual, peak = float(verified["input_i"]), float(verified["input_tp"])
        if not math.isfinite(actual) or not math.isfinite(peak) or abs(actual - integrated) > 0.5 or peak > true_peak:
            raise ValueError(f"Ses teslim koşulları karşılanmadı ({actual} LUFS, {peak} dBTP)")
        # An exclusive hard link publishes all bytes at once and preserves competing outputs.
        os.link(temporary, output)
    return {"input": str(source), "output": str(output), "targetLUFS": integrated, "maxTruePeakDBTP": true_peak,
            "integratedToleranceLU": 0.5, "sourceLUFS": measurements["measured_I"],
            "sourceTruePeakDBTP": measurements["measured_TP"], "verifiedLUFS": actual,
            "verifiedTruePeakDBTP": peak, "normalizationType": second["normalization_type"],
            "before": before, "after": after}
