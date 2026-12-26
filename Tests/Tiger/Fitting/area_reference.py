"""Replay a regular scroll-backed text area's native border and trough geometry."""
import importlib.util
import numpy as np

_replay=None


def prepare_reference(case,task):
    global _replay
    private='.aqua-tab-input/area-intel-reference/verify.py'
    task.verify_pin(private)
    if _replay is None:
        spec=importlib.util.spec_from_file_location('area_geometry_replay',task.REFERENCE/private)
        _replay=importlib.util.module_from_spec(spec);spec.loader.exec_module(_replay)
    settings=case['reference'];path=settings['path'];task.verify_pin(path)
    image=np.asarray(_replay.Image.open(task.REFERENCE/path).convert('RGB'),np.uint8)
    x,y,w,h=settings['crop'];reference=image[y:y+h,x:x+w].copy()
    geometry=np.asarray(_replay.source_box(w,h),np.uint8)
    def rgba(samples):
        pixels=np.asarray(samples,np.uint8).reshape(-1,3)
        return np.ascontiguousarray(np.column_stack((pixels,np.full(len(pixels),255,np.uint8))).reshape(-1,1,4))
    profiles={'paper':rgba(geometry[1,1]),'top':rgba(geometry[0,0]),'edge':rgba(geometry[1,0]),
              'track':rgba(reference[1,w-16:w-1])}
    if settings.get('caret'):profiles['caret']=rgba(reference[1,6])
    bx,by=settings['paper_sample'];backdrop=np.broadcast_to(image[by,bx],reference.shape).copy()
    return {'reference':reference,'backdrop':backdrop,**profiles}
