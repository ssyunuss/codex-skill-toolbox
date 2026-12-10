---
name: turkish-braille-embosser
description: Typeset plain text supported by the tr-g1.ctb table as uncontracted six-dot BRF and generate a Unicode Braille proof. Use when preparing an announcement for a compatible embosser.
---

# Prepare a Braille file for an embosser

Confirm the embosser accepts the `tr-g1.ctb` grade 1 table, six-dot cells and `en-us-brf.dis` output mapping. Check the cells per line, lines per page and whether the device needs a final form feed. This profile uses CRLF line endings. Obtain the source as UTF-8 text and choose a new output directory.

With Windows x86-64 and 64-bit Python, run these commands from the toolbox root. The first command downloads the pinned Windows build and required tables from the project. [Liblouis 3.35.0](https://github.com/liblouis/liblouis/releases/tag/v3.35.0)

```shell
python tools/prepare_runtime.py braille
python skills/turkish-braille-embosser/scripts/emboss.py examples/braille/notice.txt braille-result --columns 32 --rows 25
```

Add `--terminal-ff` if required. Deliver `duyuru.brf` to the operator, `hucreler.txt` as the Unicode translation before pagination, and `profil.json` for device settings. The writer reopens the BRF and checks the cell sequences. Unknown symbols and words too long for the requested line need an editorial decision. A physical test sheet and a fluent reader establish device and reading quality.
