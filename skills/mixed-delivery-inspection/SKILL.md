---
name: mixed-delivery-inspection
description: "Check a freelance handoff across raster images, PDFs, Office files, CBZ archives and local audio or video."
---

# Mixed delivery inspection

Supply the expected properties from the brief. PNG/JPEG/WebP dimensions, PDF pages, XLSX sheets, PPTX slides, DOCX paragraphs, CBZ pageOrder, and media codecs/streams are available. A mismatch stops the job before publishing its receipt. Inspect the deliverable visually as needed.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "files": [
    {
      "path": "brief.pdf",
      "expect": {
        "pages": 1
      }
    },
    {
      "path": "quote.xlsx",
      "expect": {
        "sheets": [
          "Teklif"
        ]
      }
    }
  ]
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py mixed-delivery-inspection --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
