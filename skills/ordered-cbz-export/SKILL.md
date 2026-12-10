---
name: ordered-cbz-export
description: "Package an ordered list of local comic pages into a CBZ with ComicInfo metadata and validate page order and archive integrity."
---

# Ordered cbz export

Use the approved page order. PNG, JPEG and WebP are preserved byte for byte. Open book.cbz in the intended reader for visual review.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "title": "Bölüm 1",
  "pages": [
    "page-b.png",
    "page-a.png"
  ]
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py ordered-cbz-export --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
