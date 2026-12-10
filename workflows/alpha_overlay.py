"""Build a straight-alpha QuickTime overlay from still frames or an existing clip."""
import hashlib
import io
import json
import math
import re
import subprocess
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile

from PIL import Image, ImageCms
import numpy as np

from alpha_animation import file_hash
from delivery_tasks import asset
from video_denoise import DEMUXERS, _audio_proof, _capture, _frame_rows, _input, _sar, _video_timeline


def video_streams(path):
    if path.suffix.lower() not in DEMUXERS:
        raise ValueError('Girdi için yerel MOV, MP4, M4V, MKV veya AVI gerekli.')
    data = json.loads(_capture(['ffprobe', '-v', 'error', *_input(path), '-show_streams',
                                '-show_chapters', '-of', 'json']))
    streams = data['streams']
    video = [s for s in streams if s['codec_type'] == 'video']
    if len(video) != 1 or data.get('chapters') or any(s['codec_type'] not in {'video', 'audio'} for s in streams):
        raise ValueError('Tek görüntü izi ve varsa ses izleri içeren bir klip gerekli.')
    stream = video[0]
    if (stream.get('disposition', {}).get('attached_pic')
            or any(s.get('side_data_type') != 'ICC Profile' for s in stream.get('side_data_list', []))
            or stream.get('color_transfer') in {'smpte2084', 'arib-std-b67'}
            or stream.get('field_order') not in {None, 'unknown', 'progressive'}):
        raise ValueError('Önce dönüşü uygulanmış, progresif SDR bir çalışma kopyası gerekli.')
    return stream, [s for s in streams if s['codec_type'] == 'audio']


def color_profile(path):
    """Decode the first frame, including the ICC supplied by the movie container."""
    png = subprocess.check_output(['ffmpeg', '-v', 'error', '-xerror', '-nostdin', '-threads', '1',
                                   *_input(path), '-map', '0:v:0', '-frames:v', '1', '-threads:v', '1',
                                   '-c:v', 'png', '-f', 'image2pipe', 'pipe:1'])
    with Image.open(io.BytesIO(png)) as image:
        return image.info.get('icc_profile') or b''


@contextmanager
def decoded(path, pix_fmt):
    args = ['ffmpeg', '-v', 'error', '-xerror', '-nostdin', '-threads', '1', *_input(path),
            '-map', '0:v:0', '-an', '-fps_mode', 'passthrough', '-threads:v', '1',
            '-f', 'rawvideo', '-pix_fmt', pix_fmt, 'pipe:1']
    with TemporaryFile() as errors, subprocess.Popen(args, stdout=subprocess.PIPE, stderr=errors) as proc:
        try:
            yield proc.stdout
            if proc.stdout.read(1):
                raise ValueError('Dosyada beklenmeyen ek görüntü karesi bulundu.')
            if proc.wait() != 0:
                errors.seek(0)
                raise ValueError('Video çözülemedi. ' + errors.read().decode('utf8', 'replace')[-900:])
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def check_pixels(path, size, count, expected=None):
    checksum = hashlib.sha256()
    lowest, highest = 255, 0
    with decoded(path, 'rgba') as stream:
        for index in range(count):
            raw = stream.read(size[0] * size[1] * 4)
            if len(raw) != size[0] * size[1] * 4:
                raise ValueError('Çözülen görüntüde eksik kare var.')
            if expected is not None and hashlib.sha256(raw).digest() != expected[index]:
                raise ValueError(f'{index + 1}. karenin RGB veya alfa değerleri değişti.')
            alpha = Image.frombytes('RGBA', size, raw).getchannel('A')
            lo, hi = alpha.getextrema()
            lowest, highest = min(lo, lowest), max(hi, highest)
            checksum.update(raw)
    if lowest == 255 or highest == 0:
        raise ValueError('Görünür konu ve gerçek saydamlık birlikte bulunamadı. Opak bir kaynak için aynı zamanlı bir maske veya kaynakta gerçekten bulunan tek renk fonu sağlayın.')
    return {'straightRGBA_SHA256': checksum.hexdigest(), 'alphaRange': [lowest, highest]}


def image_sequence(job, root, movie, work):
    frames = job['frames']
    if not isinstance(frames, list) or len(frames) < 2:
        raise ValueError('En az iki sıralı kare gerekli.')
    hashes, durations = [], []
    converted_profiles = 0
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB'))
    lines = ['ffconcat version 1.0']
    for i, frame in enumerate(frames):
        spec = {'path': frame} if isinstance(frame, str) else frame
        if not isinstance(spec, dict) or not isinstance(spec.get('path'), str):
            raise ValueError('Her kare için yerel path gerekli.')
        ms = spec.get('durationMs', job.get('durationMs', 100))
        if type(ms) is not int or not 1 <= ms <= 2147483647:
            raise ValueError('durationMs pozitif tam milisaniye olmalı.')
        with Image.open(asset(root, spec['path'])) as im:
            if (im.mode != 'RGBA' or getattr(im, 'n_frames', 1) != 1 or im.getexif().get(274, 1) != 1
                    or any(';16' in str(tile[3]) for tile in im.tile)
                    or (im.format == 'TIFF' and max(im.tag_v2.get(258, (8,))) > 8)):
                raise ValueError('Tek kare, doğru yönlendirilmiş, 8 bit düz alfa RGBA görseller sağlayın.')
            if not i:
                size = im.size
            if im.size != size:
                raise ValueError('Karelerin en ve boyu eşleşmeli.')
            im.load()
            prepared = im
            if im.info.get('icc_profile'):
                profile = ImageCms.ImageCmsProfile(io.BytesIO(im.info['icc_profile']))
                prepared = ImageCms.profileToProfile(im, profile, srgb, outputMode='RGBA')
                if prepared.getchannel('A').tobytes() != im.getchannel('A').tobytes():
                    raise ValueError('Profil dönüşümünde saydamlık değişti.')
                converted_profiles += 1
            hashes.append(hashlib.sha256(prepared.tobytes()).digest())
            frame_name = f'frame-{i}.png'
            prepared.save(work / frame_name, 'PNG', compress_level=1, icc_profile=srgb.tobytes())
        durations.append(ms)
        lines.extend([f'file {frame_name}', 'option framerate 1000',
                      f'duration {ms // 1000}.{ms % 1000:03d}'])
    concat = work / 'frames.ffconcat'
    concat.write_text('\n'.join(lines) + '\n', encoding='ascii')
    _capture(['ffmpeg', '-v', 'error', '-xerror', '-nostdin', '-n', '-f', 'concat', '-safe', '0',
              '-protocol_whitelist', 'file', '-i', str(concat), '-threads:v', '1',
              '-fps_mode:v', 'passthrough', '-enc_time_base:v', '1:1000', '-c:v', 'qtrle', '-pix_fmt', 'argb',
              '-bsf:v', f"setts=duration='if(eq(N,{len(frames)-1}),{durations[-1]},DURATION)'",
              '-video_track_timescale', '1000', '-movie_timescale', '1000',
              '-movflags', '+faststart+prefer_icc+write_colr', str(movie)])
    video, sound = video_streams(movie)
    elapsed = 0
    ticks = Fraction(video['time_base'])
    entries = _frame_rows(movie, video, 'pts,duration')
    for ms, row in zip(durations, entries, strict=True):
        if int(row['pts']) * ticks != Fraction(elapsed, 1000) or int(row['duration']) * ticks != Fraction(ms, 1000):
            raise ValueError('Çıktı kare zamanları girdiden farklı.')
        elapsed += ms
    if (sound or video['codec_name'] != 'qtrle' or video['pix_fmt'] != 'argb'
            or color_profile(movie) != srgb.tobytes()
            or (video['width'], video['height']) != size):
        raise ValueError('MOV görüntü izi doğrulanamadı.')
    return dict(method='straight-rgba-frames', frames=len(frames), durationSeconds=str(Fraction(elapsed, 1000)),
                size=size, verifiedRGBAndAlpha=True, verifiedTimeline=True, audioTracks=0,
                colorSpace='sRGB', framesConvertedFromICC=converted_profiles,
                **check_pixels(movie, size, len(frames), hashes))


ALPHA_FORMATS = {'rgba', 'bgra', 'argb', 'abgr', 'gbrap', 'yuva444p', 'yuva422p', 'yuva420p', 'ya8', 'pal8'}
COLOR_FORMATS = ALPHA_FORMATS | {'rgb24', 'bgr24', 'bgr0', 'rgb0', '0rgb', '0bgr', 'gbrp', 'yuv420p', 'yuv422p', 'yuv444p',
                                'yuvj420p', 'yuvj422p', 'yuvj444p', 'nv12', 'gray'}

def color_triplet(value):
    if not isinstance(value, str) or not re.fullmatch('#[0-9a-fA-F]{6}', value):
        raise ValueError('Fon rengi #RRGGBB şeklinde olmalı.')
    return tuple(bytes.fromhex(value[1:]))


def unmix_filter(background):
    # Solve C = F*a + B*(1-a) in encoded sample values, rounding to the nearest 8-bit value.
    values = []
    for channel, base in zip('rgb', background):
        a = 'alpha(X,Y)'
        original = f'({channel}(X,Y)*255-{base}*(255-{a}))/{a}'
        values.append(f"{channel}='if(gt({a},0),clip(floor(({original})+0.5),0,255),0)'")
    return 'format=gbrap,geq=' + ':'.join(values) + ":a='alpha(X,Y)':interpolation=nearest,"


def unmix_samples(rgba, mask, background):
    alpha = np.frombuffer(mask, dtype=np.uint8).reshape(-1, 1).astype(np.int32)
    colors = np.frombuffer(rgba, dtype=np.uint8).reshape(-1, 4)[:, :3].astype(np.int32)
    weighted = colors * 255 - np.array(background) * (255 - alpha)
    restored = np.clip((2 * weighted + alpha) // (2 * np.maximum(alpha, 1)), 0, 255)
    restored[alpha[:, 0] == 0] = 0
    return np.column_stack((restored, alpha)).astype(np.uint8).tobytes()


def movie_source(job, root, output):
    source = asset(root, job['video'])
    video, audio = video_streams(source)
    if video['pix_fmt'] not in COLOR_FORMATS:
        raise ValueError('8 bit SDR görüntü gerekli. Yüksek bitli görüntüyü önce uygun bir renk dönüşümüyle hazırlayın.')
    if 'matte' in job and 'keyColor' in job:
        raise ValueError('Aynı işte bir alfa kaynağı seçin.')
    timing = _video_timeline(source, video)
    sound = [_audio_proof(source, s) for s in audio]
    size = video['width'], video['height']
    inputs = _input(source)
    mode = 'native-alpha'
    filtr = ['-map', '0:v:0']
    matte = None
    background = color_triplet(job['matteBackground']) if 'matteBackground' in job else None
    if background is not None and 'matte' not in job:
        raise ValueError('Fon renginden kenar düzeltmesi için eşzamanlı bir maske gerekli.')
    if 'matte' in job:
        matte = asset(root, job['matte'])
        mask, _ = video_streams(matte)
        if (mask['pix_fmt'] != 'gray' or (mask['width'], mask['height']) != size or _sar(mask) != _sar(video)
                or _video_timeline(matte, mask) != timing):
            raise ValueError('Maske 8 bit gri olmalı. Görüntü boyutu, piksel oranı, başlangıç ve tüm kare süreleri eşleşmeli.')
        inputs += _input(matte)
        restoration = unmix_filter(background) if background is not None else ''
        graph = '[0:v:0]format=rgba[src];[src][1:v:0]alphamerge,' + restoration + 'format=argb[v]'
        filtr = ['-filter_complex', graph, '-map', '[v]']
        mode = 'known-background-and-matte' if background is not None else 'paired-grayscale-matte'
    elif 'keyColor' in job:
        color = job['keyColor']
        color_triplet(color)
        similarity, blend = job.get('keySimilarity', 0.10), job.get('keyBlend', 0.10)
        if any(type(x) not in (int, float) or not math.isfinite(x) for x in (similarity, blend)) or not (0.01 <= similarity <= 1 and 0 <= blend <= 1):
            raise ValueError('keySimilarity 0,01–1 ve keyBlend 0–1 aralığında olmalı.')
        filtr += ['-vf', f'format=rgba,colorkey=0x{color[1:]}:{similarity}:{blend},format=argb']
        mode = 'explicit-color-key'
    elif video['pix_fmt'] not in ALPHA_FORMATS:
        raise ValueError('Opak görüntü için aynı zamanlı gri maske ya da çekimdeki tek renk fonun keyColor değeri gerekli.')
    if mode != 'explicit-color-key' and any(key in job for key in ('keySimilarity', 'keyBlend')):
        raise ValueError('Renk anahtarı eşikleri için keyColor gerekli.')
    scale = Fraction(video['time_base']).denominator
    movie_scale = math.lcm(scale, *(int(s['sample_rate']) for s in audio))
    if movie_scale > 2147483647:
        movie_scale = scale
    _capture(['ffmpeg', '-v', 'error', '-xerror', '-nostdin', '-n', '-copyts', '-noautorotate',
              '-filter_complex_threads', '1', '-filter_threads', '1', '-threads', '1', *inputs, *filtr,
              '-map', '0:a?', '-map_metadata', '0', '-c:a', 'copy', '-threads:v', '1', '-c:v', 'qtrle',
              '-pix_fmt', 'argb', '-fps_mode:v', 'passthrough', '-enc_time_base:v', 'demux',
              '-video_track_timescale', str(scale), '-movie_timescale', str(movie_scale),
              '-avoid_negative_ts', 'disabled', '-movflags', '+faststart+prefer_icc', str(output)])
    result, tracks = video_streams(output)
    if ((result['width'], result['height']) != size or result['pix_fmt'] != 'argb' or result['codec_name'] != 'qtrle'
            or _sar(result) != _sar(video) or _video_timeline(output, result) != timing
            or [_audio_proof(output, s) for s in tracks] != sound):
        raise ValueError('MOV boyut, alfa izi, kare zamanları veya ses izleri kaynakla uyuşmuyor.')
    for key in ('color_primaries', 'color_transfer'):
        if video.get(key) not in (None, 'unknown', 'unspecified') and result.get(key) != video[key]:
            raise ValueError('Görüntünün renk tanımı değişti: ' + key)
    if any(s.get('side_data_type') == 'ICC Profile' for s in video.get('side_data_list', [])):
        original_profile = color_profile(source)
        if not original_profile or color_profile(output) != original_profile:
            raise ValueError('Kaynak renk profili MOV içinde doğrulanamadı.')
    count = timing['frames']
    pixels = check_pixels(output, size, count)
    if mode == 'native-alpha' and check_pixels(source, size, count) != pixels:
        raise ValueError('Kaynağın çözülen RGB ve alfa değerleri değişti.')
    if matte is not None:
        with decoded(source, 'rgba') as color_stream, decoded(matte, 'gray') as mask_stream, decoded(output, 'rgba') as check:
            for _ in range(count):
                expected = bytearray(color_stream.read(size[0]*size[1]*4))
                alpha = mask_stream.read(size[0]*size[1])
                if background is not None:
                    expected = unmix_samples(expected, alpha, background)
                else:
                    expected[3::4] = alpha
                if bytes(expected) != check.read(len(expected)):
                    raise ValueError('Çıktı renkleri veya alfa değerleri kaynak ve maskeden farklı.')
    return dict(method=mode, frames=count, durationSeconds=str(Fraction(timing['end']) - Fraction(timing['firstPTS'])),
                size=size, verifiedTimeline=True, audioTracks=len(sound), verifiedAudioContentAndTiming=True,
                verifiedRGBAndAlpha=mode != 'explicit-color-key', **pixels)


def deliver(job, root, dest):
    """dest is the exclusive staging directory allocated by delivery_tasks.produce."""
    from prores_overlay import checked_codec
    codec=checked_codec(job.get('codec','qtrle'))
    if ('video' in job) == ('frames' in job):
        raise ValueError('Bir yerel video veya sıralı kare listesi seçin.')
    output = dest / 'overlay.mov'
    if output.exists() or (dest / 'overlay.json').exists():
        raise FileExistsError(output)
    with TemporaryDirectory(dir=dest) as tmp:
        work = Path(tmp)
        movie = work / 'encoded.mov'
        if 'frames' in job:
            if any(k in job for k in ('matte', 'matteBackground', 'keyColor', 'keySimilarity', 'keyBlend')):
                raise ValueError('Kare dizisinde doğrudan RGBA kullanılır. Maske veya renk anahtarını video girdisine uygulayın.')
            result = image_sequence(job, root, movie, work)
        else:
            result = movie_source(job, root, movie)
        if codec=='prores4444':
            from prores_overlay import encode
            requested=work/'prores.mov'
            encode(movie,requested,job,result)
            movie=requested
        else:
            result.update(codec='qtrle',pixelFormat='argb')
        result.update(output=output.name,sha256=file_hash(movie))
        movie.rename(output)
    with (dest / 'overlay.json').open('x', encoding='utf8') as report:
        json.dump(result, report, indent=2, ensure_ascii=False)
    return result
