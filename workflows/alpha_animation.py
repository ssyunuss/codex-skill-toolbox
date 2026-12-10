"""Package ordered, 8-bit RGBA frames as a verified lossless animated WebP."""
import base64
import hashlib
import html
import io
import json
import re
import struct
from pathlib import Path

from PIL import Image


def chunk(tag, payload):
    return tag + struct.pack('<I', len(payload)) + payload + bytes(len(payload) % 2)


def u24(number):
    return number.to_bytes(3, 'little')


def visible_hash(image):
    # WebP permits hidden RGB to differ in pixels whose alpha is exactly zero.
    rgba = image.copy()
    rgba.paste((0, 0, 0, 0), mask=rgba.getchannel('A').point(lambda a: 0 if a else 255))
    return hashlib.sha256(rgba.tobytes()).hexdigest()


def file_hash(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def frame_specs(job):
    frames = job.get('frames')
    if not isinstance(frames, list) or len(frames) < 2:
        raise ValueError('Önce istenen görselleri üretin. Sıralı en az iki yerel RGBA kareyi frames listesinde sağlayın.')
    if 'format' in job and str(job['format']).lower() not in ('webp', 'image/webp'):
        raise ValueError('Teslim biçimi animated WebP olmalı.')
    for entry in frames:
        if isinstance(entry, str):
            entry = {'path': entry}
        if not isinstance(entry, dict) or not isinstance(entry.get('path'), str):
            raise ValueError('Her kare için yerel bir path gerekli.')
        duration = entry.get('durationMs', job.get('durationMs', 100))
        if type(duration) is not int or not 1 <= duration <= 0xffffff:
            raise ValueError('Kare süresi durationMs pozitif bir 24 bit milisaniye değeri olmalı.')
        yield entry['path'], duration


def lossless_payload(image):
    encoded = io.BytesIO()
    image.save(encoded, 'WEBP', lossless=True, quality=100, method=4, exact=True,
               icc_profile=b'', exif=b'', xmp=b'')
    raw = encoded.getvalue()
    offset = 12
    while offset + 8 <= len(raw):
        size, = struct.unpack_from('<I', raw, offset + 4)
        end = offset + 8 + size + size % 2
        if raw[offset:offset+4] == b'VP8L' and end <= len(raw):
            return raw[offset:end]
        offset = end
    raise ValueError('Kayıpsız VP8L karesi oluşturulamadı.')


def deliver(job, root, dest):
    from delivery_tasks import asset
    output = dest / 'animated.webp'
    title = job.get('title', 'Animasyon önizlemesi')
    if not isinstance(title, str) or not title.strip():
        raise ValueError('Başlık bir metin olmalı.')
    expected = []
    visible = transparent = False
    with output.open('xb') as handle:
        handle.write(b'RIFF\0\0\0\0WEBP')
        for path, duration in frame_specs(job):
            with Image.open(asset(root, path)) as frame:
                if any(';16' in str(tile[3]) for tile in frame.tile) or (
                        frame.format == 'TIFF' and max(frame.tag_v2.get(258, (8,))) > 8):
                    raise ValueError('WebP için 16 bit kareleri önce 8 bit RGBA olarak dışa aktarın.')
                if frame.mode != 'RGBA' or getattr(frame, 'n_frames', 1) != 1 or frame.getexif().get(274, 1) != 1:
                    raise ValueError('Her girdi gerçek, tek kare, doğru yönlendirilmiş 8 bit RGBA görüntü olmalı.')
                frame.load()
                profile = frame.info.get('icc_profile') or b''
                if not expected:
                    width, height = frame.size
                    icc = profile
                    # VP8X features: animation, alpha and, when supplied, the source ICC profile.
                    header = bytes([0x12 | (0x20 if icc else 0), 0, 0, 0]) + u24(width-1) + u24(height-1)
                    handle.write(chunk(b'VP8X', header))
                    if icc:
                        handle.write(chunk(b'ICCP', icc))
                    handle.write(chunk(b'ANIM', bytes(6)))
                    poster = io.BytesIO()
                    frame.save(poster, 'PNG', icc_profile=icc or None)
                elif frame.size != (width, height) or profile != icc:
                    raise ValueError('Tüm karelerin tuval boyutu ve renk profili aynı olmalı.')
                lo, hi = frame.getchannel('A').getextrema()
                transparent |= lo < 255
                visible |= hi > 0
                expected.append((visible_hash(frame), duration))
                # Each full frame replaces its predecessor. This preserves semitransparency and
                # consecutive identical frames with independent delays, including very long holds.
                info = bytes(6) + u24(width-1) + u24(height-1) + u24(duration) + b'\x02'
                handle.write(chunk(b'ANMF', info + lossless_payload(frame)))
        if not transparent or not visible:
            raise ValueError('Animasyon gerçek saydamlık ve görünür içerik içermeli.')
        length = handle.tell() - 8
        if length > 0xffffffff:
            raise ValueError('WebP RIFF dosyasının 4 GiB boyut sınırı aşıldı.')
        handle.seek(4)
        handle.write(struct.pack('<I', length))

    with Image.open(output) as delivered:
        if (delivered.format != 'WEBP' or delivered.size != (width, height)
                or delivered.n_frames != len(expected) or delivered.info.get('loop') != 0
                or (delivered.info.get('icc_profile') or b'') != icc):
            raise ValueError('Animasyonun biçimi, renk profili veya kare sayısı doğrulanamadı.')
        for i, (pixel_hash, duration) in enumerate(expected):
            delivered.seek(i)
            rgba = delivered.convert('RGBA')
            if visible_hash(rgba) != pixel_hash or delivered.info.get('duration') != duration:
                raise ValueError(f'{i+1}. karede renk, saydamlık veya süre uyuşmuyor.')

    template = Path(__file__).with_name('alpha_preview.html').read_text(encoding='utf-8')
    preview = dest / 'preview.html'
    before, after = template.split('{{ANIMATED}}')
    values = {'{{TITLE}}': html.escape(title), '{{WIDTH}}': str(width), '{{HEIGHT}}': str(height),
              '{{POSTER}}': base64.b64encode(poster.getvalue()).decode('ascii')}
    # Substitute once so text supplied as a title cannot become a second template token.
    markers = re.compile(r'\{\{(?:TITLE|WIDTH|HEIGHT|POSTER)\}\}')
    with preview.open('x', encoding='utf-8', newline='\n') as page, output.open('rb') as source:
        page.write(markers.sub(lambda m: values[m[0]], before))
        while block := source.read(3 * 65536):
            page.write(base64.b64encode(block).decode('ascii'))
        page.write(markers.sub(lambda m: values[m[0]], after))
    report = dict(inputFrames=len(expected), encodedFrames=len(expected), size=[width, height],
                  durationMs=sum(ms for _, ms in expected), frameDurationsMs=[ms for _, ms in expected],
                  verifiedTimingAndVisibleRGBA=True, source='provided-local-RGBA-frames',
                  filesSHA256={p.name: file_hash(p) for p in (output, preview)})
    (dest / 'animation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return report
