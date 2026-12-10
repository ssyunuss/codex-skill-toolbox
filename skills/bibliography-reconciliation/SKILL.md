---
name: bibliography-reconciliation
description: Compare CSL-JSON reference lists, find duplicate works, distinguish editions and generate a merged bibliography with a source map.
---

# Reconcile citation lists

Supply two or more distinct, UTF-8 CSL-JSON arrays. From the toolbox root run:

```shell
python skills/bibliography-reconciliation/scripts/reconcile.py examples/bibliography/first.json examples/bibliography/second.json --output citation-review
```

Read `review.html` for the side-by-side comparison, `comparisons.csv` for the decisions and `records.json` for the original records. A merge also needs the pinned CSL input schema; install it once and choose another new output directory.

```shell
python tools/prepare_specialty.py bibliography
python skills/bibliography-reconciliation/scripts/reconcile.py examples/bibliography/first.json examples/bibliography/second.json --merge --output citation-merge
```

The three example records describe two editions of a synthetic work. The two first-edition records merge into one with the extra publisher field. Check `merge-map.json` for the source rows and `merged.json` for the result. Conflicting or ambiguous identities need editorial review. [Pinned CSL input schema](https://github.com/citation-style-language/schema/blob/40b3ce0bbbda517ad14b98c93a2c65ab4cde56a9/schemas/input/csl-data.json)
