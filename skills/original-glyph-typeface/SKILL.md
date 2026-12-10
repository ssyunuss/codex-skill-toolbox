---
name: original-glyph-typeface
description: "Draw original letterforms or edit glyph outlines, sidebearings and kerning."
---

# Original glyph typeface

Draw or edit the actual letter shapes for the requested character set. Supply an editable UFO directory beside the job, or author a UTF-8 JSON design with familyName, styleName, unitsPerEm, ascender, descender and glyphs. Each glyph has name, char, advance and a closed SVG path in font coordinates (y upwards); whitespace can omit the path. Kerning is an optional list of [leftGlyphName, rightGlyphName, adjustmentInFontUnits]. Use meaningful words from the brief. Reopen source.ufo in a type editor, adjust points or spacing and rerun to a new directory. Inspect font.ttf, proof.png and receipt.json. This recipe builds original outlines or revisions. For a cover that merely uses an existing font, choose the font and typeset the cover.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "source": "design.json",
  "words": [
    "İzmir",
    "Işık"
  ],
  "size": 96
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py original-glyph-typeface --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
