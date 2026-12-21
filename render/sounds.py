"""Synthesised sounds: tools, machines, guns, trees and monsters. Writes render/snd/*.ogg and audioFiles.json.

Struck things are sums of decaying partials, friction is shaped noise, voices are a glottal pulse train through formants."""
import json
import math
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

SR = 44100
OUT = Path(__file__).resolve().parent / 'snd'


def t_(d):
    return np.arange(int(d * SR)) / SR


def band(x, lo, hi, soft=.25):
    """Band pass with soft edges, done in the frequency domain."""
    f = np.fft.rfftfreq(len(x), 1 / SR) + 1e-9
    g = 1 / (1 + np.exp(-(np.log2(f / lo)) / (soft * .4))) / (1 + np.exp(np.log2(f / hi) / (soft * .4)))
    return np.fft.irfft(np.fft.rfft(x) * g, len(x))


def env(n, attack, decay, power=1.0):
    t = np.arange(n) / SR
    return np.clip(t / max(attack, 1e-4), 0, 1) * np.exp(-np.maximum(t - attack, 0) / decay) ** power


def place(buf, x, at, gain=1.0):
    i = int(at * SR); j = min(len(buf), i + len(x))
    if i < len(buf): buf[i:j] += x[:j - i] * gain
    return buf


def struck(r, d, partials, click=.4, click_band=(1500, 9000), click_time=.004):
    """partials: (frequency, gain, decay seconds)."""
    t = t_(d); x = np.zeros_like(t)
    for f, g, dec in partials:
        x += g * np.sin(2 * np.pi * f * r.uniform(.985, 1.015) * t + r.uniform(0, 6.28)) * np.exp(-t / dec)
    return x * np.clip(t / .0008, 0, 1) + click * band(r.standard_normal(len(t)), *click_band) * env(len(t), .0005, click_time)


def metal(r, base=1.0):
    return struck(r, 1.1, [(q * base, g, d) for q, g, d in ((610, .55, .30), (1490, .50, .34), (2870, .34, .22), (4630, .20, .14), (6890, .10, .08), (212, .30, .05))], .5)


def wood(r, base=1.0):
    return struck(r, .28, [(q * base, g, d) for q, g, d in ((185, .9, .040), (430, .6, .028), (790, .35, .018), (1480, .15, .010))], .5, (900, 5000))


def stone(r):
    x = struck(r, .35, [(1750, .25, .016), (2900, .20, .012), (310, .55, .022)], .9, (1800, 11000), .010)
    for _ in range(7): place(x, band(r.standard_normal(700), 2500, 9000) * env(700, .0004, .003), r.uniform(.03, .22), r.uniform(.05, .22))   # falling chips
    return x


def saw(r, pull):
    d = .34; t = t_(d); teeth = .55 + .45 * np.sign(np.sin(2 * np.pi * (74 if pull else 88) * t * (1 + .25 * t)))
    body = band(r.standard_normal(len(t)), 900, 5200 if pull else 6800) * np.convolve(teeth, np.ones(90) / 90, 'same')
    return body * np.sin(np.pi * np.clip(t / d, 0, 1)) ** .7 + .25 * band(r.standard_normal(len(t)), 180, 480) * np.sin(np.pi * t / d)


def scratch(r):
    d = .30; t = t_(d); w = np.interp(t, np.linspace(0, d, 12), r.uniform(.15, 1, 12))
    return band(r.standard_normal(len(t)), 2600, 8200) * w * np.sin(np.pi * t / d) ** .6


def ratchet(r, n=5):
    x = np.zeros(int(.30 * SR))
    for k in range(n): place(x, struck(r, .05, [(2300, .5, .006), (3900, .4, .005), (980, .4, .009)], .8, (2000, 9000), .002), .01 + k * .040 + r.uniform(0, .004), .6 + .1 * k)
    return x


def snip(r):
    x = np.zeros(int(.22 * SR))
    for at, g in ((.0, .5), (.075, 1)): place(x, struck(r, .12, [(5200, .35, .014), (7600, .25, .010), (3100, .2, .012)], .9, (3000, 12000), .006), at, g)
    return x


def bubbles(r, d, rate):
    x = np.zeros(int(d * SR))
    for _ in range(int(d * rate)):
        n = int(r.uniform(.012, .045) * SR); t = np.arange(n) / SR; f = r.uniform(380, 1500)
        place(x, np.sin(2 * np.pi * (f * t + f * 3.2 * t * t)) * np.exp(-t / (n / SR / 4)) * np.clip(t / .001, 0, 1), r.uniform(0, d - .05), r.uniform(.1, .6))
    t = t_(d); return (x + .10 * band(r.standard_normal(len(t)), 700, 3500)) * np.sin(np.pi * t / d) ** .5


def dig(r):
    d = .42; t = t_(d); x = band(r.standard_normal(len(t)), 160, 1300) * env(len(t), .03, .09) * 1.4
    for _ in range(26): place(x, band(r.standard_normal(420), 900, 5200) * env(420, .0004, .0025), r.uniform(.02, .34), r.uniform(.08, .35))
    return x


def swish(r):
    d = .30; t = t_(d); x = band(r.standard_normal(len(t)), 1400, 6500) * np.exp(-((t - .09) / .045) ** 2)
    for _ in range(10): place(x, band(r.standard_normal(300), 3000, 10000) * env(300, .0003, .002), r.uniform(.09, .22), r.uniform(.15, .5))     # stalks giving way
    return x


def rustle(r):
    d = .26; t = t_(d); w = np.interp(t, np.linspace(0, d, 9), r.uniform(0, 1, 9)); return band(r.standard_normal(len(t)), 2200, 9000) * w * np.sin(np.pi * t / d)


def shot(r, heavy=False, tail=1.5):
    t = t_(tail); n = len(t); x = 1.5 * band(r.standard_normal(n), 250, 9000) * env(n, .0006, .020) + 1.2 * band(r.standard_normal(n), 60, 700) * env(n, .001, .075 if heavy else .055)
    x += .9 * np.sin(2 * np.pi * (95 * t - 70 * t * t.clip(0, .3))) * env(n, .002, .06)
    for k in range(7): place(x, band(r.standard_normal(n // 3), 150, 2200 / (1 + .35 * k)) * env(n // 3, .012, .09 + .03 * k), .07 + .085 * k * r.uniform(.9, 1.1), .20 * .70 ** k)      # echoes from the hills
    return np.tanh(1.6 * x)


def burst(r):
    x = np.zeros(int(1.9 * SR))
    for k in range(6): place(x, shot(r, False, .9), .092 * k, .85)
    return np.tanh(x)


def voice(r, d, f0, f1, rough, formants, breath):
    """A throat: jittering pulses through formants, with air on top."""
    t = t_(d); n = len(t); wob = np.interp(t, np.linspace(0, d, 24), r.normal(0, 1, 24)); f = np.interp(t, (0, d * .25, d), (f0 * .8, f0, f1)) * (1 + .07 * wob)
    ph = np.cumsum(f) / SR; pulse = (1 - (ph % 1)) ** 6 * (1 + rough * np.sin(2 * np.pi * ph / 2 + wob)); src = pulse - pulse.mean() + breath * r.standard_normal(n) * (.4 + .6 * (1 - ph % 1))
    F = np.fft.rfftfreq(n, 1 / SR); S = np.fft.rfft(src); H = sum(g / (1 + ((F - c) / bw) ** 2) for c, bw, g in formants)
    y = np.fft.irfft(S * H, n); trem = 1 + .35 * np.sin(2 * np.pi * r.uniform(17, 26) * t + wob)
    return np.tanh(2.2 * y / np.abs(y).max()) * trem * np.clip(t / .10, 0, 1) * np.clip((d - t) / (.45 * d), 0, 1) ** 1.2


def growl(r):
    s = r.uniform(.88, 1.12); return voice(r, r.uniform(1.0, 1.9), r.uniform(58, 82), r.uniform(44, 60), .8, [(420 * s, 90, 1), (980 * s, 140, .55), (2250 * s, 260, .18)], .10)


def groan(r):
    s = r.uniform(.9, 1.1); return voice(r, 1.35, r.uniform(105, 125), 42, .55, [(560 * s, 110, 1), (1080 * s, 150, .6), (2400 * s, 300, .15)], .16)


def claw(r):
    d = .34; t = t_(d); x = np.zeros_like(t)
    for k in range(3): x += band(r.standard_normal(len(t)), 1100, 5200) * np.exp(-((t - .06 - .018 * k) / .022) ** 2)
    return x + place(np.zeros_like(t), 1.6 * band(r.standard_normal(4000), 90, 900) * env(4000, .001, .03), .085)


def steam(r):
    d = 1.9; t = t_(d); x = np.zeros_like(t)
    for k in range(4):
        n = int(.42 * SR); place(x, band(r.standard_normal(n), 900, 7500) * env(n, .03, .10), .46 * k); place(x, band(r.standard_normal(n), 70, 420) * env(n, .004, .05), .46 * k, 1.6); place(x, metal(r, .7), .46 * k + .22, .10)
    return x


def mixer(r):
    d = 2.6; t = t_(d); w = .55 + .45 * np.sin(2 * np.pi * 1.5 * t) ** 2; x = band(r.standard_normal(len(t)), 120, 900) * w
    for _ in range(60): place(x, stone(r)[:3000], r.uniform(0, d - .1), r.uniform(.02, .10))
    return (x + .25 * np.sign(np.sin(2 * np.pi * 24 * t)) * band(r.standard_normal(len(t)), 60, 260)) * np.clip(t / .3, 0, 1) * np.clip((d - t) / .6, 0, 1)


def electric(r):
    d = 1.5; t = t_(d); hum = sum(g * np.sin(2 * np.pi * 50 * k * t) for k, g in ((2, .5), (4, .25), (6, .18), (10, .10))) * .35; x = hum * np.clip(t / .1, 0, 1) * np.clip((d - t) / .3, 0, 1)
    for _ in range(5):
        n = int(r.uniform(.03, .10) * SR); place(x, band(r.standard_normal(n), 2500, 12000) * (np.sin(2 * np.pi * 100 * np.arange(n) / SR) > 0) * env(n, .001, .05), r.uniform(.05, 1.2), .9)
    return x


def creak(r):
    d = 1.8; t = t_(d); rate = np.interp(t, (0, .6, 1.4, d), (14, 22, 46, 90)); ph = np.cumsum(rate) / SR; idx = np.flatnonzero(np.diff(np.floor(ph))); x = np.zeros_like(t)
    for i in idx: place(x, struck(r, .06, [(r.uniform(300, 360), .6, .014), (r.uniform(800, 900), .4, .010), (1900, .15, .006)], .3, (1200, 6000), .002), i / SR, .3 + .6 * i / len(t))
    for _ in range(4): place(x, wood(r, 1.5), r.uniform(1.0, 1.7), 1.3)                                                                       # the last fibres
    return x


def crash(r):
    d = 2.0; t = t_(d); n = len(t); x = 1.8 * band(r.standard_normal(n), 35, 260) * env(n, .006, .16) + 1.1 * band(r.standard_normal(n), 900, 7000) * env(n, .05, .34)
    for _ in range(18): place(x, wood(r, r.uniform(.8, 2.2)), r.uniform(.0, .55), r.uniform(.15, .7))
    for _ in range(40): place(x, rustle(r), r.uniform(0, 1.5), r.uniform(.05, .28))
    return x


# name: (maker, takes, loudness of the file, range in blocks, volume in the game)
SOUNDS = {
    'ambrymetal': (metal, 4, .80, 18, .55), 'ambrymetalsmall': (lambda r: metal(r, 1.7), 3, .6, 12, .30), 'ambrywood': (wood, 4, .9, 16, .60), 'ambrystone': (stone, 4, .8, 16, .55),
    'ambrysaw': (lambda r: saw(r, r.random() < .5), 4, .7, 14, .45), 'ambryscratch': (scratch, 4, .5, 8, .30), 'ambryratchet': (ratchet, 3, .6, 11, .35), 'ambrysnip': (snip, 3, .6, 9, .35),
    'ambrypour': (lambda r: bubbles(r, .7, 60), 3, .6, 10, .40), 'ambrydig': (dig, 4, .8, 14, .50), 'ambryswish': (swish, 4, .7, 12, .45), 'ambryrustle': (rustle, 4, .6, 9, .35),
    'ambryrifle': (shot, 3, .95, 48, .63), 'ambrymachinegun': (burst, 2, .95, 48, .55), 'ambrygrowl': (growl, 6, .8, 26, .60), 'ambrygroan': (groan, 4, .85, 30, .70), 'ambryclaw': (claw, 3, .85, 22, .60),
    'ambrysteam': (steam, 2, .7, 18, .50), 'ambrymixer': (mixer, 2, .7, 18, .45), 'ambryelectric': (electric, 2, .6, 14, .40), 'ambrybubbling': (lambda r: bubbles(r, 1.8, 45), 2, .6, 12, .45),
    'ambrycreak': (creak, 2, .8, 36, .80), 'ambrycrash': (crash, 2, .95, 44, .95)}


def encode(job):
    name, k, make, loud = job
    x = make(np.random.default_rng(sum(map(ord, name)) * 31 + k)); x = x - x.mean(); x = x / np.abs(x).max() * loud
    fade = min(600, len(x) // 8); x[-fade:] *= np.linspace(1, 0, fade)
    rate = np.abs(x).argmax() / SR                                                                                                            # where the loudest moment is
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 's16le', '-ar', str(SR), '-ac', '1', '-i', '-', '-c:a', 'libvorbis', '-q:a', '4', str(OUT / f'{name}{k}.ogg')], input=(x * 32000).astype('<i2').tobytes(), check=True, timeout=60)
    return name, k, len(x) / SR, rate


def main():
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()
    with ThreadPoolExecutor(6) as ex: done = list(ex.map(encode, [(n, k, v[0], v[2]) for n, v in SOUNDS.items() for k in range(v[1])]))
    late = [(n, k, round(p, 3)) for n, k, d, p in done if p > .05 and n in ('ambrymetal', 'ambrymetalsmall', 'ambrywood', 'ambrystone', 'ambryratchet', 'ambryrifle')]
    print('late hits', late)
    with open(OUT / 'audioFiles.json', 'w', encoding='utf-8') as t:
        json.dump([{'clipCollectionName': n, 'range': v[3], 'fileList': [{'audioGroup': 'Effects', 'path': f'./{n}{k}.ogg', 'pitchMinimum': .94, 'pitchMaximum': 1.06, 'volume': v[4]} for k in range(v[1])]} for n, v in SOUNDS.items()], t, indent=1)
    print(len(done), 'files', sum(p.stat().st_size for p in OUT.glob('*.ogg')) // 1024, 'KB')


if __name__ == '__main__':
    main()
