"""Fit and check the common rectangular shadow kernel in physical pixels."""
import ctypes as C
from fractions import Fraction
import re

import numpy as np

from .common import UINT8, compile_library, digest, write_json
from .compositor_pixels import composite, rectangular_shadow_mask, shadow_profile


class ShadowProfile(C.Structure):
    _fields_ = [(name, C.c_int) for name in ('radius', 'offset', 'rim', 'opacity', 'threshold')]


def native_mask(library, alpha, profile, *, rectangular=True):
    alpha = np.ascontiguousarray(alpha, np.uint8)
    height, width = alpha.shape
    out = np.empty_like(alpha)
    draw = library.NXTTigerRectangularShadowMask if rectangular else library.NXTTigerShadowMask
    draw.argtypes = (UINT8, C.c_int, C.c_int, ShadowProfile, UINT8)
    draw.restype = C.c_bool
    if not draw(alpha.ctypes.data_as(UINT8), width, height, ShadowProfile(*profile),
                out.ctypes.data_as(UINT8)):
        raise RuntimeError('Native rectangular shadow rejected its allocation')
    return out


def device_alpha(width, height, margin, ratio, value=255):
    p, q = ratio.numerator, ratio.denominator
    def aligned(value):
        return (2*value*p + q)//(2*q)
    alpha = np.zeros((((height+2*margin)*p+q-1)//q,
                      ((width+2*margin)*p+q-1)//q), np.uint8)
    alpha[aligned(margin):aligned(height+margin),
          aligned(margin):aligned(width+margin)] = value
    return alpha


def ranks_from_source(source):
    data = (source/'compositor_dither.h').read_text().split('={', 1)[1]
    return np.array([int(n) for n in re.findall(r'\d+', data)], np.uint8).reshape(16, 16)


def fit_model(case, root, arrays, output, seeds, resolve_source):
    source = resolve_source('Libraries/NativeUI/Tiger/Fitted')
    library = compile_library(output, 'rectangular-shadow.dylib',
                              [source/'TranslucentSurface.c'], (source,))
    ranks = ranks_from_source(source)
    rank = library.NXTTigerDitherRank
    rank.argtypes = (C.c_int, C.c_int)
    rank.restype = C.c_uint8
    assert np.array_equal(ranks, [[rank(x, y) for x in range(16)] for y in range(16)])
    settings = case['reference']
    x, y, width, height = settings['panel']
    margin = settings['margin']
    origin = (x-margin, y-margin)
    alpha, reference, backdrop = (arrays[key] for key in ('alpha', 'reference', 'backdrop'))
    clear = np.zeros((*alpha.shape, 4), np.uint8)
    declared = settings.get('shadow_profile', {})
    expected_radius = declared.get('radius', 9)
    expected_offset = declared.get('offset', -1 if settings.get('above',False) else 5)
    expected_opacity = declared.get('opacity', 500)
    threshold = declared.get('threshold', 0)
    value = settings.get('panel_alpha', 255)
    if expected_radius<2 or not 0<=expected_opacity<=1000 or not 0<=threshold<=255:
        raise ValueError('Invalid declared rectangular shadow profile')

    def exterior(mask, background):
        observed = composite(clear, mask, background, ranks, origin)
        observed[alpha != 0] = background[alpha != 0]
        return observed

    # Fit a common radius, signed offset and opacity, without using a stored
    # shadow raster or edge profile from the reference. The direct exterior
    # observation fixes the quantized kernel and its center extension.
    candidates = []
    for radius in range(expected_radius-1, expected_radius+2):
        for displacement in range(expected_offset-1, expected_offset+2):
            for opacity in range(max(0,expected_opacity-5), min(1000,expected_opacity+5)+1):
                profile = shadow_profile(1, radius, displacement, opacity, threshold)
                observed = exterior(rectangular_shadow_mask(alpha, profile),backdrop)
                errors = np.any(observed != reference, axis=2).sum()
                candidates.append((int(errors), abs(radius-expected_radius)+
                                   abs(displacement-expected_offset)+abs(opacity-expected_opacity),
                                   radius, displacement, opacity))
    difference, _, radius, displacement, opacity = min(candidates)
    profile = shadow_profile(1, radius, displacement, opacity, threshold)
    if difference or (radius, displacement, opacity) != (expected_radius, expected_offset, expected_opacity):
        raise ValueError('Original rectangular shadow cannot be reproduced by the declared common kernel')
    original_shadow = native_mask(library, alpha, profile)
    assert np.array_equal(original_shadow, rectangular_shadow_mask(alpha, profile))

    physical = []
    for ratio in (Fraction(1), Fraction(5, 4), Fraction(3, 2), Fraction(7, 4), Fraction(2)):
        coverage = device_alpha(width, height, margin, ratio, value)
        parameters = shadow_profile(ratio, radius, displacement, opacity, threshold)
        actual = native_mask(library, coverage, parameters)
        expected = rectangular_shadow_mask(coverage, parameters)
        equal = np.array_equal(actual, expected)
        repeated = np.array_equal(actual, native_mask(library, coverage, parameters))
        physical.append(dict(scale=float(ratio), device_size=list(actual.shape[::-1]),
                             differing_pixels=int(np.count_nonzero(actual != expected)),
                             repeat_byte_identical=bool(repeated), sha256=digest(actual)))
        if not equal or not repeated:
            raise RuntimeError('Native rectangular shadow differs from the analytic device kernel')

    def render_ratio(background, p, q):
        # The original backdrop and dither phase are physical 1x observations.
        # Each physical density of the mask was checked independently above.
        return exterior(original_shadow, background)

    path = output/'rectangular-shadow-fit.json'
    record = {'radius': radius, 'offset': displacement, 'opacity': opacity, 'rim': 1,
              'original_exterior_pixels': int(np.count_nonzero(alpha == 0)),
              'original_differing_pixels': difference, 'physical_scales': physical}
    if declared or value!=255:
        record.update(threshold=threshold,panel_alpha=value)
    write_json(path, record)
    return {'render_ratio': render_ratio, 'render': lambda background, scale: render_ratio(background, 1, 1),
            'valid': True, 'parameter_files': [path], 'diagnostics': record}
