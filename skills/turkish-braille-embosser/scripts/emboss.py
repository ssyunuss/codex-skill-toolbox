"""Typeset Turkish uncontracted plain text for a 6-dot North American Braille ASCII profile."""
import argparse
import ctypes
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import textwrap
import unicodedata

SCRIPT = Path(__file__).resolve().parent
RUNTIME = SCRIPT.parent / "runtime"


class Translator:
    def __init__(self):
        if not (RUNTIME / "bin/liblouis.dll").is_file():
            raise ValueError("Install the pinned engine from the toolbox root with: python tools/prepare_runtime.py braille")
        self.lib = ctypes.CDLL(str(RUNTIME / "bin/liblouis.dll"))
        if self.lib.lou_charSize() != 4:
            raise ValueError("The packaged Liblouis runtime must use 32-bit widechar.")
        self.run = self.lib.lou_translateString
        wide_pointer = ctypes.POINTER(ctypes.c_uint32)
        integer_pointer = ctypes.POINTER(ctypes.c_int)
        self.run.argtypes = [ctypes.c_char_p, wide_pointer, integer_pointer, wide_pointer, integer_pointer,
                             ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
        self.run.restype = ctypes.c_int
        tables = RUNTIME / "share/liblouis/tables"
        turkish = tables / "tr-g1.ctb"
        self.unicode = ",".join(map(str, [tables / "unicode.dis", turkish, SCRIPT / "check-undefined.ctb"])).encode()
        self.ascii = ",".join(map(str, [tables / "en-us-brf.dis", turkish])).encode()

    def line(self, text, table):
        if not text:
            return ""
        data = text.encode("utf-32-le")
        units = len(data) // 4
        if units > 2**31 - 1:
            raise ValueError("A paragraph exceeds the native translation API input range.")
        source = (ctypes.c_uint32 * units).from_buffer_copy(data)
        capacity = min(2**31 - 1, max(32, units * 2))
        while True:
            target = (ctypes.c_uint32 * capacity)()
            consumed, produced = ctypes.c_int(units), ctypes.c_int(capacity)
            ok = self.run(table, source, ctypes.byref(consumed), target, ctypes.byref(produced), None, None, 0)
            if not ok or not 0 <= produced.value <= capacity or not 0 <= consumed.value <= units:
                raise ValueError("Liblouis could not translate the input with the specified tables.")
            if consumed.value == units:
                return ctypes.string_at(target, produced.value * 4).decode("utf-32-le")
            if capacity == 2**31 - 1:
                raise ValueError("The complete paragraph exceeds the native output range.")
            capacity = min(2**31 - 1, capacity * 2)


def layout(text, columns, rows):
    if min(columns, rows) < 1:
        raise ValueError("Choose positive line and page dimensions.")
    wrapper = textwrap.TextWrapper(width=columns, break_long_words=False, break_on_hyphens=False,
                                   replace_whitespace=False, expand_tabs=False)
    engine = Translator()
    cells, sheets = [], []
    for section in text.split("\f"):
        source_lines = section.split("\n")
        unicode_cells = "\n".join(engine.line(line, engine.unicode) for line in source_lines)
        for number, line in enumerate(unicode_cells.split("\n"), 1):
            if any(not 0x2800 <= ord(c) <= 0x283F for c in line):
                raise ValueError(f"An unmapped or non-six-dot symbol occurs on source line {number} of this section.")
        ascii_cells = "\n".join(engine.line(line, engine.ascii) for line in source_lines)
        if len(ascii_cells) != len(unicode_cells):
            raise ValueError("Display tables disagreed on cell count or source line structure.")
        if any(c != "\n" and not 32 <= ord(c) <= 95 for c in ascii_cells):
            raise ValueError("The output contains a byte outside the requested Braille ASCII profile.")
        lines = []
        for paragraph in ascii_cells.split("\n"):
            wrapped = wrapper.wrap(paragraph) or [""]
            if any(len(line) > columns for line in wrapped):
                raise ValueError("A word will not fit on a line. Choose the actual device width or an approved word division.")
            lines.extend(wrapped)
        sheets.extend(lines[start:start+rows] for start in range(0, len(lines), rows))
        cells.append(unicode_cells)
    return "\f".join(cells), sheets


def verify_brf(path, cells, pages, terminal_ff):
    table = RUNTIME / "share/liblouis/tables/en-us-brf.dis"
    decoding = {}
    for row in table.read_text(encoding="utf-8-sig").splitlines():
        fields = row.split()
        if len(fields) >= 3 and fields[0] == "display":
            char = {r"\s": " ", r"\\": "\\"}.get(fields[1], fields[1])
            dots = fields[2]
            if len(char) == 1 and all(d in "0123456" for d in dots):
                mask = sum(1 << (int(d) - 1) for d in dots if d != "0")
                decoding[char] = chr(0x2800 + mask)
    if len(set(decoding.values())) != 64:
        raise ValueError("Incomplete Braille ASCII display table.")
    data = path.read_bytes().decode("ascii")
    if terminal_ff:
        if not data.endswith("\f"):
            raise ValueError("Missing requested final page feed.")
        data = data[:-1]
    reopened = [sheet.removesuffix("\r\n").split("\r\n") for sheet in data.split("\f")]
    if reopened != pages:
        raise ValueError("Saved BRF line or page boundaries changed.")
    words = ["".join(decoding[c] for c in word)
             for page in reopened for line in page for word in line.split()]
    if words != cells.replace("\u2800", " ").split():
        raise ValueError("Reopened BRF words differ from the Unicode Braille translation.")


def produce(source, destination, columns, rows, terminal_ff):
    if destination.exists():
        raise FileExistsError(f"Choose a new output directory: {destination}")
    source_text = unicodedata.normalize("NFC", source.read_text(encoding="utf-8-sig")).removesuffix("\n")
    if not source_text.strip() or any(unicodedata.category(c) == "Cc" and c not in "\n\f" for c in source_text):
        raise ValueError("Use nonempty UTF-8 prose with line or page breaks. Convert tabs and layout controls explicitly.")
    cells, pages = layout(source_text, columns, rows)
    brf = "\f".join("\r\n".join(page) + "\r\n" for page in pages)
    if terminal_ff:
        brf += "\f"
    output = brf.encode("ascii")
    destination.parent.mkdir(exist_ok=True, parents=True)
    profile = {"language": "tr", "translation": "tr-g1.ctb", "encoding": "en-us-brf.dis", "liblouis": "3.35.0",
               "cellsPerLine": columns, "linesPerPage": rows, "pageCount": len(pages), "terminalFormFeed": terminal_ff}
    with TemporaryDirectory(dir=destination.parent) as temp:
        ready = Path(temp) / "ready"
        ready.mkdir()
        (ready/"duyuru.brf").write_bytes(output)
        (ready/"hucreler.txt").write_bytes((cells + "\n").encode("utf8"))
        (ready/"profil.json").write_text(json.dumps(profile, indent=2) + "\n", encoding="utf8")
        verify_brf(ready/"duyuru.brf", cells, pages, terminal_ff)
        ready.rename(destination)
    return profile


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--columns", type=int, required=True)
    parser.add_argument("--rows", type=int, required=True)
    parser.add_argument("--terminal-ff", action="store_true")
    args = parser.parse_args()
    try:
        settings = produce(args.source, args.destination, args.columns, args.rows, args.terminal_ff)
        print(json.dumps(settings))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Braille: {exc}\n")
