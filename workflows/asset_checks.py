"""Inspect existing raster files or Unity package declarations."""
import json
import warnings
from pathlib import Path

from PIL import Image


def image_check(p,expected=None):
    with warnings.catch_warnings():
        warnings.simplefilter('error',Image.DecompressionBombWarning)
        with Image.open(p) as im:im.verify()
        with Image.open(p) as im:
            im.load()
            size=list(im.size)
            return dict(task='raster-output-verification',status='PASS' if expected is None or list(expected)==size else 'FAIL',size=size,expected=expected,format=im.format,mode=im.mode)


def project_check(p):
    manifest=p/'Packages/manifest.json'; version=p/'ProjectSettings/ProjectVersion.txt'
    if not manifest.is_file() or not version.is_file():raise ValueError('Unity proje kökü gerekli')
    def deps(f):
        if f.stat().st_size>16*1024**2:raise ValueError('Paket listesi boyutu desteklenmiyor')
        return json.loads(f.read_text(encoding='utf-8-sig'))['dependencies']
    declared=deps(manifest);lock=p/'Packages/packages-lock.json';locked=deps(lock) if lock.is_file() else {}
    vpm=p/'Packages/vpm-manifest.json'
    vpm_doc={}
    if vpm.is_file():
        if vpm.stat().st_size>16*1024**2:raise ValueError('VPM manifesti boyutu desteklenmiyor')
        vpm_doc=json.loads(vpm.read_text(encoding='utf-8-sig'))
    vpm_locked=vpm_doc.get('locked',{})
    vpm_direct=vpm_doc.get('dependencies',{})
    packages={}
    for name in ['com.vrchat.avatars','nadena.dev.modular-avatar','com.anatawa12.avatar-optimizer','com.vrcfury.vrcfury']:
        installed=p/'Packages'/name/'package.json'
        # URLs, local paths and credential-bearing git refs are never echoed.
        import re
        def clean(v):return v if isinstance(v,str) and re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}(?:[-+][A-Za-z0-9.-]+)?',v) else None
        packages[name]=dict(declared=name in declared or name in vpm_direct,locked=name in locked or name in vpm_locked,vpmLocked=name in vpm_locked,embedded=installed.is_file(),version=clean(vpm_locked.get(name,{}).get('version')) or clean(locked.get(name,{}).get('version')) or clean(declared.get(name)))
    text=version.read_text(encoding='utf-8-sig')
    import re
    m=re.search(r'^m_EditorVersion:\s*(\d+\.\d+\.\d+[abfp]\d+)\s*$',text,re.M)
    return dict(task='unity-avatar-package-preflight',status='INSPECTED',editor=m[1] if m else None,packages=packages,buildTested=False)
