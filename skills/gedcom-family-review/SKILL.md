---
name: gedcom-family-review
description: Review a local UTF-8 GEDCOM family tree for people with shared names and check their birth events, spouses, children and family links.
---

# Review possible duplicate genealogical records

Read the user's chosen GEDCOM locally. This portable Python helper groups identical normalized recorded names, including alternate NAME records, and returns the recorded birth events, family IDs and relatives of each pair. The original read-only GedFire workflow can also be used for wider spelling or place searches. [GedFire](https://github.com/morrillonline/GedFire/tree/v4.2.5)

```shell
python skills/gedcom-family-review/scripts/review.py examples/genealogy/namesakes.ged --output family-review.json
```

The synthetic tree contains a parent and child with the same recorded name and distinct births. Compare the dates, places and their roles in the family before proposing any merge. Missing family records appear as null. A shared name alone cannot establish identity. The helper covers UTF-8 exports, recorded names, birth dates and places, and the standard FAMS/FAMC family links. It preserves the input, searches exact normalized names, and writes to a new file. Broaden searches manually for transliterations or spelling variants.
