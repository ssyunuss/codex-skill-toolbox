"""Offline deliverables from explicit local inputs. Never run a catalog script."""
import base64
import io
import json
import math
import os
import re
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

# Each recipe produces a new directory. All paths in the job refer to its directory.
RECIPES = {
    'interview-speaker-balance': ('Balance quiet and loud interview voices while retaining the music intro. Söyleşide kısık ve yüksek konuşmaları ayrı dengele, açılış müziğini koru ve dinlenebilir bir WAV teslim et.',
        '{"audio":"interview.wav"}',
        'Pass a local mono or stereo WAV directly with --input for alternating speech. The offline Silero detector marks speech intervals. Each interval is measured again in the rendered interview.wav. Detected phrases carry sequence numbers. Use a JSON job for confirmed speaker labels or isolated recordings. For known nonoverlapping turns provide turns with speaker, start and end in seconds. For aligned recordings provide stems with speaker, audio and optional channel (zero based), plus an optional separate music bed. Overlapping voices and music under speech require isolated tracks for independent level changes. Set overlap to true for a mixed recording known to contain competing voices. The integrated setting controls speech LUFS and truePeak the final ceiling. Read interview.json and listen to the music, edits and voices in interview.wav.'),
    'prores-4444-overlay': ('Export an alpha-channel ProRes 4444 QuickTime MOV for a video editing timeline. Preserve motion, variable frame timing and alpha, then inspect the decoded RGB and compositing errors. Kurgu için alfa kanallı ProRes 4444 MOV teslim et.',
        '{"frames":[{"path":"ilk.png","durationMs":80},{"path":"ikinci.png","durationMs":120}]}',
        'Choose this recipe for an editor explicitly requesting straight alpha ProRes or ProRes 4444. It writes a ProRes 4444 MOV tagged ap4h. Supply 8-bit SDR RGBA stills or a supported 8-bit video. For opaque footage provide a synchronized grayscale matte or a verified flat keyColor. If an untagged video is known to use sRGB or BT.709 specify sourceColorSpace as srgb or bt709. Inspect overlay.mov in the target editor above a light and a dark plate with straight alpha. Read overlay.json for the actual stream profile, matrix, transfer, timing, channel errors and composite checks. Audio is copied and checked when present. A ProRes 422, XQ or conflicting named output is not delivered by this recipe. For a lossless Apple Animation QTRLE overlay use transparent-overlay-movie.'),
    'original-glyph-typeface': ('Draw original letterforms or edit glyph outlines, sidebearings and kerning. Build an editable UFO3, an installable TrueType font and proofs rendered from the resulting font. Özgün glifleri ve harf aralıklarını tasarla, düzenlenebilir yazıtipi ve gerçek sözcük provalarını teslim et.',
        '{"source":"design.json","words":["İzmir","Işık"],"size":96}',
        'Draw or edit the actual letter shapes for the requested character set. Supply an editable UFO directory beside the job, or author a UTF-8 JSON design with familyName, styleName, unitsPerEm, ascender, descender and glyphs. Each glyph has name, char, advance and a closed SVG path in font coordinates (y upwards); whitespace can omit the path. Kerning is an optional list of [leftGlyphName, rightGlyphName, adjustmentInFontUnits]. Use meaningful words from the brief. Reopen source.ufo in a type editor, adjust points or spacing and rerun to a new directory. Inspect font.ttf, proof.png and receipt.json. This recipe builds original outlines or revisions. For a cover that merely uses an existing font, choose the font and typeset the cover.'),
    'transparent-overlay-movie': ('Make an editing-ready transparent motion overlay from a clip, a synchronized grayscale matte or RGBA frames. Deliver a straight-alpha QuickTime MOV for the editing timeline. Hareketi korunan amblemi, ürün animasyonunu veya başka görüntünün üstüne konacak saydam katmanı kurguya aktar.',
        '{"video":"amblem.mov","matte":"maske.mov"}',
        'Inspect the source and the target editor. Use original alpha if available. For an opaque clip supply a matching full-range 8-bit grayscale matte, or use keyColor such as #00ff00 only after inspecting an actual flat background. A color key can remove foreground pixels of the same color. Retain an interior black subject with a separate matte. When that clip was already composited on a known solid color in encoded RGB, also supply matteBackground such as #000000. This removes the old color contribution at partially transparent edges. Preserve and inspect dark foreground against a light background. If an opaque image has complex surroundings, first prepare and inspect a tracked or rotoscoped matte. Reopen the alpha in motion, including fine and partially transparent edges. For ordered 8-bit RGBA stills use frames with path and durationMs, without video or matte. Read verified timing and stream details in overlay.json. Import overlay.mov above another shot using straight alpha. Inspect it on light and dark footage in the target editor; this recipe has been tried in Blender Video Sequence Editor. The MOV uses lossless Apple Animation (qtrle ARGB). If the requested editor requires another codec, use an appropriate encoder and verify it there before delivery.'),
    'reference-render-review': ('Compare renders, illustrations, product images or design variants to matched reference views. Inspect silhouette, proportions and material changes in aspect-preserving comparisons. Referans ile renderı aynı açıda karşılaştır, görünür farkları incele.',
        '{"views":[{"label":"Ön","reference":"hedef.png","candidate":"render.png","regions":[{"label":"Ayrıntı","reference":[0.3,0.2,0.6,0.5],"candidate":[0.3,0.2,0.6,0.5]}]}]}',
        'Use one pair per matching camera view. Match angle, pose and framing before attributing a silhouette difference to geometry. Inspect the full pair and cropped features for the specific likeness, shape, value or material the user requested. Supply corresponding subject regions only if they help. Coordinates use fractions from the top left of each oriented image. Optional landmarks take label, reference [x,y], candidate [x,y]. Open the numbered PNGs and comparison.json. Name concrete differences and distinguish what the view shows from an inferred cause. For production requests fix the actual editable source and rerender the same views. The comparison supplies evidence for that artistic decision.'),
    'transparent-animated-webp': ('Deliver a transparent animated WebP and an offline preview from ordered local RGBA frames. Saydam veya şeffaf hareketli çıktı, sıralı RGBA kareleri ve çevrimdışı önizleme.',
        '{"title":"Ürün animasyonu","frames":[{"path":"ilk.png","durationMs":80},{"path":"ikinci.png","durationMs":140}]}',
        'Start with two or more ordered, equally sized single RGBA images in the same color profile. Generate requested models, renders or frames before this packaging step. A video alone does not supply the required frames. Frame paths may also be strings with a shared durationMs (default 100 milliseconds). The lossless looping animated.webp preserves each hold and its alpha. Open preview.html offline to switch the background and pause or resume. Read animation.json for source-frame timing and pixel verification.'),
    'translated-comic-page': ('Read a local comic page and bind Turkish translations to its actual text regions for cleanup, editable SVG lettering and CBZ delivery. İngilizce ve dikey Japonca çizgi roman sayfasını Türkçeye çevirip balonları diz, düzenlenebilir SVG ve CBZ teslim et.',
        '{"image":"page.png","title":"Gece Postası"}',
        'Start with the source image only. Read translation-request.json from the new output and translate its recognized dialogue in context using the requested target wording. Create a second job beside the original image with translationRequest, sourceSHA256 and translations. For each translated region supply regionId, exact source, and target. Use a different output directory for the second run. Check comic-page.json for unresolved regions, open the rendered page, and verify the editable SVG and the CBZ. The reader and renderer run locally. Agent-authored or supplied dialogue is the translation input.'),
    'video-denoise': ('Reduce visible grain in an existing SDR video with FFmpeg. Preserve variable frame timestamps and audio when restoring or scaling footage. Eski videoda parazit ve gren azaltma, zaman damgalarını koruyarak 1080p ölçekleme.',
        '{"video":"input.mov","method":"hqdn3d","height":1080}',
        'Choose hqdn3d or nlmeans. Omit height to keep the source dimensions. Compare denoised.mov with the source at full resolution, especially around moving edges. Read the timing and audio checks in the result.'),
    'scanned-invoice-row-check': ('Extract rows and monetary amounts from a scanned English invoice into editable Excel. Check the printed totals and mark uncertain or missing cells. Taranmış faturadaki satırları Excel’e geçir, kuruşları koru, eksik hücreleri işaretle.',
        '{"source":"invoice.png"}',
        'Supply a local invoice page. Use the workbook for editing and the accompanying evidence to check uncertain cells against the original. An exported workbook can contain unresolved rows.'),
    'texture-preserving-photo-retouch': ('Remove marked dust, lint or small blemishes from a product photograph using local texture or an aligned clean reference. Preserve pixels outside the supplied mask.',
        '{"image":"product.png","mask":"dust.png","method":"auto"}',
        'Supply a binary mask for the defects. Inspect retouched.png at full scale against the original. Auto compares NS, Telea and texture on small held-out areas of the input. Choose ns, telea or texture to set the method explicitly. For aligned reference replacement, set method to reference and supply reference as a file path. The output preserves alpha, ICC and DPI.'),
    'wav-loudness-normalization': ('Normalize a mono or stereo podcast or voice WAV to a specified integrated LUFS and true peak ceiling, measure the written audio and preserve its sample rate, channel count and duration.',
        '{"audio":"recording.wav","integrated":-16,"truePeak":-1.5}',
        'Use a local mono or stereo WAV and choose the loudness specification for this delivery. Requires FFmpeg and FFprobe on PATH. A new 24-bit PCM normalized.wav is published after an independent measurement within 0.5 LU of the target.'),
    'mixed-delivery-inspection': ('Check a freelance handoff across raster images, PDFs, Office files, CBZ archives and local audio or video. Verify specified dimensions, sheet names, page counts or streams.',
        '{"files":[{"path":"brief.pdf","expect":{"pages":1}},{"path":"quote.xlsx","expect":{"sheets":["Teklif"]}}]}',
        'Supply the expected properties from the brief. PNG/JPEG/WebP dimensions, PDF pages, XLSX sheets, PPTX slides, DOCX paragraphs, CBZ pageOrder, and media codecs/streams are available. A mismatch stops the job before publishing its receipt. Inspect the deliverable visually as needed.'),

    'masked-artwork-cleanup': ('Inpaint an explicit binary mask on a local RGB or RGBA image with OpenCV, preserving pixels outside the mask.',
        '{"image":"source.png","mask":"mask.png","method":"telea","radius":3}', 'The mask must have two values, white for repair and black for protected artwork. Choose telea or ns. Inspect contours and texture in cleaned.png.'),
    'editable-page-lettering': ('Render approved horizontal text onto a cleaned page or graphic and deliver an editable SVG alongside the final PNG.',
        '{"image":"cleaned.png","font":"arial.ttf","lines":[{"text":"İyi günler!","x":40,"baseline":85,"size":24,"color":"#222222"}]}', 'Supply one positioned line per entry, in source image pixels. Use a local TTF/OTF file or the filename of an installed Windows font. The recipient needs the chosen font for matching SVG typography. Inspect the PNG against the source and safe area.'),
    'ordered-cbz-export': ('Package an ordered list of local comic pages into a CBZ with ComicInfo metadata and validate page order and archive integrity.',
        '{"title":"Bölüm 1","pages":["page-b.png","page-a.png"]}', 'Use the approved page order. PNG, JPEG and WebP are preserved byte for byte. Open book.cbz in the intended reader for visual review.'),
}

def asset(root, name, *, directory=False):
    if isinstance(root,WorkflowInputs):
        if isinstance(name,str) and name.startswith('@'):
            prefix,_,relative=name[1:].partition('/')
            if prefix not in root.finished or not relative or '/' in relative or chr(92) in relative:
                raise ValueError('Önceki bir adımın çıktı dosyası gerekli')
            return asset(root.finished[prefix],relative,directory=directory)
        root=root.root
    if not isinstance(name,str) or not name or Path(name).is_absolute() or ':' in name:
        raise ValueError('İş dosyasına göre yerel bir dosya adı gerekli')
    p=(root/name).resolve(strict=True)
    if not p.is_relative_to(root) or not (p.is_dir() if directory else p.is_file()):
        raise ValueError('Girdi iş klasörünün dışında')
    return p

def read_image(path):
    with Image.open(path) as im:
        if im.mode not in ('RGB','RGBA','L') or getattr(im,'n_frames',1)!=1:
            raise ValueError('Tek kare RGB, RGBA veya gri görüntü gerekli')
        if im.getexif().get(274,1)!=1:
            raise ValueError('Sayfa ve maskeyi aynı fiziksel yöne normalize edin')
        im.load()
        return im.copy()

def cleanup(job,root,dest):
    import cv2
    import numpy as np
    original=read_image(asset(root,job['image']))
    with Image.open(asset(root,job['mask'])) as mask_image:
        if mask_image.size!=original.size or mask_image.mode not in ('1','L'):
            raise ValueError('Maske görüntü ile aynı boyutta ve tek kanallı olmalı')
        mask=np.array(mask_image.convert('L'))
    if set(np.unique(mask))!={0,255}:
        raise ValueError('Maske hem siyah hem beyaz alan içermeli')
    method=job.get('method','telea')
    radius=job.get('radius',3)
    if method not in ('telea','ns') or type(radius)!=int or not 1<=radius<=32:
        raise ValueError('Yöntem telea/ns ve yarıçap 1–32 olmalı')
    source=np.asarray(original)
    pixels=source.copy()
    colors=source[:,:,:3].copy() if original.mode=='RGBA' else source
    fixed=cv2.inpaint(colors,mask,radius,cv2.INPAINT_TELEA if method=='telea' else cv2.INPAINT_NS)
    region=mask!=0
    if original.mode=='RGBA':
        pixels[:,:,:3][region]=fixed[region]
    else:
        pixels[region]=fixed[region]
    Image.fromarray(pixels).save(dest/'cleaned.png',**{k:original.info[k] for k in ('icc_profile','dpi') if k in original.info})
    return dict(maskPixels=int(region.sum()),changedPixels=int(np.any(pixels!=source,axis=2).sum() if pixels.ndim==3 else (pixels!=source).sum()))

def lettering(job,root,dest):
    from fontTools.ttLib import TTFont
    original=read_image(asset(root,job['image']))
    image=original.convert('RGBA')
    font_name=job['font']
    if not isinstance(font_name,str) or Path(font_name).suffix.lower() not in ('.ttf','.otf'):
        raise ValueError('TTF/OTF font gerekli')
    try:
        path=asset(root,font_name)
    except FileNotFoundError:
        if Path(font_name).name!=font_name:raise
        path=asset(Path(os.environ['WINDIR'],'Fonts').resolve(),font_name)
    with TTFont(path) as face:
        cmap=face.getBestCmap()
        style=face['OS/2']
        weight=str(style.usWeightClass)
        italic='italic' if style.fsSelection & 1 else 'normal'
    width,height=image.size
    svg=ET.Element('svg',xmlns='http://www.w3.org/2000/svg',width=str(width),height=str(height),viewBox=f'0 0 {width} {height}')
    buf=io.BytesIO()
    image.save(buf,format='PNG',**{k:original.info[k] for k in ('icc_profile','dpi') if k in original.info})
    uri='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode('ascii')
    ET.SubElement(svg,'image',width=str(width),height=str(height),href=uri)
    lines=job['lines']
    if not isinstance(lines,list) or not lines:raise ValueError('En az bir metin satırı gerekli')
    for line in lines:
        text,x,y,px,color=(line[k] for k in ('text','x','baseline','size','color'))
        if not isinstance(text,str) or not text.strip() or any(ord(c)<32 or ord(c) not in cmap for c in text):
            raise ValueError('Font bu metni karşılamıyor veya satır denetim karakteri içeriyor')
        if any(type(n)!=int for n in (x,y,px)) or not 1<=px<=height or not re.fullmatch('#[0-9a-fA-F]{6}',color):
            raise ValueError('Geçersiz yazı ölçüsü veya renk')
        font=ImageFont.truetype(str(path),px)
        base_box=font.getbbox(text,anchor='ls')
        area=max(1,(base_box[2]-base_box[0])*(base_box[3]-base_box[1]))
        scale=max(1,min(8,math.isqrt(12_000_000//area)))
        # FreeType basic layout rounds each glyph advance at small pixel sizes.
        # Rasterize this line at higher resolution to preserve fractional advances.
        fine=ImageFont.truetype(str(path),px*scale)
        left,top,right,bottom=fine.getbbox(text,anchor='ls')
        left,top=math.floor(left/scale),math.floor(top/scale)
        right,bottom=math.ceil(right/scale),math.ceil(bottom/scale)
        if x+left<0 or y+top<0 or x+right>width or y+bottom>height:
            raise ValueError('Satır sayfanın dışına taşıyor')
        size=(right-left,bottom-top)
        if not all(size):raise ValueError('Satır görünür glif içermiyor')
        ink=Image.new('L',(size[0]*scale,size[1]*scale))
        ImageDraw.Draw(ink).text((-left*scale,-top*scale),text,font=fine,fill=255,anchor='ls')
        mask=ink.resize(size,Image.Resampling.LANCZOS) if scale>1 else ink
        image.paste(color,(x+left,y+top,x+right,y+bottom),mask)
        attributes={'font-family':font.getname()[0],'font-size':str(px),'font-weight':weight,'font-style':italic,
                    '{http://www.w3.org/XML/1998/namespace}space':'preserve'}
        if len(text)>1:
            # Store the approved line measure as editable SVG typography, leaving glyph outlines intact.
            attributes.update(textLength=f'{fine.getlength(text)/scale:.4f}',lengthAdjust='spacing')
        ET.SubElement(svg,'text',x=str(x),y=str(y),fill=color,attrib=attributes).text=text
    ET.ElementTree(svg).write(dest/'page.svg',encoding='utf-8',xml_declaration=True)
    image.save(dest/'final.png',**{k:original.info[k] for k in ('icc_profile','dpi') if k in original.info})
    return dict(lines=len(lines),size=[width,height],font=font.getname())

def archive(job,root,dest):
    pages=job['pages']
    title=job['title']
    if not isinstance(pages,list) or not pages or not isinstance(title,str) or not title.strip() or any(ord(c)<32 for c in title):
        raise ValueError('Sayfa listesi ve başlık gerekli')
    info=ET.Element('ComicInfo')
    ET.SubElement(info,'Title').text=title
    ET.SubElement(info,'PageCount').text=str(len(pages))
    expected=[]
    with zipfile.ZipFile(dest/'book.cbz','x') as book:
        for index,name in enumerate(pages,1):
            p=asset(root,name)
            data=p.read_bytes()
            with Image.open(io.BytesIO(data)) as im:
                suffix={'PNG':'png','JPEG':'jpg','WEBP':'webp'}.get(im.format)
                if not suffix or getattr(im,'n_frames',1)!=1:raise ValueError('Desteklenmeyen sayfa biçimi')
                im.load()
            entry=f'{index:0{max(4,len(str(len(pages))))}d}.{suffix}'
            book.writestr(entry,data)
            expected.append(entry)
        book.writestr('ComicInfo.xml',ET.tostring(info,encoding='utf-8',xml_declaration=True))
    with zipfile.ZipFile(dest/'book.cbz') as book:
        if book.namelist()!=expected+['ComicInfo.xml'] or book.testzip():
            raise ValueError('CBZ doğrulaması başarısız')
    return dict(pages=len(expected),entries=expected)

from dataclasses import dataclass

@dataclass
class WorkflowInputs:
    root: Path
    finished: dict

from delivery_inspection import inspect

def normalize_audio(job,root,dest):
    from audio_delivery import normalize_wav
    result=normalize_wav(asset(root,job['audio']),dest/'normalized.wav',
                         job.get('integrated',-16),job.get('truePeak',-1.5))
    # The working directory is renamed when the complete workflow succeeds.
    result['output']='normalized.wav'
    result['input']=job['audio']
    return result

def retouch(job,root,dest):
    from photo_retouch import retouch as execute_retouch
    return execute_retouch(job,root,dest)

def denoise(job,root,dest):
    from video_denoise import denoise as execute_denoise
    return execute_denoise(job,root,dest)

def invoice(job,root,dest):
    from invoice_rows import check
    return check(job,root,dest)

def comic_page(job,root,dest):
    from comic_page_delivery import deliver
    return deliver(job,root,dest)

def alpha_animation(job,root,dest):
    from alpha_animation import deliver
    return deliver(job,root,dest)

ACTIONS={'translated-comic-page':comic_page,'video-denoise':denoise,'scanned-invoice-row-check':invoice,'texture-preserving-photo-retouch':retouch,'wav-loudness-normalization':normalize_audio,'mixed-delivery-inspection':inspect,'masked-artwork-cleanup':cleanup,'editable-page-lettering':lettering,'ordered-cbz-export':archive}
ACTIONS['transparent-animated-webp']=alpha_animation
def overlay_movie(job,root,dest):
    from alpha_overlay import deliver
    return deliver(job,root,dest)

ACTIONS['transparent-overlay-movie']=overlay_movie

def prores_movie(job,root,dest):
    from prores_overlay import checked_codec
    if checked_codec(job.get('codec','prores4444'))!='prores4444':
        raise ValueError('ProRes 4444 tarifinin kodeği ile iş dosyasındaki codec farklı.')
    return overlay_movie(dict(job,codec='prores4444'),root,dest)

ACTIONS['prores-4444-overlay']=prores_movie
def compare_visuals(job,root,dest):
    from reference_render_review import compare
    return compare(job,root,dest)

ACTIONS['reference-render-review']=compare_visuals

def interview_balance(job,root,dest):
    from interview_audio import deliver
    return deliver(job,root,dest)

ACTIONS['interview-speaker-balance']=interview_balance

def original_glyphs(job,root,dest):
    from glyph_delivery import deliver
    return deliver(job,root,dest)

ACTIONS['original-glyph-typeface']=original_glyphs

def workflow(job,root,stage,requested):
    steps=job.get('steps')
    if not isinstance(steps,list) or not steps:raise ValueError('Sıralı steps listesi gerekli')
    names=set()
    for step in steps:
        if not isinstance(step,dict):raise ValueError('Geçersiz adım')
        key=step.get('id')
        if not isinstance(key,str) or not re.fullmatch(r'[a-z][a-z0-9-]{0,50}',key) or key in names or Path(key).is_reserved():
            raise ValueError('Her adımın benzersiz ve geçerli kısa adı olmalı')
        if step.get('skill') not in ACTIONS or not isinstance(step.get('job'),dict):
            raise ValueError('Yalnız yerel üretim becerileri ve ilgili job girdisi desteklenir')
        names.add(key)
    if requested and {s['skill'] for s in steps}!=set(requested):
        raise ValueError('İş dosyasındaki beceriler istenen görevle eşleşmiyor')
    inputs=WorkflowInputs(root,{})
    receipts=[]
    for step in steps:
        key=step['id']
        path=stage/key
        path.mkdir()
        result=ACTIONS[step['skill']](step['job'],inputs,path)
        inputs.finished[key]=path
        receipts.append(dict(id=key,skill=step['skill'],files=sorted(p.name for p in path.iterdir()),result=result))
    return dict(steps=receipts)

def bind_media_requirements(name,job,requirements):
    if name=='mixed-delivery-inspection':
        inspections=[job]
    else:
        inspections=[step.get('job',{}) for step in job.get('steps',[]) if step.get('skill')=='mixed-delivery-inspection']
    files=[item for inspect_job in inspections for item in inspect_job.get('files',[])
           if isinstance(item,dict) and Path(str(item.get('path',''))).suffix.lower() in ('.mp4','.mkv','.mov','.webm')]
    if len(files)!=1:
        raise ValueError('Doğal dildeki akış koşullarını bağlamak için tek hedef video gerekli')
    expected=files[0].setdefault('expect',{})
    tracks=expected.setdefault('trackRequirements',[])
    if not isinstance(tracks,list):raise ValueError('trackRequirements liste olmalı')
    tracks.extend(req for req in requirements if req not in tracks)


def produce(name,manifest,destination,requested=None,media_requirements=None,denoise_height=None,overlay_codec=None,photo_formats=None,
            interview_overlap=False):
    root=manifest.resolve(strict=True).parent
    if name=='interview-speaker-balance' and manifest.suffix.lower()=='.wav':
        job={'audio':manifest.name}
    else:
        job=json.loads(manifest.read_text(encoding='utf-8-sig'))
    if interview_overlap:
        jobs=[job] if name=='interview-speaker-balance' else [s['job'] for s in job.get('steps',[])
                                                               if s.get('skill')=='interview-speaker-balance']
        if any('stems' not in item for item in jobs):
            raise ValueError('Örtüşen konuşmaları ayrı dengelemek için konuşmacılara ait ayrı izler veya kanallar gerekli')
    if photo_formats:
        from photo_retouch import output_formats
        photo='texture-preserving-photo-retouch'
        jobs=[job] if name==photo else [s['job'] for s in job.get('steps',[]) if s.get('skill')==photo]
        requested_formats=output_formats(photo_formats)
        if len(jobs)!=1:
            raise ValueError('İstenen fotoğraf biçimini bağlamak için tek bir rötuş adımı gerekli')
        if 'formats' in jobs[0] and set(output_formats(jobs[0]['formats']))!=set(requested_formats):
            raise ValueError('İstenen fotoğraf biçimi ile iş dosyasındaki formats farklı')
        jobs[0]['formats']=requested_formats
    if overlay_codec is not None:
        from prores_overlay import checked_codec
        overlays={'transparent-overlay-movie','prores-4444-overlay'}
        jobs=[job] if name in overlays else [s['job'] for s in job.get('steps',[]) if s.get('skill') in overlays]
        if len(jobs)!=1:
            raise ValueError('İstenen kurgu kodeğini uygulamak için tek bir hedef katman gerekli.')
        chosen=checked_codec(jobs[0].get('codec',overlay_codec))
        if chosen!=overlay_codec:raise ValueError('İstenen teslim kodeği ile iş dosyasındaki codec farklı.')
        jobs[0]['codec']=chosen
    if denoise_height is not None:
        jobs=[job] if name=='video-denoise' else [s['job'] for s in job.get('steps',[]) if s.get('skill')=='video-denoise']
        if len(jobs)!=1:
            raise ValueError('İstenen yüksekliği uygulamak için tek bir video parazit giderme adımı gerekli')
        if jobs[0].get('height',denoise_height)!=denoise_height:
            raise ValueError('İstenen video yüksekliği ile iş dosyasındaki height farklı')
        jobs[0]['height']=denoise_height
    if media_requirements:bind_media_requirements(name,job,media_requirements)
    # Workflow steps compare resolved inputs with their staging directory.
    # Resolve the parent so Windows short names and directory links agree.
    dest = destination.parent.resolve(strict=True) / destination.name
    if os.path.lexists(dest):raise ValueError('Yeni bir çıktı klasörü gerekli')
    with tempfile.TemporaryDirectory(dir=dest.parent) as temporary:
        stage=Path(temporary)/'output'
        stage.mkdir()
        result=workflow(job,root,stage,requested) if name=='delivery-workflow' else ACTIONS[name](job,root,stage)
        files=sorted(p.name for p in stage.iterdir())
        stage.rename(dest)
    return dict(task=name,destination=str(dest),files=files,status='WRITTEN',**result)
