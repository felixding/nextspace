"""Reproduce fixed-position vector labels from a redistributable typeface."""

from pathlib import Path
import json
import math

import numpy as np

from .caption import font_outlines, write_caption_header


def source(font, glyphs, adjustments=()):
    points, contours = [], []
    for glyph in glyphs:
        (outline, flags, ends), = font_outlines(font, glyph['text'])
        x, y, width, height = glyph['ink_rect']
        lo, hi = outline.min(axis=0), outline.max(axis=0)
        normalized = (outline - lo) / (hi - lo)
        normalized[:, 1] = 1. - normalized[:, 1]
        for adjustment in adjustments:
            if adjustment['glyph'] != glyph['text']:
                continue
            axis, indices, coordinate = adjustment['axis'], adjustment['indices'], adjustment['value']
            if axis not in (0, 1) or not 0. <= coordinate <= 1. or any(
                    index < 0 or index >= len(outline) for index in indices):
                raise ValueError('Invalid independent glyph outline adjustment')
            normalized[indices, axis] = coordinate
        position = normalized * (width, height) + (x, y)
        points.append(position.tolist())
        contours.append({'on': flags.tolist(), 'ends': ends})
    return {'points': points, 'contours': contours, 'gamma': 1.0}


def write_labels(root, settings, output):
    path = Path(output)
    outline = settings.get('outline_seed')
    if outline:
        model = json.loads((root / outline).read_text())
        if len(model['points']) != len(settings['glyphs']) or len(model['contours']) != len(settings['glyphs']):
            raise ValueError('Fixed vector labels do not match their licensed glyph declarations')
    else:
        model = source(root / settings['font'], settings['glyphs'], settings.get('outline_adjustments', ()))
    write_caption_header(path, model, exact=bool(outline))
    result = path.read_text().splitlines()
    result[0] = '/* Fixed labels generated from the independently licensed Go typeface. */'
    path.write_text('\n'.join(result) + '\n')


def verify_labels(root, settings, output):
    """Regenerate the declared vector source and verify the production bytes."""
    actual = root / settings['generated']
    rebuilt = Path(output) / actual.name
    write_labels(root, settings, rebuilt)
    if actual.read_bytes() != rebuilt.read_bytes():
        raise ValueError(f'Fixed vector label source is stale: {actual}')


def write_optical_parameters(root, settings, output):
    """Export declarative continuous optical profiles as native coefficients.

    The source contains the measured geometry, radial stops, lighting and
    layer parameters, never a sampled image or a per-pixel color allocation.
    """
    definitions=json.loads((root/settings['source']).read_text())
    lines=['/* Generated from independently fitted continuous optical profiles. */']
    def initializer(value):
        if isinstance(value,list):return '{'+', '.join(initializer(v) for v in value)+'}'
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
            raise ValueError('Invalid continuous optical coefficient')
        return format(value,'.17g')
    for name,values in definitions.items():
        if not name.isidentifier() or not isinstance(values,list):raise ValueError('Invalid optical parameter name')
        array=np.asarray(values,dtype=float)
        if array.ndim not in (1,2) or not np.isfinite(array).all() or not array.size:
            raise ValueError('Optical parameters must describe a finite profile')
        extent=''.join(f'[{n}]' for n in array.shape)
        if array.ndim==1:lines.append(f'static const double {name}{extent}={initializer(values)};')
        else:
            lines.append(f'static const double {name}{extent}={{')
            lines.extend('    '+initializer(row)+',' for row in values)
            lines.append('};')
    Path(output).write_text('\n'.join(lines)+'\n')


def fit_model(case, root, arrays, output, seeds, resolve_source):
    from .native_raster_model import fit_model as fit_native
    verify_labels(root,case['vector_labels'],output)
    optical=case.get('optical_parameters')
    if optical:
        generated=root/optical['generated'];rebuilt=Path(output)/generated.name
        write_optical_parameters(root,optical,rebuilt)
        if generated.read_bytes()!=rebuilt.read_bytes():raise ValueError(f'Stale optical coefficients: {generated}')
    return fit_native(case,root,arrays,output,seeds,resolve_source)
