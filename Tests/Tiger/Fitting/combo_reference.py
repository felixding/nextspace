"""Original stock NSComboBox composition and independently reflowable surfaces."""
from functools import lru_cache
import runpy
import numpy as np

from .sprite_reference import compose, screenshot


@lru_cache(maxsize=1)
def original(task):
    for path in ('stock-combo-box/replay.py', 'pane-caption-proof/trace.py',
                 'pane-caption-proof/machine.py', 'tiger-square-field-provider/source_replay.py',
                 'text-field-trace/native.py'):
        task.verify_pin('.aqua-tab-input/'+path)
    task.verify_pin('preview/extract-artwork.py')
    return runpy.run_path(str(task.EVIDENCE/'stock-combo-box/replay.py'))['Surface']()


def horizontal_caps(image, cap):
    middle=image[:,cap:cap+1]
    if not np.array_equal(image[:,cap:-cap],np.repeat(middle,image.shape[1]-2*cap,axis=1)):
        raise ValueError('Original rectangular material does not have a uniform center')
    return np.ascontiguousarray(np.concatenate((image[:,:cap],middle,image[:,-cap:]),axis=1))


def rectangular_parts(image, horizontal_cap, vertical_cap):
    compact=horizontal_caps(image,horizontal_cap)
    middle=compact[vertical_cap:vertical_cap+1]
    if not np.array_equal(compact[vertical_cap:-vertical_cap],
                          np.repeat(middle,compact.shape[0]-2*vertical_cap,axis=0)):
        raise ValueError('Original rectangular material does not have a uniform vertical center')
    return dict(top=compact[:vertical_cap].copy(), middle=middle.copy(), bottom=compact[-vertical_cap:].copy())


def prepare_reference(case,task):
    settings=case['reference']; surface=original(task)
    args={key:settings[key] for key in ('size','tint','focus_tint','enabled','editable','held','bordered','active','focused','caret','background')}
    width,height=settings['width'],settings['height']
    expected,body,arrow,rect,arrow_origin,ring=surface.paint(width,height,**args)
    body_parts=rectangular_parts(np.array(body),2,2)
    key='normal' if settings['enabled'] and settings['editable'] else 'dim'
    materials={f'field_{key}_{name}':data for name,data in body_parts.items()}
    materials[settings['arrow_profile']]=np.array(arrow)
    if ring is not None:
        key='blue' if settings['focus_tint']==1 else 'graphite'
        parts=rectangular_parts(np.array(surface.ring_material(settings['focus_tint'])),5,5)
        materials.update({f'focus_{key}_{name}':data for name,data in parts.items()})
    if args['caret']:
        materials['caret']=np.array([[[0,0,0,255]]],dtype=np.uint8)
    reference=np.ascontiguousarray(np.array(expected)[:,:,:3])
    backdrop=np.empty_like(reference);backdrop[:]=settings['background']
    layers=case['layers'];x,y=arrow_origin
    editor_overlay=settings['size']==2 and not settings['bordered'] and settings['focused'] and settings['editable']
    end=next((i for i,layer in enumerate(layers) if layer['profile']=='caret'),len(layers)) if editor_overlay else len(layers)
    if x<3 or y<3 or x+arrow.width>width+3 or y+arrow.height>height+3:
        split=next((i for i,layer in enumerate(layers) if layer['profile'].startswith('focus_') or layer['profile']=='caret'),len(layers))
        face=compose(backdrop,layers[:split],materials);clipped=backdrop.copy()
        clipped[3:height+3,3:width+3]=face[3:height+3,3:width+3]
        composed=compose(clipped,layers[split:end],materials)
    else:composed=compose(backdrop,layers[:end],materials)
    if editor_overlay:
        x,y,w,h=map(int,surface.editor(rect))
        composed[y-1:y+h,x:x+w]=255
        composed=compose(composed,layers[end:],materials)
    if not np.array_equal(composed,reference):
        raise ValueError('Registered independent cap geometry differs from original AppKit and Quartz')
    if 'path' in settings:
        captured=screenshot(task,settings['path'],settings['crop'])
        if not np.array_equal(captured,reference):
            raise ValueError('Original framebuffer differs from the native NSComboBox replay')
        reference=captured
    return dict(reference=reference,backdrop=backdrop,**materials)
