---
name: editable-page-lettering
description: "Render approved horizontal text onto a cleaned page or graphic and deliver an editable SVG alongside the final PNG."
---

# Editable page lettering

Supply one positioned line per entry, in source image pixels. Use a local TTF/OTF file or the filename of an installed Windows font. The recipient needs the chosen font for matching SVG typography. Inspect the PNG against the source and safe area.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "image": "cleaned.png",
  "font": "arial.ttf",
  "lines": [
    {
      "text": "İyi günler!",
      "x": 40,
      "baseline": 85,
      "size": 24,
      "color": "#222222"
    }
  ]
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py editable-page-lettering --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
