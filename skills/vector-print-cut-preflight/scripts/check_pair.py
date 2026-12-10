"""Check a single print sheet against a separate vector cut file and placement plan."""
import argparse
import io
import json
import math
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from pypdf import PdfReader

from svgelements import Close, Path as VectorPath, Shape, SVG

MM_PER_PX = 25.4 / 96
SHAPES = {"path", "circle", "ellipse", "rect", "polygon", "polyline", "line"}
NAMESPACE = "{http://www.w3.org/2000/svg}"
MM_PER_UNIT = {"mm": 1, "cm": 10, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6, "px": MM_PER_PX}
LENGTH = re.compile(r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*(mm|cm|in|pt|pc|px)\s*")
GEOMETRY_LENGTHS = {"x", "y", "cx", "cy", "x1", "y1", "x2", "y2", "r", "rx", "ry", "width", "height"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def svg_measurement(value):
    match = LENGTH.fullmatch(value or "")
    require(match, "Declare the SVG sheet width and height with physical units or CSS px.")
    length = float(match[1]) * MM_PER_UNIT[match[2]]
    require(math.isfinite(length) and length > 0, "Invalid sheet dimension.")
    return length


def svg_contours(file):
    raw = file.read_bytes()
    root = ET.fromstring(raw)
    require(root.tag == NAMESPACE + "svg", "Expected an SVG sheet.")
    sheet = [svg_measurement(root.get(axis)) for axis in ("width", "height")]
    shape_count = 0
    for node in root.iter():
        tag = node.tag.removeprefix(NAMESPACE)
        require(node.tag.startswith(NAMESPACE) and (node is root or tag in SHAPES | {"g", "title", "desc"}),
                f"Expand or remove unsupported cut-layer element: {tag}.")
        attrs = dict(node.attrib)
        if attrs.get("style"):
            for declaration in attrs["style"].split(";"):
                if declaration.strip():
                    key, value = declaration.split(":", 1)
                    require(key.strip() in {"stroke", "stroke-width", "fill", "stroke-linejoin", "stroke-linecap",
                                            "fill-rule", "stroke-miterlimit"}, f"Unverified style: {key}.")
                    attrs[key.strip()] = value.strip()
        forbidden = {"display", "visibility", "clip-path", "mask", "filter", "href", "stroke-dasharray",
                     "marker", "marker-start", "marker-mid", "marker-end", "opacity", "stroke-opacity"}
        require(not forbidden.intersection(attrs), "Expand hidden, clipped, dashed, marked, or translucent geometry first.")
        # The geometry reader rounds its inch-per-mm constant. Convert absolute
        # lengths once using the CSS mm/px ratio so inclusive tolerances stay symmetric.
        for key in GEOMETRY_LENGTHS.intersection(node.attrib):
            match = LENGTH.fullmatch(node.attrib[key])
            if match:
                node.set(key, str(float(match[1]) * MM_PER_UNIT[match[2]] / MM_PER_PX))
        shape_count += int(tag in SHAPES)
    parsed = SVG.parse(io.BytesIO(ET.tostring(root)), ppi=96, reify=True, on_error="raise")
    shapes = [s for s in parsed.elements() if isinstance(s, Shape)]
    require(len(shapes) == shape_count and shapes, "Some cut geometry is empty or unparsed.")
    boxes, geometry = [], []
    for s in shapes:
        path = VectorPath(s)
        path.reify()
        paths = list(path.as_subpaths())
        require(paths, "Empty shape.")
        for sub in paths:
            require(isinstance(sub[-1], Close), "An open subpath was found. Close it explicitly.")
            contour = VectorPath(sub)
            box = contour.bbox()
            require(box and all(math.isfinite(v) for v in box) and box[2] > box[0] and box[3] > box[1],
                    "A cut contour has zero or invalid bounds.")
            boxes.append([v * MM_PER_PX for v in box])
            geometry.append(contour.d())
    return sheet, boxes, geometry


def pdf_sheet(file, tolerance):
    pdf = PdfReader(file)
    require(len(pdf.pages) == 1, "Expected a single print sheet.")
    page = pdf.pages[0]
    require(page.rotation % 360 == 0, "Flatten page rotation before comparing coordinates.")
    factor = float(page.user_unit) * 25.4 / 72
    require(math.isfinite(factor) and factor > 0, "Invalid PDF unit.")
    require(all(abs(float(a) - float(b)) * factor <= tolerance for a, b in zip(page.cropbox, page.mediabox)),
            "PDF crop and media boxes differ. Agree the sheet origin before comparison.")
    return [float(page.mediabox.width) * factor, float(page.mediabox.height) * factor]


def close_enough(left, right, tolerance):
    # The reader serializes an intermediate viewport matrix as decimal text.
    # Allow its numerical precision at the coordinate scale, even near zero.
    return len(left) == len(right) and all(
        abs(a - b) <= tolerance + 1e-12 * max(abs(a), abs(b), 1.0) for a, b in zip(left, right))


def vector(row, size):
    require(isinstance(row, list) and len(row) == size and
            all(type(v) in (float, int) and math.isfinite(v) for v in row), "Invalid measurement in plan.")
    return row


def inspect_pair(pdf, svg, plan):
    tol = plan["tolerance_mm"]
    require(type(tol) in (float, int) and math.isfinite(tol) and tol > 0, "Invalid tolerance.")
    target = vector(plan["sheet_mm"], 2)
    require(min(target) > 0, "Invalid sheet in plan.")
    expected = [vector(row, 4) for row in plan["boxes_mm"]]
    require(expected, "Placement plan is empty.")
    for x0, y0, x1, y1 in expected:
        require(0 <= x0 < x1 <= target[0] and 0 <= y0 < y1 <= target[1], "Invalid or off-sheet placement.")
    paper = pdf_sheet(pdf, tol)
    canvas, boxes, paths = svg_contours(svg)
    require(close_enough(target, canvas, tol) and close_enough(target, paper, tol)
            and close_enough(canvas, paper, tol), "PDF, SVG or expected sheet dimensions differ.")
    require(len(boxes) == len(expected), f"Found {len(boxes)} contours for {len(expected)} placements.")
    matched = set()
    for box in boxes:
        candidates = [i for i, row in enumerate(expected) if close_enough(box, row, tol)]
        require(len(candidates) == 1, f"No unique planned position for cut bounds {box}.")
        require(candidates[0] not in matched, "Multiple contours occupy the same planned position.")
        matched.add(candidates[0])
    return {"pdf_sheet_mm": paper, "svg_sheet_mm": canvas, "closed_contours": len(boxes),
            "measured_boxes_mm": boxes, "tolerance_mm": tol}, paths


def make_proof(pdf, sheet, paths, destination):
    import pymupdf
    require(destination.suffix.lower() == ".png", "Proof output must be a new PNG.")
    root = ET.Element("svg", {"xmlns": NAMESPACE[1:-1], "width": f"{sheet[0]}mm", "height": f"{sheet[1]}mm",
                              "viewBox": f"0 0 {sheet[0] / MM_PER_PX} {sheet[1] / MM_PER_PX}"})
    for d in paths:
        ET.SubElement(root, "path", {"d": d, "stroke": "#ff0080", "stroke-width": "0.9", "fill": "none"})
    with pymupdf.open(pdf) as art, pymupdf.open(stream=ET.tostring(root), filetype="svg") as overlay:
        with pymupdf.open(stream=overlay.convert_to_pdf(), filetype="pdf") as lines:
            art[0].show_pdf_page(art[0].rect, lines, 0)
        data = art[0].get_pixmap(dpi=144, alpha=False).tobytes("png")
    with destination.open("xb") as output:
        output.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pdf", "svg", "plan"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--proof", type=Path)
    args = parser.parse_args()
    try:
        result, paths = inspect_pair(args.pdf, args.svg, json.loads(args.plan.read_bytes()))
        if args.proof:
            make_proof(args.pdf, result["svg_sheet_mm"], paths, args.proof)
        print(json.dumps(result, indent=2))
    except (ValueError, KeyError, OSError, IndexError, TypeError) as error:
        parser.exit(1, f"Preflight: {error}\n")
