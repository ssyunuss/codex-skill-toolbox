---
name: raster-output-verification
description: Decode an existing raster image and compare its dimensions to an export specification.
---

# Verify an exported image

Run the command from the toolbox root with Pillow installed. Supply the width and height from the job specification. The command reopens the file, fully decodes its pixels and returns a nonzero status if its dimensions differ.

```sh
python workflows/run.py raster-output-verification --input exported.png --size 1920 1080
```
