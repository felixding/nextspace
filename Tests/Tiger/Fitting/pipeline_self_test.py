"""Exercise the common pipeline contract with independent non-button shapes."""
import ctypes
from fractions import Fraction
import math
import json
import numpy as np

from . import pipeline
from .common import UINT8, compile_library, digest


def prepare_reference(case, task=None):
    # Synthetic contract test only. Model-specific shape and RGB backdrop
    # deliberately contain neither a caption nor rounded-button geometry.
    height,width=case["size"]
    y,x=np.indices((height,width))
    backdrop=np.stack((100+x,140+y,200-x),axis=2).astype(np.uint8)
    reference=backdrop.copy()
    inside=(x>=2)&(x<width-2)&(y>=2)&(y<height-2)
    if case["shape"]==1:inside&=((x==width//2)|(y==height//2))
    reference[inside]=(40,80,120)
    return {"reference":reference,"backdrop":backdrop}


def fit_model(case,root,arrays,output,seeds,resolve_source):
    source=output/"model.c"
    source.write_text("""#include <stdint.h>
void render(int width,int height,int p,int q,int pw,int ph,int shape,const uint8_t *bg,uint8_t *out) {
  for(int y=0;y<ph;y++)for(int x=0;x<pw;x++) {
    int lx=x*q/p,ly=y*q/p;
    if(lx>=width)lx=width-1;
    if(ly>=height)ly=height-1;
    int inside=lx>=2&&lx<width-2&&ly>=2&&ly<height-2;
    if(shape)inside=inside&&(lx==width/2||ly==height/2);
    for(int c=0;c<3;c++)out[3*(y*pw+x)+c]=inside?(40+40*c):bg[3*(ly*width+lx)+c];
  }
}
""")
    library=compile_library(output,"model.dylib",[source])
    fn=library.render
    fn.argtypes=(ctypes.c_int,)*7+(UINT8,UINT8)
    fn.restype=None
    def render_ratio(background,p,q):
        h,w=background.shape[:2]
        ph,pw=(h*p+q-1)//q,(w*p+q-1)//q
        result=np.empty((ph,pw,3),np.uint8)
        fn(w,h,p,q,pw,ph,case["shape"],
           background.ctypes.data_as(UINT8),result.ctypes.data_as(UINT8))
        if case.get("bad_ratio") and math.gcd(p,q)>1:
            result[0,0,0]^=1
        return result
    def render(background,scale):
        ratio=Fraction(scale)
        return render_ratio(background,ratio.numerator,ratio.denominator)
    return {"render":render,"render_ratio":render_ratio,"valid":True,"parameter_files":[source],"diagnostics":{}}


def export_model(recipe,output,results):
    export=output/'synthetic-export.json'
    export.write_text(json.dumps([result['name'] for result in results]))
    return [export]


def conservation_self_test(root,output):
    """Preserve deterministic results through repeated-column and channel optimizations."""
    source=root/"Libraries/NativeUI/Tiger/Fitted/hidpi"
    library=compile_library(output,"conservation.dylib",
                            [source/"SmoothConservation.c",source/"LayerRaster.c"],(source,))
    solve=library.smooth_conserve_integrals
    solve.argtypes=(UINT8,ctypes.c_int,ctypes.c_int,ctypes.c_int,UINT8)
    solve.restype=ctypes.c_bool
    width,height=180,4
    expected={
        2:"814ef342e96db1b50f26bff05c5044ec7420e9bd9bf196f15f919ebbf3eeae5f",
        3:"f5feb194efe49c0a1d848c059596f35336c49dea8cdfe4241541a819581f20d1",
        5:"6f7c973fe4fff86ac9021f8e0598b7aea99f49327f3d998a514ca387ed724061",
        7:"de8d272922b1746c81ef2200a2a5b70943d2cc29d08b1080e8361a691fbb3d0e",
    }
    for factor,checksum in expected.items():
        y,x=np.indices((height,width))
        anchor=((49*x+31*y+17)%256).astype(np.uint8)
        anchor[:,20:160]=anchor[:,20:21]
        py,px=np.indices((height*factor,width*factor))
        surface=((11*px+37*py+19)%256).astype(np.uint8)
        surface[:,20*factor:160*factor]=np.tile(surface[:,20*factor:21*factor].copy(),(1,140))
        if not solve(surface.ctypes.data_as(UINT8),width,height,factor,anchor.ctypes.data_as(UINT8)):
            raise RuntimeError("Repeated-column conservation failed")
        if digest(surface)!=checksum:
            raise RuntimeError("Repeated-column conservation changed physical samples")
    width,height=180,9
    callback=ctypes.CFUNCTYPE(ctypes.c_bool,ctypes.c_void_p,ctypes.c_int,UINT8)
    @callback
    def material(context,factor,out):
        region=np.ctypeslib.as_array(out,shape=(width*height*factor*factor*3,)).reshape(height*factor,width*factor,3)
        y,x=np.indices(region.shape[:2])
        x=np.where((x>=20*factor)&(x<160*factor),20*factor+x%factor,x)
        for c in range(3):region[:,:,c]=(11*x+37*y+19+23*c)%256
        return True
    raster=library.NXTTigerRasterLayer
    raster.argtypes=(ctypes.c_int,)*5+(callback,ctypes.c_void_p,UINT8)
    raster.restype=ctypes.c_bool
    expected={
        (5,4):"ae389194a54fd26fcf44a4c113a19d72e1c5ec3356c7f109b4e383f983a3c530",
        (7,4):"f86cc49adbcf098617caa8a73702a5e83820910384d544706d84d156cd79f50e",
        (2,1):"e52bed2d5607fda0b2f543b77cb57e4e806371e74d04332f2283d8d78aa51e05",
    }
    for (p,q),checksum in expected.items():
        pixels=np.empty(((height*p+q-1)//q,(width*p+q-1)//q,3),np.uint8)
        for _ in range(2):
            if not raster(width,height,3,p,q,material,None,pixels.ctypes.data_as(UINT8)) or digest(pixels)!=checksum:
                raise RuntimeError("Parallel channel conservation changed physical samples")


def self_test(root,output):
    output.mkdir(parents=True,exist_ok=True)
    conservation_self_test(root,output)
    # Color animation uses the same logical grid as grayscale animation.
    color_backdrop=np.zeros((3,5,3),np.uint8)
    def phase_reference(background,phase,steps):
        return np.broadcast_to(np.array([32+phase,72+phase,160-phase],np.uint8),background.shape).copy()
    def phase_render(background,p,q,phase,steps):
        shape=((background.shape[0]*p+q-1)//q,(background.shape[1]*p+q-1)//q,3)
        return np.broadcast_to(np.array([32+phase,72+phase,160-phase],np.uint8),shape).copy()
    animation=pipeline.evaluate_animation(phase_render,phase_reference,color_backdrop,2)
    assert all(r['differing_pixels']==0 and r['repeat_byte_identical'] and r['equivalent_scale_byte_identical'] for r in animation)
    cases=[];arrays={}
    for name,shape,size in (("rectangle",0,[8,12]),("cross",1,[12,8])):
        case={"id":name,"name":name,"model":"synthetic-shape","model_adapter":"Fitting.pipeline_self_test",
              "reference_adapter":"Fitting.pipeline_self_test","input_sha256":{},"shape":shape,"size":size}
        data=prepare_reference(case)
        case["reference"]={"sha256":digest(data["reference"]),"backdrop_sha256":digest(data["backdrop"])}
        cases.append(case);arrays.update({name+"::"+k:v for k,v in data.items()})
    cases[0]['export_adapter']='Fitting.pipeline_self_test'
    fixture=output/"reference.npz"
    np.savez_compressed(fixture,**arrays)
    recipe={"name":"model-contract-test","cases":cases}
    result=pipeline.fit_control(recipe,root,fixture,output/"fit")
    if result["status"]!="passed" or len(result["cases"])!=2:
        raise RuntimeError("Model-independent control pipeline failed")
    if json.loads((output/'fit/synthetic-export.json').read_text())!=['rectangle'] or len(result['export_sha256'])!=1:
        raise RuntimeError('The common pipeline routed cases to the wrong exporter')
    for entry in result["cases"]:
        if not all(r["differing_pixels"]==0 and r["repeat_byte_identical"] for r in entry["scales"]+entry["generated_backdrop"]):
            raise RuntimeError("Common native verification failed")
    open_result=pipeline.qualify_control(recipe,root,fixture,output/"qualification",installed=True)
    if open_result["status"]!="open" or open_result["installed"]["status"]!="open":
        raise RuntimeError("Visual fitting bypassed the installed control contract")
    # A bad accepted digest must fail for the same non-button model.
    cases[0]["expected_native_sha256"]={str(int(v["scale"]*100)):"0"*64 for v in result["cases"][0]["scales"]}
    negative=pipeline.fit_control(recipe,root,fixture,output/"negative")
    if negative["status"]!="failed":raise RuntimeError("The pipeline accepted incorrect native hashes")
    del cases[0]["expected_native_sha256"]
    cases[0]["bad_ratio"]=True
    negative=pipeline.fit_control(recipe,root,fixture,output/"negative-ratio")
    if negative["status"]!="failed":raise RuntimeError("The pipeline accepted differing equivalent scale fractions")
    print("AppKit model contract self-test passed: two arbitrary non-button geometry cases, open installed gate, native-hash and equivalent-scale rejection.")
