---
name: translated-comic-page
description: "Read a local comic page and bind supplied translations to its actual text regions for cleanup, editable SVG lettering and CBZ delivery."
---

# Translated comic page

Start with the source image only. Read translation-request.json from the new output and translate its recognized dialogue in context using the requested target wording. Create a second job beside the original image with translationRequest, sourceSHA256 and translations. For each translated region supply regionId, exact source, and target. Use a different output directory for the second run. Check comic-page.json for unresolved regions, open the rendered page, and verify the editable SVG and the CBZ. The reader and renderer run locally. Agent-authored or supplied dialogue is the translation input.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "image": "page.png",
  "title": "Gece Postası"
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py translated-comic-page --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
