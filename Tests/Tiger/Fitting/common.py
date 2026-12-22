"""Shared image, overlap and deterministic C build utilities."""
from ctypes import CDLL, POINTER, c_bool, c_double, c_int, c_uint8
from fractions import Fraction
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import subprocess
import zlib

import numpy as np
from scipy import sparse

UINT8 = POINTER(c_uint8)
DOUBLE = POINTER(c_double)
SCALES = (1., 1.25, 1.5, 1.75, 2.)


def load_json(path):
    return json.loads(Path(path).read_text())


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n")


def digest(array):
    return sha256(np.ascontiguousarray(array).tobytes()).hexdigest()


def rgb(gray):
    return np.repeat(gray[:, :, None], 3, axis=2)


def metrics(image, target, mask=None):
    delta = np.abs(image.astype(np.int16) - target.astype(np.int16))
    if mask is not None:
        delta = delta[mask]
    return {
        "differing": int(np.count_nonzero(delta)),
        "pixels": int(delta.size),
        "mae": float(delta.mean()),
        "rmse": float(np.sqrt(np.mean(delta.astype(np.float64) ** 2))),
        "maximum": int(delta.max()),
    }


def write_png(path, image):
    image = np.ascontiguousarray(image, dtype=np.uint8)
    height, width, channels = image.shape
    if channels not in (3, 4):
        raise ValueError("Expected RGB or RGBA")

    def chunk(kind, payload):
        return (struct.pack(">I", len(payload)) + kind + payload
                + struct.pack(">I", zlib.crc32(kind + payload) & 0xffffffff))

    rows = b"".join(b"\x00" + row.tobytes() for row in image)
    header = struct.pack(">IIBBBBB", width, height, 8, 2 if channels == 3 else 6, 0, 0, 0)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                           + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def read_native_png(path):
    """Read the lossless RGB evidence written by this tool."""
    data=Path(path).read_bytes()
    if data[:8]!=b"\x89PNG\r\n\x1a\n":raise ValueError("Invalid native evidence PNG")
    position=8;compressed=[];width=height=channels=None
    while position<len(data):
        length,kind=struct.unpack_from(">I4s",data,position)
        payload=data[position+8:position+8+length];position+=length+12
        if kind==b"IHDR":
            width,height,depth,color,_,_,interlace=struct.unpack(">IIBBBBB",payload)
            if depth!=8 or color not in (2,6) or interlace:raise ValueError("Unsupported native evidence format")
            channels=3 if color==2 else 4
        elif kind==b"IDAT":compressed.append(payload)
        elif kind==b"IEND":break
    rows=np.frombuffer(zlib.decompress(b"".join(compressed)),np.uint8).reshape(height,1+width*channels)
    if np.any(rows[:,0]):raise ValueError("Native evidence includes an unexpected PNG filter")
    return np.ascontiguousarray(rows[:,1:].reshape(height,width,channels))


def compare_pixels(actual,expected,diff_path=None):
    if actual.shape!=expected.shape:raise ValueError("Native pixel allocations differ")
    delta=np.abs(actual.astype(np.int16)-expected.astype(np.int16))
    different=np.any(delta!=0,axis=2)
    if diff_path is not None:
        heat=np.zeros_like(actual);heat[different,0]=np.minimum(255,30+8*delta.max(axis=2)[different])
        write_png(diff_path,heat)
    return {"differing_pixels":int(different.sum()),"pixel_diff":metrics(actual,expected)}


def roi(box):
    x0, y0, x1, y1 = box
    return slice(y0, y1), slice(x0, x1)


def overlap(length, scale):
    ratio = Fraction(scale)
    p, q = ratio.numerator, ratio.denominator
    count = (length * p + q - 1) // q
    rows, cols, data = [], [], []
    for i in range(length):
        for j in range(i * p // q, ((i + 1) * p + q - 1) // q):
            weight = min((i + 1) * p, (j + 1) * q) - max(i * p, j * q)
            if weight > 0:
                rows.append(i)
                cols.append(j)
                data.append(weight)
    return sparse.csr_matrix((data, (rows, cols)), shape=(length, count), dtype=np.int64)


def inverse(length, scale):
    ratio = Fraction(scale)
    weights = overlap(length, scale).T.toarray().astype(float)
    weights[-1, -1] += ratio.denominator - weights[-1].sum()
    weights /= ratio.denominator
    return np.linalg.solve(weights.T @ weights, weights.T)


def scale_matrices(backdrop, scale):
    height, width = backdrop.shape
    ratio = Fraction(scale)
    mx, my = overlap(width, scale), overlap(height, scale)
    ux, uy = mx.T.toarray().astype(float), my.T.toarray().astype(float)
    q = ratio.denominator
    ux[-1, -1] += q - ux[-1].sum()
    uy[-1, -1] += q - uy[-1].sum()
    physical = np.floor((uy @ backdrop.astype(float) @ ux.T) / (q * q) + .5).astype(np.uint8)
    return sparse.kron(my, mx, format="csr"), ratio.numerator ** 2, physical


def box_average(native, backdrop, scale):
    weights, area, _ = scale_matrices(backdrop, scale)
    sums = weights @ native.ravel().astype(np.int64)
    return ((2 * sums + area) // (2 * area)).astype(np.uint8).reshape(backdrop.shape)


def reconstruct(native, prior, logical, backdrop, scale):
    if Fraction(scale).denominator == 1:
        return box_average(native, backdrop, scale)
    h, w = backdrop.shape
    rx, ry = inverse(w, scale), inverse(h, scale)
    image = np.clip(np.floor(logical + ry @ (native.astype(float) - prior.astype(float))
                             @ rx.T + .5), 0, 255).astype(np.uint8)
    weights, _, _ = scale_matrices(backdrop, scale)
    flat = native.ravel()
    for i in range(h * w):
        footprint = flat[weights.indices[weights.indptr[i]:weights.indptr[i + 1]]]
        if np.all(footprint == 0) or np.all(footprint == 255):
            image.ravel()[i] = footprint[0]
    return image


def compile_library(directory, name, sources, includes=()):
    output = Path(directory) / name
    command = ["clang", "-O3", "-dynamiclib"]
    for include in includes:
        command.extend(["-I", str(include)])
    command.extend(str(source) for source in sources)
    command.extend(["-o", str(output)])
    subprocess.run(command, cwd=directory, check=True)
    return CDLL(str(output))


def layer(library, size, output_shape, scale=1., visual=False):
    height, width = output_shape
    fn = library.render_visual_button if visual else library.render_button
    fn.argtypes = (c_int, c_int, c_double, c_int, c_int, UINT8)
    fn.restype = c_bool
    rgba = np.empty((height, width, 4), np.uint8)
    if not fn(*size, scale, width, height, rgba.ctypes.data_as(UINT8)):
        raise RuntimeError("Renderer rejected the requested geometry")
    return rgba


def composite(rgba, backdrop):
    return (rgba[:, :, 0].astype(int) +
            (backdrop.astype(int) * (255 - rgba[:, :, 3].astype(int)) + 127) // 255).astype(np.uint8)


def native(library, size, backdrop, scale, prior=False):
    ratio = Fraction(scale)
    height, width = (math.ceil(d * scale) for d in backdrop.shape)
    fn = library.render_visual_prior_gray if prior else library.render_hidpi_button_gray
    fn.argtypes = (c_int, c_int, c_int, c_int, UINT8, c_int, c_int, UINT8)
    fn.restype = c_bool
    result = np.empty((height, width), np.uint8)
    ok = fn(*size, ratio.numerator, ratio.denominator, backdrop.ctypes.data_as(UINT8),
            width, height, result.ctypes.data_as(UINT8))
    return bool(ok), result


def held_native(library, size, backdrop, scale, state="held"):
    ratio=Fraction(scale)
    height,width=(math.ceil(d*scale) for d in backdrop.shape)
    fn=getattr(library,{"held":"NXTTigerRasterHeldCancel","disabled":"NXTTigerRasterDisabledCancel",
                        "focused":"NXTTigerRasterFocusedCancel"}[state])
    fn.argtypes=(c_int,c_int,c_int,c_int,UINT8,c_int,c_int,UINT8)
    fn.restype=c_bool
    output=np.empty((height,width,4),np.uint8)
    ok=fn(*size,ratio.numerator,ratio.denominator,backdrop.ctypes.data_as(UINT8),
          width,height,output.ctypes.data_as(UINT8))
    return bool(ok),np.ascontiguousarray(output[:,:,:3])


def held_reconstruction(library, size, backdrop, image, anchor, scale, state="held"):
    ratio=Fraction(scale)
    height,width=image.shape[:2]
    recovered=[]
    for channel in range(3):
        base=np.ascontiguousarray(anchor[:,:,channel])
        if ratio.denominator==1:
            result=box_average(image[:,:,channel],backdrop,scale)
        else:
            fn=getattr(library,{"held":"nxs_held_visual_prior","disabled":"nxs_disabled_visual_prior",
                                "focused":"nxs_focus_visual_prior"}[state])
            fn.argtypes=(c_int,c_int,c_int,c_int,c_int,c_int,c_int,c_int,UINT8,UINT8)
            fn.restype=c_bool
            prior=np.empty((height,width),np.uint8)
            if not fn(*size,ratio.numerator,ratio.denominator,width,height,int(backdrop[0,0]),
                      channel,base.ctypes.data_as(UINT8),prior.ctypes.data_as(UINT8)):
                raise RuntimeError("Held-state physical prior failed")
            result=reconstruct(image[:,:,channel],prior,base,backdrop,scale)
        recovered.append(result)
    return np.stack(recovered,axis=2)


def logical_prior(library, size, backdrop):
    fn = library.render_visual_logical_precise
    fn.argtypes = (c_int, c_int, UINT8, c_int, c_int, DOUBLE)
    fn.restype = c_bool
    height, width = backdrop.shape
    image = np.empty((height, width), np.float64)
    if not fn(*size, backdrop.ctypes.data_as(UINT8), width, height, image.ctypes.data_as(DOUBLE)):
        raise RuntimeError("Unable to render the logical baseline")
    return image


def array_definition(name, values, multiline=False):
    if multiline:
        return (f"static const double {name}[{len(values)}] = {{\n" +
                ",\n".join("  " + ", ".join(format(v, ".17g") for v in values[i:i + 6])
                            for i in range(0, len(values), 6)) + "\n};\n")
    return f"static const double {name}[]={{{', '.join(format(v, '.17g') for v in values)}}};\n"


def write_bezel_header(path, base, fit):
    pairs = [("geometry", base["geometry"]), ("lighting", base["lighting"]),
             ("upper_ramp", base["top"]), ("lower_ramp", base["bottom"]),
             ("premul_coeff", fit["premul_coefficients"]), ("alpha_coeff", fit["alpha_coefficients"])]
    Path(path).write_text("/* Independently optimized procedural coefficients. No artwork atlas. */\n"
                          + "".join(array_definition(n, a, True) for n, a in pairs))


def write_geometry_header(path, result):
    pairs = [("refined_geometry", "geometry"), ("refined_appearance", "appearance"),
             ("refined_upper", "upper"), ("refined_lower", "lower")]
    if "contrast" in result:
        pairs.append(("sharp_contrast", "contrast"))
    Path(path).write_text("/* Independently fitted continuous geometry. */\n" +
                          "".join(array_definition(name, result[key]) for name, key in pairs))
