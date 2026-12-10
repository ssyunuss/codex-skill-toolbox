---
name: scanned-invoice-row-check
description: "Extract rows and monetary amounts from a scanned invoice with supported field labels into editable Excel."
---

# Scanned invoice row check

Supply a local invoice page. Use the workbook for editing and the accompanying evidence to check uncertain cells against the original. An exported workbook can contain unresolved rows.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "source": "invoice.png"
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py scanned-invoice-row-check --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
