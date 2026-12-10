---
name: transparent-animated-webp
description: "Deliver a transparent animated WebP and an offline preview from ordered local RGBA frames."
---

# Transparent animated webp

Start with two or more ordered, equally sized single RGBA images in the same color profile. Generate requested models, renders or frames before this packaging step. A video alone does not supply the required frames. Frame paths may also be strings with a shared durationMs (default 100 milliseconds). The lossless looping animated.webp preserves each hold and its alpha. Open preview.html offline to switch the background and pause or resume. Read animation.json for source-frame timing and pixel verification.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "title": "Ürün animasyonu",
  "frames": [
    {
      "path": "ilk.png",
      "durationMs": 80
    },
    {
      "path": "ikinci.png",
      "durationMs": 140
    }
  ]
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py transparent-animated-webp --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
