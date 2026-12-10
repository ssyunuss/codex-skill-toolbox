---
name: local-vector-lottie-loop-review
description: Render a local, self-contained 2D vector Lottie animation and compare first, middle and last frames and the loop seam.
---

# Inspect a vector animation loop

Use Node.js 20+ and an installed Chromium browser. Prepare the pinned light SVG player, then render an animation into a new directory. The input animation stays local. Only setup fetches the player.

```shell
python tools/prepare_specialty.py lottie
node skills/local-vector-lottie-loop-review/scripts/review.mjs examples/lottie/pulse.json loop-result
```

Use `--chrome` with the path to the Chromium executable when auto-detection fails. Open `frames.png` and inspect `report.json`. It compares the last-to-first change with changes inside the animation. A difference score describes pixel changes and does not express distance travelled. The sample uses a moving amber square and 12 frames. Repeat two revisions at the same `--max-edge`. The supported subset covers vector shape, solid, null and internal precomposition layers. External files, expressions, effects, text and 3D layers require other players. [Pinned lottie-web player](https://github.com/airbnb/lottie-web/tree/bede03d25d232826e0c9dca1733d542d8a7754fb)
