"""Procedural SFX for the fireball showcase. Usage: python synth_sfx.py <out_dir>

Every sound is layered from filtered noise, swept oscillators and envelopes, then soft-clipped,
given a short synthetic room reverb and normalized. Deterministic (fixed seeds).
"""
import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, fftconvolve

SR = 48000


def t_axis(dur):
    return np.arange(int(dur * SR)) / SR


def noise(n, rng):
    return rng.standard_normal(n)


def brown(n, rng):
    x = np.cumsum(rng.standard_normal(n))
    x -= np.convolve(x, np.ones(2048) / 2048, mode="same")  # remove DC drift
    return x / (np.abs(x).max() + 1e-9)


def filt(x, kind, freq, order=2):
    sos = butter(order, freq, btype=kind, fs=SR, output="sos")
    return sosfilt(sos, x)


def sweep_filter(x, f0, f1, kind="lowpass", blocks=64, curve=1.0):
    """Time-varying filter by block crossfading (cheap but smooth enough for noise)."""
    out = np.zeros_like(x)
    n = len(x)
    edges = np.linspace(0, n, blocks + 1).astype(int)
    win = 1024
    for i in range(blocks):
        a, b = edges[i], edges[i + 1]
        k = (i / max(blocks - 1, 1)) ** curve
        f = f0 * (f1 / f0) ** k
        lo, hi = max(a - win, 0), min(b + win, n)
        seg = filt(x[lo:hi], kind, f)
        out[a:b] = seg[a - lo:a - lo + (b - a)]
    return out


def env_adsr(n, a, d_curve, total):
    t = np.arange(n) / SR
    e = np.minimum(t / max(a, 1e-4), 1.0)
    e *= np.exp(-np.maximum(t - a, 0) / d_curve)
    return e


def crackles(n, rate, rng, decay=0.002, bright=4000):
    """Random clicks (fire crackle / embers). rate = clicks per second."""
    x = np.zeros(n)
    count = int(rate * n / SR)
    pos = rng.integers(0, n, count)
    amp = rng.uniform(0.2, 1.0, count) ** 2
    x[pos] = amp * rng.choice([-1, 1], count)
    k = np.exp(-np.arange(int(decay * 6 * SR)) / (decay * SR))
    x = np.convolve(x, k)[:n]
    return filt(x, "highpass", bright * 0.3)


def room(x, rt=1.0, wet=0.25, rng=None, stereo=False):
    rng = rng or np.random.default_rng(0)
    n = int(rt * SR)
    t = np.arange(n) / SR
    chans = []
    for c in range(2 if stereo else 1):
        ir = rng.standard_normal(n) * np.exp(-t * 6.9 / rt)
        ir = filt(ir, "lowpass", 5000)
        ir[: int(0.012 * SR)] = 0  # pre-delay
        ir /= np.sqrt((ir ** 2).sum())
        wet_sig = fftconvolve(x, ir)
        chans.append(np.pad(wet_sig, (0, max(0, len(x) + n - len(wet_sig))))[: len(x) + n])
    dry = np.pad(x, (0, n))
    out = [dry * (1 - wet) + ch * wet * 3 for ch in chans]
    return np.stack(out, axis=1) if stereo else out[0]


def soft(x, drive=1.5):
    return np.tanh(x * drive) / np.tanh(drive)


def norm(x, peak_db=-1.0):
    return x / (np.abs(x).max() + 1e-9) * 10 ** (peak_db / 20)


def fade(x, fin=0.003, fout=0.05):
    n = len(x)
    a, b = int(fin * SR), int(fout * SR)
    e = np.ones(n)
    e[:a] = np.linspace(0, 1, a)
    e[n - b:] = np.linspace(1, 0, b)
    return x * (e[:, None] if x.ndim == 2 else e)


def write(path, x):
    x = np.clip(x, -1, 1)
    wavfile.write(path, SR, (x * 32767).astype(np.int16))


# ----------------------------------------------------------------------------- sounds

def charge(rng):
    """0.75 s: rising roar + crackle + tonal hum sweeping up, ends at release."""
    dur = 0.75
    t = t_axis(dur)
    n = len(t)
    rise = (t / dur) ** 1.6
    roar = sweep_filter(noise(n, rng), 300, 2600, "lowpass", curve=1.3) * rise
    phase = 2 * np.pi * np.cumsum(70 + 110 * (t / dur) ** 2) / SR
    hum = (np.sin(phase) + 0.4 * np.sin(2 * phase)) * rise * 0.5
    crk = crackles(n, 90, rng, bright=5000) * (0.3 + rise) * 0.6
    x = roar + hum + crk
    x = soft(norm(x), 1.8)
    x = room(x, rt=0.6, wet=0.15, rng=rng)
    return fade(norm(x, -4), 0.02, 0.02)


def launch(rng):
    """0.6 s: thump + downward whoosh."""
    dur = 0.6
    t = t_axis(dur)
    n = len(t)
    thump = np.sin(2 * np.pi * np.cumsum(110 * np.exp(-t * 9) + 45) / SR) * np.exp(-t * 14)
    whoosh = sweep_filter(noise(n, rng), 4000, 500, "lowpass", curve=0.7)
    whoosh = filt(whoosh, "highpass", 250) * env_adsr(n, 0.015, 0.16, dur)
    x = thump * 0.9 + whoosh * 0.8
    x = soft(norm(x), 2.0)
    x = room(x, rt=0.8, wet=0.2, rng=rng)
    return fade(norm(x, -3), 0.002, 0.1)


def fire_loop(rng):
    """2 s seamless loop: roaring fire (brown noise, wobble) + crackle."""
    dur = 2.0
    n = int(dur * SR)
    x = brown(n + SR, rng)
    x = filt(x, "lowpass", 1400) + 0.25 * filt(noise(n + SR, rng), "bandpass", [600, 2500])
    tt = np.arange(n + SR) / SR
    wob = 0.75 + 0.25 * np.sin(2 * np.pi * 3.1 * tt) * np.sin(2 * np.pi * 0.7 * tt)
    x = x * wob + crackles(n + SR, 40, rng) * 0.5
    # crossfade the extra second onto the start → seamless loop
    xf = SR // 2
    head, tail = x[:n], x[n:n + xf]
    ramp = np.linspace(0, 1, xf)
    head[:xf] = head[:xf] * ramp + tail * (1 - ramp)
    return norm(soft(norm(head), 1.4), -6)


def explosion(rng):
    """4 s stereo: crack transient + sub boom + body + debris-free rumble tail + room."""
    dur = 4.0
    t = t_axis(dur)
    n = len(t)
    crack = filt(noise(n, rng), "highpass", 1500) * np.exp(-t * 90)
    sub_f = 32 + 55 * np.exp(-t * 6)
    sub = np.sin(2 * np.pi * np.cumsum(sub_f) / SR) * np.exp(-t * 2.6) * np.minimum(t / 0.004, 1)
    body = sweep_filter(noise(n, rng), 6000, 180, "lowpass", blocks=96, curve=0.45)
    body *= env_adsr(n, 0.006, 0.45, dur)
    rumble = filt(brown(n, rng), "lowpass", 220) * env_adsr(n, 0.08, 1.3, dur) * 1.2
    crk = crackles(n, 60, rng, bright=3000) * np.exp(-t * 1.5) * 0.35
    x = crack * 0.9 + sub * 1.6 + body * 1.1 + rumble + crk
    x = soft(norm(x), 2.6)  # saturate: loud and dense
    st = room(x, rt=1.6, wet=0.3, rng=rng, stereo=True)
    return fade(norm(st, -0.8), 0.0005, 0.3)


def debris(rng):
    """2.5 s: brick chunks clattering on the floor, density decaying."""
    dur = 2.5
    n = int(dur * SR)
    x = np.zeros(n)
    t0 = 0.12
    for i in range(70):
        start = t0 + rng.exponential(0.45)
        if start > dur - 0.2:
            continue
        s = int(start * SR)
        length = int(rng.uniform(0.02, 0.07) * SR)
        f = rng.uniform(700, 2600)
        tt = np.arange(length) / SR
        hit = noise(length, rng) * np.exp(-tt * rng.uniform(60, 140))
        hit = filt(hit, "bandpass", [f * 0.6, min(f * 1.6, 20000)])
        thud = np.sin(2 * np.pi * rng.uniform(90, 200) * tt) * np.exp(-tt * 45) * 0.6
        amp = rng.uniform(0.2, 1.0) * np.exp(-start * 0.9)
        x[s:s + length] += (hit + thud) * amp
    x = room(norm(x), rt=0.9, wet=0.25, rng=rng)
    return fade(norm(x, -6), 0.002, 0.2)


def embers(rng):
    """3 s: sizzle + sparse crackle fading out."""
    dur = 3.0
    t = t_axis(dur)
    n = len(t)
    hiss = filt(noise(n, rng), "bandpass", [3000, 9000]) * np.exp(-t * 1.1) * 0.35
    crk = crackles(n, 55, rng, bright=4500) * np.exp(-t * 1.4)
    x = hiss + crk
    return fade(norm(x, -10), 0.05, 0.4)


SOUNDS = {
    "sfx_charge": charge,
    "sfx_launch": launch,
    "sfx_fire_loop": fire_loop,
    "sfx_explosion": explosion,
    "sfx_debris": debris,
    "sfx_embers": embers,
}

if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for i, (name, fn) in enumerate(SOUNDS.items()):
        x = fn(np.random.default_rng(100 + i))
        write(out / f"{name}.wav", x)
        print(f"{name}: {len(x) / SR:.2f}s, {'stereo' if x.ndim == 2 else 'mono'}")
