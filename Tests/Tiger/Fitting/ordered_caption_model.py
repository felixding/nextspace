"""Fit independent captions whose original drawing quantizes each glyph separately."""
import ctypes
from fractions import Fraction

import numpy as np

from . import vector_caption
from .caption_model import export_caption, export_model
from .common import UINT8, compile_library, metrics, write_json


def fit_model(case,root,arrays,output,seeds,resolve_source):
    glyphs=arrays['glyph_ink'];backdrop=arrays['backdrop']
    production=resolve_source('Libraries/NativeUI/Tiger/Fitted')
    basis_header=output/'color_caption.h'
    basis_header.write_text('static const double caption_gamma=1;\nstatic const Segment segments[]={{{0,0},{0,0},{0,0},true}};\nstatic const size_t glyph_ends[]={1};\n')
    basis=compile_library(output,'ordered-caption-basis.dylib',
        [resolve_source('Tests/Tiger/Fitting/ColorCaption.c')],(output,production))
    font=resolve_source(case['font']['path']);title=case['caption'];settings=case.get('caption_fit',{})
    seed=seeds.get('caption')
    fitted=seed if seed is not None else vector_caption.fit_caption(font,title,glyphs,settings)
    points=[];contours=[];checks=[]
    for index,(character,ink) in enumerate(zip(title,glyphs)):
        single={'points':[fitted['points'][index]],'contours':[fitted['contours'][index]],'gamma':fitted['gamma']}
        refined=vector_caption.refine_quantized_caption(basis,single,ink)
        crossings=vector_caption.outline_crossings(refined['points'][0],refined['contours'][0])
        if crossings or refined['quantized_refinement']['final'][1]:
            options={}
            if 'preferred_contour_spacing' in settings:options['preferred_contour_spacing']=[settings['preferred_contour_spacing'][index]]
            independent=vector_caption.fit_caption(font,character,glyphs[index:index+1],options,single)
            refined=vector_caption.refine_quantized_caption(basis,independent,ink)
            refined=vector_caption.normalize_caption(refined)
            refined=vector_caption.refine_quantized_caption(basis,refined,ink)
            crossings=vector_caption.outline_crossings(refined['points'][0],refined['contours'][0])
        checks.append({'glyph':character,'native_differences':refined['quantized_refinement']['final'][1],
                       'outline_crossings':crossings})
        if crossings or checks[-1]['native_differences']:
            raise RuntimeError(f'Ordered caption glyph {character!r} has an unresolved native residual')
        points.append(refined['points'][0]);contours.append(refined['contours'][0]);
    fitted={'points':points,'contours':contours,'gamma':fitted['gamma']}
    header=export_caption(case,output,fitted)
    (output/'caption_layers.h').write_bytes(header.read_bytes())
    write_json(output/'caption-fit.json',fitted)
    library=compile_library(output,'ordered-caption.dylib',
        [production/name for name in ('ProceduralCaption.c','CaptionLayer.c','OrderedCaption.c',
            'hidpi/LayerRaster.c','hidpi/SmoothConservation.c')],(output,production))
    get=library.NXTTigerCaptionForTitle;get.argtypes=(ctypes.c_char_p,);get.restype=ctypes.c_void_p
    model=get(case['title'].encode())
    draw=library.NXTTigerRasterOrderedCaption
    draw.argtypes=(ctypes.c_void_p,ctypes.c_int,ctypes.c_int,UINT8,UINT8);draw.restype=ctypes.c_bool
    def render_ratio(background,p,q):
        h,w=((d*p+q-1)//q for d in background.shape)
        pixels=np.empty((h,w,3),np.uint8)
        if not model or not draw(model,p,q,background.ctypes.data_as(UINT8),pixels.ctypes.data_as(UINT8)):
            raise RuntimeError('Ordered caption raster failed')
        return pixels
    def render(background,scale):
        ratio=Fraction(scale);return render_ratio(background,ratio.numerator,ratio.denominator)
    comparison=metrics(render(backdrop,1.),arrays['reference'])
    return {'render':render,'render_ratio':render_ratio,'parameter_files':[header,output/'caption-fit.json'],
            'valid':not comparison['differing'],'diagnostics':{'caption_diff':comparison,'glyphs':checks}}
