"""Quantization-aware refinement of an independent continuous bezel basis."""
import ctypes
import numpy as np
from scipy import sparse
from scipy.optimize import linprog

from .common import DOUBLE


def fit_bezel(library, reference, backdrop, mask, seed, settings):
    pc = np.array(seed["premul_coefficients"])
    ac = np.array(seed["alpha_coefficients"])
    ncoeff = len(pc)
    pixels = reference.size
    library.render_button_fields.argtypes = (DOUBLE, DOUBLE, DOUBLE)
    library.render_button_fields.restype = ctypes.c_int
    pa = np.empty(pixels)
    aa = np.empty_like(pa)
    fields = np.empty((pixels, ncoeff))
    count = library.render_button_fields(pa.ctypes.data_as(DOUBLE), aa.ctypes.data_as(DOUBLE),
                                         fields.ctypes.data_as(DOUBLE))
    if count != ncoeff:
        raise RuntimeError("Renderer basis does not match the seed")
    F = np.ascontiguousarray(fields[mask.ravel()] * 255.)
    pb, ab = pa[mask.ravel()] * 255., aa[mask.ravel()] * 255.
    T, B = reference[mask].astype(int), backdrop[mask].astype(int)

    def r8(q):
        return np.floor(np.clip(q, 0, 255) + .5).astype(int)

    def assess(p, a):
        a8 = r8(a)
        p8 = np.minimum(r8(p), a8)
        delta = abs(p8 + (B * (255 - a8) + 127) // 255 - T)
        return (int(np.count_nonzero(delta)), int(delta.sum()),
                int(np.square(delta).sum()), int(delta.max())), delta

    p, a = pb + F @ pc, ab + F @ ac
    initial, delta = assess(p, a)
    best = initial
    if best[0]:
        a8 = r8(a)
        need = T - (B * (255 - a8) + 127) // 255
        if not np.all((need >= 0) & (need <= a8)):
            raise RuntimeError("The seed alpha must permit the target premultiplied color")
        lp = np.where(need == 0, -np.inf, need - .4999999)
        hp = np.where(need == a8, np.inf, need + .4999999)

        Y, X = np.indices(reference.shape)
        xx, yy = X[mask], Y[mask]
        capx = np.minimum(xx, reference.shape[1] - 1 - xx)
        near = np.zeros(len(T), bool)
        radius = settings["support_radius"]
        for i in np.flatnonzero(delta):
            near |= (abs(capx - capx[i]) <= radius) & (abs(yy - yy[i]) <= radius)
        active = np.max(np.abs(F[near, :]), axis=0) > 1e-7
        touched = (np.max(np.abs(F[:, active]), axis=1) > 1e-9) | (delta != 0)
        FM, k = F[:, active], int(active.sum())
        hiidx = np.flatnonzero(touched & np.isfinite(hp))
        loidx = np.flatnonzero(touched & np.isfinite(lp))
        MX = sparse.csr_matrix(np.r_[FM[hiidx], -FM[loidx]])
        Id = sparse.eye(k, format="csr")
        matrix = sparse.bmat([[MX, sparse.csr_matrix((len(hiidx) + len(loidx), k))],
                              [Id, -Id], [-Id, -Id]], format="csr")
        rhs = np.r_[hp[hiidx] - p[hiidx], p[loidx] - lp[loidx], np.zeros(2*k)]
        costs = np.r_[np.zeros(k), np.ones(k)]
        bounds = []
        step = settings["max_step"]
        for idx in np.flatnonzero(active):
            _, low, high = next(b for b in settings["coefficient_bands"] if idx < b[0])
            bounds.append((max(-step, low - pc[idx]), min(step, high - pc[idx])))
        bounds.extend([(0, None)] * k)
        solution = linprog(costs, A_ub=matrix, b_ub=rhs, bounds=bounds, method="highs",
                           options={"time_limit": 8., "primal_feasibility_tolerance": 1e-8})
        if solution.x is not None:
            candidate = pc.copy()
            candidate[active] += solution.x[:k]
            score, _ = assess(pb + F @ candidate, a)
            if score < best:
                pc, best = candidate, score
        if best[0]:
            raise RuntimeError(f"Bezel fit has {best[0]} remaining quantization differences")

    return {"initial_score": list(initial), "bezel_score": {"differing": best[0], "pixels": len(T),
                "mae": best[1] / len(T), "maximum": best[3]},
            "premul_coefficients": pc.tolist(), "alpha_coefficients": ac.tolist()}
