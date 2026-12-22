"""Original horizontal AppKit slider screenshot and source-ordered primitives."""
import sys

import numpy as np

def prepare_reference(case,task):
    settings=case['reference']
    for name in ('src/tiger/slider.rgba','src/tiger/slider-inactive.rgba','src/tiger/slider-focus-raw.a8'):
        task.verify_pin(name)
    atlas=np.frombuffer((task.REFERENCE/'src/tiger/slider.rgba').read_bytes(),np.uint8)
    thumbs=atlas[:5292].reshape(3,21,21,4)
    caps=atlas[5292:5740].reshape(2,7,8,4)
    tiles=atlas[5740:6188].reshape(2,7,8,4)
    inactive=np.frombuffer((task.REFERENCE/'src/tiger/slider-inactive.rgba').read_bytes(),np.uint8).reshape(2,21,21,4)
    phase=settings['phase'];rail_index=int(phase=='disabled')
    rail=np.concatenate((caps[rail_index,:,:4],tiles[rail_index],caps[rail_index,:,4:]),axis=1)
    thumb=inactive[0] if phase=='inactive' else thumbs[{'idle':0,'held':1,'disabled':2}[phase]]
    path=settings['path'];task.verify_pin(path)
    sys.path.insert(0,str(task.EVIDENCE/'gtk4/pane-allocation/.build/pillow'))
    from PIL import Image
    pixels=np.array(Image.open(task.REFERENCE/path).convert('RGB'))
    reference=pixels[131:158,241:401,:]
    backdrop=pixels[131:158,405+(241+np.arange(160)-405)%11,:]
    if settings.get('source_replay'):
        def over(dest,source):
            return source[:,:,:3].astype(int)+dest.astype(int)*(255-source[:,:,3:].astype(int))//255
        reference=backdrop.copy()
        track=np.concatenate((rail[:,:4],np.tile(rail[:,4:12],(1,18,1))[:,:142],rail[:,12:]),axis=1)
        reference[10:17,5:155]=over(reference[10:17,5:155],track)
        x,y=case['layers'][1]['origin']
        reference[y:y+21,x:x+21]=over(reference[y:y+21,x:x+21],thumb)
    rail_name,thumb_name=(layer['profile'] for layer in case['layers'])
    arrays={'reference':reference,'backdrop':backdrop,rail_name:rail,thumb_name:thumb}
    if 'halo_inset' in case['layers'][1]:
        mask=np.frombuffer((task.REFERENCE/'src/tiger/slider-focus-raw.a8').read_bytes(),np.uint8).reshape(27,27)
        arrays[thumb_name+'_halo_mask']=mask
        arrays[thumb_name+'_halo_rgba']=((mask[...,None].astype(int)*np.array([100,139,173,204])+254)//255).astype(np.uint8)
    return {name:np.ascontiguousarray(value) for name,value in arrays.items()}
