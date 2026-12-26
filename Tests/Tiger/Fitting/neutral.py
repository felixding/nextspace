"""Refine compositing quantization on the original neutral panel backings."""
import ctypes

import numpy as np
from scipy import sparse
from scipy.optimize import linprog

from .common import DOUBLE, UINT8, array_definition


def quantize(values):
    return np.floor(np.clip(values, 0, 255) + .5).astype(int)


def refine(library, reference, backdrop, target, shade, seed):
    height, width = reference.shape
    count = reference.size
    p = np.array(seed["premul_coefficients"])
    a = np.array(seed["alpha_coefficients"])
    n = len(p)
    pbase, abase = np.empty(count), np.empty(count)
    fields = np.empty((count, n))
    fn = library.render_button_fields
    fn.argtypes = (DOUBLE, DOUBLE, DOUBLE)
    fn.restype = ctypes.c_int
    if fn(pbase.ctypes.data_as(DOUBLE), abase.ctypes.data_as(DOUBLE),
          fields.ctypes.data_as(DOUBLE)) != n:
        raise RuntimeError("Incompatible analytic button basis")
    fields *= 255
    pbase *= 255
    abase *= 255
    matrix = sparse.csr_matrix(fields)
    caption = library.render_caption_gray
    caption.argtypes = (UINT8, ctypes.c_int, ctypes.c_int, ctypes.c_double,
                        ctypes.c_double, ctypes.c_double)
    caption.restype = ctypes.c_bool
    # Invert the independently rendered caption's integer compositing.
    mapping = np.empty((256, count), np.uint8)
    for value in range(256):
        buffer = np.full(count, value, np.uint8)
        if not caption(buffer.ctypes.data_as(UINT8), width, height, 1., 0., 0.):
            raise RuntimeError("Could not evaluate caption")
        mapping[value] = buffer
    target = target.ravel().astype(int)
    reference = reference.ravel().astype(int)
    backdrop = backdrop.ravel().astype(int)
    allowed = mapping == target[None, :]
    lower = np.argmax(allowed, axis=0)
    upper = 255 - np.argmax(allowed[::-1], axis=0)
    alpha = np.arange(256)[None, :]
    contribution = (shade * (255 - alpha) + 127) // 255
    low = np.maximum(lower[:, None] - contribution, 0)
    high = np.minimum(upper[:, None] - contribution, alpha)
    possible = (low <= high) & allowed.any(0)[:, None]
    valid = possible.any(1)
    alo = np.argmax(possible, axis=1)
    ahi = 255 - np.argmax(possible[:, ::-1], axis=1)
    pixels = np.arange(count)

    def score(p, a):
        pa = quantize(abase + fields @ a)
        pp = np.minimum(quantize(pbase + fields @ p), pa)
        original = mapping[pp + (backdrop * (255 - pa) + 127) // 255, pixels]
        neutral = mapping[pp + (shade * (255 - pa) + 127) // 255, pixels]
        return (int(np.count_nonzero(original != reference)),
                int(np.count_nonzero(neutral != target)),
                int(np.abs(original - reference).max()),
                int(np.abs(neutral - target).max()))

    def solve(coefficients, base, lo, hi, valid):
        upper_rows = np.flatnonzero(valid & np.isfinite(hi))
        lower_rows = np.flatnonzero(valid & np.isfinite(lo))
        rows = np.r_[upper_rows, lower_rows]
        basis = sparse.vstack([matrix[upper_rows], -matrix[lower_rows]], format="csr")
        slack = sparse.csr_matrix((-np.ones(len(rows)), (np.arange(len(rows)), rows)),
                                  shape=(len(rows), count))
        constraints = sparse.hstack([basis, -basis, slack], format="csr")
        initial = base + fields @ coefficients
        rhs = np.r_[hi[upper_rows] - initial[upper_rows],
                    initial[lower_rows] - lo[lower_rows]]
        result = linprog(np.r_[np.full(2*n, .005), np.ones(count)],
                         A_ub=constraints, b_ub=rhs,
                         bounds=[(0, .25)]*(2*n) + [(0, None)]*count,
                         method="highs", options={"time_limit": 20,
                                                   "primal_feasibility_tolerance": 1e-8})
        if result.x is None:
            return coefficients
        return coefficients + result.x[:n] - result.x[n:2*n]

    initial = best = score(p, a)
    best_p, best_a = p.copy(), a.copy()
    history = [initial]
    for _ in range(4):
        a = solve(a, abase, np.where(alo == 0, -np.inf, alo - .4999999),
                  np.where(ahi == 255, np.inf, ahi + .4999999), valid)
        pa = quantize(abase + fields @ a)
        lo, hi = low[pixels, pa], high[pixels, pa]
        p = solve(p, pbase, np.where(lo == 0, -np.inf, lo - .4999999),
                  np.where(hi == pa, np.inf, hi + .4999999), valid & (lo <= hi))
        result = score(p, a)
        history.append(result)
        if (result[1], result[0]) < (best[1], best[0]):
            best, best_p, best_a = result, p.copy(), a.copy()
        if result[:2] == (0, 0):
            break
    if best[1]:
        raise RuntimeError(f"Neutral backing {shade} still differs at {best[1]} pixels")
    return {"score": best, "history": history, "premul_coefficients": best_p.tolist(),
            "alpha_coefficients": best_a.tolist()}


def write_header(path, results):
    text = "/* Independently fitted analytic coefficients for neutral panel compositing. */\n"
    for shade, prefix in ((170, "flat"), (168, "flat168")):
        fitted = results[str(shade)]
        for kind in ("premul", "alpha"):
            text += array_definition(f"{prefix}_{kind}_coeff", fitted[f"{kind}_coefficients"], True)
    path.write_text(text)
