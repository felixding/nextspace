"""Common installed pixel gate for a composed translucent native surface."""
import ctypes as C
from fractions import Fraction
from hashlib import sha256
import json
import sys
import tarfile
import numpy as np
from . import installed
from .common import UINT8,compile_library,compare_pixels,write_png
from .menu_source import original_menu_layer,compare_logical_surface
from .compositor_pixels import composite,shadow_mask,shadow_profile

TITLES=('None','5','10','15','20','30','50')


class MenuRow(C.Structure):
    _fields_=[('caption',C.c_void_p),('selected',C.c_bool),('checked',C.c_bool),
              ('enabled',C.c_bool),('separator',C.c_bool)]


def renderer(library,width,selected,highlighted,p,q):
    get=library.NXTTigerMenuCaption
    get.argtypes=(C.c_char_p,);get.restype=C.c_void_p
    rows=(MenuRow*len(TITLES))(*(MenuRow(get(title.encode()),index==highlighted,index==selected,True,False)
                                 for index,title in enumerate(TITLES)))
    draw=library.NXTTigerRasterMenuPaper
    draw.argtypes=(C.c_int,C.POINTER(MenuRow),C.c_size_t,C.c_int,C.c_int,UINT8)
    draw.restype=C.c_bool
    w=(int(width+32)*p+q-1)//q;h=(int(141+32)*p+q-1)//q
    surface=np.empty((h,w,4),np.uint8)
    if not draw(width,rows,len(rows),p,q,surface.ctypes.data_as(UINT8)):
        raise RuntimeError('Packaged menu renderer rejected allocation')
    return surface


class ShadowProfile(C.Structure):
    _fields_=[(name,C.c_int) for name in ('radius','offset','rim','opacity','threshold')]


def native_shadow(library,surface,scale):
    alpha=np.ascontiguousarray(surface[:,:,3]);h,w=alpha.shape;out=np.empty_like(alpha)
    draw=library.NXTTigerShadowMask
    draw.argtypes=(UINT8,C.c_int,C.c_int,ShadowProfile,UINT8);draw.restype=C.c_bool
    if not draw(alpha.ctypes.data_as(UINT8),w,h,ShadowProfile(*shadow_profile(scale)),out.ctypes.data_as(UINT8)):
        raise RuntimeError('Native alpha shadow rejected allocation')
    return out


def original_measurement(root,library,directory,ranks):
    # Cursor-free original keyboard-open frame and the immediately retained
    # focused, pressed closed control after Escape on the same original panel.
    private=root/'.build/tiger/reference'
    source=private/'.aqua-tab-input/popup-choice-intel-reference/frames'
    pins=json.loads((root/'docs/tiger/reference-inputs.json').read_text())['inputs']
    sys.path.insert(0,str(private/'.aqua-tab-input/gtk4/pane-allocation/.build/pillow'))
    from PIL import Image
    def capture(name):
        path=source/(name+'.png')
        expected=pins[path.relative_to(private).as_posix()]['sha256']
        if sha256(path.read_bytes()).hexdigest()!=expected:raise RuntimeError('Original menu framebuffer changed')
        return np.asarray(Image.open(path).convert('RGB').crop((417,339,543,512))).copy()
    observed=capture('space-open-20');background=capture('space-escape-focus-20')
    paper=renderer(library,94,4,4,1,1)
    shadow=native_shadow(library,paper,Fraction(1))
    rendered=composite(paper,shadow,background,ranks,(417,339))
    write_png(directory/'original-open-menu.png',observed)
    write_png(directory/'reference-background.png',background)
    write_png(directory/'reproduced-original-menu.png',rendered)
    result=compare_pixels(rendered,observed,directory/'original-open-menu-diff.png')
    return result


def verify_installed(root,recipe,output,wait_seconds=0):
    receipt=output.parent/'fitted/fit-receipt.json'
    exports=json.loads(receipt.read_text())['export_sha256']
    ranks=json.loads((receipt.parent/'compositor/compositor-fit.json').read_text())['ranks']
    for name,digest in exports.items():
        if sha256((root/'Libraries/NativeUI/Tiger/Fitted'/name).read_bytes()).hexdigest()!=digest:
            raise RuntimeError('Current source does not contain the fitted export '+name)
    def compare(directory,result):
        archive=root/'.build/native-ui/nextspace-browser-controls-update.tar.gz'
        with tarfile.open(archive,'r:gz') as package:
            member=next(m for m in package.getmembers() if m.name.endswith('/.build/native-ui/runtime-update/nextspace-compositor'))
            expected_compositor=sha256(package.extractfile(member).read()).hexdigest()
        if result.get('runtime',{}).get('compositor_binary_sha256')!=expected_compositor:
            raise RuntimeError('Installed compositor differs from the published package')
        source=directory/'renderer-source/Fitted'
        for name,digest in exports.items():
            if sha256((source/name).read_bytes()).hexdigest()!=digest:raise RuntimeError('Packaged menu model differs from '+name)
        library=compile_library(directory,'menu-installed.dylib',[source/name for name in
            ('MenuSurface.c','PeriodicLayer.c','CoverageTransfer.c','TranslucentSurface.c','ProceduralCaption.c','hidpi/LayerRaster.c','hidpi/SmoothConservation.c')],(source,))
        for tag in recipe['qualification']['scale_cases']:
            for state in ('selected','hover'):
                stem=state+'-'+tag
                path=directory/(stem+'-rect.json')
                if not path.is_file():continue
                meta=json.loads(path.read_text());w,h=meta['pixel_size']
                actual=np.frombuffer((directory/(stem+'-crop.rgb')).read_bytes(),np.uint8).reshape(h,w,3)
                background=np.frombuffer((directory/(stem+'-backdrop.rgb')).read_bytes(),np.uint8).reshape(h,w,3)
                ratio=Fraction(meta['scale'],120)
                rgba=renderer(library,meta['panel_width'],meta['selected'],meta['highlighted'],ratio.numerator,ratio.denominator)
                shadow=native_shadow(library,rgba,ratio)
                expected=composite(rgba,shadow,background,ranks,meta['crop_origin'])
                write_png(directory/(stem+'-shadow.png'),np.repeat(shadow[:,:,None],3,axis=2))
                write_png(directory/(stem+'-surface.png'),rgba)
                result['checks'].append(installed.native_layer_record(directory,stem,'installed_'+state+'_pixels',tag,actual,expected,meta))
        reference_path=output.parent/'reference.npz'
        if sha256(reference_path.read_bytes()).hexdigest()!=json.loads(receipt.read_text())['cases'][0]['fixture_sha256']:
            raise RuntimeError('Prepared source-layer reference differs from the fitting receipt')
        with np.load(reference_path,allow_pickle=False) as prepared:
            for state,selected,highlighted in (('selected',2,2),('hover',2,3)):
                reference=original_menu_layer(prepared,selected,highlighted)
                anchor=renderer(library,94,selected,highlighted,1,1)
                write_png(directory/('original-source-'+state+'.png'),reference)
                for tag in recipe['qualification']['scale_cases']:
                    ratio=Fraction(int(tag.split('-')[0]),100)
                    native=renderer(library,94,selected,highlighted,ratio.numerator,ratio.denominator)
                    repeat=renderer(library,94,selected,highlighted,ratio.numerator,ratio.denominator)
                    record=compare_logical_surface(native,repeat,anchor,reference,float(ratio))
                    equivalent=renderer(library,94,selected,highlighted,4*ratio.numerator,4*ratio.denominator)
                    record['equivalent_scale_byte_identical']=bool(np.array_equal(native,equivalent))
                    passed=not record['differing_pixels'] and record['repeat_byte_identical'] and record['equivalent_scale_byte_identical']
                    result['checks'].append(dict(toolkit='GNUstep',operation='original_source_'+state,scale_case=tag,
                        status='passed' if passed else 'failed',**record))
                    # At 1x the independently recorded original alpha defines the
                    # shadow. At higher densities the same measured optical kernel
                    # acts on the qualified physical paper samples.
                    shadow_reference=shadow_mask((reference if ratio==1 else native)[:,:,3],shadow_profile(ratio))
                    measured=native_shadow(library,native,ratio)
                    repeated=native_shadow(library,repeat,ratio)
                    delta=np.abs(measured.astype(int)-shadow_reference.astype(int))
                    record={'differing_pixels':int(np.count_nonzero(delta)),
                            'maximum_channel_error':int(delta.max()),
                            'repeat_byte_identical':bool(np.array_equal(measured,repeated))}
                    passed=not record['differing_pixels'] and record['repeat_byte_identical']
                    result['checks'].append(dict(toolkit='GNUstep',operation='original_shadow_'+state,scale_case=tag,
                        status='passed' if passed else 'failed',**record))
        original=original_measurement(root,library,directory,ranks)
        result['original_screenshot_comparison']=original
        result['checks'].append(dict(toolkit='GNUstep',operation='original_menu_pixels',scale_case=None,density=100,
            status='passed' if not original['differing_pixels'] else 'failed',**original,
            capture='original-open-menu.png',diff='original-open-menu-diff.png'))
        result['generated_model_sha256']=exports
        result['fitting_receipt_sha256']=sha256(receipt.read_bytes()).hexdigest()
    return installed.verify_installed(root,recipe,output,wait_seconds,toolkits=['GNUstep'],
        operations=[o['name'] for o in recipe['qualification']['operations']],guest_adapter='guest_open_menu.py',compare=compare)
