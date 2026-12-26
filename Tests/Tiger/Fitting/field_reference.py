"""Regular square field primitive from the original AppKit geometry replay."""
import sys
import numpy as np

_original=None


def prepare_reference(case,task):
    global _original
    settings=case['reference']
    provider=task.EVIDENCE/'tiger-square-field-provider'
    task.verify_pin('.aqua-tab-input/tiger-square-field-provider/source_replay.py')
    sys.path.insert(0,str(provider))
    from source_replay import Original,Image
    if _original is None:_original=Original()
    state=settings['state'];profile=case['layers'][0]['profile']
    primitive=np.array(_original.artwork(13,**state),np.uint8)
    caps=np.concatenate((primitive[:,:6],primitive[:,-5:]),axis=1)
    path=settings['path'];task.verify_pin(path)
    image=np.array(Image.open(task.REFERENCE/path).convert('RGB'),np.uint8)
    x,y,w,h=settings['crop'];reference=image[y:y+h,x:x+w].copy()
    bx,by=settings['backdrop_origin'];backdrop=image[by:by+h,bx:bx+w].copy()
    # The source fixture has an unoccupied region of the same opaque backing.
    layers={'reference':np.ascontiguousarray(reference),'backdrop':np.ascontiguousarray(backdrop),
            profile:np.ascontiguousarray(caps)}
    if len(case['layers'])>1:
        caret=np.zeros((17,1,4),dtype=np.uint8);caret[:,:,3]=255;layers['caret']=caret
    return layers
