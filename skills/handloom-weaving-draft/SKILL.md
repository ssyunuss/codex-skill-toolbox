---
name: handloom-weaving-draft
description: Turn a rising-shed treadle loom design into editable WIF, a colour drawdown PNG and Turkish pick-by-pick instructions.
---

# Draft a rising-shed weave

Confirm shaft and treadle counts, threading order, tie-up, treadling sequence and the warp and weft colours. In the JSON example each tie-up entry lists the shafts lifted by that treadle. Threading and treadling count from one. The WIF title uses printable ASCII.

From the toolbox root, use Python 3.12 in a virtual environment and write to a new directory.

```shell
python -m pip install -r skills/handloom-weaving-draft/requirements.txt
python skills/handloom-weaving-draft/scripts/draft.py examples/weaving/twill.json weaving-result
```

Deliver the editable `desen.wif`, `gecis-semasi.png` and Turkish `dokuma-sirasi.md`. The writer reopens the WIF, checks its threading, treadling, tie-up and colours, then verifies the centre pixel of every drawdown cell. The first pick appears at the bottom and the first warp end at the right. Yarn diameter, sett, tension, shrinkage and the physical fabric require a woven sample.
