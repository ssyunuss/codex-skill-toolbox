---
name: musicxml-score-delivery
description: Engrave an editable MusicXML score as printable SVG pages and playable MIDI, then check the MIDI notes and duration.
---

# Deliver an editable score

Use an uncompressed MusicXML partwise or timewise score. For a new composition, write the clef, key, time signature, tempo, voices and note durations the brief calls for. Check measure lengths, pickups and bar lines before engraving.

Use Python 3.12 in a virtual environment. The renderer works offline after installing the packages.

```shell
python -m pip install -r skills/musicxml-score-delivery/requirements.txt
python skills/musicxml-score-delivery/scripts/render_score.py examples/music/lantern.musicxml --output score-result
```

The example is an original two-bar flute melody at 96 beats per minute. Open the editable MusicXML, play the MIDI and inspect the page SVG for clipped glyphs or collisions. The six sounding MIDI pitches in order are 62, 65, 69, 67, 64 and 62. The receipt lists the renderer version, page files, MIDI track count and duration. Embedded notation glyphs come from the installed engraving engine; the example distributes its own musical inputs and MIDI. [Verovio](https://www.verovio.org/)
