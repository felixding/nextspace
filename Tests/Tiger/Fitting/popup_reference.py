"""Original AppKit pop-up capture and replay adapter (private evaluation only)."""
from functools import lru_cache
from hashlib import sha256
import json
import runpy
import subprocess
import sys
from pathlib import Path

import numpy as np


@lru_cache(maxsize=1)
def native(task):
    for name in ('stock-closed-popup/original.py','closed-popup-state-reference/verify.py',
                 'closed-popup-state-reference/paint.py','closed-popup-caption/appearance.py'):
        task.verify_pin('.aqua-tab-input/'+name)
    stock=runpy.run_path(str(task.EVIDENCE/'stock-closed-popup/original.py'))
    reference=stock['reference']
    bins=reference['read_dvd'](*reference['SOURCE_BINS'],'Extras2.rsrc')
    extras=bins.pop('Extras2.rsrc')
    archive=json.loads(subprocess.check_output([sys.executable,'-I','-B',str(task.EVIDENCE/'closed-popup-caption/appearance.py')]))
    popup=reference['ClosedPopup'](bins,extras,archive['fixtures'][0])
    return stock,reference,bins,popup,reference['QuartzPixels'](bins)


def rgba(words,w,h):
    data=np.asarray(words,dtype='<u4').view(np.uint8).reshape(h,w,4)
    return np.ascontiguousarray(data[:,:,[2,1,0,3]])


@lru_cache(maxsize=32)
def face(task,phase,width):
    stock,reference,bins,popup,quartz=native(task)
    options={'held':{'held':True},'inactive':{'key_window':False},
             'held-inactive':{'held':True,'key_window':False},'disabled':{'cell_enabled':False},
             'focused':{'focused':True},'focus-held':{'focused':True,'held':True}}.get(phase,{})
    drawing=stock['draw'](popup,2,width,**options)
    bezel,arrow=stock['planes'](quartz,drawing,popup.bitmaps,width)
    h=26;outer=np.zeros((h+6,width+6,4),np.uint8)
    if options.get('focused'):
        from paint import source_focus,focus_onto
        focused={'operations':drawing['operations']}
        ring,mask=source_focus(bins,focused,width,h,bezel)
        style,color=next((op[1],op[2]) for op in drawing['operations'] if op[0]=='style')
        # The independent original window blitter supplies the complete halo.
        task.verify_pin('.aqua-tab-input/stock-popup-focus/rip.py')
        result=subprocess.run([sys.executable,'-I','-B',str(task.EVIDENCE/'stock-popup-focus/rip.py')],
            input=json.dumps({'size':[width,h],'bezel_alpha':bytes(pixel>>24 for pixel in bezel).hex(),
                'style':style,'color':color,'mask_sha256':sha256(mask).hexdigest()}).encode(),capture_output=True,check=True)
        raw=np.frombuffer(bytes.fromhex(json.loads(result.stdout)['source']),dtype='<u4')
        outer=rgba(raw,width+6,h+6)
        bezel=focus_onto(quartz,bezel,(0,0,width,h),ring,mask)
    outer[3:29,3:width+3]=rgba(quartz.blit(bezel,arrow,width,h),width,h)
    return outer


def prepare_reference(case,task):
    settings=case['reference'];w,h=case['cell_size'];width=w-6
    source=face(task,settings['phase'],width).copy()
    if 'path' in settings:
        path=settings['path'];task.verify_pin(path)
        sys.path.insert(0,str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'))
        from PIL import Image
        pixels=np.asarray(Image.open(task.REFERENCE/path).convert('RGB'))
        x,y=settings['origin'];reference=pixels[y:y+h,x:x+w].copy();composite=reference.copy()
        paper=pixels[y:y+h,settings['backing_x'],:]
        backdrop=np.repeat(paper[:,:1],w,axis=1).copy()
        # The periodic fill in the original source is flat in this sample.
        # Remove only the selected title's allocation for the separate vector fit.
        if 'caption_rect' in settings:
            cx,cy,cw,ch=settings['caption_rect'];sample=settings['fill_x']
            reference[cy:cy+ch,cx:cx+cw]=reference[cy:cy+ch,sample:sample+1]
        # Preserve the original coverage where physically valid, calibrating
        # the premultiplied channels to the exact framebuffer quantization.
        alpha=source[:,:,3].astype(int);target=reference.astype(int);paper=backdrop.astype(int)
        for yy,xx in np.ndindex(alpha.shape):
            value=int(alpha[yy,xx]);bg=int(paper[yy,xx]);rgb=target[yy,xx]
            for candidate in sorted(range(256),key=lambda a:abs(a-value)):
                color=rgb-bg*(255-candidate)//255
                if np.all(color>=0) and np.all(color<=candidate):
                    source[yy,xx,:3]=color;source[yy,xx,3]=candidate;break
            else:raise RuntimeError('Original screen layer cannot be composited')
    else:
        backdrop=np.full((h,w),settings['backing'],np.uint8)
        alpha=source[:,:,3].astype(np.uint16)
        reference=(source[:,:,:3].astype(np.uint16)+backdrop[:,:,None].astype(np.uint16)*(255-alpha[:,:,None])//255).clip(0,255).astype(np.uint8)
    result={'reference':reference,'backdrop':backdrop,'face':source}
    if 'path' in settings:result['composite']=composite
    return result
