"""Measure the original translucent compositor with synthetic, asset-free inputs."""
from hashlib import sha256
import os
import sys

import numpy as np


def prepare_reference(case,task):
    evidence=task.EVIDENCE
    for path in ('menu-caption-reference/native_inputs.py','menu-caption-reference/native_replay.py',
                 'pane-caption-proof/machine.py','pane-caption-proof/trace.py',
                 'brushed-metal/unfocused-shadow/inspect-macho.py'):
        task.verify_pin('.aqua-tab-input/'+path)
    sys.path[:0]=[str(evidence/'brushed-metal/unfocused-shadow/packages'),
                  str(evidence/'menu-caption-reference')]
    os.environ['LIBUNICORN_PATH']=str(evidence/'scroller-trace')
    from native_inputs import read_dvd
    from native_replay import Replay,DITHER
    from machine import Machine
    binaries=read_dvd('AppKit','CoreGraphics')
    expected=case['reference']['binaries']
    for name,contents in binaries.items():
        if sha256(contents).hexdigest()!=expected[name]:raise RuntimeError('Original compositor binary changed: '+name)
    class CompositorReplay(Machine):
        run=Replay.run
        def address(self,image,symbol):return self.images[image].symbols[symbol]
    machine=CompositorReplay(binaries);scratch=machine.reserve(0x24000)
    # With one retained background step, sweeping the byte range measures
    # the threshold at every physical phase without reading original artwork.
    width=height=256
    Y,X=np.indices((height,width));values=(Y//16*16+X//16).astype(np.uint32)
    backdrop=(0xff000000|values*0x010101).astype('<u4')
    output=np.empty((height,width),np.uint8)
    for y in range(0,height,16):
        count=16*width;source,shadow,under,destination=(scratch+k for k in (0,0x4000,0x5000,0x9000))
        machine.cpu.mem_write(source,np.full(count,0xfe000000,dtype='<u4').tobytes())
        machine.cpu.mem_write(shadow,bytes(count))
        machine.cpu.mem_write(under,backdrop[y:y+16].tobytes())
        machine.run('CoreGraphics','_CGSARGB8888OverShadowOverXRGB8888',source,width*4,shadow,width,
                    under,width*4,destination,width*4,width,16,DITHER,0,y)
        rgb=np.frombuffer(machine.cpu.mem_read(destination,count*4),dtype='<u4').reshape(16,width)
        if np.any((rgb&0xffffff)!=((rgb&255)*0x010101)):raise RuntimeError('Synthetic compositor channels disagree')
        output[y:y+16]=(rgb&255).astype(np.uint8)
    observations=output.reshape(16,16,16,16).transpose(0,2,1,3).reshape(256,16,16).copy()
    if observations.max()>1 or np.any(np.diff(observations.astype(int),axis=0)<0):
        raise RuntimeError('Original compositor did not produce a monotonic byte threshold')
    reference=np.repeat(observations.sum(axis=0).astype(np.uint8)[:,:,None],3,axis=2)
    return {'reference':reference,'backdrop':np.zeros((16,16,3),np.uint8),'observations':observations}
