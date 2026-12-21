"""Shared bounded, quantization-aware fitting of continuous color coefficients."""
import numpy as np
from scipy import sparse
from scipy.linalg import solve
from scipy.optimize import linprog

def fit_channels(base,matrix,reference):
    basis=sparse.csr_matrix(matrix)
    profiles=[]
    for c in range(reference.shape[-1]):
        goal=reference[:,:,c].ravel().astype(int)
        coeff=solve(matrix.T@matrix+np.eye(matrix.shape[1])*.01,
                    matrix.T@(goal-base),assume_a="pos")
        def score(values):
            pixel=np.clip(np.floor(base+matrix@values+.5),0,255).astype(int)
            delta=abs(pixel-goal)
            return int(np.count_nonzero(delta)),int(delta.max()),float(delta.mean())
        start=best=score(coeff)
        upper=np.flatnonzero(goal<255);lower=np.flatnonzero(goal>0)
        rows=np.r_[upper,lower]
        J=sparse.vstack([basis[upper],-basis[lower]],format="csr")
        slack=sparse.csr_matrix((-np.ones(len(rows)),(np.arange(len(rows)),rows)),shape=(len(rows),len(goal)))
        changes=sparse.hstack([J,-J,slack],format="csr")
        k=matrix.shape[1]
        for _ in range(3):
            if best[0]==0:break
            raw=base+matrix@coeff
            result=linprog(np.r_[np.full(2*k,.0003),np.ones(len(goal))],A_ub=changes,
                b_ub=np.r_[goal[upper]+.499999-raw[upper],raw[lower]-goal[lower]+.499999],
                bounds=[(0,.4)]*(2*k)+[(0,None)]*len(goal),method="highs",
                options={"time_limit":35,"primal_feasibility_tolerance":1e-8})
            if result.x is None:continue
            trial=coeff+result.x[:k]-result.x[k:2*k]
            if score(trial)<best:coeff,best=trial,score(trial)
        print(f"Color channel {c}: {start[0]} -> {best[0]} differing pixels",flush=True)
        profiles.append({"initial_score":start,"score":best,"coefficients":coeff.tolist()})
    return profiles
