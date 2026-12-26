"""Registered original framebuffer crops and coverage observations."""
import gzip
from io import BytesIO
import sys

import numpy as np


def crop(task, capture):
    task.verify_pin(capture['path'])
    sys.path.insert(0, str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'))
    from PIL import Image
    path=task.REFERENCE/capture['path']
    source=BytesIO(gzip.decompress(path.read_bytes())) if path.suffix=='.gz' else path
    x,y,w,h=capture['crop']
    with Image.open(source) as image:
        if x<0 or y<0 or x+w>image.width or y+h>image.height:
            raise ValueError('Original framebuffer crop exceeds the capture')
        return np.array(image.convert('RGB').crop((x,y,x+w,y+h)),np.uint8)


def prepare_reference(case, task):
    settings=case['reference'];width,height=case['cell_size']
    backdrop=np.empty((height,width,3),np.uint8);backdrop[:]=settings['background']
    if 'mask_observations' not in settings:
        actual=crop(task,settings)
        if actual.shape!=backdrop.shape:
            raise ValueError('Original framebuffer and registered allocation differ')
        return {'reference':actual,'backdrop':backdrop}

    # Find a single linear coverage value that reproduces each independent
    # foreground and backing observation under the original blend rule.
    possible=np.ones((height,width,256),bool)
    alpha=np.arange(256,dtype=np.int32)[None,:,None]
    for observation in settings['mask_observations']:
        actual=crop(task,observation)
        if actual.shape!=backdrop.shape:
            raise ValueError('Coverage observation allocation differs')
        ink=np.asarray(observation['ink'],np.int32)
        paper=np.asarray(observation['background'],np.int32)
        expected=(ink*alpha+paper*(255-alpha))//255
        possible &= np.all(actual[:,:,None,:]==expected,axis=3)
    if not possible.any(axis=2).all():
        raise ValueError('Original observations do not define a common coverage')
    # Quantized colors can admit several values. Use the center of the
    # feasible interval and require it to reproduce every observation.
    low=np.argmax(possible,axis=2)
    high=255-np.argmax(possible[:,:,::-1],axis=2)
    mask=((low+high)//2).astype(np.uint8)
    if not np.take_along_axis(possible,mask[:,:,None],axis=2).all():
        raise ValueError('Noncontiguous coverage observation interval')
    optical=np.zeros((height,width,4),np.uint8);optical[:,:,3]=mask
    target=(backdrop.astype(np.uint16)*(255-mask[:,:,None].astype(np.uint16))//255).astype(np.uint8)
    return {'reference':target,'backdrop':backdrop,settings['mask_profile']:optical}
