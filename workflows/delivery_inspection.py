"""Verify explicit delivery requirements and write an offline receipt."""
import json
import posixpath
from urllib.parse import unquote
import subprocess
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from PIL import Image

def media_tracks(streams):
    """Describe each demuxed stream in container order and within its own type."""
    counts={}
    tracks=[]
    for stream in streams:
        kind=stream['codec_type']
        counts[kind]=counts.get(kind,0)+1
        tags={k.lower():v for k,v in stream.get('tags',{}).items()}
        language=tags.get('language')
        default=stream.get('disposition',{}).get('default')
        track=dict(index=stream['index'],type=kind,ordinal=counts[kind],codec=stream.get('codec_name'),
                   languageTag=language.lower() if language else None,
                   default=bool(default) if default in (0,1) else None)
        if kind=='audio':
            track.update(channels=stream.get('channels'),channelLayout=stream.get('channel_layout'))
        tracks.append(track)
    return tracks


def required_tracks(observed,requirements):
    """Every requested group of attributes must describe at least one actual track."""
    if 'tracks' not in observed or not isinstance(requirements,list) or not requirements:
        raise ValueError('Medya için boş olmayan trackRequirements listesi gerekli')
    allowed={'type','ordinal','index','codec','languageTag','default','channels','channelLayout'}
    matched=[]
    for item in requirements:
        if (not isinstance(item,dict) or item.get('type') not in ('audio','subtitle','video')
                or set(item)-allowed):
            raise ValueError('Geçersiz akış türü veya beklenti alanı')
        for key,value in item.items():
            if key in ('ordinal','index','channels'):
                if type(value) is not int or value < (0 if key=='index' else 1):
                    raise ValueError('Geçersiz akış indeksi, sıra veya kanal sayısı')
            elif key=='default':
                if type(value) is not bool:raise ValueError('default true veya false olmalı')
            elif not isinstance(value,str) or not value.strip():
                raise ValueError('Akış etiketi veya türü boş olamaz')
        conditions=dict(item)
        if 'languageTag' in conditions:conditions['languageTag']=conditions['languageTag'].lower()
        indexes=[t['index'] for t in observed['tracks'] if all(t.get(k)==v for k,v in conditions.items())]
        if not indexes:raise ValueError('Beklenen medya akışı bulunamadı: '+json.dumps(item,ensure_ascii=False))
        matched.append(dict(requirement=item,streamIndexes=indexes))
    return matched


def check_parts(archive,main,entries,allowed):
    if not entries:raise ValueError('Office bileşen listesi boş')
    folder,file=posixpath.split(main)
    relationships=ET.fromstring(archive.read(folder+'/_rels/'+file+'.rels'))
    links={r.get('Id'):r for r in relationships}
    if len(links)!=len(relationships):raise ValueError('Yinelenen Office ilişkisi')
    for part in entries:
        key=next((v for k,v in part.attrib.items() if k.endswith('}id')),None)
        rel=links.get(key)
        if rel is None or rel.get('TargetMode','Internal')!='Internal':raise ValueError('Yerel Office bileşeni eksik')
        rel_type=rel.get('Type','').rsplit('/',1)[-1]
        if rel_type not in allowed:raise ValueError('Office ilişki türü uyuşmuyor')
        target=unquote(rel.attrib['Target'])
        path=posixpath.normpath(target.lstrip('/') if target.startswith('/') else posixpath.join(folder,target))
        if path.startswith('../') or path not in archive.namelist():raise ValueError('Office bileşen içeriği eksik')
        component=ET.fromstring(archive.read(path))
        if component.tag.rsplit('}',1)[-1]!=allowed[rel_type]:raise ValueError('Office bileşen türü uyuşmuyor')

def inspect_file(path):
    ext=path.suffix.lower()
    if ext in {'.png','.jpg','.jpeg','.webp'}:
        with Image.open(path) as image:
            image.load()
            return dict(format=image.format,width=image.width,height=image.height)
    if ext=='.pdf':
        import fitz
        with fitz.open(path) as document:
            if not document.is_pdf or not document.page_count or document.needs_pass:raise ValueError('Açık PDF gerekli')
            # Render each page to a bounded thumbnail so corrupt content isn't counted as a page merely by its header.
            for page in document:
                factor=128/max(1,page.rect.width,page.rect.height)
                pixmap=page.get_pixmap(matrix=fitz.Matrix(factor,factor))
                if not pixmap.width or not pixmap.height:raise ValueError('PDF sayfası çizilemedi')
            return dict(format='PDF',pages=document.page_count)
    if ext in {'.xlsx','.docx','.pptx','.cbz'}:
        with ZipFile(path) as z:
            entries=z.infolist()
            if sum(e.file_size for e in entries)>512*1024**2 or len(entries)>30000:raise ValueError('Arşiv kontrol sınırını aşıyor')
            names=z.namelist()
            if len(set(names))!=len(names) or z.testzip():raise ValueError('Arşiv yinelenen veya bozuk üye içeriyor')
            if ext=='.cbz':
                pages=[n for n in names if n.lower().endswith(('.png','.jpg','.jpeg','.webp'))]
                if not pages:raise ValueError('CBZ sayfası bulunamadı')
                for name in pages:
                    with z.open(name) as stream, Image.open(stream) as img:img.load()
                return dict(format='CBZ',pages=len(pages),pageOrder=pages)
            xml_path={'.xlsx':'xl/workbook.xml','.docx':'word/document.xml','.pptx':'ppt/presentation.xml'}[ext]
            if xml_path not in names or '[Content_Types].xml' not in names:raise ValueError('Office paket yapısı eksik')
            root=ET.fromstring(z.read(xml_path))
            if ext=='.xlsx':
                sheets=root.findall('{*}sheets/{*}sheet')
                check_parts(z,xml_path,sheets,{'worksheet':'worksheet','chartsheet':'chartsheet','dialogsheet':'dialogsheet','macrosheet':'macrosheet'})
                return dict(format='XLSX',sheets=[s.get('name') for s in sheets])
            if ext=='.pptx':
                slides=root.findall('{*}sldIdLst/{*}sldId')
                check_parts(z,xml_path,slides,{'slide':'sld'})
                return dict(format='PPTX',slides=len(slides))
            if root.tag.rsplit('}',1)[-1]!='document' or root.find('{*}body') is None:raise ValueError('Word belge gövdesi eksik')
            return dict(format='DOCX',paragraphs=len(root.findall('.//{*}p')))
    if ext in {'.mp4','.mov','.mkv','.webm','.wav','.mp3'}:
        entries=('stream=index,codec_type,codec_name,width,height,channels,channel_layout:'
                 'stream_tags=language:stream_disposition=default:format=duration')
        args=['ffprobe','-v','error','-protocol_whitelist','file','-format_whitelist','mov,matroska,webm,wav,mp3',
              '-show_entries',entries,'-of','json',str(path)]
        call=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45)
        if call.returncode:raise ValueError('ffprobe yerel medya akışını okuyamadı')
        meta=json.loads(call.stdout)
        streams=meta.get('streams',[])
        if not streams:raise ValueError('Medya akışı yok')
        video=next((s for s in streams if s['codec_type']=='video'),{})
        tracks=media_tracks(streams)
        return dict(format=ext[1:].upper(),streams=[s['codec_type'] for s in streams],
                    codecs=[s.get('codec_name') for s in streams],width=video.get('width'),height=video.get('height'),
                    tracks=tracks,audioStreamCount=sum(t['type']=='audio' for t in tracks),
                    subtitleStreamCount=sum(t['type']=='subtitle' for t in tracks),
                    languageEvidence='container_metadata_only',
                    seconds=float(meta['format']['duration']) if meta.get('format',{}).get('duration') else None)
    raise ValueError('Desteklenmeyen teslim biçimi: '+ext)

def inspect(job,root,dest):
    from delivery_tasks import asset
    items=job.get('files')
    if not isinstance(items,list) or not items:raise ValueError('Doğrulanacak files listesi gerekli')
    receipts=[]
    for item in items:
        if not isinstance(item,dict) or not isinstance(item.get('expect'),dict) or not item['expect']:
            raise ValueError('Her dosyanın beklenen teslim özelliklerini belirtin')
        result=inspect_file(asset(root,item['path']))
        receipt=dict(path=item['path'],observed=result,expected=item['expect'])
        for key,expected in item['expect'].items():
            if key=='trackRequirements':
                receipt['matchedTracks']=required_tracks(result,expected)
                continue
            if key not in result or result[key]!=expected:
                raise ValueError(f'Teslim uyuşmuyor: {item["path"]} / {key}')
        receipts.append(receipt)
    (dest/'inspection.json').write_text(json.dumps(receipts,ensure_ascii=False,indent=2),'utf8')
    return dict(verifiedFiles=len(receipts))
