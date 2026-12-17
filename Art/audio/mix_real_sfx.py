# Layer real CC0 field recordings (Freesound, see fs/index.json) into the game's explosion and debris clips.
#   explosion = blast body (220062) + sub-only low end (592000) + flame roar (592572), soft-limited
#   debris    = bricks/stones falling (567249)
#   embers    = synth crackle (synth_backup) trimmed
# Lengths follow the on-screen action: bricks settle ~1 s after impact, the wall stops moving at ~2 s.
# usage: <venv python> mix_real_sfx.py <out_dir>
import os, sys
import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfilt

SR = 48000
HERE = os.path.dirname(os.path.abspath(__file__))
out = sys.argv[1]


def load(sid):
    a, sr = sf.read(os.path.join(HERE, "fs", f"fs{sid}.ogg"), always_2d=True)
    if a.shape[1] == 1: a = np.repeat(a, 2, 1)
    if sr != SR:
        g = np.gcd(SR, sr); a = resample_poly(a, SR // g, sr // g, axis=0)
    return a[:, :2]


def trim(a, threshold_db=-30):
    env = np.abs(a).max(1)
    start = np.argmax(env > env.max() * 10 ** (threshold_db / 20))
    return a[max(0, start - int(0.004 * SR)):]


def filt(a, kind, hz, order=4):
    return sosfilt(butter(order, hz, kind, fs=SR, output="sos"), a, axis=0)


def place(dst, src, at, gain):
    i = int(at * SR); n = min(len(src), len(dst) - i)
    dst[i:i + n] += src[:n] * gain


def fade_out(a, seconds):
    n = int(seconds * SR); a[-n:] *= np.linspace(1, 0, n)[:, None] ** 2
    return a


def decay_from(a, start, tau):
    """Exponential tail after `start` seconds: the recording's own long reverb is pulled in."""
    t = np.arange(len(a)) / SR - start
    return a * np.exp(-np.clip(t, 0, None) / tau)[:, None]


def norm(a): return a / (np.abs(a).max() + 1e-9)


def finish(a, peak_db=-1.0):
    a = np.tanh(norm(a) * 1.6) / np.tanh(1.6)  # soft limiter: keeps the crack, tames clipped peaks
    return a * 10 ** (peak_db / 20)


# Explosion: 3.5 s.
mix = np.zeros((int(3.5 * SR), 2))
body = norm(filt(trim(load(220062)), "highpass", 35))
sub = norm(filt(trim(load(592000)), "lowpass", 250))
roar = norm(filt(trim(load(592572)), "highpass", 120))
place(mix, body, 0.0, 1.0)
place(mix, sub, 0.0, 0.8)
place(mix, roar, 0.03, 0.45)
sf.write(os.path.join(out, "sfx_explosion.wav"), finish(fade_out(decay_from(mix, 1.2, 0.55), 0.4)), SR, subtype="PCM_16")

# Debris: bricks and stones tumbling, 2 s (played 0.12 s after the boom).
deb = np.zeros((int(2.0 * SR), 2))
place(deb, norm(filt(trim(load(567249)), "highpass", 60)), 0.0, 1.0)
sf.write(os.path.join(out, "sfx_debris.wav"), finish(fade_out(decay_from(deb, 1.1, 0.35), 0.3), -3.0), SR, subtype="PCM_16")
# Embers: crackle of the burning remains, 2 s.
emb, esr = sf.read(os.path.join(HERE, "synth_backup", "sfx_embers.wav"), always_2d=True)
emb = emb[: int(2.0 * esr)]
sf.write(os.path.join(out, "sfx_embers.wav"), fade_out(decay_from(emb, 1.0, 0.5), 0.3), esr, subtype="PCM_16")
print("ok")
