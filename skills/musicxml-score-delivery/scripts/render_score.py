"""Engrave uncompressed MusicXML as SVG pages and MIDI using a local Verovio runtime."""
import argparse
import base64
import io
import json
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

import mido
import verovio


def render(score: Path, destination: Path) -> dict:
    score = score.resolve(strict=True)
    destination = destination.resolve()
    if destination.exists():
        raise ValueError("Choose a new output directory.")
    raw = score.read_bytes()
    root = ET.fromstring(raw)
    if root.tag.split("}")[-1] not in {"score-partwise", "score-timewise"}:
        raise ValueError("An uncompressed MusicXML score is required.")

    has_breaks = any(
        node.get("new-system") == "yes" or node.get("new-page") == "yes"
        for node in root.findall(".//{*}print")
    )
    toolkit = verovio.toolkit()
    toolkit.setOptions({
        "pageWidth": 2100, "pageHeight": 2000, "pageMarginTop": 85, "pageMarginBottom": 80,
        "pageMarginLeft": 90, "pageMarginRight": 90, "scale": 60, "adjustPageHeight": True,
        "breaks": "encoded" if has_breaks else "auto", "header": "auto", "footer": "none",
        "svgViewBox": True,
    })
    if not toolkit.loadFile(str(score)) or toolkit.getPageCount() < 1:
        raise ValueError("Verovio could not engrave this score.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "score"
        staged.mkdir()
        editable = score.stem + ".musicxml"
        (staged / editable).write_bytes(raw)
        midi = base64.b64decode(toolkit.renderToMIDI(), validate=True)
        parsed = mido.MidiFile(file=io.BytesIO(midi))
        midi_name = score.stem + ".mid"
        (staged / midi_name).write_bytes(midi)
        pages = []
        for number in range(1, toolkit.getPageCount() + 1):
            svg = toolkit.renderToSVG(number)
            if ET.fromstring(svg).tag.split("}")[-1] != "svg":
                raise ValueError(f"Page {number} has an invalid SVG root.")
            filename = f"{score.stem}-{number:02d}.svg"
            (staged / filename).write_text(svg, encoding="utf-8", newline="\n")
            pages.append(filename)
        receipt = {
            "verovio": toolkit.getVersion(), "pages": pages, "editable": editable,
            "midi": midi_name, "seconds": round(parsed.length, 5), "midiTracks": len(parsed.tracks),
            "ticksPerQuarter": parsed.ticks_per_beat,
        }
        (staged / "render.json").write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        staged.rename(destination)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("musicxml", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(render(args.musicxml, args.output), ensure_ascii=False))
