"""Tiling materials described for MaterialCraft, from ArtCraft. No AI and no input images.

Version 0.5.0 of the program has only basic nodes and no ready material, so the graphs are built here.
"""

from __future__ import annotations

import math

from meshmind.artcraft.graph import F1, F4, G

OUT = {"basecolor": 2, "normal": 4, "roughness": 6, "metallic": 8, "height": 10, "ambientocclusion": 12}
TAU = 6.283185307


class Builder:
    def __init__(s, color=None, wear=0.5, seed=0):
        s.steps, s.next, s.lat = [], 13, {}
        s.color, s.wear, s.seed = color, wear * 2.0, seed
        s.metallic = None

    def tint(s, reference):
        """Function that moves the colors of a recipe from its usual tone to the one asked for."""
        if s.color is None:
            return lambda srgb: srgb
        ratio = [lin(wanted) / lin(usual) for wanted, usual in zip(s.color, reference)]

        def tone(srgb):
            moved = [lin(v) * r for v, r in zip(srgb, ratio)]
            # A light that does not fit is lowered as a whole, or it would change hue.
            fit = min(1.0, lin(238) / max(moved))
            return tuple(unlin(v * fit) for v in moved)

        return tone

    def add(s, defn, params, inputs=(), fmt="u16", size=None):
        i = s.next
        s.next += 1
        s.steps.append({"id": "graph.node.add", "params": {"def": defn, "params": params}})
        base = {"id": i, "format": fmt}
        if size:
            base.update(sizeMode="absolute", size=[int(math.log2(v)) for v in size])
        s.steps.append({"id": "graph.node.base", "params": base})
        for n, src in enumerate(inputs):
            port = "input" if defn == "normal" else f"input{n}"
            s.steps.append({"id": "graph.connect", "params": {"from": src, "to": i, "toPort": port}})
        return i

    def pp(s, fn, inputs=(), color=True, size=None):
        """fn(g, ctx) -> output expression"""
        g = G()
        ctx = Ctx(g, inputs)
        out = fn(g, ctx)
        return s.add("pixel_processor", {"color_mode": {"t": "bool", "v": color},
                     "function": {"t": "function", "v": g.graph(out)}}, ctx.inputs, size=size)

    def lattice(s, fx, fy, seed=0):
        """fx*fy image of 4 independent random values per texel (node-id returned)"""
        key = (fx, fy, seed)
        if key not in s.lat:
            def fn(g, c):
                x, y = g.pos()
                ix, iy = g.floor(x * fx), g.floor(y * fy)
                return g.rgba(*[g.hash(ix, iy, (seed + s.seed * 23) * 4 + k + 1) for k in range(4)])
            s.lat[key] = s.pp(fn, size=(fx, fy))
        return s.lat[key]

    def output(s, name, node):
        s.steps.append({"id": "graph.connect", "params": {"from": node, "to": OUT[name]}})


class Ctx:
    """per pixel-processor helpers that need input images"""
    def __init__(s, g, inputs):
        s.g, s.inputs = g, list(inputs)

    def slot(s, node):
        if node not in s.inputs:
            s.inputs.append(node)
        return s.inputs.index(node)

    def tex(s, node, x, y, linear=True):
        g = s.g
        v = g.node("samplecol", F4, [g.vec2(x, y)], {"t": "int4", "v": [s.slot(node), int(linear), 0, 0]})
        return [g.node("swizzle1", F1, [v], {"t": "int", "v": k}) for k in range(4)]

    def noise(s, b, x, y, fx, fy, seed=0, ch=0):
        """tileable value noise: one bilinear fetch from an fx*fy random lattice"""
        g = s.g
        def axis(p, f):
            p = p * f
            i = g.floor(p)
            t = p - i
            return (i + t * t * (3.0 - 2.0 * t) + 0.5) / f
        return s.tex(b.lattice(fx, fy, seed), axis(x, float(fx)), axis(y, float(fy)))[ch]

    def fbm(s, b, x, y, fx, fy, octaves, seed=0, ch=0, gain=0.5):
        total, amp, norm = s.g.c(0.0), 1.0, 0.0
        for o in range(octaves):
            total = total + s.noise(b, x, y, fx << o, fy << o, seed, ch) * amp
            norm += amp
            amp *= gain
        return total / norm


def lin(c):
    """sRGB 0..255 -> linear (export converts basecolor back to sRGB)"""
    v = c / 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def unlin(v):
    return 255.0 * (v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)


def ramp(g, t, stops):
    """piecewise-linear color ramp; stops = [(pos, (r,g,b) sRGB)] -> linear rgb"""
    col = [g.c(lin(v)) for v in stops[0][1]]
    for (p0, _), (p1, c1) in zip(stops, stops[1:]):
        k = g.clamp((t - p0) / (p1 - p0))
        col = [g.lerp(col[i], lin(c1[i]), k) for i in range(3)]
    return col


def mix(g, col, srgb, k):
    return [g.lerp(col[i], lin(srgb[i]), k) for i in range(3)]


def ambient_occlusion(b, height, radii_px, strength):
    def fn(g, c):
        x, y = g.pos()
        h = c.tex(height, x, y)[0]
        occ = g.c(0.0)
        for r in radii_px:
            for k in range(8):
                a = (k + 0.5 * (radii_px.index(r) % 2)) * TAU / 8
                q = c.tex(height, x + r / 1024 * math.cos(a), y + r / 1024 * math.sin(a))[0]
                occ = occ + g.clamp((q - h) * strength)
        return g.clamp(1.0 - occ / (8.0 * len(radii_px)), 0.0, 1.0)
    return b.pp(fn, [height], color=False)


# ---------------------------------------------------------------- wood -------
def wood(b):
    ROWS = 5

    def layout(g, c):
        """R = height profile of board (0 in joints), G = board-local v, B = board tone, A = butt-end factor"""
        x, y = g.pos()
        wob = (c.noise(b, x, y, 16, 16, 1) - 0.5) * 0.006
        yy = y + wob
        yy = yy - g.floor(yy)
        row = g.floor(yy * ROWS)
        v = yy * ROWS - row
        rnd = c.tex(b.lattice(8, 4, 9), (row + 0.5) / 8, 0.125, False)
        cut = rnd[0]                         # butt joint position along x
        dx = x - cut + (c.noise(b, x, y, 8, 64, 2) - 0.5) * 0.008
        dx = dx - g.floor(dx + 0.5)          # wrapped distance -0.5..0.5
        edge_v = g.min(v, 1.0 - v) / ROWS    # distance to long joint, in uv
        edge = g.min(edge_v, g.abs(dx))
        chip = c.fbm(b, x, y, 32, 32, 3, 3)
        e = edge - g.max(chip - 0.55, 0.0) * 0.022
        prof = g.smooth(0.0022, 0.012, e)
        tone = g.frac(rnd[1])
        return g.rgba(prof, v, tone, g.smooth(0.0, 0.05, g.abs(dx)))

    L = b.pp(layout)

    def grain(g, c):
        """R = growth-ring lines, G = fine fibres, B = pores/cracks, A = knot"""
        x, y = g.pos()
        lay = c.tex(L, x, y)
        row = g.floor(y * ROWS)
        v = lay[1]
        rnd = c.tex(b.lattice(8, 4, 9), (row + 0.5) / 8, 0.375, False)
        xx = x + rnd[0]
        # one knot per board
        kx = xx - rnd[1]
        kx = kx - g.floor(kx + 0.5)
        ky = (v - (0.3 + 0.4 * rnd[2])) / ROWS
        kr = g.sqrt(kx * kx * 0.22 + ky * ky)
        has = g.smooth(0.04, 0.08, rnd[3])
        bend = g.pow(g.c(2.718), (kr * kr) * -700.0) * has
        warp = (c.fbm(b, xx, y, 4, 16, 3, 4) - 0.5) * 1.9 + (c.noise(b, xx, y, 16, 64, 5) - 0.5) * 0.35
        side = ky / (g.abs(ky) + 0.004)
        rings = v * (5.0 + rnd[2] * 3.0) + warp * 1.6 - bend * side * 1.7 + rnd[1] * 7.0
        t = g.frac(rings)
        line = g.smooth(0.0, 0.62, t) * (1.0 - g.smooth(0.72, 0.98, t))
        line = line * (0.55 + 0.45 * c.noise(b, xx, y, 8, 32, 6))
        knot_core = (1.0 - g.smooth(0.013, 0.026, kr + (c.noise(b, x, y, 64, 64, 7) - 0.5) * 0.008)) * has
        knot_ring = 0.5 + 0.5 * g.sin(kr * 520.0)
        knot = g.clamp(knot_core * (0.85 + 0.15 * knot_ring) + bend * knot_ring * 0.55)
        yw = y + warp * 0.012 - bend * side * 0.02
        fib = c.noise(b, xx, yw, 16, 512, 8) * 0.6 + c.noise(b, xx, yw, 64, 256, 10) * 0.4
        pore = g.smooth(0.70, 0.82, c.noise(b, xx, yw, 64, 512, 11))
        crack_n = c.noise(b, xx, yw, 8, 128, 12)
        crack = g.smooth(0.77, 0.86, crack_n) * g.smooth(0.45, 0.65, c.noise(b, xx, y, 16, 16, 13))
        return g.rgba(line, fib, g.max(pore * 0.55, crack), knot)

    N = b.pp(grain, [L])

    def wearmap(g, c):
        """R = large blotches, G = scuffs, B = edge wear, A = dirt"""
        x, y = g.pos()
        lay = c.tex(L, x, y)
        blot = c.fbm(b, x, y, 4, 4, 5, 14)
        scuff = g.smooth(0.55, 0.78, c.fbm(b, x, y, 16, 32, 4, 15))
        near = (1.0 - g.smooth(0.3, 1.0, lay[0])) * g.smooth(0.0, 0.2, lay[0])
        rim = g.min(lay[1], 1.0 - lay[1])
        ew = (1.0 - g.smooth(0.03, 0.16, rim)) * g.smooth(0.45, 0.7, c.fbm(b, x, y, 8, 32, 4, 16))
        dirt = g.smooth(0.42, 0.72, c.fbm(b, x, y, 8, 8, 5, 17))
        return g.rgba(blot, g.clamp(scuff * b.wear), g.clamp((ew + near * 0.5) * b.wear), g.clamp(dirt * b.wear))

    W = b.pp(wearmap, [L])
    tone = b.tint(USUAL["wood"])

    def color(g, c):
        x, y = g.pos()
        lay, gr, w = c.tex(L, x, y), c.tex(N, x, y), c.tex(W, x, y)
        t = g.clamp(0.5 + (lay[2] - 0.5) * 0.8 + (w[0] - 0.5) * 1.1 + (gr[1] - 0.5) * 0.7)
        col = ramp(g, t, [(0.0, tone((52, 31, 19))), (0.35, tone((74, 45, 26))), (0.65, tone((96, 60, 34))), (1.0, tone((123, 83, 49)))])
        col = mix(g, col, tone((34, 18, 9)), gr[0] * 0.85)
        col = mix(g, col, tone((31, 17, 10)), gr[2] * 0.8)
        col = mix(g, col, tone((20, 10, 5)), gr[3] * 0.95)
        col = mix(g, col, tone((150, 110, 72)), w[2] * 0.6)
        col = mix(g, col, tone((122, 88, 60)), w[1] * 0.11)
        col = mix(g, col, tone((40, 29, 20)), w[3] * 0.38)
        grime = 1.0 - g.smooth(0.25, 1.0, lay[0])
        col = mix(g, col, tone((17, 10, 6)), grime * 0.85)
        return g.rgba(*col)

    b.output("basecolor", b.pp(color, [L, N, W]))

    def height(g, c):
        x, y = g.pos()
        lay, gr, w = c.tex(L, x, y), c.tex(N, x, y), c.tex(W, x, y)
        surf = 0.66 + (lay[2] - 0.5) * 0.08 + (w[0] - 0.5) * 0.10
        surf = surf - gr[0] * 0.045 + (gr[1] - 0.5) * 0.05 - gr[2] * 0.09 - gr[3] * 0.02 - w[2] * 0.04
        return g.clamp(g.lerp(0.18, surf, lay[0]))

    H = b.pp(height, [L, N, W], color=False)
    b.output("height", H)
    b.output("normal", b.add("normal", {"intensity": 5.0, "opengl": True, "height_alpha": False}, [H]))

    def rough(g, c):
        x, y = g.pos()
        lay, gr, w = c.tex(L, x, y), c.tex(N, x, y), c.tex(W, x, y)
        r = 0.58 + (w[0] - 0.5) * 0.25 + gr[0] * 0.06 + gr[2] * 0.15 + w[3] * 0.16 - w[2] * 0.10
        r = r + (gr[1] - 0.5) * 0.14 + w[1] * 0.10
        return g.clamp(g.lerp(0.92, r, lay[0]))

    b.output("roughness", b.pp(rough, [L, N, W], color=False))
    b.output("ambientocclusion", ambient_occlusion(b, H, [4, 10, 22], 2.6))


# --------------------------------------------------------------- metal -------
def metal(b):
    def cells(c, x, y, n, seed):
        """soft-min distance to jittered points of a tileable n*n grid, in cell units"""
        g = c.g
        jit = b.lattice(n, n, seed)  # n must be a power of two
        px, py = x * n, y * n
        ix, iy = g.floor(px), g.floor(py)
        acc = g.c(0.0)
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                cx, cy = ix + float(ox), iy + float(oy)
                r = c.tex(jit, (cx + 0.5) / n, (cy + 0.5) / n, False)
                dx, dy = cx + 0.15 + r[0] * 0.7 - px, cy + 0.15 + r[1] * 0.7 - py
                d = g.sqrt(dx * dx + dy * dy) * (0.85 + r[2] * 0.35)
                acc = acc + g.pow(g.c(2.718), d * -9.0)
        return g.max(g.f1("log", acc) * (-1.0 / 9.0), 0.0)

    def forge(g, c):
        """R = hammered relief, G = grain/pitting, B = blotches, A = scratches"""
        x, y = g.pos()
        wx = x + (c.noise(b, x, y, 16, 16, 1) - 0.5) * 0.035
        wy = y + (c.noise(b, x, y, 16, 16, 2) - 0.5) * 0.035
        d1 = cells(c, wx, wy, 8, 3)
        d2 = cells(c, wx, wy, 16, 4)
        dent = g.clamp(d1 * d1 * 1.45) * 0.84 + g.clamp(d2 * d2 * 1.2) * 0.16
        fine = c.fbm(b, x, y, 64, 64, 3, 5)
        pit = g.smooth(0.80, 0.94, c.noise(b, x, y, 256, 256, 6)) * g.smooth(0.50, 0.75, c.noise(b, x, y, 16, 16, 7))
        blot = c.fbm(b, x, y, 4, 4, 6, 8)
        u, v = x * 1.0, y * 1.0
        s1 = g.smooth(0.86, 0.93, c.noise(b, u + v, v - u + (c.noise(b, x, y, 8, 8, 9) - 0.5) * 0.05, 8, 256, 10))
        s2 = g.smooth(0.87, 0.94, c.noise(b, u - v, u + v, 16, 256, 11))
        scr = g.max(s1 * g.smooth(0.65, 0.8, c.noise(b, x, y, 8, 8, 12)),
                    s2 * g.smooth(0.68, 0.82, c.noise(b, x, y, 8, 8, 13)))
        return g.rgba(dent, g.clamp(fine - pit * 0.6 + 0.0), blot, scr)

    F = b.pp(forge)

    def wearmap(g, c):
        """R = worn bright metal, G = pit mask, B = rust tint, A = mottling"""
        x, y = g.pos()
        f = c.tex(F, x, y)
        patch = c.fbm(b, x, y, 8, 8, 6, 14, gain=0.62)
        w_grain = c.fbm(b, x, y, 64, 64, 3, 18)
        ridge = g.smooth(0.28, 0.75, f[0])
        broken = patch * 0.55 + w_grain * 0.45                      # broken-up, scratchy wear edges
        high = g.smooth(0.20, 0.62, f[0])                           # tops of the hammer ridges
        worn = g.clamp(high * (0.04 + 0.96 * g.smooth(0.44, 0.62, broken)) + g.smooth(0.62, 0.76, broken) * 0.2)
        pit = 1.0 - g.smooth(0.12, 0.34, f[1])
        rust = g.smooth(0.62, 0.84, c.fbm(b, x, y, 8, 8, 6, 15, gain=0.6)) * (1.0 - ridge * 0.7)
        mott = c.fbm(b, x, y, 32, 32, 4, 16, gain=0.65)
        return g.rgba(worn, g.clamp(pit * b.wear), g.clamp(rust * b.wear), mott)

    W = b.pp(wearmap, [F])
    tone = b.tint(USUAL["metal"])

    def color(g, c):
        x, y = g.pos()
        f, w = c.tex(F, x, y), c.tex(W, x, y)
        t = g.clamp(0.42 + (f[2] - 0.5) * 0.6 + (w[3] - 0.5) * 0.55 + (f[1] - 0.5) * 0.5 + (f[0] - 0.25) * 0.55)
        col = ramp(g, t, [(0.0, tone((36, 36, 37))), (0.5, tone((57, 56, 57))), (1.0, tone((82, 80, 78)))])
        col = mix(g, col, (88, 56, 39), w[2] * 0.45)
        col = mix(g, col, tone((122, 118, 113)), w[0] * 0.75)
        col = mix(g, col, tone((122, 117, 112)), f[3] * 0.25)
        col = mix(g, col, tone((30, 26, 24)), w[1] * 0.45)
        return g.rgba(*col)

    b.output("basecolor", b.pp(color, [F, W]))

    def height(g, c):
        x, y = g.pos()
        f, w = c.tex(F, x, y), c.tex(W, x, y)
        h = 0.22 + f[0] * 0.66 + (f[2] - 0.5) * 0.14 + (f[1] - 0.5) * 0.028 - w[1] * 0.025 - f[3] * 0.012
        return g.clamp(h)

    H = b.pp(height, [F, W], color=False)
    b.output("height", H)
    b.output("normal", b.add("normal", {"intensity": 10.0, "opengl": True, "height_alpha": False}, [H]))

    def rough(g, c):
        x, y = g.pos()
        f, w = c.tex(F, x, y), c.tex(W, x, y)
        r = 0.58 + (w[3] - 0.5) * 0.30 - (f[0] - 0.3) * 0.15 + (f[2] - 0.5) * 0.18 + w[2] * 0.22 - w[0] * 0.24 - f[3] * 0.16 + w[1] * 0.18
        return g.clamp(r, 0.2, 0.95)

    b.output("roughness", b.pp(rough, [F, W], color=False))

    def metalness(g, c):
        x, y = g.pos()
        w = c.tex(W, x, y)
        return g.clamp(0.92 + w[0] * 0.08 - w[2] * 0.35 - w[1] * 0.25)

    b.output("metallic", b.pp(metalness, [W], color=False))
    b.output("ambientocclusion", ambient_occlusion(b, H, [8, 22, 48], 3.0))
    b.metallic = True


# --------------------------------------------------------------- stone -------
def stone(b):
    def rock(g, c):
        """R = relief, G = grain, B = blotches, A = cracks"""
        x, y = g.pos()
        wx = x + (c.fbm(b, x, y, 4, 4, 3, 1) - 0.5) * 0.12
        wy = y + (c.fbm(b, x, y, 4, 4, 3, 2) - 0.5) * 0.12
        big = c.fbm(b, wx, wy, 4, 4, 5, 3)
        # Chipped faces: folds of the noise give edges, as in split rock.
        fold = 1.0 - g.abs(c.fbm(b, wx, wy, 8, 8, 4, 4) * 2.0 - 1.0) * 2.2
        relief = g.clamp(big * 0.75 + g.clamp(fold) * 0.28)
        grain = c.fbm(b, x, y, 64, 64, 4, 5, gain=0.65)
        line = g.abs(c.fbm(b, wx, wy, 4, 4, 5, 6) - 0.5)
        crack = (1.0 - g.smooth(0.0, 0.010, line)) * g.smooth(0.50, 0.66, c.fbm(b, x, y, 4, 4, 3, 7))
        return g.rgba(relief, grain, c.fbm(b, x, y, 4, 4, 5, 8), crack)

    R = b.pp(rock)

    def wearmap(g, c):
        """R = worn edges, G = dirt in the hollows, B = lichen, A = pits"""
        x, y = g.pos()
        r = c.tex(R, x, y)
        broken = c.fbm(b, x, y, 16, 16, 4, 9)
        worn = g.smooth(0.62, 0.80, r[0]) * g.smooth(0.40, 0.60, broken)
        dirt = 1.0 - g.smooth(0.34, 0.56, r[0])
        lichen = g.smooth(0.60, 0.68, c.fbm(b, x, y, 8, 8, 6, 10, gain=0.6)) * g.smooth(0.45, 0.6, broken)
        pit = g.smooth(0.72, 0.84, c.noise(b, x, y, 128, 128, 11))
        return g.rgba(g.clamp(worn * b.wear), g.clamp(dirt * b.wear), g.clamp(lichen * (b.wear - 0.6)), pit)

    W = b.pp(wearmap, [R])
    tone = b.tint(USUAL["stone"])

    def color(g, c):
        x, y = g.pos()
        r, w = c.tex(R, x, y), c.tex(W, x, y)
        t = g.clamp(0.5 + (r[2] - 0.5) * 1.3 + (r[1] - 0.5) * 0.9 + (r[0] - 0.5) * 0.35)
        col = ramp(g, t, [(0.0, tone((84, 81, 76))), (0.5, tone((122, 118, 110))), (1.0, tone((160, 155, 145)))])
        col = mix(g, col, tone((186, 181, 170)), w[0] * 0.5)
        col = mix(g, col, tone((62, 57, 50)), w[1] * 0.5)
        col = mix(g, col, (122, 124, 78), w[2] * 0.7)
        col = mix(g, col, tone((58, 54, 49)), w[3] * 0.4)
        col = mix(g, col, tone((34, 31, 28)), r[3] * 0.85)
        return g.rgba(*col)

    b.output("basecolor", b.pp(color, [R, W]))

    def height(g, c):
        x, y = g.pos()
        r, w = c.tex(R, x, y), c.tex(W, x, y)
        return g.clamp(0.12 + r[0] * 0.8 + (r[1] - 0.5) * 0.07 - w[3] * 0.03 - r[3] * 0.10)

    H = b.pp(height, [R, W], color=False)
    b.output("height", H)
    b.output("normal", b.add("normal", {"intensity": 9.0, "opengl": True, "height_alpha": False}, [H]))

    def rough(g, c):
        x, y = g.pos()
        r, w = c.tex(R, x, y), c.tex(W, x, y)
        return g.clamp(0.82 + (r[1] - 0.5) * 0.2 - w[0] * 0.12 + w[1] * 0.08, 0.5, 0.98)

    b.output("roughness", b.pp(rough, [R, W], color=False))
    b.output("ambientocclusion", ambient_occlusion(b, H, [6, 16, 36], 2.6))


# -------------------------------------------------------------- fabric -------
def fabric(b):
    THREADS = 64

    def weave(g, c):
        """R = height of the threads, G = thread tone, B = blotches, A = worn"""
        x, y = g.pos()
        wx = x + (c.fbm(b, x, y, 8, 8, 3, 1) - 0.5) * 0.010
        wy = y + (c.fbm(b, x, y, 8, 8, 3, 2) - 0.5) * 0.010
        u, v = wx * THREADS, wy * THREADS
        iu, iv = g.floor(u), g.floor(v)
        fu, fv = u - iu, v - iv
        side = g.floor((iu + iv) * 0.5) * -2.0 + (iu + iv)      # 0 or 1: which thread is on top
        across = g.sqrt(g.clamp(1.0 - (fu * 2.0 - 1.0) * (fu * 2.0 - 1.0)))
        along = g.sqrt(g.clamp(1.0 - (fv * 2.0 - 1.0) * (fv * 2.0 - 1.0)))
        warp, weft = across * (0.45 + 0.55 * along), along * (0.45 + 0.55 * across)
        # Each thread has its own thickness and tone.
        a = c.tex(b.lattice(THREADS, 4, 3), (iu + 0.5) / THREADS, 0.125, False)
        o = c.tex(b.lattice(THREADS, 4, 4), (iv + 0.5) / THREADS, 0.125, False)
        height = g.lerp(warp * (0.8 + a[0] * 0.2), weft * (0.8 + o[0] * 0.2), side)
        fibre = g.lerp(c.noise(b, x, y, 512, 64, 5), c.noise(b, x, y, 64, 512, 6), side)
        tone = g.lerp(a[1], o[1], side) * 0.6 + fibre * 0.4
        worn = g.smooth(0.54, 0.74, c.fbm(b, x, y, 4, 4, 5, 7))
        return g.rgba(g.clamp(height + (fibre - 0.5) * 0.14), tone, c.fbm(b, x, y, 4, 4, 5, 8), g.clamp(worn * b.wear))

    F = b.pp(weave)
    tone = b.tint(USUAL["fabric"])

    def color(g, c):
        x, y = g.pos()
        f = c.tex(F, x, y)
        t = g.clamp(0.5 + (f[1] - 0.5) * 0.9 + (f[2] - 0.5) * 0.6)
        col = ramp(g, t, [(0.0, tone((112, 92, 66))), (0.5, tone((148, 125, 92))), (1.0, tone((182, 158, 121)))])
        col = mix(g, col, tone((60, 47, 32)), (1.0 - g.smooth(0.1, 0.6, f[0])) * 0.75)
        col = mix(g, col, tone((186, 165, 131)), f[3] * 0.22)
        return g.rgba(*col)

    b.output("basecolor", b.pp(color, [F]))

    def height(g, c):
        x, y = g.pos()
        f = c.tex(F, x, y)
        return g.clamp(0.15 + f[0] * 0.7)

    H = b.pp(height, [F], color=False)
    b.output("height", H)
    b.output("normal", b.add("normal", {"intensity": 2.5, "opengl": True, "height_alpha": False}, [H]))
    b.output("roughness", b.pp(lambda g, c: g.clamp(0.94 - c.tex(F, *g.pos())[3] * 0.10), [F], color=False))
    b.output("ambientocclusion", ambient_occlusion(b, H, [3, 6, 10], 1.2))


# Mean color of each recipe, in sRGB: what the color asked for replaces.
USUAL = {"wood": (78, 51, 30), "metal": (61, 59, 59), "stone": (117, 113, 105), "fabric": (148, 125, 92)}
RECIPES = {"wood": wood, "metal": metal, "stone": stone, "fabric": fabric}
# Meters covered by one repetition.
TILE_SIZE_M = {"wood": 0.7, "metal": 0.4, "stone": 1.0, "fabric": 0.12}


def build_steps(material, color=None, wear=0.5, seed=0):
    """Commands for `materialcraft-cli batch`, over the pbr template."""
    b = Builder(color, wear, seed)
    RECIPES[material](b)
    # Nodes of the template that were replaced.
    unused = [1, 3, 5, 9, 11] + ([7] if b.metallic else [])
    b.steps.append({"id": "edit.delete", "params": {"ids": unused}})
    return b.steps
