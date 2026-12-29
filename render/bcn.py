"""Small BC1/BC4 encoder (numpy). BC3 = BC4 alpha + BC1 colour, BC5 = two BC4."""
import numpy as np


def blocks(a):
    h, w = a.shape[:2]
    return a.reshape(h // 4, 4, w // 4, 4, -1).swapaxes(1, 2).reshape(h * w // 16, 16, -1)


def pack(index, bits):
    """16 small numbers per block into little-endian bytes."""
    v = (index.astype(np.uint64) << (np.arange(16, dtype=np.uint64) * bits)).sum(1, dtype=np.uint64)
    return v.astype('<u8').view(np.uint8).reshape(-1, 8)[:, :2 * bits]


def bc4(a):
    """a: h x w in 0..1. Eight levels between the block's extremes, one refinement."""
    b = blocks(np.clip(a, 0, 1).astype(np.float32))[..., 0] * 255
    best = None
    for shrink in (0, 1 / 32, 1 / 14):
        lo, hi = b.min(1), b.max(1); d = (hi - lo) * shrink
        hi, lo = np.rint(hi - d), np.rint(lo + d); same = hi <= lo; hi = np.where(same, np.minimum(lo + 1, 255), hi); lo = np.where(same & (lo >= 255), 254, lo)
        t = np.clip(np.rint((b - lo[:, None]) / (hi - lo)[:, None] * 7), 0, 7); e = ((lo[:, None] + (hi - lo)[:, None] * t / 7 - b) ** 2).sum(1)
        code = np.where(t == 7, 0, np.where(t == 0, 1, 8 - t)).astype(np.uint8)
        out = np.concatenate([np.stack([hi, lo], 1).astype(np.uint8), pack(code, 3)], 1)
        if best is None: best, err = out, e
        else: best = np.where((e < err)[:, None], out, best); err = np.minimum(e, err)
    return best


def _565(c):
    q = np.rint(np.clip(c, 0, 1) * (31, 63, 31)).astype(np.int32)
    return (q[:, 0] << 11) | (q[:, 1] << 5) | q[:, 2]


def _un(v):
    r, g, b = v >> 11, (v >> 5) & 63, v & 31
    return np.stack([(r << 3 | r >> 2), (g << 2 | g >> 4), (b << 3 | b >> 2)], 1) / 255.


def bc1(a):
    """a: h x w x 3 in 0..1. Principal axis, then two least-squares rounds."""
    b = blocks(np.clip(a, 0, 1).astype(np.float32)); m = b.mean(1, keepdims=True); d = b - m; cov = np.einsum('nki,nkj->nij', d, d)
    ax = np.ones((len(b), 3), np.float32)
    for _ in range(8): ax = np.einsum('nij,nj->ni', cov, ax) + 1e-9; ax /= np.linalg.norm(ax, axis=1, keepdims=True)
    t = np.einsum('nki,ni->nk', d, ax); e0, e1 = m[:, 0] + ax * t.max(1)[:, None], m[:, 0] + ax * t.min(1)[:, None]; best = None
    w = np.array([1, 0, 2 / 3, 1 / 3], np.float32)
    for step in range(3):
        c0, c1 = _565(e0), _565(e1); swap = c0 < c1; c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
        same = c0 == c1; c1 = np.where(same & (c1 > 0), c1 - 1, c1); c0 = np.where(same & (c0 == 0), 1, c0)
        p0, p1 = _un(c0), _un(c1); pal = p0[:, None] * w[:, None] + p1[:, None] * (1 - w[:, None]); dist = ((b[:, :, None] - pal[:, None]) ** 2).sum(3); i = dist.argmin(2); e = dist.min(2).sum(1)
        out = np.concatenate([np.stack([c0, c1], 1).astype('<u2').view(np.uint8).reshape(-1, 4), pack(i, 2)], 1)
        if best is None: best, err = out, e
        else: best = np.where((e < err)[:, None], out, best); err = np.minimum(e, err)
        u = w[i]; v = 1 - u; aa, bb, ab = (u * u).sum(1), (v * v).sum(1), (u * v).sum(1); det = aa * bb - ab * ab; ok = det > 1e-4; det = np.where(ok, det, 1)
        x, y = np.einsum('nk,nki->ni', u, b), np.einsum('nk,nki->ni', v, b)
        e0 = np.where(ok[:, None], (x * bb[:, None] - y * ab[:, None]) / det[:, None], p0); e1 = np.where(ok[:, None], (y * aa[:, None] - x * ab[:, None]) / det[:, None], p1)
    return best


def unblock(b, h, w):
    return b.reshape(h // 4, w // 4, 4, 4, -1).swapaxes(1, 2).reshape(h, w, -1)


def un4(b, h, w):
    hi, lo = b[:, 0].astype(float), b[:, 1].astype(float); v = np.concatenate([b[:, 2:], np.zeros((len(b), 2), np.uint8)], 1).copy().view('<u8')[:, 0]
    i = (v[:, None] >> (np.arange(16, dtype=np.uint64) * np.uint64(3))) & np.uint64(7); t = np.where(i == 0, 7, np.where(i == 1, 0, 8 - i.astype(int)))
    return unblock((lo[:, None] + (hi - lo)[:, None] * t / 7) / 255, h, w)[..., 0]


def un1(b, h, w):
    c = b[:, :4].copy().view('<u2').astype(np.int32); v = b[:, 4:].copy().view('<u4')[:, 0]; i = (v[:, None] >> (np.arange(16, dtype=np.uint32) * 2)) & 3
    k = np.array([1, 0, 2 / 3, 1 / 3])[i][..., None]; return unblock(_un(c[:, 0])[:, None] * k + _un(c[:, 1])[:, None] * (1 - k), h, w)


if __name__ == '__main__':                                      # self-check: smooth ramps survive the round trip
    y, x = np.mgrid[0:64, 0:64] / 63.; g = np.stack([x, y, (x + y) / 2], 2)
    assert np.abs(un4(bc4(x), 64, 64) - x).max() < .01 and np.abs(un1(bc1(g), 64, 64) - g).max() < .05 and bc1(g).shape == (256, 8); print('ok')
