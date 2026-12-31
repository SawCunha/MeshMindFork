#!/usr/bin/env python3
"""Make tiling wood boards or wrought iron with MaterialCraft (ArtCraft). No AI and no input images.

  python build.py wood --cli /path/to/materialcraft-cli --out textures/wood --size 1024

Writes the maps, the editable graph (.sbs) and a .json with the arguments of material_from_textures.
Tested with MaterialCraft 0.5.0 on Linux x86_64: about 7 minutes for the wood on 2 cores.
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sbsfn import F1, F4, G

OUT = {"basecolor": 2, "normal": 4, "roughness": 6, "metallic": 8, "height": 10, "ambientocclusion": 12}
TAU = 6.283185307


class Builder:
    def __init__(s):
        s.steps, s.next, s.lat = [], 13, {}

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
                return g.rgba(*[g.hash(ix, iy, seed * 4 + k + 1) for k in range(4)])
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
        return g.rgba(blot, scuff, g.clamp(ew + near * 0.5), dirt)

    W = b.pp(wearmap, [L])

    def color(g, c):
        x, y = g.pos()
        lay, gr, w = c.tex(L, x, y), c.tex(N, x, y), c.tex(W, x, y)
        t = g.clamp(0.5 + (lay[2] - 0.5) * 0.8 + (w[0] - 0.5) * 1.1 + (gr[1] - 0.5) * 0.7)
        col = ramp(g, t, [(0.0, (52, 31, 19)), (0.35, (74, 45, 26)), (0.65, (96, 60, 34)), (1.0, (123, 83, 49))])
        col = mix(g, col, (34, 18, 9), gr[0] * 0.85)
        col = mix(g, col, (31, 17, 10), gr[2] * 0.8)
        col = mix(g, col, (20, 10, 5), gr[3] * 0.95)
        col = mix(g, col, (150, 110, 72), w[2] * 0.6)
        col = mix(g, col, (122, 88, 60), w[1] * 0.11)
        col = mix(g, col, (40, 29, 20), w[3] * 0.38)
        grime = 1.0 - g.smooth(0.25, 1.0, lay[0])
        col = mix(g, col, (17, 10, 6), grime * 0.85)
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
    b.metallic = 0.0


# ---------------------------------------------------------------- iron -------
def iron(b):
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
        return g.rgba(worn, pit, rust, mott)

    W = b.pp(wearmap, [F])

    def color(g, c):
        x, y = g.pos()
        f, w = c.tex(F, x, y), c.tex(W, x, y)
        t = g.clamp(0.42 + (f[2] - 0.5) * 0.6 + (w[3] - 0.5) * 0.55 + (f[1] - 0.5) * 0.5 + (f[0] - 0.25) * 0.55)
        col = ramp(g, t, [(0.0, (36, 36, 37)), (0.5, (57, 56, 57)), (1.0, (82, 80, 78))])
        col = mix(g, col, (88, 56, 39), w[2] * 0.45)
        col = mix(g, col, (122, 118, 113), w[0] * 0.75)
        col = mix(g, col, (122, 117, 112), f[3] * 0.25)
        col = mix(g, col, (30, 26, 24), w[1] * 0.45)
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

    def metal(g, c):
        x, y = g.pos()
        w = c.tex(W, x, y)
        return g.clamp(0.92 + w[0] * 0.08 - w[2] * 0.35 - w[1] * 0.25)

    b.output("metallic", b.pp(metal, [W], color=False))
    b.output("ambientocclusion", ambient_occlusion(b, H, [8, 22, 48], 3.0))
    b.metallic = None


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode or '"failed": null' not in p.stdout and cmd[1] == "batch":
        sys.exit(f"failed: {' '.join(map(str, cmd[:3]))}\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}")
    return p.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("material", choices=["wood", "iron"])
    ap.add_argument("--cli", default="materialcraft-cli")
    ap.add_argument("--size", type=int, default=1024)
    ap.add_argument("--out", type=pathlib.Path)
    a = ap.parse_args()
    out = (a.out or pathlib.Path("textures") / a.material).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sbs = out / f"{a.material}.sbs"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        run([a.cli, "new", "pbr", tmp / "base.sbs", "--size", "1024", "--name", a.material])
        b = Builder()
        {"wood": wood, "iron": iron}[a.material](b)
        keep_metal = b.metallic is not None
        unused = [1, 3, 5, 9, 11] + ([] if keep_metal else [7])
        b.steps.append({"id": "edit.delete", "params": {"ids": unused}})
        script = tmp / "batch.json"
        script.write_text(json.dumps({"open": str(tmp / "base.sbs"), "steps": b.steps, "save": str(sbs)}))
        run([a.cli, "batch", script])
        t = time.time()
        # 8-bit maps, then 16-bit height and normal over them
        run([a.cli, "export", sbs, out, "--size", str(a.size), "--depth", "8", "--pattern", "$(identifier)"])
        run([a.cli, "export", sbs, tmp / "hi", "--size", str(a.size), "--depth", "16", "--pattern", "$(identifier)"])
        shutil.copy(tmp / "hi" / "height.png", out / "height.png")
        shutil.copy(tmp / "hi" / "normal.png", out / "normal.png")
        maps = {"base_color": "basecolor", "normal": "normal", "roughness": "roughness", "metallic": "metallic"}
        (out / f"{a.material}.json").write_text(json.dumps({"material_from_textures": {
            "textures": {key: str(out / f"{name}.png") for key, name in maps.items()},
            "tile_size_m": {"wood": 0.7, "iron": 0.4}[a.material],
            "license_id": "own-work",
            "normal_convention": "opengl",
        }}, indent=2) + "\n")
        print(f"{a.material}: {a.size}px -> {out} in {time.time() - t:.0f}s")


if __name__ == "__main__":
    main()
