"""Repair explicitly marked dust on RGB product photographs using clean local texture."""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def output_formats(value):
    if isinstance(value,str):
        value=[value]
    if not isinstance(value,list) or not value or not all(isinstance(v,str) for v in value):
        raise ValueError('Fotoğraf teslimi için formats alanında PNG veya JPEG gerekli')
    formats=list(dict.fromkeys('jpeg' if v.lower()=='jpg' else v.lower() for v in value))
    if not set(formats)<={'png','jpeg'}:
        raise ValueError('Fotoğraf rötuşu PNG ve JPEG teslim biçimlerini destekler')
    return formats


def _texture_repair(source, mask, radius, target_mask=None):
    """Find donors by the color pattern surrounding each defect, avoiding other marked pixels."""
    height, width = mask.shape
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask if target_mask is None else target_mask)
    repaired = source.copy()
    matches = []
    for label in range(1, count):
        x, y, w, h, _ = map(int, stats[label])
        # A matching border gives both the weave direction and phase information.
        margin = min(16, max(5, (max(w, h) + 1) // 2))
        left, top = max(0, x - margin), max(0, y - margin)
        right, bottom = min(width, x + w + margin), min(height, y + h + margin)
        target = source[top:bottom, left:right]
        marked = labels[top:bottom, left:right] == label
        context = mask[top:bottom, left:right] == 0
        if source.shape[2] == 4:
            context &= target[:, :, 3] != 0
        if context.sum() < 4:
            raise ValueError('Lekenin çevresinde eşleştirme için yeterli görünür temiz piksel yok')

        sx, sy = max(0, left - radius), max(0, top - radius)
        ex, ey = min(width, right + radius), min(height, bottom + radius)
        area = source[sy:ey, sx:ex]
        th, tw = target.shape[:2]
        # Each clean sample must fit in full and exclude the complete user mask.
        integral = cv2.integral(mask[sy:ey, sx:ex], sdepth=cv2.CV_64F)
        contamination = integral[th:, tw:] - integral[:-th, tw:] - integral[th:, :-tw] + integral[:-th, :-tw]
        usable = contamination == 0
        if source.shape[2] == 4:
            transparent = (area[:, :, 3] == 0).astype(np.float32)
            visible_target = (marked & (target[:, :, 3] != 0)) | context
            overlap = cv2.matchTemplate(transparent, visible_target.astype(np.float32), cv2.TM_CCORR)
            usable &= overlap < 0.5
        if not usable.any():
            raise ValueError('Arama çevresinde yeterli maskesiz doku bulunamadı. Arama yarıçapını büyütün veya hizalı referans kullanın.')

        rgb = area[:, :, :3]
        target_rgb = target[:, :, :3]
        error = cv2.matchTemplate(rgb, target_rgb, cv2.TM_SQDIFF, mask=context.astype(np.uint8))
        error = np.maximum(error, 0) / (3 * int(context.sum()))
        yy, xx = np.ogrid[:error.shape[0], :error.shape[1]]
        distance_squared = (xx + sx - left)**2 + (yy + sy - top)**2
        # In a repeated weave prefer the nearest nearly equivalent sample.
        score = np.where(usable, error + distance_squared / (radius * radius), np.inf)
        my, mx = np.unravel_index(score.argmin(), score.shape)
        donor = rgb[my:my+th, mx:mx+tw]
        delta = np.median(target_rgb[context].astype(np.int16) - donor[context].astype(np.int16), axis=0)
        adjusted = np.clip(donor[marked].astype(np.float32) + np.clip(delta, -16, 16), 0, 255)
        repaired[top:bottom, left:right, :3][marked] = np.rint(adjusted).astype(np.uint8)
        matches.append({'targetXYWH': [x, y, w, h], 'offsetXY': [int(sx + mx - left), int(sy + my - top)],
                        'contextRmsRGB': round(float(np.sqrt(error[my, mx])), 3)})
    return repaired, matches


def retouch(job, root, dest):
    """Apply the supplied mask and encode requested outputs directly from the repaired pixels."""
    from delivery_tasks import asset, read_image
    formats=output_formats(job.get('formats','png'))
    if not job.get('mask'):
        raise ValueError('Rötuş için fotoğrafla aynı boyutta bir alan maskesi gerekli. Beyaz pikseller onarılacak alanı gösterir.')
    original = read_image(asset(root, job['image']))
    if original.mode not in ('RGB', 'RGBA'):
        raise ValueError('Rötuş için tek kare RGB veya RGBA fotoğraf gerekli')
    with Image.open(asset(root, job['mask'])) as mask_image:
        if (mask_image.mode not in ('1', 'L') or mask_image.size != original.size
                or getattr(mask_image, 'n_frames', 1) != 1 or mask_image.getexif().get(274, 1) != 1):
            raise ValueError('Maske, fotoğrafla aynı boyut ve yönde tek kare ve tek kanallı olmalı')
        raw = np.asarray(mask_image.convert('L'))
    if not np.array_equal(np.unique(raw), [0, 255]):
        raise ValueError('Maske siyah korunan alan ve beyaz leke içermeli; yalnız 0 ve 255 kabul edilir')
    mask = (raw == 255).astype(np.uint8)
    marked = mask.astype(bool)
    source = np.asarray(original)
    method = job.get('method', 'auto')
    selections = []
    matches = []
    if method == 'reference':
        if 'reference' not in job or 'searchRadius' in job:
            raise ValueError('Referans yöntemi için hizalı referans dosyası gerekli')
        reference = read_image(asset(root, job['reference']))
        if reference.mode not in ('RGB', 'RGBA') or reference.size != original.size:
            raise ValueError('Referans tek kare RGB/RGBA ve fotoğrafla aynı boyutta olmalı')
        original_profile = original.info.get('icc_profile')
        ref_profile = reference.info.get('icc_profile')
        if original_profile and ref_profile and original_profile != ref_profile:
            raise ValueError('Referans ve fotoğrafın ICC renk profilleri uyuşmuyor')
        donor = np.asarray(reference)
        if donor.shape[2] == 4:
            visible = marked if source.shape[2] == 3 else (marked & (source[:, :, 3] != 0))
            if (donor[:, :, 3][visible] == 0).any():
                raise ValueError('Referans, onarılacak görünür alanda renk örneği içermiyor')
        output = source.copy()
        output[:, :, :3][marked] = donor[:, :, :3][marked]
    elif method == 'texture':
        radius = job.get('searchRadius', 64)
        if type(radius) != int or not 4 <= radius <= 256 or 'reference' in job:
            raise ValueError('Doku yönteminde searchRadius 4 ile 256 arasında bir tam sayı olmalı')
        output, matches = _texture_repair(source, mask, radius)
    elif method in ('auto', 'ns', 'telea'):
        if 'reference' in job or 'searchRadius' in job:
            raise ValueError('searchRadius yalnız texture yönteminde, reference yalnız reference yönteminde kullanılabilir')
        if method == 'auto':
            output, selections = _auto_repair(source, mask)
        else:
            output = source.copy()
            output[:, :, :3][marked] = _inpaint(source, mask, method)[marked]
    else:
        raise ValueError('Rötuş yöntemi auto, texture, ns, telea veya reference olmalı')
    metadata={key:original.info[key] for key in ('icc_profile','dpi') if key in original.info}
    master=Image.fromarray(output)
    names=[]
    for fmt in formats:
        name='retouched.jpg' if fmt=='jpeg' else 'retouched.png'
        image=master
        options={}
        if fmt=='jpeg':
            if master.mode=='RGBA' and master.getchannel('A').getextrema()!=(255,255):
                raise ValueError('Saydam piksel içeren fotoğraf JPEG için önceden seçilmiş bir arka plan veya PNG gerektirir')
            image=master.convert('RGB')
            options=dict(quality=96,subsampling=0,optimize=True)
        with (Path(dest)/name).open('xb') as handle:
            image.save(handle,format=fmt.upper(),**metadata,**options)
        names.append(name)
    return {'output':names[0],'outputs':names,'method': method, 'maskPixels': int(marked.sum()),
            'changedPixelBasis':'before file encoding',
            'changedPixels': int(np.any(output != source, axis=2).sum()), 'donors': matches, 'selections': selections}

_INPAINT_FLAGS = {'ns': cv2.INPAINT_NS, 'telea': cv2.INPAINT_TELEA}
_PROBE_LIMIT = 36


def _inpaint(source, mask, method):
    return cv2.inpaint(source[:, :, :3].copy(), mask, 3, _INPAINT_FLAGS[method])


def _probe_sites(source, mask, x, y, shape):
    """Compare clean context only. Pixels that will be withheld never rank their own probe."""
    h, w = shape.shape
    height, width = mask.shape
    margin = min(9, max(4, max(w, h) // 2))
    x0, y0 = max(0, x-margin), max(0, y-margin)
    x1, y1 = min(width, x+w+margin), min(height, y+h+margin)
    reference = source[y0:y1, x0:x1]
    visible = mask[y0:y1, x0:x1] == 0
    if reference.shape[2] == 4:
        visible &= reference[:, :, 3] > 0
    if visible.sum() < 8:
        return []
    target_rgb = reference[:, :, :3][visible].astype(np.int16)
    spacing = max(4, (max(w, h) + 1) // 2)
    candidates = []
    for iy in range(-4, 5):
        for ix in range(-4, 5):
            dx, dy = ix*spacing, iy*spacing
            if abs(dx)<w+2 and abs(dy)<h+2:
                continue
            if x0+dx<0 or y0+dy<0 or x1+dx>width or y1+dy>height:
                continue
            if mask[y0+dy:y1+dy, x0+dx:x1+dx].any():
                continue
            candidate = source[y0+dy:y1+dy, x0+dx:x1+dx]
            if candidate.shape[2] == 4:
                opacity = candidate[:, :, 3]
                if not (opacity[visible] > 0).all() or not (source[y+dy:y+dy+h,x+dx:x+dx+w,3][shape] > 0).all():
                    continue
            delta = np.abs(candidate[:, :, :3][visible].astype(np.int16) - target_rgb)
            score = float(delta.mean()) + 0.025 * np.hypot(dx, dy)
            candidates.append((score, x+dx, y+dy))
    sites = []
    for _, px, py in sorted(candidates):
        if any(abs(px-ox)<w+2 and abs(py-oy)<h+2 for ox,oy in sites):
            continue
        sites.append((px,py))
        if len(sites)==3:
            break
    return sites


def _repair_tile(source, original_mask, x, y, shape, modes):
    """Apply the real methods to the marked shape, with its original RGB values concealed."""
    h, w = shape.shape
    radius = 64
    pad = radius + 16
    x0, y0 = max(0, x-pad), max(0, y-pad)
    x1, y1 = min(source.shape[1], x+w+pad), min(source.shape[0], y+h+pad)
    tile = source[y0:y1, x0:x1].copy()
    marked = np.zeros(tile.shape[:2], dtype=np.uint8)
    marked[y-y0:y-y0+h, x-x0:x-x0+w] = shape
    inside = marked != 0
    blocked = original_mask[y0:y1, x0:x1] | marked
    tile[:, :, :3][inside] = 0
    values = {}
    for mode in modes:
        if mode == 'texture':
            try:
                result,_ = _texture_repair(tile, blocked, radius, target_mask=marked)
            except ValueError:
                continue
            values[mode] = result[:, :, :3][inside]
        else:
            values[mode] = _inpaint(tile, blocked, mode)[inside]
    return values


def _choose_method(source, mask, x, y, shape, sites):
    totals = {name: [] for name in ('ns','telea','texture')}
    for px, py in sites:
        patches = _repair_tile(source,mask,px,py,shape,totals)
        truth = source[py:py+shape.shape[0], px:px+shape.shape[1], :3][shape]
        for mode, predicted in patches.items():
            totals[mode].append(float(np.abs(predicted.astype(np.int16)-truth).mean()))
    means = {k: float(np.mean(v)) for k,v in totals.items() if len(v)==len(sites)}
    baseline = means['ns']
    eligible = ['ns']
    for mode in ('telea','texture'):
        if mode not in means:
            continue
        wins = sum(a < b for a,b in zip(totals[mode],totals['ns']))
        if wins >= 2 and baseline-means[mode] >= max(0.25, 0.1*baseline):
            eligible.append(mode)
    chosen = min(eligible,key=means.get)
    return chosen,{k:round(v,3) for k,v in means.items()}


def _auto_repair(source, mask):
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    output = source.copy()
    diagnostics = []
    eligible = [i for i in range(1,count) if max(stats[i,cv2.CC_STAT_WIDTH],stats[i,cv2.CC_STAT_HEIGHT]) <= 48]
    # Spread a fixed budget across the scan, including the lower half of a busy image.
    indices = np.linspace(0,len(eligible)-1,min(len(eligible),_PROBE_LIMIT//3),dtype=int)
    to_calibrate = {eligible[j] for j in indices}
    cached = {}
    for i in range(1, count):
        x, y, w, h, _ = map(int,stats[i])
        shape = labels[y:y+h,x:x+w] == i
        mode, reason, errors = 'ns', 'probe_budget_or_component_size', {}
        sites = []
        if i in to_calibrate:
            sites = _probe_sites(source,mask,x,y,shape)
            if len(sites) == 3:
                mode,errors = _choose_method(source,mask,x,y,shape,sites)
                reason = 'local_holdout'
            else:
                reason = 'insufficient_clean_probes'
        if mode == 'texture':
            result = _repair_tile(source,mask,x,y,shape,('texture',))
            if mode not in result:
                mode, reason = 'ns', 'no_clean_donor_for_actual_defect'
            else:
                output[y:y+h,x:x+w,:3][shape] = result[mode]
        if mode in _INPAINT_FLAGS:
            if mode not in cached:
                cached[mode] = _inpaint(source,mask,mode)
            output[y:y+h,x:x+w,:3][shape] = cached[mode][y:y+h,x:x+w][shape]
        diagnostics.append({'targetXYWH':[x,y,w,h],'method':mode,'reason':reason,
                            'holdoutXY':[[a,b] for a,b in sites] if errors else [],
                            'holdoutMeanAbsoluteRGBError':errors})
    return output,diagnostics
