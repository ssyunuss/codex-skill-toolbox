---
name: prores-4444-overlay
description: "Export an alpha-channel ProRes 4444 QuickTime MOV for a video editing timeline."
---

# Prores 4444 overlay

Choose this recipe for an editor explicitly requesting straight alpha ProRes or ProRes 4444. It writes a ProRes 4444 MOV tagged ap4h. Supply 8-bit SDR RGBA stills or a supported 8-bit video. For opaque footage provide a synchronized grayscale matte or a verified flat keyColor. If an untagged video is known to use sRGB or BT.709 specify sourceColorSpace as srgb or bt709. Inspect overlay.mov in the target editor above a light and a dark plate with straight alpha. Read overlay.json for the actual stream profile, matrix, transfer, timing, channel errors and composite checks. Audio is copied and checked when present. A ProRes 422, XQ or conflicting named output is not delivered by this recipe. For a lossless Apple Animation QTRLE overlay use transparent-overlay-movie.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "frames": [
    {
      "path": "ilk.png",
      "durationMs": 80
    },
    {
      "path": "ikinci.png",
      "durationMs": 120
    }
  ]
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py prores-4444-overlay --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
