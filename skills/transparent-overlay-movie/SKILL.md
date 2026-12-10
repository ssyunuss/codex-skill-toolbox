---
name: transparent-overlay-movie
description: "Make an editing-ready transparent motion overlay from a clip, a synchronized grayscale matte or RGBA frames."
---

# Transparent overlay movie

Inspect the source and the target editor. Use original alpha if available. For an opaque clip supply a matching full-range 8-bit grayscale matte, or use keyColor such as #00ff00 only after inspecting an actual flat background. A color key can remove foreground pixels of the same color. Retain an interior black subject with a separate matte. When that clip was already composited on a known solid color in encoded RGB, also supply matteBackground such as #000000. This removes the old color contribution at partially transparent edges. Preserve and inspect dark foreground against a light background. If an opaque image has complex surroundings, first prepare and inspect a tracked or rotoscoped matte. Reopen the alpha in motion, including fine and partially transparent edges. For ordered 8-bit RGBA stills use frames with path and durationMs, without video or matte. Read verified timing and stream details in overlay.json. Import overlay.mov above another shot using straight alpha. Inspect it on light and dark footage in the target editor; this recipe has been tried in Blender Video Sequence Editor. The MOV uses lossless Apple Animation (qtrle ARGB). If the requested editor requires another codec, use an appropriate encoder and verify it there before delivery.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "video": "amblem.mov",
  "matte": "maske.mov"
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py transparent-overlay-movie --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
