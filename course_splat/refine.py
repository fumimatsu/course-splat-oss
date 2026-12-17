"""GPU refinement against a frozen original, using only supplied synthetic views."""
import math
import numpy as np

from . import ply
from .gpu import Renderer


def image(renderer, params, frame, views, degree):
    p, q, logs, logits, colors = params
    sizes = logs.exp() * views.unit
    model = (p, q, sizes, logits.sigmoid(), colors)
    rgb, alpha = renderer.render(model, frame, views, degree)
    background = renderer.tensor([.064, .076, .09])
    return (rgb + (1 - alpha) * background).clamp(0, 1), alpha


def evaluate(renderer, teacher, student, degrees, views):
    t = renderer.torch
    with t.no_grad():
        values = []
        for frame in views.frames:
            ref, alpha = image(renderer, teacher, frame, views, degrees[0])
            test, _ = image(renderer, student, frame, views, degrees[1])
            values.append(t.stack([(ref - test).square().mean(), alpha.max()]))
        metrics = t.stack(values).cpu().numpy()
    if not np.isfinite(metrics).all() or np.any(metrics[:, 1] <= 0):
        raise ValueError("non-finite evaluation or empty reference view")
    psnr = -10 * np.log10(metrics[:, 0].clip(min=1e-12))
    return dict(mean_psnr_db=float(psnr.mean()), min_psnr_db=float(psnr.min()),
                worst_frame=int(psnr.argmin()), frames=len(psnr))


def compare(source, candidate, views):
    renderer = Renderer(views)
    return evaluate(renderer, renderer.read(source, True), renderer.read(candidate, True),
                    (source.degree, candidate.degree), views)


def store(path, initial, params, unit):
    rows = initial.rows.copy()
    p, q, logs, logits, colors = [tensor.detach().cpu().numpy() for tensor in params]
    for keys, fields in ((ply.XYZ, p / unit), (ply.ROT, q), (ply.SCALE, logs),
                         (ply.DC, colors[:, 0]), (ply.rest(initial.degree),
                         colors[:, 1:].transpose(0, 2, 1).reshape(len(rows), -1))):
        for key, column in zip(keys, fields.T):
            rows[key] = column
    rows["opacity"] = logits
    ply.write(path, ply.Cloud(rows, initial.degree))


def fit(source, initial, dest, train, steps, validation=None):
    if steps < 1 or len(initial) > len(source):
        raise ValueError("need positive steps and a smaller or equal initial cloud")
    if validation:
        if validation.unit != train.unit:
            raise ValueError("camera units disagree")
        poses = {tuple(v.round(6).flat) for v, *_ in train.frames}
        if any(tuple(v.round(6).flat) in poses for v, *_ in validation.frames):
            raise ValueError("training and validation camera poses overlap")
    renderer = Renderer(train)
    t = renderer.torch
    teacher = renderer.read(source, True)
    student = renderer.read(initial, True)
    degrees = (source.degree, initial.degree)
    result = {"steps": steps, "count": len(initial)}
    if validation:
        result["before_db"] = evaluate(renderer, teacher, student, degrees, validation)["mean_psnr_db"]
    origin = [param.clone() for param in student]
    rates = (.00042, .0018, .006, .028, .009)
    limits = (.024, .12, .4, 1.7, .45)
    optimizer = t.optim.Adam([dict(params=[p.requires_grad_()], lr=lr)
                              for p, lr in zip(student, rates)], eps=1e-12, fused=True)
    for step in range(steps):
        frame = train.frames[step % len(train.frames)]
        with t.no_grad():
            target, alpha = image(renderer, teacher, frame, train, source.degree)
            if not (alpha.max() > 0).item():
                raise ValueError(f"empty teacher image at step {step}")
        optimizer.zero_grad(set_to_none=True)
        factor = .1 + .9 * math.cos(.5 * math.pi * step / steps)**2
        for group, rate in zip(optimizer.param_groups, rates):
            group["lr"] = rate * factor
        prediction, _ = image(renderer, student, frame, train, initial.degree)
        error = prediction - target
        loss = error.abs().mean() + .5 * error.square().mean()
        loss.backward()
        if not t.stack([t.isfinite(loss)] + [t.isfinite(p.grad).all() for p in student]).all().item():
            raise ValueError(f"non-finite loss or gradient at step {step}")
        optimizer.step()
        with t.no_grad():
            for p, original, bound in zip(student, origin, limits):
                p.clamp_(min=original - bound, max=original + bound)
    if validation:
        result["after_db"] = evaluate(renderer, teacher, student, degrees, validation)["mean_psnr_db"]
    store(dest, initial, student, train.unit)
    return result
