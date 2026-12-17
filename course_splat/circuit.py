"""Generate a small synthetic race circuit, with no source scans or textures."""

import numpy as np

from . import cameras, ply


def lane(x):
    return 1.45 * np.sin(x * .43)


def build():
    rng = np.random.default_rng(67)
    parts = []

    def splats(points, color, sigma):
        xyz = np.array(points, float).reshape(-1, 3)
        cells = np.zeros(len(xyz), ply.dtype(ply.BASE))
        cells["rot_0"], cells["opacity"] = 1, 4.2
        rgb = np.asarray(color, float) / 255.
        for i in range(3):
            cells[ply.XYZ[i]] = xyz[:, i]
            cells[ply.DC[i]] = (rgb[..., i] - .5) / .2820947918
            cells[ply.SCALE[i]] = np.log(sigma[i])
        parts.append(cells)

    def grid(a, b, pitch):
        count = max(1, int(np.ceil((b-a)/pitch)))
        return a + (np.arange(count)+.5) * (b-a)/count

    def box(x, y, z, w, d, h, color, pitch=.067):
        center = np.array([x, y, z])
        size = np.array([w, d, h])
        # Axis-aligned surface splats. The floor and stands hide bottom faces.
        for axis, sign, light in ((2, 1, 1.1), (0, -1, 1.), (0, 1, .63),
                                  (1, -1, .78), (1, 1, .56)):
            a, b = [k for k in range(3) if k != axis]
            u, v = np.meshgrid(grid(-size[a]/2, size[a]/2, pitch),
                               grid(-size[b]/2, size[b]/2, pitch))
            pts = np.zeros((u.size, 3))
            pts[:, a], pts[:, b], pts[:, axis] = u.ravel(), v.ravel(), sign*size[axis]/2
            widths = np.minimum(size, pitch) * .94
            widths[axis] = min(pitch * .17, size[axis]/3)
            splats(pts + center, np.array(color)*light, widths)

    # An undulating track, alternating kerbs and long cast shadows.
    x, y = np.meshgrid(grid(-14, 21, .052), grid(-10, 12, .052))
    x, y = x.ravel(), y.ravel()
    offset = abs(y - lane(x))
    asphalt = np.where((offset < 2.5)[:, None], [67, 82, 93], [28, 54, 68]).astype(float)
    asphalt[(offset > 2.14) & (offset < 2.25)] = [217, 232, 221]
    kerb = (offset > 2.45) & (offset < 2.93)
    asphalt[kerb] = np.where((x[kerb] % 1.1 < .55)[:, None], [251, 94, 43], [216, 213, 185])
    asphalt[(offset < .055) & (x % .95 < .47)] = [211, 218, 208]
    stripe = (offset < 2.14) & (abs(x+1.15) < .32)
    asphalt[stripe] = np.where(((np.floor((x[stripe]+1.15)/.32)
                                 + np.floor(y[stripe]/.32)) % 2 == 0)[:, None],
                               [230, 229, 210], [21, 32, 45])
    gates = [0, 5, 10, 15]
    light = .97 + rng.normal(0, .064, len(x)) + .07*np.cos(y*1.18)
    for pos in gates:
        dy = y - lane(pos)
        light[(abs(x-pos-2.25) < .16) & (abs(dy-1.2) < 2.1)] *= .62
        for side in (-1, 1):
            light[(abs(dy - side*1.92 - .53*(x-pos)) < .14) & (x > pos) & (x < pos+2.25)] *= .62
    splats(np.stack([x, y, x*0], axis=1), asphalt*light[:, None], (.048, .048, .009))
    orange, snow, ink, ice = [250, 83, 26], [238, 235, 214], [20, 29, 42], [73, 222, 221]
    for i, pos in enumerate(gates):
        mid = lane(pos)
        hue = orange if i % 2 == 0 else ice
        for side in (-1, 1):
            yp = mid + side*1.92
            box(pos, yp, .15, .84, .7, .30, ink)
            box(pos, yp, 1.76, .31, .30, 3., hue, .044)
            box(pos-.175, yp-.105*side, 1.75, .055, .055, 2.85, snow, .032)
            for j in range(3):
                box(pos-.19, yp, .52+j*.18, .04, .32, .075, ink, .034)
        box(pos, mid, 3.28, .34, 4.17, .34, hue, .043)
        box(pos-.18, mid, 3.15, .045, 3.63, .038, snow, .032)
        box(pos-.20, mid, 3.45, .12, 1.04, .69, ink, .038)
        # Seven-segment digits, first gate 01.
        for shift, seg in ((.22, "abcdef"), (-.22, ("bc", "abged", "abgcd", "fgbc")[i])):
            for label, uy, uz, horizontal in zip("abcdefg", (0,-1,-1,0,1,1,0),
                                                (2,1,-1,-2,-1,1,0), (1,0,0,1,0,0,1)):
                if label in seg:
                    box(pos-.27, mid+shift+uy*.118, 3.45+uz*.12, .02,
                        .218 if horizontal else .042, .042 if horizontal else .20, snow, .022)

    # Seating tiers, railings, light columns and back wall.
    box(4, 11, 4.8, 38, .4, 9.6, [31, 44, 63], .125)
    box(20, 0, 4.8, .4, 23, 9.6, [45, 63, 76], .125)
    for i in range(8):
        z, yp = .42*i, 5.25+.67*i
        box(4, yp, z+.19, 35, .68, .41, [54, 76, 89], .103)
        for x0 in np.arange(-12., 19., .59):
            if x0 % 5.31 < .7:
                continue
            color = (snow if (i + int(x0/.59)) % 9 < 2 else
                     [192, 72, 37] if i < 3 else [65, 126, 145])
            box(x0, yp, z+.58, .45, .18, .35, color, .11)
    for col in np.arange(-13, 20, 2.65):
        box(col, 10.67, 5.7, .19, .36, 7.8, ink, .1)
        box(col, 10.42, 5.35, .065, .06, 2., ice, .047)
        box(col, 4.64, .65, .055, .055, 1.30, [175, 184, 191], .042)
        box(19.65, col/2, 4, .12, .16, 8, ink, .1)
    for z in (1.31, .96):
        box(4, 4.64, z, 35, .062, .063, snow, .047)
    for y0 in (-2, 2, 6, 9):
        box(3, y0, 7.3, 35, .36, .56, ink, .14)
        box(3, y0-.17, 7.02, 35, .16, .09, snow, .069)
    box(2, 0, 8, 38, 23, .2, [35, 52, 68], .23)
    return ply.Cloud(np.concatenate(parts), 0)


def views(holdout):
    # Include low passes and oblique views, with no shared camera poses.
    count = 8 if holdout else 72
    t = (np.arange(count) + (.47 if holdout else 0)) / count
    records = []
    for a in 2*np.pi*t:
        eye = [-5.4+.8*np.sin(2*a), -3.9+3.6*np.sin(a), 2.65+1.65*np.cos(a)]
        records.append((eye, [1.15, .19, 1.59], [0, 0, 1]))
    return cameras.make_views(records, 43, 864, 576, 1., 5, .05, 100)
