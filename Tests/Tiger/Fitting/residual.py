"""Fit and audit a shared local RGB correction on an opaque procedural layer."""
import ctypes
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch
from torch import nn

from .common import UINT8, compare_pixels, compile_library, digest, load_json, read_native_png, write_json, write_png
from .vector_labels import write_optical_parameters


def network():
    return nn.Sequential(nn.Linear(49, 64), nn.SiLU(), nn.Linear(64, 64), nn.SiLU(), nn.Linear(64, 3))


def coefficients(model, prefix):
    """The native inner two layers store contiguous output columns."""
    result = {}
    for index, name in ((0, 'neighborhood'), (2, 'mixing'), (4, 'tint')):
        weights = model[index].weight.detach()
        result[f'{prefix}_{name}'] = (weights if index == 4 else weights.T).tolist()
        bias = 'bias' if index == 0 else name + '_bias'
        result[f'{prefix}_{bias}'] = model[index].bias.detach().tolist()
    return result


def samples(black, white, profile):
    """Use only procedural samples. The reference never selects the training region."""
    # Preserve the training order of operations through the double-precision pass.
    darkness = (765. - black.sum(axis=2)) / 3.
    density = np.sqrt(darkness / 255.)
    patches = np.lib.stride_tricks.sliding_window_view(density, (7, 7))
    active = np.zeros(density.shape, bool)
    active[3:-3, 3:-3] = patches.any(axis=(2, 3))
    active &= (black == white).all(axis=2)
    if 'circle' in profile:
        cx, cy, radius = profile['circle']
        y, x = np.indices(density.shape)
        active &= (x + .5 - cx)**2 + (y + .5 - cy)**2 < radius**2
    if not active.any():
        raise ValueError('No opaque nonblank neighborhoods to fit')
    return active, patches[active[3:-3, 3:-3]].reshape(-1, 49)


def optimize(features, prior, target, seed):
    """Minimize RGB error, then move each value inside its rounding interval."""
    torch.manual_seed(seed)
    model = network()

    def error():
        delta = base + model(x) * 16. - goal
        saturated = ((delta > 0) & (goal == 255)) | ((delta < 0) & (goal == 0))
        return torch.where(saturated, 0., delta)

    x, base, goal = [torch.tensor(a, dtype=torch.float32) for a in (features, prior, target)]
    optimizer = torch.optim.AdamW(model.parameters(), lr=.008, weight_decay=.002)
    for step in range(1500):
        if step in (750, 1150, 1350):
            optimizer.param_groups[0]['lr'] *= .35
        optimizer.zero_grad(set_to_none=True)
        error().square().mean().backward()
        optimizer.step()

    for slack, steps in ((.08, 12), (.32, 12), (.44, 30), (.42, 320), (.465, 150)):
        final = slack == .465
        if final:
            model.double()
            x, base, goal = [torch.tensor(a, dtype=torch.float64) for a in (features, prior, target)]
        optimizer = torch.optim.LBFGS(model.parameters(), max_iter=100, line_search_fn='strong_wolfe',
                                      tolerance_change=1e-15 if final else 1e-12, history_size=40)

        def closure():
            optimizer.zero_grad(set_to_none=True)
            loss = (error().abs() - slack).relu().square().sum()
            loss.backward()
            return loss

        for step in range(steps):
            optimizer.step(closure)
            with torch.no_grad():
                maximum = error().abs().max().item()
            if maximum < (.49 if final else .47):
                return model
        print(f'Rounding tolerance {slack:g}, maximum error {maximum:.5f}', flush=True)
    return model


def variant(case, root, directory, definitions):
    """Build the real layer with a private header beside the translation unit."""
    optical = case['optical_parameters']
    layer = case['installed_layer']
    if layer['arguments']:
        raise ValueError('Local ink fitting requires a static RGB layer')
    source = root / 'Libraries/NativeUI/Tiger/Fitted'
    unit, *others = [source / path for path in layer['sources']]
    local = directory / unit.name
    local.write_bytes(unit.read_bytes())
    write_json(directory / 'optical-parameters.json', definitions)
    header = directory / Path(optical['generated']).name
    write_optical_parameters(directory, {'source': 'optical-parameters.json'}, header)
    library = compile_library(directory, 'material.dylib', [local, *others], (source,))
    draw = getattr(library, layer['entry_point'])
    draw.argtypes = (ctypes.c_int, ctypes.c_int, UINT8, UINT8)
    draw.restype = ctypes.c_bool

    def render_ratio(background, p, q):
        if background.shape != (*reversed(case['cell_size']), 3) or background.dtype != np.uint8:
            raise ValueError('Expected a registered native RGB backing')
        height, width = background.shape[:2]
        output = np.empty(((height*p+q-1)//q, (width*p+q-1)//q, 3), np.uint8)
        if not draw(p, q, np.ascontiguousarray(background).ctypes.data_as(UINT8), output.ctypes.data_as(UINT8)):
            raise ValueError('Native layer rejected the registered backing')
        return output

    def render(background, scale=1):
        ratio = Fraction(scale)
        return render_ratio(background, ratio.numerator, ratio.denominator)

    return render, render_ratio


def baseline(case, root, output, profile, definitions):
    """Zero the entire output projection including its bias, preserving geometry."""
    raw = definitions.copy()
    for suffix in ('_tint', '_tint_bias'):
        name = profile['prefix'] + suffix
        raw[name] = np.zeros_like(raw[name]).tolist()
    with TemporaryDirectory(dir=output) as scratch:
        render, _ = variant(case, root, Path(scratch), raw)
    blank = np.zeros((*reversed(case['cell_size']), 3), np.uint8)
    black, white = render(blank), render(255 - blank)
    active, features = samples(black, white, profile)
    return render, active, features


def registration(case, root):
    optical = case['optical_parameters']
    for key in ('source', 'generated', 'residual'):
        if optical.get(key) not in case['input_sha256']:
            raise ValueError(f'Missing pinned optical {key}')
    profile = load_json(root / optical['residual'])
    definitions = load_json(root / optical['source'])
    return profile, definitions


def registered(case):
    declared = bool(case.get('optical_parameters', {}).get('residual'))
    if declared != (case.get('model') == 'native-analytic-with-learned-residual'):
        raise ValueError('Declare the learned model and its optical fitting profile together')
    return declared


def predict(before, active, features, profile, definitions):
    """Cross-check the C output, including every pixel outside the fit."""
    prefix = profile['prefix'] + '_'

    def array(name, shape):
        value = np.asarray(definitions[prefix + name], dtype=np.float64)
        if value.shape != shape or not np.isfinite(value).all():
            raise ValueError(f'Invalid learned coefficient array {name}')
        return value

    def silu(x):
        return x / (1. + np.exp(-x))

    first = silu(features @ array('neighborhood', (49, 64)) + array('bias', (64,)))
    second = silu(first @ array('mixing', (64, 64)) + array('mixing_bias', (64,)))
    delta = second @ array('tint', (3, 64)).T + array('tint_bias', (3,))
    expected = before.copy()
    expected[active] = np.floor(np.clip(before[active] + 16. * delta, 0., 255.) + .5)
    return expected


def report(profile, before, after, target):
    def measure(frame):
        comparison = compare_pixels(frame, target)
        different = comparison['differing_pixels']
        return dict(sha256=digest(frame), matching_pixels=total - different,
                    differing_pixels=different, maximum_channel_error=comparison['pixel_diff']['maximum'])

    total = target.shape[0] * target.shape[1]
    training = profile['training_reference_sha256']
    return dict(training_reference_sha256=training, target='Tiger artwork',
                use='training' if training == digest(target) else 'comparison-only',
                parameter_count=(49+1)*64 + (64+1)*64 + (64+1)*3,
                limitation='The weights can memorize the target. A pixel match cannot establish independent artwork.',
                total_pixels=total, before=measure(before), after=measure(after))


def audit(profile, definitions, base, arrays, after, directory):
    render, active, features = base
    before = render(arrays['backdrop'])
    if not np.array_equal(predict(before, active, features, profile, definitions), after):
        raise ValueError('The declared local correction does not reproduce the complete native layer')
    write_png(directory / 'before-residual.png', before)
    result = report(profile, before, after, arrays['reference'])
    print(f"Learned RGB correction ({result['use']}, {result['parameter_count']} parameters): "
          f"{result['before']['matching_pixels']} -> {result['after']['matching_pixels']} "
          f"of {result['total_pixels']} exact pixels. {result['limitation']}", flush=True)
    return result


def verify_saved(case, root, directory, row):
    if not registered(case):
        return
    profile, _ = registration(case, root)
    before, after, target = [read_native_png(directory / name) for name in
                             ('before-residual.png', 'native-100.png', 'reference.png')]
    if (row.get('fit_mode') not in ('frozen-residual', 'full-optimization') or digest(target) != case['reference']['sha256'] or
            not np.array_equal(target, after) or
            row.get('learned_residual') != report(profile, before, after, target)):
        raise ValueError('Missing or changed learned correction evidence')
    if row['fit_mode'] == 'full-optimization':
        if row.get('frozen_byte_identical') is not True or row.get('training_seed') != profile['seed']:
            raise ValueError('Rebuilt optical parameters differ from the accepted model')
        if row['learned_residual']['use'] == 'training':
            for key in ('source', 'generated'):
                name = case['optical_parameters'][key]
                filename = 'optical-parameters.json' if key == 'source' else Path(name).name
                if row['parameters_sha256'].get('learned/' + filename) != case['input_sha256'][name]:
                    raise ValueError('Missing or changed fitted optical parameters')


def fit_layer(case, root, directory, training):
    """Build once per shared material, then use it for every registered backing."""
    profile, definitions = registration(case, root)
    directory.mkdir(parents=True, exist_ok=True)
    base = baseline(case, root, directory, profile, definitions)
    layer = dict(profile=profile, definitions=definitions, base=base)
    if training is None:
        return layer
    render, active, features = base
    prior = render(training['backdrop'])
    target = training['reference']
    if digest(target) != profile['training_reference_sha256']:
        raise ValueError('Training reference differs from the pinned optical profile')
    if not np.array_equal(prior[~active], target[~active]):
        raise ValueError('Fix geometry or compositing outside the ink region before fitting')
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    model = optimize(features, prior[active], target[active], profile['seed'])
    definitions.update(coefficients(model, profile['prefix']))
    candidate = directory / 'learned'
    candidate.mkdir(exist_ok=True)
    draw, draw_ratio = variant(case, root, candidate, definitions)
    optical = case['optical_parameters']
    files = {optical['source']: candidate / 'optical-parameters.json',
             optical['generated']: candidate / Path(optical['generated']).name}
    identical = all(sha256(path.read_bytes()).hexdigest() == case['input_sha256'][name]
                    for name, path in files.items())
    layer.update(render=draw, render_ratio=draw_ratio, files=list(files.values()), identical=identical,
                 training_directory=directory)
    return layer


def apply(layer, fitted, arrays, directory):
    """Send the freshly compiled candidate through the ordinary native scale checks."""
    if 'render' in layer:
        fitted.update(render=layer['render'], render_ratio=layer['render_ratio'])
        if layer['training_directory'] == directory:
            fitted['parameter_files'].extend(layer['files'])
        fitted['diagnostics'].update(frozen_byte_identical=layer['identical'],
                                     training_seed=layer['profile']['seed'], torch_version=torch.__version__)
    after = fitted['render'](arrays['backdrop'], 1.)
    fitted['diagnostics']['learned_residual'] = audit(
        layer['profile'], layer['definitions'], layer['base'], arrays, after, directory)
