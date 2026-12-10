---
name: masked-artwork-cleanup
description: "Inpaint an explicit binary mask on a local RGB or RGBA image with OpenCV, preserving pixels outside the mask."
---

# Masked artwork cleanup

The mask must have two values, white for repair and black for protected artwork. Choose telea or ns. Inspect contours and texture in cleaned.png.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "image": "source.png",
  "mask": "mask.png",
  "method": "telea",
  "radius": 3
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py masked-artwork-cleanup --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
