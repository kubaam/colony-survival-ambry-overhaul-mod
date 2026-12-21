"""Renders a Milky Way night sky as six cube faces side by side: milkyway.py out.png [face size]"""
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

S = int(sys.argv[2]) if len(sys.argv) > 2 else 1024
rng = np.random.default_rng(2026)
LATTICE = rng.standard_normal((32, 32, 32)).astype(np.float32)


def noise(p, freq, octaves, gain=.55, shift=0.0):
    """Smooth 3D noise on the sphere, so there are no seams between cube faces."""
    out, amp, total = 0, 1.0, 0.0
    for o in range(octaves):
        q = (p * freq * 2 ** o + shift + 7.3 * o + 16).transpose(2, 0, 1)
        out = out + amp * map_coordinates(LATTICE, q, order=1 if freq * 2 ** o > 24 else 2, mode='grid-wrap')
        total += amp * amp
        amp *= gain
    return out / total ** .5


# Unity cube face axes: right, left, up, down, front, back (forward, image right, image down)
FACES = [((1, 0, 0), (0, 0, -1), (0, -1, 0)), ((-1, 0, 0), (0, 0, 1), (0, -1, 0)), ((0, 1, 0), (1, 0, 0), (0, 0, 1)),
         ((0, -1, 0), (1, 0, 0), (0, 0, -1)), ((0, 0, 1), (1, 0, 0), (0, -1, 0)), ((0, 0, -1), (-1, 0, 0), (0, -1, 0))]
POLE = np.array((.62, .42, .66)); POLE /= np.linalg.norm(POLE)                      # galactic pole, tilted against the sky's axis
CORE = np.cross(POLE, (0, 1, 0)); CORE /= np.linalg.norm(CORE)
SIDE = np.cross(POLE, CORE)


def sky(d):
    """Colour of the diffuse sky for unit directions d (h, w, 3)."""
    lat = np.arcsin(np.clip(d @ POLE, -1, 1))
    lon = np.arctan2(d @ SIDE, d @ CORE)
    toward = np.exp(-(lon / 1.05) ** 2)                                              # 1 at the galactic centre
    wob = .055 * noise(d, 1.6, 3, shift=3)
    width = .125 + .085 * toward + .02 * noise(d, 2.2, 3, shift=9)
    band = np.exp(-np.abs((lat + wob) / width) ** 1.55)
    bulge = np.exp(-((lon / .42) ** 2 + (lat / .21) ** 2))
    clouds = np.clip(.62 + .34 * noise(d, 5, 6, .60, 21), .05, 2.2)
    grain = np.clip(1 + .22 * noise(d, 60, 3, .7, 33), .3, 2)
    light = band * clouds * grain * (.34 + .85 * toward) + .85 * bulge * grain * np.clip(.8 + .2 * noise(d, 6, 4, shift=41), .2, 2)
    ridge = 1 - np.abs(noise(d, 3.4, 6, .58, 55)) * 1.25                             # ragged dark lanes along the middle
    lane = np.exp(-((lat + wob * 1.2 + .018 * noise(d, 7, 4, shift=61)) / (.040 + .030 * toward)) ** 2)
    dust = np.clip(lane * np.clip(.55 + ridge, 0, 1.5) + np.clip(ridge - .55, 0, 1) * band * 1.1, 0, 1)
    light = light * (1 - .84 * dust)
    warm, cool = np.array((1.0, .80, .60)), np.array((.66, .78, 1.0))
    t = np.clip(toward * .75 + bulge * .5 + .12 * noise(d, 4, 3, shift=71), 0, 1)[..., None]
    rgb = light[..., None] * (cool * (1 - t) + warm * t)
    rgb += (light * dust * .55)[..., None] * np.array((.55, .27, .14))               # reddened light at the lane edges
    neb = np.clip(noise(d, 9, 5, .6, 81) - 1.55, 0, 1.4) * band
    rgb += neb[..., None] * np.array((.85, .20, .34)) * .55
    blue = np.clip(noise(d, 11, 4, .6, 91) - 1.9, 0, 1.2) * band
    rgb += blue[..., None] * np.array((.25, .45, .95)) * .45
    rgb += np.array((.010, .013, .022)) * (1 + .4 * noise(d, 1.2, 3, shift=99))[..., None]
    for lo, la, r, a in ((2.35, -.62, .085, .42), (2.62, -.80, .050, .30)):           # two satellite galaxies
        c = np.cos(la) * (np.cos(lo) * CORE + np.sin(lo) * SIDE) + np.sin(la) * POLE
        m = np.exp(-(np.arccos(np.clip(d @ c, -1, 1)) / r) ** 1.5) * np.clip(1 + .4 * noise(d, 22, 4, .6, 111), .1, 2)
        rgb += (m * a)[..., None] * np.array((.80, .86, 1.0))
    return np.clip(rgb, 0, None), band


def stars(count):
    """Directions, brightness and colour; two thirds crowd towards the galactic plane."""
    v = rng.standard_normal((count, 3))
    crowd = rng.random(count) < .66
    v[crowd] -= np.outer(v[crowd] @ POLE, POLE) * (1 - rng.uniform(.05, .35, crowd.sum()))[:, None]
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    mag = rng.pareto(1.35, count) * .055 + .035
    temp = rng.random(count)[:, None]
    col = np.where(temp < .22, (1.0, .72, .50), np.where(temp < .55, (1.0, .93, .82), (.74, .84, 1.0)))
    return v, np.minimum(mag, 2.2), col


def main():
    v, mag, col = stars(150000)
    strip = np.zeros((S, S * 6, 3), np.uint8)
    g = (np.arange(S) + .5) / S * 2 - 1
    X, Y = np.meshgrid(g, g)
    for k, (f, r, dn) in enumerate(FACES):
        f, r, dn = (np.array(a, float) for a in (f, r, dn))
        d = f + X[..., None] * r + Y[..., None] * dn
        d /= np.linalg.norm(d, axis=-1, keepdims=True)
        rgb, _ = sky(d)
        z = v @ f
        ok = z > .5
        x, y = (v[ok] @ r) / z[ok], (v[ok] @ dn) / z[ok]
        m, c = mag[ok], col[ok]
        px, py = (x + 1) / 2 * S - .5, (y + 1) / 2 * S - .5
        inside = (px > 1) & (px < S - 2) & (py > 1) & (py < S - 2)
        px, py, m, c = px[inside], py[inside], m[inside], c[inside]
        ix, iy = np.floor(px).astype(int), np.floor(py).astype(int)
        fx, fy = px - ix, py - iy
        pts = np.zeros((S, S, 3))
        for ox, wx in ((0, 1 - fx), (1, fx)):
            for oy, wy in ((0, 1 - fy), (1, fy)):
                np.add.at(pts, (iy + oy, ix + ox), c * (m * wx * wy)[:, None])
        glow = np.stack([gaussian_filter(np.clip(pts[..., i] - .55, 0, None), 2.2) for i in range(3)], -1) * 5
        rgb = rgb * .58 + pts * 1.25 + glow
        rgb = 1 - np.exp(-rgb * 1.15)
        strip[:, k * S:(k + 1) * S] = (np.clip(rgb, 0, 1) ** (1 / 2.2) * 255 + .5).astype(np.uint8)
    Image.fromarray(strip).save(sys.argv[1], quality=93, subsampling=0)
    print('milky way', strip.shape, strip.mean().round(1))


main()
