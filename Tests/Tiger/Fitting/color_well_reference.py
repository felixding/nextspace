"""Compose the independently registered Intel NSColorWell optical operations.

Original theme pixels live only in this development-time path. The runtime
uses the C optical fit and the stock color-well geometry contract.
"""
from functools import lru_cache
import runpy
import struct
import numpy as np
from .sprite_reference import theme_frame, over
from .framebuffer_reference import crop


def stretched(source, width, height):
    """Original 16.16 low-quality image sampling, including its dyadic weights."""
    sh, sw = source.shape[:2]
    sx, sy = float(np.float32(width / sw)), float(np.float32(height / sh))
    determinant = 1. / (sx * sy)
    ix, iy = sy * determinant, sx * determinant
    def positions(extent, dest, inverse, edge_sample=False):
        start, step = int(inverse * 32768), int(inverse * 65536 + 1. / dest)
        fixed = start + np.arange(dest) * step
        if edge_sample and start < step // 2:fixed[0] = 32768
        main = np.clip(fixed >> 16, 0, extent - 1)
        phase = (fixed >> 12) & 15
        neighbor = np.clip(main + np.where(phase < 7, -1, np.where(phase > 8, 1, 0)), 0, extent - 1)
        shift = np.minimum(4, 1 + (np.minimum(phase, 15 - phase) + 1) // 2)
        return main, neighbor, shift
    x, xn, xs = positions(sw, width, ix)
    y, yn, ys = positions(sh, height, iy, width < sw and height < sh)
    source = source.astype(np.int32)
    def blend(a, b, shift): return a - (a >> shift) + (b >> shift)
    left = blend(source[y[:, None], x], source[yn[:, None], x], ys[:, None, None])
    right = blend(source[y[:, None], xn], source[yn[:, None], xn], ys[:, None, None])
    return blend(left, right, xs[None, :, None]).astype(np.uint8)


@lru_cache(maxsize=1)
def ring_replay(evidence):
    # Same Intel Quartz ring-only render used to audit the square field and
    # level indicator. AppKit's color-well transparency layer has opaque
    # rectangular coverage in all enabled bordered allocations.
    spec = runpy.run_path(str(evidence / 'stock-field-focus/replay.py'))
    return spec['Ring'](), spec['Image']


def focus(task, surface, graphite, width, height):
    for name in ('stock-field-focus/replay.py', 'tiger-square-field-provider/source_replay.py'):
        task.verify_pin('.aqua-tab-input/' + name)
    ring, image = ring_replay(task.EVIDENCE)
    tint = 6 if graphite else 1
    source = image.fromarray(surface, 'RGB').convert('RGBA')
    return np.asarray(ring.quartz.composite(source, ring.original.styles[tint], (4,4,width,height)).convert('RGB')).copy()


def borderless(face, enabled, textured):
    h, w = face.shape[:2]
    if not textured:
        face[0] = 142 if enabled else 190
        face[-1] = face[1:-1, 0] = face[1:-1, -1] = 190 if enabled else 213
        return
    def put(y, cols, gray): face[y, cols] = gray if enabled else (gray + 256) // 2
    put(0, (0, w-1), 105); put(0, (1, w-2), 119); put(0, slice(2,-2), 124)
    put(1, (0, w-1), 154); put(1, (1, w-2), 185); put(1, slice(2,-2), 195)
    put(-1, (0, w-1), 185); put(-1, (1, w-2), 207); put(-1, slice(2,-2), 221)
    put(slice(2,-1), (0, w-1), 195); put(slice(2,-1), (1, w-2), 240)
    put(-2, slice(2,-2), 254)


def triangle(task, width, height):
    """Native 8H1619 antialiased straight-edge coverage in a development buffer."""
    for name in ('stock-field-focus/replay.py', 'tiger-square-field-provider/source_replay.py'):
        task.verify_pin('.aqua-tab-input/' + name)
    ring, _ = ring_replay(task.EVIDENCE)
    quartz = ring.quartz
    def word(value):
        return struct.unpack('<I',struct.pack('<f',value))[0]
    def call(name,*args):
        return quartz.call_in(quartz.cg,name,*args)
    stride = (width + 3) // 4 * 4
    path = call('_aa_create',0,0,0)
    if not path:
        raise RuntimeError('Original Quartz triangle allocation failed')
    call('_aa_newpath',path)
    call('_aa_clipping',path,7,*map(word,(0.,0.,width,height)))
    call('_aa_moveto',path,*map(word,(0.,0.)))
    call('_aa_lineto',path,*map(word,(0.,height)))
    call('_aa_lineto',path,*map(word,(width,height)))
    call('_aa_closepath',path)
    plane = quartz.reserve(stride * height)
    if call('_aa_render',path,0,plane,stride,0,0,width,height) != 0xffffffff:
        raise RuntimeError('Original Quartz triangle rasterization failed')
    return np.frombuffer(quartz.cpu.mem_read(plane,stride*height),np.uint8).reshape(height,stride)[:,:width].copy()


def device_mark(sample):
    """Device color corner and the one-point diagonal stroke from original AppKit."""
    h, w = sample.shape[:2]
    size = min(w, h) // 3
    if not size:return
    area = sample[:size].astype(np.int32)
    y, x = np.indices((size, w))
    diagonal = x - (w - size) - y
    triangle = np.where(diagonal > 0, 255, np.where(diagonal == 0, 128, 0))[:, :, None]
    area = (128 * triangle + area * (255 - triangle)) // 255
    # The original one-point 45-degree stroke conserves its 12-bit grid width.
    half = int(np.sqrt(.5) * 4096) / 4096
    side = int(128 * half * half)
    center = int(512 * half + .5) - 2 * side
    stroke = np.where(diagonal == -1, center, np.where((diagonal == -2) | (diagonal == 0), side, 0))[:, :, None]
    sample[:size] = (85 * stroke + area * (255 - stroke)) // 255


def swatch(task, face, ref):
    inset = 5 if ref['bordered'] else 2
    sample = face[inset:-inset,inset:-inset]
    h,w = sample.shape[:2]
    if not ref['drawSwatch'] or not w or not h:return
    color = np.asarray([ref[c]/255. for c in ('red','green','blue')], dtype=np.float32)
    coverage = np.float32(ref['alpha']/255.)*np.float32(255)
    alpha = int(np.floor(coverage+np.float32(.5)))
    ink = np.floor(color*coverage+np.float32(.5)).astype(np.int32)
    if alpha == 255:sample[:] = ink
    else:
        matte = 255 - triangle(task,w,h).astype(np.int32)
        sample[:] = (ink + matte[:,:,None]*(255-alpha)//255).astype(np.uint8)
    if ref.get('deviceMark'):device_mark(sample)
    if ref['bordered']:
        original=sample.copy().astype(np.uint16)
        sample[1:-1,1:2] = original[1:-1,1:2]*229//255
        sample[1:-1,-2:-1] = original[1:-1,-2:-1]*229//255
        sample[1,2:-2] = original[1,2:-2]*229//255
        sample[0] = original[0]*204//255;sample[-1] = original[-1]*204//255
        sample[1:-1,0] = original[1:-1,0]*204//255;sample[1:-1,-1] = original[1:-1,-1]*204//255


def prepare_reference(case, task):
    ref = case['reference']; w,h = ref['width'],ref['height']; pad = 4 if ref['bordered'] and ref['focused'] else 0
    backdrop = np.empty((h+2*pad,w+2*pad,3),np.uint8);backdrop[:] = ref['background']
    surface = backdrop.copy();face = surface[pad:pad+h,pad:pad+w]
    if ref['bordered']:
        frame = (2 if ref['active'] else 0) if ref['enabled'] else (4 if ref['active'] else 3)
        corner = theme_frame(task,3030,frame); edge = theme_frame(task,3050,frame)
        columns = np.arange(w-6) % edge.shape[1]
        rows = np.concatenate((corner[:,:3], edge[:,columns], corner[:,3:]),axis=1)
        face[:6] = over(face[:6],rows[:6]);face[-4:] = over(face[-4:],rows[6:])
        for ident,x,n in ((3060,0,3),(3040,3,w-6),(3070,w-3,3)):
            if n and h>10:
                source = theme_frame(task,ident,frame)
                face[6:h-4,x:x+n] = over(face[6:h-4,x:x+n],stretched(source,n,h-10))
        if ref['focused']:
            surface=focus(task,surface,ref['graphite'],w,h);face=surface[pad:pad+h,pad:pad+w]
    else:
        borderless(face,ref['enabled'],ref['textured'])
    swatch(task,face,ref)
    if 'path' in ref:
        direct=crop(task,ref)
        if direct.shape!=surface.shape or not np.array_equal(direct,surface):
            raise ValueError('Original color-well replay differs from the registered native framebuffer')
        surface=direct
    return {'reference':surface,'backdrop':backdrop}
