---
name: vector-print-cut-preflight
description: Compare a single-page print PDF, cut-only SVG contours and a physical placement plan in millimetres. Use for sticker sheets, labels and print-and-cut registration checks.
---

# Print and cut preflight

Collect the print PDF, the separate cut SVG, sheet size, a tolerance in millimetres and the intended contour bounds. Convert multipage jobs into individual pairs. Each plan box uses left, top, right and bottom from the top-left sheet corner.

From the toolbox root, use a Python 3.12 virtual environment. For geometry alone, install `skills/vector-print-cut-preflight/requirements.txt`. For the PNG overlay, install the proof dependencies and run this example.

```shell
python -m pip install -r skills/vector-print-cut-preflight/requirements-proof.txt
python skills/vector-print-cut-preflight/scripts/check_pair.py examples/vector/print.pdf examples/vector/cut.svg examples/vector/plan.json --proof preview.png
```

Report the measured sheet size, contour count and tolerance. Inspect the magenta overlay against the printed artwork, especially near curved corners. Two shapes can share the same bounds and differ inside them. A blank PDF with the right sheet size can also pass the numerical check. Verify physical registration with a test print before running a cutter.
