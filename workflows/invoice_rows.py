"""Offline scan-to-Excel for invoices with printed description, quantity, unit price and amount columns."""
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import tempfile
import unicodedata
from decimal import Decimal, ROUND_HALF_UP

from PIL import Image, ImageOps

FIELDS = ("description", "quantity", "unitPrice", "amount")
HEADINGS = {
    "description": {"description", "item", "item description", "service", "aciklama", "urun", "hizmet"},
    "quantity": {"quantity", "qty", "miktar", "adet"},
    "unitPrice": {"unit price", "unit cost", "price", "rate", "birim fiyat"},
    "amount": {"amount", "line total", "line amount", "tutar", "toplam"},
}
CENT = Decimal("0.01")


def norm(text):
    return " ".join("".join(c for c in unicodedata.normalize("NFKD", text.casefold().replace("ı", "i"))
                            if not unicodedata.combining(c)).split()).strip(" :.")


def number(text, *, monetary=False):
    """Amounts use explicit cent precision. A lone 1.234 or 1,234 is ambiguous."""
    t = re.sub(r"^(?:USD|EUR|TRY|GBP|[$€£₺])\s*|\s*(?:USD|EUR|TRY|GBP|[$€£₺])$", "", text.strip(), flags=re.I)
    if re.fullmatch(r"\(.*\)", t):
        t = "-" + t[1:-1]
    direct = r"[+-]?\d+"
    # Spaces may group thousands, but must not combine two OCR tokens masquerading as cents.
    if re.fullmatch(r"[+-]?\d{1,3}(?:[ \u00a0]\d{3})+[.,]\d{2}", t):
        t = t.replace(" ", "").replace("\u00a0", "")
    if re.fullmatch(direct, t) and not monetary:
        val = t
    elif re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)\.\d{2}", t):
        val = t.replace(",", "")
    elif re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:\.\d{3})+),\d{2}", t):
        val = t.replace(".", "").replace(",", ".")
    elif not monetary and re.fullmatch(r"[+-]?\d+[.,]\d", t):
        val = t.replace(",", ".")
    else:
        return None
    if len(re.sub(r"\D", "", val).lstrip("0")) > 15:
        return None
    return Decimal(val)


def center(region):
    left, top, right, bottom = region["box"]
    return (left + right) / 2, (top + bottom) / 2


def heading_slope(regions):
    """Estimate the table baseline from independently recognized column labels."""
    labels = []
    for region in regions:
        if not region.get("box"):
            continue
        word = norm(region["text"])
        field = next((key for key, aliases in HEADINGS.items() if word in aliases), None)
        if field:
            x, y = center(region)
            labels.append((field, x, y, region["box"][3] - region["box"][1]))
    if len({label[0] for label in labels}) < 3:
        return 0.0, 0
    height = statistics.median(label[3] for label in labels)
    best, fitted = (0, 0.0, 0.0), 0.0
    for i, (first, x, y, _) in enumerate(labels):
        for second, xx, yy, _ in labels[i + 1:]:
            if first == second or abs(xx - x) < 3 * height:
                continue
            slope = (yy - y) / (xx - x)
            if abs(slope) > math.tan(math.radians(8)):
                continue
            closest = {}
            for name, px, py, _ in labels:
                residual = abs((py - y) - slope * (px - x))
                if residual <= height * .35 and (name not in closest or residual < closest[name][0]):
                    closest[name] = residual, px, py
            if len(closest) < 3:
                continue
            support = list(closest.values())
            spread = max(q[1] for q in support) - min(q[1] for q in support)
            rank = (len(support), -sum(q[0] for q in support), spread)
            if rank > best:
                pair_slopes = [(qy - py) / (qx - px) for j, (_, px, py) in enumerate(support)
                               for _, qx, qy in support[j + 1:] if abs(qx - px) >= 3 * height]
                best, fitted = rank, statistics.median(pair_slopes)
    return fitted, best[0]


def group_lines(regions, slope=0.0):
    def baseline(cell):
        x, y = center(cell)
        return y - slope * x
    usable = [r for r in regions if r.get("box")]
    lines = []
    for region in sorted(usable, key=lambda r: (baseline(r), r["box"][0])):
        height = region["box"][3] - region["box"][1]
        if lines and abs(baseline(region) - statistics.median(map(baseline, lines[-1]))) <= .54 * height:
            lines[-1].append(region)
        else:
            lines.append([region])
    return [sorted(line, key=lambda cell: cell["box"][0]) for line in lines]


def anchors(line):
    mapped = {}
    for pos, cell in enumerate(line):
        next_cells = line[pos:pos+2]
        for cells in (next_cells, [cell]):
            key = norm(" ".join(c["text"] for c in cells))
            field = next((k for k,v in HEADINGS.items() if key in v), None)
            if field and field not in mapped:
                mapped[field] = (cells[0]["box"][0]+cells[-1]["box"][2])/2
    if len(mapped)==len(FIELDS) and len(set(mapped.values()))==len(FIELDS):
        return mapped
    return None


def footer_kind(text):
    # Match the whole printed label. A description such as “Tax consulting” is an item.
    label = re.sub(r"(?:[$€£₺]|USD|EUR|TRY|GBP)?\s*[+-]?\d[\d.,]*\s*(?:USD|EUR|TRY|GBP|[$€£₺])?\s*$", "", text, flags=re.I)
    label = norm(label)
    for field, pattern in (
        ("count",r"(?:line count|item count|number of (?:items|lines)|satir sayisi)"),
        ("subtotal",r"(?:sub\s*total|ara toplam)"),
        ("tax",r"(?:vat|tax|sales tax|kdv)(?:\s*(?:\d+(?:[.,]\d+)?\s*%|%\s*\d+(?:[.,]\d+)?))?"),
        ("total",r"(?:grand total|total due|amount due|invoice total|total|genel toplam|odenecek tutar)"),
    ):
        if re.fullmatch(pattern,label):
            return field
    return None


PAGE_MARKER = re.compile(r"\b(?:page|sayfa)\s+(\d+)\s*(?:of|/)\s*(\d+)\b(?![.,]\d)", re.I)


def has_table_value(line, header):
    if not header:
        return False
    for region in line:
        field = min(header, key=lambda key: abs(header[key] - center(region)[0]))
        if field != "description" and any(ch.isdigit() for ch in region["text"]):
            return True
    return False


def page_markers(line, header):
    """Keep a page reference inside a charged item, and read markers beside other footer text."""
    words = [region["text"].strip() for region in line]
    text = " ".join(words)
    matches = list(PAGE_MARKER.finditer(text))
    if not matches:
        return [], line
    offset = 0
    kept = []
    description_marker = False
    for region, word in zip(line, words):
        end = offset + len(word)
        segments = []
        cursor = offset
        for match in matches:
            if match.end() <= offset or match.start() >= end:
                continue
            segments.append(text[cursor:max(cursor, match.start())])
            cursor = min(end, match.end())
            if header and min(header, key=lambda key: abs(header[key] - center(region)[0])) == "description":
                description_marker = True
        segments.append(text[cursor:end])
        remainder = " ".join("".join(segments).split())
        if remainder:
            kept.append(dict(region, text=remainder))
        offset = end + 1
    # “Page 1 of 3” also occurs as an actual service/product name. Its other cells
    # have table-column meaning and must never be discarded as pagination.
    if description_marker and has_table_value(kept, header):
        return [], line
    return [(int(m[1]), int(m[2])) for m in matches], kept


def currency_round(amount):
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def extract(pages):
    rows, controls, issues = [], {}, []
    for page_no, page in enumerate(pages,1):
        header = None
        seen_header = False
        slope, heading_count = heading_slope(page["regions"])
        page["rowGrouping"] = dict(baselineAngleDegrees=round(math.degrees(math.atan(slope)), 3),
                                   headingLabelsUsed=heading_count, coordinates="unchanged original OCR boxes")
        for line in group_lines(page["regions"], slope):
            markers, line = page_markers(line, header)
            words = [r["text"].strip() for r in line]
            text = " ".join(words).strip()
            if any(marker != (page_no, len(pages)) for marker in markers):
                issues.append(f"page_{page_no}_printed_page_sequence_differs")
            if markers and not footer_kind(text) and not has_table_value(line, header):
                continue
            header_candidate = anchors(line)
            if header_candidate:
                header = header_candidate
                seen_header = True
                continue
            if not seen_header:
                continue
            field = footer_kind(text)
            if field:
                # When a line's label and amount share one OCR region, capture the final amount only.
                pattern = r"([+-]?\d[\d.,]*)\s*(?:USD|EUR|TRY|GBP|[$€£₺])?\s*$"
                m = re.search(pattern,text)
                value = number(m.group(1),monetary=field!="count") if m else None
                if field in controls:
                    issues.append("multiple_"+field+"_controls")
                controls[field] = value
                if field=="tax":
                    rate = re.search(r"(\d+(?:[.,]\d+)?)\s*%|%\s*(\d+(?:[.,]\d+)?)",text)
                    controls["rate"] = number(next(x for x in rate.groups() if x)) if rate else None
                header = None
                continue
            if not header:
                if re.search(r"\d[\d.,]*[.,]\d{2}\b",text):
                    issues.append(f"page_{page_no}_unclassified_footer_amount")
                continue
            cells = {k:[] for k in FIELDS}
            for r in line:
                x=(r["box"][0]+r["box"][2])/2
                field = min(header, key=lambda k:abs(header[k]-x))
                cells[field].append(r["text"])
            raw = {k:" ".join(v).strip() for k,v in cells.items()}
            row = dict(page=page_no, box=[min(x["box"][0] for x in line),min(x["box"][1] for x in line),
                                            max(x["box"][2] for x in line),max(x["box"][3] for x in line)],
                       raw=raw,description=raw["description"] or None,issues=[])
            for key in FIELDS[1:]:
                row[key] = number(raw[key],monetary=key!="quantity")
            for key in FIELDS:
                if row[key] is None:
                    row["issues"].append("missing_or_ambiguous_"+key)
            if all(row[key] is not None for key in FIELDS[1:]):
                if currency_round(row["quantity"]*row["unitPrice"]) != row["amount"]:
                    row["issues"].append("quantity_times_price_differs_from_print")
            rows.append(row)
        if not seen_header:
            issues.append(f"page_{page_no}_table_header_unresolved")
        if page.get("candidateLimitReached"):
            issues.append(f"page_{page_no}_ocr_region_limit")
    if not rows:
        issues.append("no_readable_item_rows")
    for key in ("subtotal","tax","rate","total","count"):
        if controls.get(key) is None:
            issues.append("missing_or_ambiguous_"+key+"_control")
    if controls.get("count") is not None and controls["count"]!=len(rows):
        issues.append("printed_line_count_differs")
    if all(row["amount"] is not None for row in rows) and rows and controls.get("subtotal") is not None:
        if sum(row["amount"] for row in rows)!=controls["subtotal"]:
            issues.append("item_sum_differs_from_printed_subtotal")
    if all(controls.get(k) is not None for k in ("subtotal","tax","rate","total")):
        if currency_round(controls["subtotal"]*controls["rate"]/100)!=controls["tax"]:
            issues.append("tax_differs_from_printed_rate")
        if controls["subtotal"]+controls["tax"]!=controls["total"]:
            issues.append("subtotal_and_tax_differ_from_total")
    return rows, controls, list(dict.fromkeys(issues))


def raster_pages(source, temp):
    if source.suffix.lower()==".pdf":
        import fitz
        with fitz.open(source) as pdf:
            if pdf.needs_pass or not 1<=len(pdf)<=30:
                raise ValueError("Şifreli veya 30 sayfadan büyük PDF bu yerel akışta desteklenmiyor")
            for i, page in enumerate(pdf):
                size=max(page.rect.width,page.rect.height)
                if not size or min(page.rect.width,page.rect.height)<=0:
                    raise ValueError("PDF sayfa boyutu geçersiz")
                scale=min(2.5,2200/size)
                pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False,colorspace=fitz.csRGB)
                out=temp/f"page-{i+1}.png"
                pix.save(out)
                yield out
        return
    if source.suffix.lower() not in {".png",".jpg",".jpeg",".tif",".tiff"}:
        raise ValueError("PNG/JPEG/TIFF görüntüsü veya PDF gerekli")
    with Image.open(source) as image:
        if not 1<=image.n_frames<=30:
            raise ValueError("Görüntü 1–30 sayfa olmalı")
        for i in range(image.n_frames):
            image.seek(i)
            if image.width*image.height>16_000_000:
                raise ValueError("OCR sayfası 16 milyon pikseli aşıyor")
            rgba=ImageOps.exif_transpose(image).convert("RGBA")
            page=Image.new("RGB",rgba.size,"white")
            page.paste(rgba,mask=rgba.getchannel("A"))
            out=temp/f"page-{i+1}.png"
            page.save(out)
            yield out


def read_ocr(page_paths, engine, temporary):
    if engine=="paddle":
        from panel_reader import read_panel, _read_line
        pages=[]
        for path in page_paths:
            page=read_panel(path)
            # A square single-digit cell may be tagged uncertain by the panel detector.
            with Image.open(path) as image:
                for region in page["regions"]:
                    if not region["text"] and region["status"]=="UNCERTAIN_ORIENTATION":
                        crop=image.crop(region["box"]).convert("RGB")
                        padded=Image.new("RGB",(crop.width+crop.height,crop.height),"white")
                        padded.paste(crop,(crop.height//2,0))
                        region["text"],region["status"]=_read_line(padded)
            pages.append(page)
        return pages
    if engine!="easyocr":
        raise ValueError("engine için paddle, easyocr veya compare seçin")
    import easyocr
    import numpy as np
    import torch
    os.environ.setdefault("TORCH_FORCE_WEIGHTS_ONLY_LOAD","1")
    torch.set_num_threads(min(4,os.cpu_count() or 1))
    reader=easyocr.Reader(["en"],gpu=False,download_enabled=False,verbose=False,
                          model_storage_directory=str(Path.home()/".EasyOCR/model"),user_network_directory=str(temporary))
    pages=[]
    for path in page_paths:
        with Image.open(path) as im:
            rec=reader.readtext(np.asarray(im.convert("RGB")),detail=1,paragraph=False,canvas_size=1800)
        boxes=[]
        for polygon,text,confidence in rec:
            x,y=zip(*polygon)
            boxes.append(dict(text=text,box=[int(min(x)),int(min(y)),int(max(x)),int(max(y))],confidence=float(confidence)))
        pages.append(dict(regions=boxes,engine="EasyOCR English",candidateLimitReached=False,downloadEnabled=False))
    return pages


def excel(report, dest):
    from invoice_workbook import write_workbook
    write_workbook(json.loads(report.read_text(encoding="utf8")), dest / "invoice-rows.xlsx")


def check(job, root, dest):
    from delivery_tasks import asset
    source=asset(root,job["source"])
    engine=job.get("engine","paddle")
    if engine not in ("paddle","easyocr","compare"):
        raise ValueError("engine için paddle, easyocr veya compare seçin")
    engines=("paddle","easyocr") if engine=="compare" else (engine,)
    runs={}
    with tempfile.TemporaryDirectory() as tmp:
        directory=Path(tmp)
        pages=list(raster_pages(source,directory))
        for name in engines:
            ocr=read_ocr(pages,name,directory)
            rows,controls,issues=extract(ocr)
            runs[name]=dict(rows=rows,controls=controls,issues=issues,ocr=ocr)
    primary=runs[engines[0]]
    rows,controls,issues=primary["rows"],primary["controls"],list(primary["issues"])
    if len(engines)==2:
        other=runs[engines[1]]
        if other["issues"]:
            issues.append("second_ocr_has_document_issues")
        if len(rows)!=len(other["rows"]):
            issues.append("ocr_engines_disagree_on_item_count")
        for current,alt in zip(rows,other["rows"]):
            for k in FIELDS:
                if current[k]!=alt[k]:
                    current["issues"].append("ocr_disagreement_"+k)
        if controls!=other["controls"]:
            issues.append("ocr_engines_disagree_on_printed_controls")
    needs=bool(issues or any(r["issues"] for r in rows))
    with source.open("rb") as f:
        source_hash=hashlib.file_digest(f,"sha256").hexdigest()
    currency=sorted({currency for page in primary["ocr"] for region in page["regions"]
                     for currency in re.findall(r"\b(?:USD|EUR|GBP|TRY|CAD|AUD|CHF|JPY)\b",region["text"])})
    data=dict(source=source.name,sourceSHA256=source_hash,currencyCodesObserved=currency,engines=list(engines),
              assessment="NEEDS_REVIEW" if needs else "PRINTED_CONTROLS_RECONCILED",needsReview=needs,
              rows=rows,controls=controls,issues=issues,
              limitation="Kontrol, OCR ile okunan basılı değerlerin iç tutarlılığını ölçer. Kaynak faturanın ticari doğruluğunu doğrulamaz.",
              evidence=runs)
    report=dest/"invoice-check.json"
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    with (dest/"invoice-rows.csv").open("w",encoding="utf-8-sig",newline="") as out:
        writer=csv.writer(out)
        writer.writerow(("page",*FIELDS,"issues"))
        for row in rows:
            desc=row["description"] or ""
            if desc.lstrip().startswith(("=","@","+","-")):
                desc="'"+desc
            writer.writerow((row["page"],desc,row["quantity"],row["unitPrice"],row["amount"],"|".join(row["issues"])))
    excel(report,dest)
    return dict(assessment=data["assessment"],needsReview=needs,rows=len(rows),issues=issues,
                flaggedRows=sum(bool(r["issues"]) for r in rows),report="invoice-check.json",rowsCsv="invoice-rows.csv",
                workbook="invoice-rows.xlsx",engines=list(engines))
