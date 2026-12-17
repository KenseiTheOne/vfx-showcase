# Render a recorded take's soundtrack from its AudioLog (Recordings/<name>_audio.txt), frame-accurate:
# each one-shot / loop plays from its frame with the source's per-frame volume and pitch (slow-mo pitch-down
# included), cut when its source is stopped or destroyed. Writes a 48 kHz stereo WAV.
# usage: <venv python> render_take.py <audio_log.txt> <clips_dir> <out.wav> [fps=60]
import os, sys
from collections import defaultdict
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

SR = 48000
log_path, clips_dir, out_path = sys.argv[1:4]
fps = float(sys.argv[4]) if len(sys.argv) > 4 else 60.0

clips = {}
def clip(name):
    if name not in clips:
        a, sr = sf.read(os.path.join(clips_dir, name + ".wav"), always_2d=True)
        if a.shape[1] == 1: a = np.repeat(a, 2, 1)
        if sr != SR:
            g = np.gcd(SR, sr); a = resample_poly(a, SR // g, sr // g, axis=0)
        clips[name] = a[:, :2]
    return clips[name]

keys = defaultdict(list)          # source -> [(frame, volume, pitch)]
voices = []                       # dicts: source, start frame, clip, gain, loop
ends = defaultdict(list)          # source -> [(frame, kind)] kind: stop (loops only) | gone (everything)
last = 0
for line in open(log_path):
    p = line.split()
    if not p: continue
    kind, f = p[0], int(p[1]); last = max(last, f)
    if kind == "k": keys[int(p[2])].append((f, float(p[3]), float(p[4])))
    elif kind == "shot": voices.append(dict(src=int(p[2]), f=f, clip=p[3], gain=float(p[4]), loop=False))
    elif kind == "loop": voices.append(dict(src=int(p[2]), f=f, clip=p[3], gain=1.0, loop=True))
    elif kind in ("stop", "gone"): ends[int(p[2])].append((f, kind))

total = int((last + 1) / fps * SR) + SR
mix = np.zeros((total, 2))
t_frames = np.arange(total) / SR * fps

def track(src, column):
    k = keys.get(src)
    if not k: return np.ones(total)
    fr = np.array([x[0] for x in k], float); v = np.array([x[column] for x in k], float)
    return np.interp(t_frames, fr, v)

for v in voices:
    a = clip(v["clip"])
    vol, pitch = track(v["src"], 1), track(v["src"], 2)
    s0 = int(v["f"] / fps * SR)
    cut = [f for f, k in ends[v["src"]] if f >= v["f"] and (k == "gone" or v["loop"])]
    s1 = min(total, int(min(cut) / fps * SR)) if cut else total
    if s1 <= s0: continue
    pos = np.concatenate([[0.0], np.cumsum(pitch[s0:s1 - 1])])   # playback position in clip samples
    if v["loop"]: pos = pos % len(a)
    else:
        n = np.searchsorted(pos, len(a) - 1); pos = pos[:n]
    if not len(pos): continue
    seg = np.stack([np.interp(pos, np.arange(len(a)), a[:, c]) for c in range(2)], 1)
    g = v["gain"] * vol[s0:s0 + len(pos)]
    # a few ms of fade at a hard cut avoids clicks
    if s0 + len(pos) >= s1 and len(pos) > 240: g[-240:] *= np.linspace(1, 0, 240)
    mix[s0:s0 + len(seg)] += seg * g[:, None]

pk = np.abs(mix).max()
if pk > 0.89: mix *= 0.89 / pk   # -1 dBFS ceiling, balance between sounds untouched
mix = mix[: int((last + 1) / fps * SR)]
sf.write(out_path, mix, SR, subtype="PCM_16")
print(f"voices {len(voices)}  duration {len(mix)/SR:.2f}s  peak {np.abs(mix).max():.2f}")
