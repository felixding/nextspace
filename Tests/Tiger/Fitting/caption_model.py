"""Fit any independent vector caption and export a native model descriptor."""
import ctypes
from fractions import Fraction
import json
import re

import numpy as np

from . import caption, vector_caption
from .common import UINT8, compile_library, metrics, rgb, write_json


def export_caption(case, output, seed):
    outline=output/'outline.h'
    caption.write_caption_header(outline,seed,exact=True)
    data=outline.read_text().replace('static const Segment','static const NXTTigerCaptionSegment')
    width,height=case['cell_size']
    name=json.dumps(case['title'])
    header=output/'caption_fit.h'
    header.write_text(data+f'\nstatic const NXTTigerCaptionModel caption_models[] = {{{{{name},{width},{height},segments,sizeof(segments)/sizeof(*segments),glyph_ends,sizeof(glyph_ends)/sizeof(*glyph_ends),{seed["gamma"]:.17g}}}}};\n')
    return header


def fit_model(case, root, arrays, output, seeds, resolve_source):
    ink=arrays['ink'];glyphs=arrays['glyph_ink'];backdrop=arrays['backdrop']
    production=resolve_source('Libraries/NativeUI/Tiger/Fitted')
    # The generic C evaluator and final native library consume the same vector definition.
    basis_header=output/'color_caption.h'
    basis_header.write_text('static const double caption_gamma=1;\nstatic const Segment segments[]={{{0,0},{0,0},{0,0},true}};\nstatic const size_t glyph_ends[]={1};\n')
    basis=compile_library(output,'caption-basis.dylib',[resolve_source('Tests/Tiger/Fitting/ColorCaption.c')],(output,production))
    fitted=vector_caption.fit_caption(resolve_source(case['font']['path']),case['caption'],glyphs,case.get('caption_fit',{}),seeds.get('caption'))
    fitted=vector_caption.refine_quantized_caption(basis,fitted,ink)
    fitted=vector_caption.normalize_caption(fitted)
    header=export_caption(case,output,fitted)
    (output/'caption_layers.h').write_bytes(header.read_bytes())
    write_json(output/'caption-fit.json',fitted)
    library=compile_library(output,'caption-fitted.dylib',[production/'ProceduralCaption.c',production/'CaptionLayer.c',production/'hidpi/LayerRaster.c',production/'hidpi/SmoothConservation.c'],(output,production))
    get=library.NXTTigerCaptionForTitle;get.argtypes=(ctypes.c_char_p,);get.restype=ctypes.c_void_p
    model=get(case['title'].encode())
    draw=library.NXTTigerRasterCaption;draw.argtypes=(ctypes.c_void_p,ctypes.c_int,ctypes.c_int,UINT8,UINT8);draw.restype=ctypes.c_bool
    def render_ratio(background,p,q):
        h,w=((d*p+q-1)//q for d in background.shape)
        pixels=np.empty((h,w),np.uint8)
        if not model or not draw(model,p,q,background.ctypes.data_as(UINT8),pixels.ctypes.data_as(UINT8)):
            raise RuntimeError('Caption raster failed')
        return rgb(pixels)
    def render(background,scale):
        ratio=Fraction(scale)
        return render_ratio(background,ratio.numerator,ratio.denominator)
    actual=render(backdrop,1.)
    comparison=metrics(actual,arrays['reference'])
    crossings=sum(vector_caption.outline_crossings(points,topology) for points,topology in zip(fitted['points'],fitted['contours']))
    return {'render':render,'render_ratio':render_ratio,'parameter_files':[header,output/'caption-fit.json'],
            'valid':not comparison['differing'] and not crossings,
            'diagnostics':{'caption_diff':comparison,'outline_crossings':crossings}}


def export_model(recipe, output, results):
    # Multiple independently fitted captions share one native registration table.
    definitions=[];models=[]
    symbol=recipe.get("caption_export_symbol","caption")
    if not symbol.isidentifier():raise ValueError("Invalid caption export symbol")
    for index,result in enumerate(results):
        directory=output/result['id'] if 'id' in result else output
        data=(directory/'caption_fit.h').read_text()
        body,table=data.split('static const NXTTigerCaptionModel caption_models[] = {',1)
        name=f'{symbol}_{index}_'
        for token in ('caption_gamma','segments','glyph_ends'):
            body=re.sub(r'\b'+token+r'\b',name+token,body)
            table=re.sub(r'\b'+token+r'\b',name+token,table)
        definitions.append(body);models.append(table.strip().removesuffix('};'))
    header=output/(symbol+'_layers.h')
    header.write_text('\n'.join(definitions)+'\nstatic const NXTTigerCaptionModel '+symbol+'_models[] = {\n'+',\n'.join(models)+'\n};\n')
    return [header]
