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


def self_test(root,output):
    output.mkdir(parents=True,exist_ok=True)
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
