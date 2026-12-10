# Runnable examples

Each folder contains synthetic inputs that you can replace. Commands below run from the toolbox root. Use Python 3.12 in a virtual environment.

| Example | Input | Open the result | What the run checks |
| --- | --- | --- | --- |
| Print and cut | [Print PDF](vector/print.pdf), [cut contours](vector/cut.svg), [millimetre plan](vector/plan.json) | [Registration overlay](vector/overlay.png) | Two closed contours on a 90 × 60 mm sheet with 0.15 mm tolerance |
| Volunteer rota | [Workshop](shifts/workshop.json) | [Roster](shifts/roster.csv) | Three one-hour assignments with qualifications and availability |
| Handloom | [Four-shaft pointed twill](weaving/twill.json) | [Editable WIF](weaving/twill.wif) and [drawdown](weaving/drawdown.png) | The saved WIF and 12 × 12 warp/weft crossings agree |
| Braille embossing | [Sample notice](braille/notice.txt) | [Embosser BRF](braille/notice.brf) and [Unicode cells](braille/cells.txt) | Grade 1 with `tr-g1.ctb` at 32 cells × 25 lines using `en-us-brf.dis` |
| Irrigation | [Both outlets open](irrigation/both-open.inp) and [near outlet closed](irrigation/near-closed.inp) | [Pressure head at the far outlet](irrigation/results.json) | The model changes from 18.47449 to 19.02633 metres at the far outlet |
| Bibliography | [First list](bibliography/first.json) and [second list](bibliography/second.json) | [Merged bibliography](bibliography/merged.json) | Reconcile overlapping sources and distinguish editions |
| Family archive | [GEDCOM fixture](genealogy/namesakes.ged) | [Namesake review](genealogy/namesakes-result.json) | Keep similar people distinguishable by their records |
| Animation | [Local vector animation](lottie/pulse.json) | [Rendered frames](lottie/frames.png) | Review timing and the loop boundary |
| Music | [Source score](music/lantern.musicxml) | [Playable MIDI](music/lantern.mid) | Reopen engraved music and inspect exported notes |
| Astronomy | [Observing command](../skills/solar-system-horizon/SKILL.md) | [Archived result](astronomy/greenwich-moon.json) | Query an observing position for a specific place and time |
| Game localization | [Demo files generator](localization/make_demo.py) | [Apply and reverse](../skills/localization-file-patching/SKILL.md) | Compare the source and result digests |
| Block editor | [Example theme](wordpress/theme/) and [pattern](wordpress/product-photo-pattern.json) | [Validation command](../skills/wordpress-block-pattern-editor/SKILL.md) | Check a pattern against a local theme |

The [ordered two-page delivery](page-handoff.json) runs two recipes from the [delivery runner](../workflows/README.md). The [three-part task list](tasks.json) demonstrates grouped search with dependencies.

## Reproduce the print, shifts, weaving, Braille and irrigation examples

The first three examples use Python packages available from PyPI. Install the pinned dependencies and run the checks.

```shell
python -m pip install -r skills/vector-print-cut-preflight/requirements-proof.txt -r skills/volunteer-shift-planner/requirements.txt -r skills/handloom-weaving-draft/requirements.txt
python tools/check_examples.py
```

The other two examples use Windows x86-64 native libraries. On that platform, a 64-bit Python interpreter can prepare both and test all five.

```shell
python tools/prepare_runtime.py braille
python tools/prepare_runtime.py epanet
python tools/check_examples.py --native
```

The preparer downloads official versioned archives, verifies their SHA-256 digests, then copies just the needed engine and tables into a local runtime folder. The tests create their outputs in a temporary directory and compare them with the included examples. For a persistent output, use the command in the corresponding `skills/<name>/SKILL.md`.

These are software checks. Physical printing, embossing, weaving and field pressure were not measured.
