"""Bind supplied translations to local OCR and edit contrasting text in enclosed, flat-color balloons."""
import base64
import xml.etree.ElementTree as ET
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import tempfile
import unicodedata

import cv2
import numpy as np
from PIL import Image, ImageFont, ImageOps
from fontTools.ttLib import TTFont

from delivery_tasks import archive, asset, cleanup, lettering, read_image
import panel_reader


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def local_seal(payload, token=None):
    """Only reuse an unchanged receipt minted for this Windows account. Other hosts can reread."""
    if os.name != "nt":
        return None
    try:
        import win32crypt
        fingerprint = hashlib.sha256(b"comic-page-ocr-v1\0" + canonical(payload)).digest()
        if token is None:
            return win32crypt.CryptProtectData(fingerprint, "Local comic page OCR", None, None, None, 1).hex()
        if not isinstance(token, str) or len(token) > 4096:
            return False
        return win32crypt.CryptUnprotectData(bytes.fromhex(token), None, None, None, 1)[1] == fingerprint
    except (ImportError, OSError, ValueError):
        return None
    except Exception as error:
        if error.__class__.__module__ in {"pywintypes", "win32crypt"}:
            return None
        raise


def observed(source, source_sha, identity):
    panel = panel_reader.read_panel(source)
    regions = []
    for i, item in enumerate(sorted(panel["regions"], key=lambda r:(r["box"][1], r["box"][0], r["box"][3], r["box"][2], r["text"]))):
        record = dict(source=item["text"], box=item["box"], orientation=item["orientation"], status=item["status"],
                      detectionScore=item["detectionScore"])
        record["id"] = digest(canonical([source_sha, identity, i, record]))[:24]
        regions.append(record)
    return dict(schema=1, sourceSHA256=source_sha, readerIdentity=identity, size=panel["size"], engine=panel["engine"],
                detectionLimit=panel["candidateLimitReached"], pageStatus=panel["status"], regions=regions)


def get_observation(job, root, source, source_sha):
    identity = digest(canonical([digest(Path(panel_reader.__file__).read_bytes()), panel_reader.MODEL_HASHES]))
    if not job.get("translationRequest"):
        return observed(source, source_sha, identity), "fresh_local_ocr"
    req = asset(root, job["translationRequest"])
    if req.stat().st_size > 4_000_000:
        raise ValueError("OCR istek dosyası çok büyük")
    request = json.loads(req.read_text(encoding="utf-8-sig"))
    supplied = {k:request[k] for k in ("schema","sourceSHA256","readerIdentity","size","engine","detectionLimit","pageStatus","regions")}
    if supplied["schema"] != 1 or supplied["sourceSHA256"] != source_sha or supplied["readerIdentity"] != identity:
        raise ValueError("OCR isteği bu kaynak sürümüne ve okuyucuya ait değil")
    token = request.get("localSeal")
    if token and local_seal(supplied, token) is True:
        return supplied, "verified_local_receipt"
    fresh = observed(source, source_sha, identity)
    if canonical(fresh) != canonical(supplied):
        raise ValueError("OCR istek içeriği bu sayfanın yeniden okunan bölgeleriyle uyuşmuyor")
    return fresh, "fresh_local_ocr_verified_request"


def valid_area(area):
    return (isinstance(area, list) and len(area) == 4 and
            all(type(x) in (float, int) and math.isfinite(x) for x in area) and
            0 <= area[0] < area[2] <= 1 and 0 <= area[1] < area[3] <= 1)


def covers(area, box, size):
    l,t,r,b = box
    x,y,xx,yy = [n * size[i % 2] for i,n in enumerate(area)]
    overlap = max(0,min(xx,r)-max(x,l))*max(0,min(yy,b)-max(y,t))
    return overlap >= .80*(r-l)*(b-t) and x <= (l+r)/2 <= xx and y <= (t+b)/2 <= yy


def bind(entries, observation):
    regions = observation["regions"]
    claims, errors = {}, []
    for i, entry in enumerate(entries):
        if not isinstance(entry,dict) or not isinstance(entry.get("source"),str) or not isinstance(entry.get("target"),str):
            raise ValueError("Her çeviri source ve target metni taşımalı")
        src,target = entry["source"],entry["target"]
        if not src.strip() or not target.strip() or len(target)>1600 or any(unicodedata.category(c)=="Cc" for c in target):
            raise ValueError("Okunabilir kaynak ve tek paragraf hedef metni gerekli")
        matches = [r for r in regions if r["status"]=="READ" and normalize(r["source"])==normalize(src)]
        if "regionId" in entry:
            if not isinstance(entry["regionId"],str):
                raise ValueError("regionId yazı olmalı")
            matches = [r for r in matches if r["id"]==entry["regionId"]]
        if "area" in entry:
            if not valid_area(entry["area"]):
                raise ValueError("area normalize [sol, üst, sağ, alt] olmalı")
            matches = [r for r in matches if covers(entry["area"],r["box"],observation["size"])]
        if len(matches)!=1:
            errors.append(dict(translation=i,source=src,reason="ambiguous_source" if matches else "source_or_position_unmatched"))
            continue
        claims.setdefault(matches[0]["id"],[]).append((i,target))
    result = {}
    for key, group in claims.items():
        if len(group)==1:
            result[key]=group[0][1]
        else:
            errors.extend(dict(translation=i,regionId=key,reason="multiple_translations_for_region") for i,_ in group)
    return result,errors


def font_file(root,name):
    if not isinstance(name,str) or Path(name).suffix.lower() not in {".ttf",".otf"}:
        raise ValueError("TTF/OTF yazı tipi gerekli")
    try:
        return asset(root,name)
    except FileNotFoundError:
        if Path(name).name != name:
            raise
        return asset(Path(os.environ["WINDIR"],"Fonts").resolve(),name)


class LayoutReview(ValueError):
    pass


def balloon(image, box):
    l,t,r,b = box
    crop=image[t:b,l:r,:3]
    samples=crop.reshape(-1,3)
    # Select the most common paper color, independent of source language and exact palette.
    bins=(samples.astype(np.int32)//16) @ np.array([256,16,1])
    picked=np.bincount(bins,minlength=4096).argmax()
    paper=np.median(samples[bins==picked],axis=0).astype(np.int16)
    diff=np.max(np.abs(image[:,:,:3].astype(np.int16)-paper),axis=2)
    flat=(diff<=16).astype(np.uint8)
    _,labels,stats,_=cv2.connectedComponentsWithStats(flat,8)
    candidates=labels[t:b,l:r]; ids,counts=np.unique(candidates[candidates>0],return_counts=True)
    if not len(ids):
        raise LayoutReview("enclosed_balloon_not_found")
    component=int(ids[counts.argmax()]);x,y,w,h,area=map(int,stats[component])
    height,width=flat.shape
    if x<=0 or y<=0 or x+w>=width or y+h>=height or area>.65*height*width:
        raise LayoutReview("enclosed_balloon_not_found")
    if area<(r-l)*(b-t)*.75:
        raise LayoutReview("unstable_balloon_background")
    tile=(labels[y:y+h,x:x+w]==component).astype(np.uint8)
    contours,_=cv2.findContours(tile,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    shape=np.zeros((height,width),np.uint8)
    cv2.drawContours(shape,contours,-1,255,cv2.FILLED,offset=(x,y))
    if np.count_nonzero(shape[t:b,l:r]) < crop.shape[0]*crop.shape[1]*.92:
        raise LayoutReview("source_overlaps_balloon_edge")
    return shape,diff,(x,y,x+w,y+h)


def uncertain_ink_tip(component):
    """A long, thin, one-sided spur can be pen artwork touching a heavier letter."""
    # Baseline stroke width comes from local maxima of the distance to paper.
    # The padding gives edge pixels the same definition as pixels inside the glyph.
    padded=np.pad(component.astype(np.uint8),1)
    distance=cv2.distanceTransform(padded,cv2.DIST_L2,5)
    ridges=(distance>0)&(distance==cv2.dilate(distance,np.ones((3,3),np.uint8)))
    stroke=max(1.0,2*float(np.median(distance[ridges]))-1)
    for projection in (component.sum(axis=0),component.sum(axis=1)):
        tips=[]
        for profile in (projection,projection[::-1]):
            body=np.flatnonzero(profile>stroke*.5)
            length=int(body[0]) if body.size else 0
            width=int(profile[:length].max()) if length else 0
            thin=length>=max(4,2.5*width) and profile[length]>=1.8*width
            tips.append((length,width) if thin else None)
        if any(tips):
            # Paired terminals of similar lengths and weights support a crossbar or serif.
            if not all(tips):
                return True
            (a,wa),(b,wb)=tips
            if max(a,b)>1.5*min(a,b) or abs(wa-wb)>1:
                return True
    return False


def check_ink_extension(core, left, top, right, bottom):
    # Beyond the OCR boundary, accept local continuations and rounded tips. A
    # newly widening branch has no supporting shape inside the detected word.
    for rows,lo,hi in ((core,top,bottom),(core.T,left,right)):
        for edge,outer in ((rows[lo],rows[:lo][::-1]),(rows[hi-1],rows[hi:])):
            previous=edge.astype(bool)
            for row in outer:
                reachable=previous.copy()
                reachable[1:] |= previous[:-1]
                reachable[:-1] |= previous[1:]
                if np.any((row!=0)&~reachable):
                    raise LayoutReview("source_ink_extension_ambiguous")
                previous=row.astype(bool)


def source_mask(image,region,shape,diff):
    l,t,r,b=region["box"]
    core=(diff[t:b,l:r]>=48).astype(np.uint8)
    if core[0].any() or core[-1].any() or core[:,0].any() or core[:,-1].any():
        # An OCR box can end on a serif or an overshooting accent. Follow only
        # ink components anchored inside that box, within a narrow local margin.
        height,width=shape.shape
        margin=max(2,min(8,round(min(r-l,b-t)*.18)))
        left,top=max(0,l-margin),max(0,t-margin)
        right,bottom=min(width,r+margin),min(height,b+margin)
        extended=(diff[top:bottom,left:right]>=48).astype(np.uint8)
        _,labels=cv2.connectedComponents(extended,connectivity=8)
        original=labels[t-top:b-top,l-left:r-left]
        ids=np.unique(original[original!=0])
        core=np.isin(labels,ids).astype(np.uint8)
        if core[0].any() or core[-1].any() or core[:,0].any() or core[:,-1].any():
            raise LayoutReview("source_ink_reaches_detection_edge")
        check_ink_extension(core,l-left,t-top,r-left,b-top)
        l,t,r,b=left,top,right,bottom
    count,labels,stats,centers=cv2.connectedComponentsWithStats(core,8)
    active=np.count_nonzero(core)
    if not .025*core.size <= active <= .62*core.size or count<2:
        raise LayoutReview("source_ink_not_isolated")
    for index,(x,y,w,h,_) in enumerate(stats[1:],1):
        if max(w,h)>=5 and uncertain_ink_tip(labels[y:y+h,x:x+w]==index):
            raise LayoutReview("source_ink_attachment_ambiguous")
    char_height,angle=source_metrics(region["orientation"], r-l, stats, centers)
    marked=np.zeros(shape.shape,np.uint8)
    marked[t:b,l:r]=core*255
    expanded=cv2.dilate(marked,np.ones((5,5),np.uint8))
    if np.any((expanded!=0)&(marked==0)&(diff>=48)):
        raise LayoutReview("source_ink_neighbour_ambiguous")
    marked=expanded
    interior=cv2.erode(shape,np.ones((5,5),np.uint8))
    if np.any((marked!=0)&(interior==0)):
        raise LayoutReview("source_ink_touches_art")
    if image.shape[2]==4 and np.any(image[:,:,3][marked!=0]!=255):
        raise LayoutReview("transparency_requires_review")
    color=np.median(image[t:b,l:r,:3][core!=0],axis=0).astype(int)
    return marked,int(char_height),("#%02x%02x%02x"%tuple(color)),angle


def source_metrics(orientation, width, stats, centers):
    angle=None
    if orientation=="horizontal":
        char_height=max(s[cv2.CC_STAT_HEIGHT] for s in stats[1:])
        points=[xy for st,xy in zip(stats[1:],centers[1:]) if st[cv2.CC_STAT_HEIGHT]>=char_height*.65]
        slopes=[(qy-py)/(qx-px) for i,(px,py) in enumerate(points) for qx,qy in points[i+1:] if abs(qx-px)>.20*width]
        if not slopes:
            raise LayoutReview("source_baseline_uncertain")
        angle=math.degrees(math.atan(statistics.median(slopes)))
        if abs(angle)>9:
            raise LayoutReview("angled_source_requires_layout_review")
    elif orientation=="vertical":
        char_height=width
    else:
        raise LayoutReview("source_orientation_uncertain")
    return int(char_height),angle


def guide_bounds(box, size):
    l,t,r,b = box
    margin = max(2,min(8,round(min(r-l,b-t)*.18)))
    return max(0,l-margin),max(0,t-margin),min(size[0],r+margin),min(size[1],b+margin)


def read_clean_reference(job, root, picture, pixels, regions):
    if "reference" not in job and "mask" not in job and job.get("method") != "reference":
        return None
    if "reference" not in job or job.get("method", "reference") != "reference":
        raise ValueError("Kılavuzlu temizleme için hizalı yazısız referans sayfası gerekli")
    plate = page_pixels(asset(root, job["reference"]))
    if plate.size != picture.size:
        raise ValueError("Referans ile sayfanın boyutları uyuşmuyor")
    if plate.info.get("icc_profile") and picture.info.get("icc_profile") and plate.info["icc_profile"] != picture.info["icc_profile"]:
        raise ValueError("Referans ile sayfanın renk profilleri uyuşmuyor")
    donor = np.asarray(plate.convert("RGBA"))
    if not np.array_equal(donor[:, :, 3], pixels[:, :, 3]):
        raise ValueError("Referans ile sayfanın saydamlığı uyuşmuyor")
    changed = np.any(donor != pixels, axis=2)
    if not changed.any():
        raise ValueError("Referans kaynakla aynı olduğu için silinmiş metin bulunamadı")
    outside = changed.copy()
    for region in regions:
        l,t,r,b = guide_bounds(region["box"], picture.size)
        outside[t:b,l:r] = False
    if outside.any():
        raise ValueError("Referans OCR alanları dışında da değişiyor. Hizalı yazısız sayfa gerekli")
    if "mask" in job:
        with Image.open(asset(root, job["mask"])) as image:
            if (image.mode not in ("1","L") or image.size != plate.size or
                    getattr(image, "n_frames", 1) != 1 or image.getexif().get(274, 1) != 1):
                raise ValueError("Onaylı maske, sayfayla aynı boyut ve yönde tek kanallı olmalı")
            allowed = np.asarray(image.convert("L"))
        if not np.array_equal(np.unique(allowed), [0,255]) or np.any(changed & (allowed == 0)):
            raise ValueError("Referanstaki değişiklikler ikili onay maskesiyle uyuşmuyor")
    return donor, changed


def guided_region(pixels, region, shape, difference, reference):
    donor, changed = reference
    left,top,right,bottom = region["box"]
    l,t,r,b = guide_bounds(region["box"], (shape.shape[1],shape.shape[0]))
    tile = np.s_[t:b, l:r]
    edit = changed[tile]
    if not edit.any():
        raise LayoutReview("reference_has_no_changed_ink")
    count, labels = cv2.connectedComponents(edit.astype(np.uint8), connectivity=8)
    anchored = labels[top-t:bottom-t,left-l:right-l]
    if len(np.unique(anchored[anchored != 0])) != count-1:
        raise LayoutReview("reference_change_outside_text_not_connected")
    original = pixels[tile][:,:,:3]
    paper = np.median(original[difference[tile] <= 16], axis=0)
    donor_contrast = np.max(abs(donor[tile][:,:,:3] - paper), axis=2)
    donor_ink = donor_contrast >= 48
    original_ink = difference[tile] >= 48
    stroke_area = cv2.dilate(original_ink.astype(np.uint8), np.ones((5,5),np.uint8)) != 0
    if np.any(edit & ~stroke_area):
        raise LayoutReview("reference_changes_paper_away_from_source_ink")
    if np.any(donor_ink & ~original_ink & edit):
        raise LayoutReview("reference_introduces_unverified_ink")
    removed = (original_ink & ~donor_ink & edit).astype(np.uint8)
    count, _, stats, centers = cv2.connectedComponentsWithStats(removed, connectivity=8)
    if count < 2 or not .025 <= np.mean(removed) <= .62:
        raise LayoutReview("reference_ink_removal_uncertain")
    if region["orientation"] == "horizontal" and count == 2:
        # The clean plate isolates the one glyph. There is no second glyph to
        # measure a baseline with, so leave the measured angle unspecified.
        h, angle = int(stats[1,cv2.CC_STAT_HEIGHT]), None
    else:
        h, angle = source_metrics(region["orientation"], r-l, stats, centers)
    # A short art stroke may remain. A substantial surviving glyph makes a
    # partial erasure uncertain; placing the translation over it would hide it.
    _, _, residual, _ = cv2.connectedComponentsWithStats((donor_contrast > 16).astype(np.uint8), connectivity=8)
    if any(max(w,ht) >= .55*h and min(w,ht) >= max(2,.14*h) for _,_,w,ht,_ in residual[1:]):
        raise LayoutReview("reference_contains_unresolved_ink")
    marked = np.zeros_like(shape)
    marked[tile] = edit.astype(np.uint8)*255
    if np.any(edit & ((shape[tile] == 0) | (pixels[tile][:,:,3] != 255))):
        raise LayoutReview("reference_overlaps_balloon_edge_or_transparency")
    # Keep surviving artwork clear of the new lettering as well as the eraser.
    x, y, width, height = cv2.boundingRect(shape)
    balloon_slice = np.s_[y:y+height, x:x+width]
    surviving_art = np.max(abs(donor[balloon_slice][:,:,:3] - paper), axis=2) > 16
    shape[balloon_slice][surviving_art] = 0
    color = np.median(original[removed != 0], axis=0).astype(int)
    return marked, h, "#%02x%02x%02x"%tuple(color), angle


def wrap(text,font,width):
    lines=[]
    for word in text.split():
        if font.getlength(word)>width:
            return []
        if lines and font.getlength(lines[-1]+" "+word)<=width:
            lines[-1]+=" "+word
        else:
            lines.append(word)
    return lines


def body_layout_space(shape, bounds):
    x, y, xx, yy = bounds
    body = (shape[y:yy, x:xx] != 0).astype(np.uint8)
    depth = cv2.distanceTransform(np.pad(body, 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
    radius = float(depth.max())
    if radius == 0:
        raise LayoutReview("target_does_not_fit_balloon")
    # Use the thick part to anchor the lettering; a thin speech tail may extend far beyond it.
    core = depth >= radius / 2
    half = (np.count_nonzero(core) - 1) / 2
    column = int(np.searchsorted(core.sum(axis=0).cumsum(), half, side="right"))
    row = int(np.searchsorted(core.sum(axis=1).cumsum(), half, side="right"))
    cx, cy = x + column + .5, y + row + .5
    margin = max(4, round(radius * .1))
    safe = cv2.erode(body, np.ones((margin*2+1, margin*2+1), np.uint8),
                     borderType=cv2.BORDER_CONSTANT, borderValue=0).astype(bool)
    # Each row contributes only its contiguous span around the text center.
    left = np.pad(safe[:, :column+1], ((0, 0), (1, 0)))[:, ::-1]
    right = np.pad(safe[:, column:], ((0, 0), (0, 1)))
    capacities = 2 * np.minimum(np.argmax(~left, axis=1), np.argmax(~right, axis=1)) - 1
    return cx, cy, safe, capacities


def fit(text,font_path,shape,bounds,char_height,color):
    x,y,xx,yy=bounds
    cx,cy,safe,capacities=body_layout_space(shape,bounds)
    start=min(96,max(18,round(char_height*1.25)))
    minimum=max(14,round(start*.55))
    for size in range(start,minimum-1,-1):
        face=ImageFont.truetype(str(font_path),size)
        step=max(size,round(size*1.14))
        width = int(capacities[int(cy-y)]) - 4
        while width > 0:
            paragraphs = wrap(text, face, width)
            if not paragraphs:
                break
            metrics = [face.getbbox(line, anchor="ls") for line in paragraphs]
            top = min(i*step + box[1] for i, box in enumerate(metrics))
            bottom = max(i*step + box[3] for i, box in enumerate(metrics))
            base = round(cy - (top+bottom)/2)
            if base+top-2 < y or base+bottom+2 > yy:
                break
            lines, ink_bounds = [], []
            for i, (line, (left, up, right, down)) in enumerate(zip(paragraphs, metrics)):
                origin = round(cx - (left+right)/2)
                baseline = base + i*step
                l, t, r, b = origin+left-2, baseline+up-2, origin+right+2, baseline+down+2
                if l < x or r > xx or not safe[t-y:b-y, l-x:r-x].all():
                    # Reflow at the actual capacity of the failing band before reducing type size.
                    width = min(int(capacities[t-y:b-y].min())-4, math.floor(face.getlength(line))-1)
                    break
                lines.append(dict(text=line,x=origin,baseline=baseline,size=size,color=color))
                ink_bounds.append((l,t,r,b))
            else:
                return lines, ink_bounds
    raise LayoutReview("target_does_not_fit_balloon")


def fit_target(text,font,shape,bounds,char_height,color,source_orientation):
    try:
        horizontal=fit(text,font,shape,bounds,char_height,color)
    except LayoutReview:
        horizontal=None
    natural_size=min(96,max(18,round(char_height*1.25)))
    if horizontal and (source_orientation!="vertical" or horizontal[0][0]["size"]>=.80*natural_size):
        return (*horizontal,"horizontal")
    if source_orientation=="vertical" and bounds[3]-bounds[1]>bounds[2]-bounds[0]:
        width=shape.shape[1]
        left,top,right,bottom=bounds
        virtual_bounds=(top,width-right,bottom,width-left)
        try:
            lines,rects=fit(text,font,np.rot90(shape),virtual_bounds,char_height,color)
            if horizontal is None or lines[0]["size"]>=1.20*horizontal[0][0]["size"]:
                page_rects=[(width-b,l,width-t,r) for l,t,r,b in rects]
                return lines,page_rects,"rotated_clockwise"
        except LayoutReview:
            pass
    if horizontal:
        return (*horizontal,"horizontal")
    raise LayoutReview("target_does_not_fit_balloon")


def render_lettering(work,font,plans):
    horizontal=plans["horizontal"]
    sideways=plans["rotated_clockwise"]
    normal_page=work/"cleaned.png"
    if horizontal:
        lettering({"image":"cleaned.png","font":font.name,"lines":horizontal},work,work)
        normal_page=work/"final.png"
    if not sideways:
        return
    # Render the same editable Latin lines in a quarter-turned coordinate system.
    # A right-angle transposition preserves the already cleaned art and text samples exactly.
    side=work/"sideways"
    side.mkdir()
    with Image.open(normal_page) as page:
        width,height=page.size
        page.transpose(Image.Transpose.ROTATE_90).save(work/"rotated.png")
    lettering({"image":"rotated.png","font":font.name,"lines":sideways},work,side)
    with Image.open(side/"final.png") as page:
        page.transpose(Image.Transpose.ROTATE_270).save(work/"final.png")
    svg_ns="http://www.w3.org/2000/svg"
    ET.register_namespace("",svg_ns)
    tag=lambda name:f"{{{svg_ns}}}{name}"
    rotated=ET.parse(side/"page.svg").getroot()
    if horizontal:
        master=ET.parse(work/"page.svg").getroot()
    else:
        master=ET.Element(tag("svg"),width=str(width),height=str(height),viewBox=f"0 0 {width} {height}")
        uri="data:image/png;base64,"+base64.b64encode((work/"cleaned.png").read_bytes()).decode("ascii")
        ET.SubElement(master,tag("image"),width=str(width),height=str(height),href=uri)
    group=ET.SubElement(master,tag("g"),transform=f"translate({width} 0) rotate(90)")
    group.extend(rotated.findall(tag("text")))
    ET.ElementTree(master).write(work/"page.svg",encoding="utf-8",xml_declaration=True)


def page_pixels(path):
    with Image.open(path) as image:
        if getattr(image,"n_frames",1)!=1:
            raise ValueError("Tek kare çizgi roman sayfası gerekli")
        if image.getexif().get(274,1)==1 and image.mode in ("RGB","RGBA","L"):
            return read_image(path)
        oriented=ImageOps.exif_transpose(image)
        return oriented.convert("RGBA" if "A" in oriented.getbands() or "transparency" in oriented.info else "RGB")


def deliver(job,root,dest):
    path=asset(root,job["image"])
    entries=job.get("translations")
    if entries is not None and not isinstance(entries,list):
        raise ValueError("translations bir liste olmalı")
    with tempfile.TemporaryDirectory(dir=dest.parent) as rawdir:
        work=Path(rawdir).resolve()
        original=work/"original"
        shutil.copyfile(path,original)
        with original.open("rb") as stream:
            source_sha=hashlib.file_digest(stream,"sha256").hexdigest()
        if job.get("sourceSHA256",source_sha)!=source_sha:
            raise ValueError("Bu çeviri işi farklı kaynak baytlarına ait")
        observation,read_mode=get_observation(job,root,original,source_sha)
        if not entries:
            save_json(dest/"translation-request.json",dict(observation,localSeal=local_seal(observation)))
            return dict(assessment="AWAITING_TRANSLATIONS",needsReview=True,regions=len(observation["regions"]),
                        sourceSHA256=source_sha,ocrMode=read_mode,request="translation-request.json")
        targets,errors=bind(entries,observation)
        approved_font=font_file(root,job.get("font","arialbd.ttf"))
        font=work/("font"+approved_font.suffix.lower())
        shutil.copyfile(approved_font,font)
        with TTFont(font) as face:
            cmap=face.getBestCmap()
        picture=page_pixels(original)
        picture.save(work/"source.png",**{k:picture.info[k] for k in ("dpi","icc_profile") if k in picture.info})
        pixels=np.asarray(picture.convert("RGBA"))
        reference=read_clean_reference(job,root,picture,pixels,observation["regions"])
        mask=np.zeros(pixels.shape[:2],np.uint8)
        plans={'horizontal':[],'rotated_clockwise':[]};results=[]
        for region in observation["regions"]:
            key=region["id"];record=dict(region,target=targets.get(key))
            results.append(record)
            if key not in targets:
                record["result"]="ocr_unresolved" if region["status"]!="READ" else "translation_not_bound"
                continue
            try:
                target=targets[key]
                if any(ord(c) not in cmap for c in target):
                    raise LayoutReview("font_missing_target_glyph")
                shape,difference,interior=balloon(pixels,region["box"])
                for other in observation["regions"]:
                    if other["id"]!=key:
                        l,t,r,b=other["box"]
                        if shape[(t+b)//2,(l+r)//2]:
                            raise LayoutReview("shared_balloon_requires_joint_layout")
                if reference is None:
                    part,h,color,angle=source_mask(pixels,region,shape,difference)
                else:
                    part,h,color,angle=guided_region(pixels,region,shape,difference,reference)
                lines,ink_bounds,orientation=fit_target(target,font,shape,interior,h,color,region['orientation'])
                if np.any(mask & part):
                    raise LayoutReview("overlapping_source_masks")
                mask|=part
                plans[orientation].extend(lines)
                record.update(result="lettered",balloonBounds=interior,maskPixels=int(np.count_nonzero(part)),
                              targetOrientation=orientation,lineCoordinateSpace='quarter_turn_ccw' if orientation=='rotated_clockwise' else 'page',
                              sourceAngleDegrees=None if angle is None else round(angle,2),lines=lines,targetBounds=ink_bounds)
            except LayoutReview as issue:
                record["result"]=str(issue)
        Image.fromarray(mask).save(work/"mask.png")
        has_text=any(plans.values())
        if has_text:
            if reference is None:
                cleanup({"image":"source.png","mask":"mask.png","method":"ns","radius":3},work,work)
            else:
                cleaned=picture.convert("RGBA" if picture.mode=="RGBA" else "RGB")
                cleaned.paste(Image.fromarray(reference[0]).convert(cleaned.mode), mask=Image.fromarray(mask))
                cleaned.save(work/"cleaned.png",**{k:picture.info[k] for k in ("dpi","icc_profile") if k in picture.info})
            render_lettering(work,font,plans)
        else:
            for name in ("cleaned.png","final.png"):
                shutil.copyfile(work/"source.png",work/name)
        archive({"pages":["final.png"],"title":job.get("title","Çizgi roman sayfası")},work,work)
        for name in ["mask.png","cleaned.png","final.png","book.cbz"]+(["page.svg"] if has_text else []):
            os.replace(work/name,dest/name)
        applied=sum(r["result"]=="lettered" for r in results)
        needs=bool(errors or not applied or applied!=len(results) or observation["detectionLimit"])
        assessment="NEEDS_REVIEW" if needs else "SUPPLIED_TRANSLATIONS_APPLIED"
        report=dict(assessment=assessment,needsReview=needs,source=path.name,sourceSHA256=source_sha,readerIdentity=observation["readerIdentity"],
                    ocrMode=read_mode,translationSource="supplied",size=observation["size"],detectionLimit=observation["detectionLimit"],
                    cleanupMethod="aligned clean reference" if reference is not None else "OpenCV Navier-Stokes",
                    matchedAndLettered=applied,regions=results,unboundTranslations=errors,editableFile="page.svg" if has_text else None)
        save_json(dest/"comic-page.json",report)
        return dict(assessment=assessment,needsReview=needs,ocrMode=read_mode,regions=len(results),matchedAndLettered=applied,
                    sourceSHA256=source_sha,report="comic-page.json",final="final.png",editable=report["editableFile"],cbz="book.cbz")
