"""Build a static, editable outline typeface and proof its actual glyphs offline."""
import argparse
import hashlib
import json
import os
import plistlib
import shutil
import stat
import tempfile
from pathlib import Path, PureWindowsPath

import freetype
import uharfbuzz as hb
from PIL import Image, ImageChops, ImageOps
from fontTools.pens.recordingPen import RecordingPen
from fontTools.feaLib.lexer import Lexer
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont
from ufo2ft import compileTTF
from ufo2ft.featureCompiler import FeatureCompiler
from ufoLib2 import Font


def require(condition, message):
    if not condition:
        raise ValueError(message)


def package_member(root, name):
    if not isinstance(name, str):
        raise ValueError("UFO member path must be text")
    win = PureWindowsPath(name)
    require(name and not win.anchor and not win.drive and ":" not in name and ".." not in win.parts,
            "UFO member must stay inside its package")
    member = (root / Path(*win.parts)).resolve()
    require(member.is_relative_to(root) and member != root, "UFO member outside package")
    return member


def copy_ufo(source, destination):
    def check_entries(directory, names):
        for name in names:
            member = Path(directory) / name
            info = member.lstat()
            linked = stat.S_ISLNK(info.st_mode) or bool(
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
            require(not linked, "UFO contains a symbolic link or reparse point")
            require(stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode), "Unexpected UFO member type")
        return ()
    shutil.copytree(source, destination, symlinks=True, ignore=check_entries)
    # Inspect the private snapshot before a reader can follow any UFO metadata.
    for directory, dirs, files in os.walk(destination, followlinks=False):
        check_entries(directory, dirs + files)
    layers = plistlib.loads((destination / "layercontents.plist").read_bytes())
    for _, relative in layers:
        layer = package_member(destination, relative)
        names = plistlib.loads((layer / "contents.plist").read_bytes())
        for filename in names.values():
            require(package_member(layer, filename).is_file(), "Missing UFO glyph member")


def normalize_features(root, original_name):
    first = root / "features.fea"
    visited = set()

    def visit(path, stack):
        require(path not in stack, "Cyclic UFO feature include")
        if path in visited:
            return
        text = path.read_text(encoding="utf-8-sig")
        lines = text.splitlines(keepends=True)
        line_starts = [0]
        for line in lines:
            line_starts.append(line_starts[-1] + len(line))
        replacements = []
        tokens = iter(Lexer(text, str(path)))
        for kind, value, _ in tokens:
            if kind == Lexer.NAME and value == "include":
                token, name, location = next(tokens)
                require(token == Lexer.FILENAME, "Invalid UFO feature include")
                member = PureWindowsPath(name)
                if member.parts and member.parts[0].casefold() in {original_name.casefold(),root.name.casefold()}:
                    member = PureWindowsPath(*member.parts[1:])
                include = package_member(root, str(member))
                require(include.is_file(), "Missing package-local UFO feature include")
                visit(include, stack | {path})
                # UFO feature includes are relative to the package's parent. Retarget
                # them to the delivered UFO's filename so another editor can reopen it.
                start = line_starts[location.line - 1] + location.column - 1
                require(text[start] == "(", "Invalid feature filename delimiter")
                end = text.index(")",start)
                replacements.append((start+1, end, f"{root.name}/{include.relative_to(root).as_posix()}"))
        for start, end, name in reversed(replacements):
            text = text[:start] + name + text[end:]
        if replacements:
            path.write_text(text, encoding="utf-8")
        visited.add(path)

    if first.is_file():
        visit(first, set())


def write_source(spec, path):
    font = Font()
    for key in ("familyName", "styleName", "unitsPerEm", "ascender", "descender"):
        setattr(font.info, key, spec[key])
    for key in ("xHeight", "capHeight", "versionMajor", "versionMinor", "openTypeHeadCreated", "openTypeOS2Type"):
        if key in spec:
            setattr(font.info, key, spec[key])
    require(font.info.familyName.strip() and font.info.styleName.strip(), "Family and style required")
    require(16 <= font.info.unitsPerEm <= 16384, "Invalid unitsPerEm")
    require(font.info.ascender > font.info.descender, "Invalid vertical metrics")
    used = set()
    for row in spec["glyphs"]:
        name = row["name"]
        require(name not in font, f"Duplicate glyph name: {name}")
        glyph = font.newGlyph(name)
        char = row.get("char")
        if char is not None:
            require(len(char) == 1 and char not in used, f"Duplicate or invalid character: {char}")
            used.add(char)
            glyph.unicode = ord(char)
        glyph.width = row["advance"]
        require(0 <= glyph.width <= 65535, f"Invalid advance: {name}")
        if row.get("path"):
            pen = RecordingPen()
            parse_path(row["path"], pen)
            require(all(op != "endPath" for op, _ in pen.value), f"Open contour: {name}")
            pen.replay(glyph.getPen())
        elif char is None or not char.isspace():
            raise ValueError(f"Missing outline: {name}")
    require(len(used) > 0, "No encoded glyphs")
    for left, right, amount in spec.get("kerning", []):
        require(left in font and right in font, f"Unknown kerning pair: {left}/{right}")
        font.kerning[left, right] = amount
    font.save(path, formatVersion=3)


def shape(font, text, kern=True):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"kern": kern})
    rows = [(info.codepoint, pos.x_advance, pos.y_advance, pos.x_offset, pos.y_offset)
            for info, pos in zip(buf.glyph_infos, buf.glyph_positions)]
    require(rows and all(gid != 0 for gid, *_ in rows), f"Missing glyph when shaping {text!r}")
    return rows


def raster(face, scaled_font, text):
    rows = shape(scaled_font, text)
    x = y = 0
    items = []
    for gid, dx, dy, offset_x, offset_y in rows:
        face.load_glyph(gid, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_TARGET_NORMAL)
        slot = face.glyph
        bmp = slot.bitmap
        if bmp.width and bmp.rows:
            require(bmp.pixel_mode == freetype.FT_PIXEL_MODE_GRAY, "Expected grayscale outline raster")
            stride = abs(bmp.pitch)
            data = bytes(bmp.buffer)
            mask = Image.frombytes("L", (bmp.width, bmp.rows), data, "raw", "L", stride,
                                   1 if bmp.pitch >= 0 else -1)
            items.append((round((x + offset_x) / 64) + slot.bitmap_left,
                          -round((y + offset_y) / 64) - slot.bitmap_top, mask))
        x += dx
        y += dy
    require(items, f"Blank proof: {text!r}")
    left = min([0] + [x0 for x0, _, _ in items])
    top = min(y0 for _, y0, _ in items)
    right = max([round(x / 64)] + [x0 + m.width for x0, _, m in items])
    bottom = max(y0 + m.height for _, y0, m in items)
    result = Image.new("L", (right-left, bottom-top))
    for x0, y0, mask in items:
        dest = (x0-left, y0-top, x0-left+mask.width, y0-top+mask.height)
        result.paste(ImageChops.lighter(result.crop(dest), mask), dest)
    return result, rows


def build(source, output, words, size=96):
    source, output = Path(source).resolve(), Path(output).resolve()
    require(words and all(w.strip() for w in words), "Supply actual proof words")
    require(size > 0, "A positive proof size in pixels is required")
    require(not output.exists(), f"Choose a new delivery directory: {output}")
    require(not source.is_dir() or not output.is_relative_to(source), "Output cannot sit inside its UFO source")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".type-design-") as temp:
        stage = Path(temp) / "result"
        stage.mkdir()
        ufo = stage / "source.ufo"
        if source.is_dir() and source.suffix.lower() == ".ufo":
            copy_ufo(source, ufo)
        elif source.is_file() and source.suffix.lower() == ".json":
            write_source(json.loads(source.read_text(encoding="utf-8-sig")), ufo)
        else:
            raise ValueError("Supply an editable UFO directory or an original JSON outline design")

        normalize_features(ufo, source.name)
        with Font.open(ufo, lazy=False, validate=True) as design:
            custom_keys = {"com.github.googlei18n.ufo2ft.filters", "com.github.googlei18n.ufo2ft.featureWriters"}
            require(not custom_keys.intersection(design.lib), "This UFO requests a custom Python compiler plug-in")
            font = compileTTF(design, filters=[], featureWriters=FeatureCompiler.defaultFeatureWriters,
                              feaIncludeDir=str(ufo.parent))
            path = stage / "font.ttf"
            font.save(path)
            font.close()
            family, style = design.info.familyName, design.info.styleName
        binary = path.read_bytes()
        with TTFont(path, checkChecksums=2) as reopened:
            for tag in reopened.keys()[1:]:
                reopened[tag]
            cmap = reopened.getBestCmap() or {}
            require("glyf" in reopened and bool(cmap), "Expected Unicode TrueType outlines")
            upm = reopened["head"].unitsPerEm
            tags = sorted(reopened.reader.keys())
        face = freetype.Face.from_bytes(binary)
        face.set_pixel_sizes(0, size)
        hbface = hb.Face(binary)
        design_font = hb.Font(hbface)
        design_font.scale = (upm, upm)
        scaled_font = hb.Font(hbface)
        scaled_font.scale = (size*64, size*64)
        proofs = []
        images = []
        for word in words:
            mask, _ = raster(face, scaled_font, word)
            images.append(mask)
            rows = shape(design_font, word)
            no_kern = shape(design_font, word, kern=False)
            proofs.append({"text": word, "gids": [g[0] for g in rows],
                           "widthUnits": sum(g[1] for g in rows),
                           "widthWithoutKern": sum(g[1] for g in no_kern),
                           "inkPixels": sum(mask.histogram()[1:]), "maskSHA256": hashlib.sha256(mask.tobytes()).hexdigest()})
        pad = max(8, size//3)
        sheet = Image.new("L", (max(im.width for im in images)+2*pad,
                                sum(im.height for im in images)+pad*(len(images)+1)))
        y = pad
        for im in images:
            sheet.paste(im, (pad, y))
            y += im.height+pad
        proof = stage / "proof.png"
        ImageOps.colorize(sheet, black="#f6f3ea", white="#202b31").save(proof)
        with Image.open(proof) as reopened:
            reopened.load()
            low, high = reopened.getchannel("R").getextrema()
            require(reopened.size == sheet.size and low < high, "Blank or damaged raster proof")
        report = {"familyName": family, "styleName": style, "format":"TrueType",
                  "source":"source.ufo", "font":"font.ttf", "proof":"proof.png",
                  "unitsPerEm": upm, "tables": tags, "codepoints": [f"U+{code:04X}" for code in sorted(cmap)],
                  "fontSha256":hashlib.sha256(binary).hexdigest(), "rasterSizePx":size, "proofs":proofs}
        (stage/"receipt.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n",encoding="utf-8")
        os.rename(stage, output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="UFO3 directory or UTF-8 JSON outline design")
    parser.add_argument("output", type=Path, help="New delivery directory")
    parser.add_argument("--word", action="append", required=True, dest="words", help="Repeat for each proof string")
    parser.add_argument("--size", type=int, default=96, help="Proof size in pixels")
    args = parser.parse_args()
    result = build(args.source, args.output, args.words, args.size)
    print(result["familyName"], result["fontSha256"])


if __name__ == "__main__":
    main()
