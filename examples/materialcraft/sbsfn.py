"""Tiny builder: Python expressions -> MaterialCraft function graph (JSON for graph.node.param)."""
F1, F2, F3, F4, INT = 256, 512, 1024, 2048, 16

class G:
    def __init__(s):
        s.nodes, s.memo = [], {}

    def node(s, op, ty, inputs=(), value=None):
        key = (op, ty, tuple(i.id for i in inputs), repr(value))
        if key not in s.memo:
            n = {"id": len(s.nodes) + 1, "op": op, "type_code": ty, "inputs": [i.id for i in inputs],
                 "pos": [0.0, 0.0]}
            if value is not None:
                n["value"] = value
            s.nodes.append(n)
            s.memo[key] = E(s, n["id"], ty)
        return s.memo[key]

    def c(s, v):
        return v if isinstance(v, E) else s.node("const_float1", F1, value={"t": "float", "v": float(v)})

    def pos(s):
        p = s.node("get_float2", F2, value={"t": "text", "v": "$pos"})
        return s.node("swizzle1", F1, [p], {"t": "int", "v": 0}), s.node("swizzle1", F1, [p], {"t": "int", "v": 1})

    def f1(s, op, *a):
        return s.node(op, F1, [s.c(x) for x in a])

    def floor(s, a): return s.f1("floor", a)
    def abs(s, a): return s.f1("abs", a)
    def sin(s, a): return s.f1("sin", a)
    def sqrt(s, a): return s.f1("sqrt", a)
    def pow(s, a, b): return s.f1("pow", a, b)
    def min(s, a, b): return s.f1("min", a, b)
    def max(s, a, b): return s.f1("max", a, b)
    def lerp(s, a, b, t): return s.f1("lerp", a, b, t)
    def frac(s, a): return a - s.floor(a)
    def wrap(s, a, m): return a - s.floor((a + 0.001) / m) * m  # integer lattice wrap
    def clamp(s, a, lo=0.0, hi=1.0): return s.min(s.max(a, lo), hi)
    def smooth(s, e0, e1, x):
        t = s.clamp((s.c(x) - e0) / (s.c(e1) - e0))
        return t * t * (3.0 - 2.0 * t)

    def vec2(s, a, b): return s.node("vector2", F2, [s.c(a), s.c(b)])
    def rgba(s, r, g, b, a=1.0):
        v3 = s.node("vector3", F3, [s.vec2(r, g), s.c(b)])
        return s.node("vector4", F4, [v3, s.c(a)])

    def sample(s, image, x, y):
        """color sample of input image -> [r, g, b, a]"""
        v = s.node("samplecol", F4, [s.vec2(x, y)], {"t": "int4", "v": [image, 0, 0, 0]})
        return [s.node("swizzle1", F1, [v], {"t": "int", "v": i}) for i in range(4)]

    def gray(s, image, x, y):
        return s.node("samplelum", F1, [s.vec2(x, y)], {"t": "int4", "v": [image, 0, 0, 0]})

    # periodic noise ----------------------------------------------------------
    def hash(s, x, y, seed):
        ax = s.frac((x + seed * 17.0) * 0.1031)
        ay = s.frac((y + seed * 31.0) * 0.1030)
        az = s.frac((x + seed * 47.0) * 0.0973)
        d = ax * (ay + 33.33) + ay * (az + 33.33) + az * (ax + 33.33)
        ax, ay, az = ax + d, ay + d, az + d
        return s.frac((ax + ay) * az)

    def vnoise(s, x, y, fx, fy, seed):
        """value noise, x,y in 0..1 texture space, fx,fy integer periods -> tileable"""
        px, py = x * float(fx), y * float(fy)
        ix, iy = s.floor(px), s.floor(py)
        tx, ty = px - ix, py - iy
        tx, ty = tx * tx * (3.0 - 2.0 * tx), ty * ty * (3.0 - 2.0 * ty)
        x0, x1 = s.wrap(ix, float(fx)), s.wrap(ix + 1.0, float(fx))
        y0, y1 = s.wrap(iy, float(fy)), s.wrap(iy + 1.0, float(fy))
        a = s.lerp(s.hash(x0, y0, seed), s.hash(x1, y0, seed), tx)
        b = s.lerp(s.hash(x0, y1, seed), s.hash(x1, y1, seed), tx)
        return s.lerp(a, b, ty)

    def fbm(s, x, y, fx, fy, seed, octaves, gain=0.5):
        total, amp, norm = s.c(0.0), 1.0, 0.0
        for o in range(octaves):
            total = total + s.vnoise(x, y, fx << o, fy << o, seed + o * 7) * amp
            norm += amp
            amp *= gain
        return total / norm

    def graph(s, out):
        return {"nodes": s.nodes, "output": out.id}

class E:
    def __init__(s, g, i, ty):
        s.g, s.id, s.ty = g, i, ty
    def _op(s, op, a, b):
        return s.g.f1(op, a, b)
    def __add__(s, o): return s._op("add", s, o)
    def __radd__(s, o): return s._op("add", o, s)
    def __sub__(s, o): return s._op("sub", s, o)
    def __rsub__(s, o): return s._op("sub", o, s)
    def __mul__(s, o): return s._op("mul", s, o)
    def __rmul__(s, o): return s._op("mul", o, s)
    def __truediv__(s, o): return s._op("div", s, o)
