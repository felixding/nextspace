"""The shared AppKit control recipe and adapter contract."""
from importlib import import_module
import re

import numpy as np

from .common import digest


def cases(recipe):
    """A single control recipe can register any number of states and sizes."""
    if "cases" not in recipe:
        return [(None,recipe)]
    common={key:value for key,value in recipe.items() if key!="cases"}
    result=[];seen=set()
    for entry in recipe["cases"]:
        name=entry["id"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]+",name) or name in seen:
            raise ValueError(f"Invalid or duplicated control case {name!r}")
        seen.add(name)
        result.append((name,dict(common,**{key:value for key,value in entry.items() if key!="id"})))
    if not result:raise ValueError("A multi-case recipe must register at least one case")
    return result


def adapter(case,key,entrypoint):
    """Load a model or reference adapter from the local fitting implementation.

    The adapter supplies model geometry or original measurements only. The
    tool owns the preparation, fitting, verification and reporting sequence.
    """
    module=case.get(key)
    if not module or not re.fullmatch(r"Fitting(?:\.[a-zA-Z_][a-zA-Z_0-9]*)+",module):
        raise ValueError(f"A local fitting adapter is required for {key}")
    function=getattr(import_module(module),entrypoint,None)
    if not callable(function):raise ValueError(f"Adapter {module} has no {entrypoint}")
    return function


def validate_reference(case,arrays,require_pinned=True):
    settings=case["reference"]
    if "reference" not in arrays or "backdrop" not in arrays:
        raise ValueError("A control reference requires its original RGB capture and backdrop")
    reference,backdrop=arrays["reference"],arrays["backdrop"]
    if reference.ndim!=3 or reference.shape[2]!=3 or reference.dtype!=np.uint8:
        raise ValueError("The reference must be a native RGB screenshot")
    if backdrop.shape[:2]!=reference.shape[:2] or backdrop.dtype!=np.uint8:
        raise ValueError("The reference backdrop must match the logical image allocation")
    if digest(reference)!=settings["sha256"]:raise ValueError("Actual Tiger screenshot changed")
    for name,array in arrays.items():
        if name=="reference":continue
        expected=settings.get(name+"_sha256")
        if require_pinned and expected is None:raise ValueError(f"Missing original evaluation pin: {name}")
        if expected is not None and digest(array)!=expected:raise ValueError(f"Changed original evaluation input: {name}")
