# Collect CC0 candidates from Freesound search pages (no login: public HQ previews),
# then report duration / spectral balance so the real recordings can be picked by measurement.
# usage: <venv python> fetch_freesound.py <out_dir> "query 1" "query 2" ...
import html, json, os, re, sys, time, urllib.parse, urllib.request
import numpy as np
import soundfile as sf

UA = {"User-Agent": "Mozilla/5.0 (Macintosh) VfxShowcaseSfx/1.0"}
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
idx_path = os.path.join(out, "index.json")
index = json.load(open(idx_path)) if os.path.exists(idx_path) else {}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()


for q in sys.argv[2:]:
    url = "https://freesound.org/search/?" + urllib.parse.urlencode(
        {"q": q, "f": 'license:"Creative Commons 0"', "s": "Num downloads desc"})
    page = get(url).decode("utf-8", "replace")
    titles = dict(re.findall(r'href="/people/[^/]+/sounds/(\d+)/" title="([^"]*)"', page))
    users = dict((sid, u) for u, sid in re.findall(r'href="/people/([^/]+)/sounds/(\d+)/"', page))
    for pv in sorted(set(re.findall(r'previews/\d+/\d+_\d+-lq\.ogg', page))):
        sid = re.search(r'/(\d+)_', pv).group(1)
        if sid in index: continue
        fn = os.path.join(out, f"fs{sid}.ogg")
        try:
            open(fn, "wb").write(get("https://cdn.freesound.org/" + pv.replace("-lq.", "-hq.")))
        except Exception as e:
            print("skip", sid, e); continue
        index[sid] = {"query": q, "title": html.unescape(titles.get(sid, "?")), "user": users.get(sid, "?"),
                      "url": f"https://freesound.org/people/{users.get(sid, '?')}/sounds/{sid}/", "license": "CC0"}
        time.sleep(0.3)
    print(q, "->", len(index))
json.dump(index, open(idx_path, "w"), indent=1, ensure_ascii=False)

for sid, info in sorted(index.items(), key=lambda kv: kv[1]["query"]):
    a, sr = sf.read(os.path.join(out, f"fs{sid}.ogg"))
    m = a.mean(1) if a.ndim > 1 else a
    S = np.abs(np.fft.rfft(m)) ** 2; fr = np.fft.rfftfreq(len(m), 1 / sr); T = S.sum() + 1e-20
    band = lambda lo, hi: 10 * np.log10(S[(fr >= lo) & (fr < hi)].sum() / T + 1e-12)
    print(f"{sid:>7} {info['query'][:14]:14s} {len(m)/sr:5.1f}s ch{a.ndim} <60:{band(20,60):5.1f} 60-200:{band(60,200):5.1f} "
          f"2-8k:{band(2000,8000):5.1f} >8k:{band(8000,22000):5.1f} | {info['title'][:50]} ({info['user']})")
