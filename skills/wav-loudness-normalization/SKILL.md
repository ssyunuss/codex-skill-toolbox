---
name: wav-loudness-normalization
description: "Normalize a mono or stereo podcast or voice WAV to a specified integrated LUFS and true peak ceiling, measure the written audio and preserve its sample rate, channel count and duration."
---

# Wav loudness normalization

Use a local mono or stereo WAV and choose the loudness specification for this delivery. Requires FFmpeg and FFprobe on PATH. A new 24-bit PCM normalized.wav is published after an independent measurement within 0.5 LU of the target.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "audio": "recording.wav",
  "integrated": -16,
  "truePeak": -1.5
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py wav-loudness-normalization --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
