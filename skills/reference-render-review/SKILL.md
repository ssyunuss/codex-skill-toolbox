---
name: reference-render-review
description: "Compare renders, illustrations, product images or design variants to matched reference views."
---

# Reference render review

Use one pair per matching camera view. Match angle, pose and framing before attributing a silhouette difference to geometry. Inspect the full pair and cropped features for the specific likeness, shape, value or material the user requested. Supply corresponding subject regions only if they help. Coordinates use fractions from the top left of each oriented image. Optional landmarks take label, reference [x,y], candidate [x,y]. Open the numbered PNGs and comparison.json. Name concrete differences and distinguish what the view shows from an inferred cause. For production requests fix the actual editable source and rerender the same views. The comparison supplies evidence for that artistic decision.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "views": [
    {
      "label": "Ön",
      "reference": "hedef.png",
      "candidate": "render.png",
      "regions": [
        {
          "label": "Ayrıntı",
          "reference": [
            0.3,
            0.2,
            0.6,
            0.5
          ],
          "candidate": [
            0.3,
            0.2,
            0.6,
            0.5
          ]
        }
      ]
    }
  ]
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py reference-render-review --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
