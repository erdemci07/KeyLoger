from __future__ import annotations
import struct


def _samples(frames: bytes, sw: int = 2):
    if sw != 2:
        raise ValueError("only 16-bit PCM supported by fallback")
    return list(struct.unpack("<" + "h" * (len(frames) // 2), frames)) if frames else []


def _pack(vals):
    vals = [builtins_max(-32768, builtins_min(32767, int(v))) for v in vals]
    return struct.pack("<" + "h" * len(vals), *vals) if vals else b""


def max(frames, sw):
    vals = _samples(frames, sw)
    return builtins_max((abs(v) for v in vals), default=0)


def avg(frames, sw):
    vals = _samples(frames, sw)
    return int(sum(vals) / len(vals)) if vals else 0


def bias(frames, sw, b):
    return _pack([v + b for v in _samples(frames, sw)])


def mul(frames, sw, factor):
    return _pack([v * factor for v in _samples(frames, sw)])


def add(a, b, sw):
    av = _samples(a, sw)
    bv = _samples(b, sw)
    n = min(len(av), len(bv))
    return _pack([av[i] + bv[i] for i in range(n)])


def tomono(frames, sw, lf, rf):
    vals = _samples(frames, sw)
    out = []
    for i in range(0, len(vals) - 1, 2):
        out.append(vals[i] * lf + vals[i + 1] * rf)
    return _pack(out)


def tostereo(frames, sw, lf, rf):
    out = []
    for v in _samples(frames, sw):
        out.extend([v * lf, v * rf])
    return _pack(out)


builtins_max = (
    __builtins__["max"] if isinstance(__builtins__, dict) else __builtins__.max
)
builtins_min = (
    __builtins__["min"] if isinstance(__builtins__, dict) else __builtins__.min
)
