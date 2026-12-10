---
name: texture-preserving-photo-retouch
description: "Remove marked dust, lint or small blemishes from a product photograph using local texture or an aligned clean reference."
---

# Texture preserving photo retouch

Supply a binary mask for the defects. Inspect retouched.png at full scale against the original. Auto compares NS, Telea and texture on small held-out areas of the input. Choose ns, telea or texture to set the method explicitly. For aligned reference replacement, set method to reference and supply reference as a file path. The output preserves alpha, ICC and DPI.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "image": "product.png",
  "mask": "dust.png",
  "method": "auto"
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py texture-preserving-photo-retouch --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
