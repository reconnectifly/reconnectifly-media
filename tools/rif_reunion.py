#!/usr/bin/env python3
"""ReconnectIFly school / college reunion reel generator ("Did you study here?").

Usage:  python3 tools/rif_reunion.py spec.json OUT_DIR
Writes OUT_DIR/{video.mp4, cover.jpg, thumb.jpg, poster.jpg, sheet.png}.
Exits non-zero (and prints why) on text overflow, missing glyphs or a bad duration.
Uses the friends illustrations in brand/scenes/ and the RIF soundtrack at LOW volume.

spec.json: see tools/example-reunion-spec.json
  kind     "school" or "college" (sets the wording and the default scene)
  name     short institution name, e.g. "V.R. High School"
  place    "Nellore, Andhra Pradesh"
  since    founding year as text, e.g. "1875"
  hook_te  optional Telugu line (AP/TG only); use "hook_local" for no local line
  fact     {"big": "152", "text": "...", "note": "..."}   one verified fact
  memory   3 short lines, e.g. ["Same bench.", "Same gang.", "Same bell."]
  source   where the facts come from
  scenes   optional {"then": "school-friends", "now": "college-friends"}
"""
import json, os, subprocess, sys
import cv2, numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rif_reel as R
from rif_reel import (W, H, M, FPS, BLUE, DARK, WHITE, YEL, LIGHT, ERRORS, wrapped, text_el, chip_el, fit_size, logo, draw, tw)

VOLUME = 0.28          # "little sound": soundtrack sits about 11 dB under full level
TOP, TEXT_END = 270, 850   # text stays above the friends' faces
PILL_Y = 1500          # bottom pill, above the Reels/Shorts buttons

def scene(name):
    im = cv2.imread(os.path.join(R.REPO, 'brand/scenes', name + '.jpg'))
    if im is None: sys.exit('no such scene: ' + name)
    s = max(W * 1.12 / im.shape[1], H * 1.12 / im.shape[0])
    return cv2.cvtColor(cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC), cv2.COLOR_BGR2RGB)

def camera(img, p, mode, w=W, h=H):
    """Slow zoom/pan. p in 0..1. Returns an exact w x h RGB frame."""
    ih, iw = img.shape[:2]
    z = 1.0 + (0.08 * p if mode % 2 == 0 else 0.08 * (1 - p))
    k = min(iw / w, ih / h) / z
    cx = iw / 2 + (iw - w * k) / 2 * (0.5 - p) * (1 if mode % 3 else -1); cy = ih / 2
    A = np.array([[1 / k, 0, w / 2 - cx / k], [0, 1 / k, h / 2 - cy / k]], np.float32)
    return cv2.warpAffine(img, A, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

def shade(w, h, top_end, foot):
    """Blue fade behind the text: strong at the top, clear over the friends, soft at the foot."""
    a = np.zeros(h, np.float32); y = np.arange(h)
    a = np.where(y < top_end * .72, .93, np.clip(.93 * (1 - (y - top_end * .72) / (top_end * .42)), 0, 1))
    a = np.maximum(a, np.clip((y - foot) / (h - foot), 0, 1) * .92)
    L = np.zeros((h, w, 4), np.uint8); L[..., :3] = DARK
    t = np.clip(y / h, 0, 1)[:, None]
    L[..., :3] = (np.array(BLUE) * (1 - t) + np.array(DARK) * t).astype(np.uint8)[:, None, :]
    L[..., 3] = (a * 255).astype(np.uint8)[:, None]
    return Image.fromarray(L, 'RGBA')

def stack(items, top=TOP, end=TEXT_END, maxgap=0):
    """items: [(image, gap_after)] -> layers with staggered delays; checks they stay above the faces."""
    els, y = [], top
    for i, (im, gap) in enumerate(items):
        els.append((im, M, y, 0.12 * i)); y += im.height + gap
    if y > end + 40: ERRORS.append(f'text runs into the picture ({y} > {end + 40})')
    return els

def pill(text, delay=.5):
    s = 46
    probe = ImageDraw.Draw(Image.new('RGB', (1, 1)))
    while tw(probe, text, 'Bold', s) > W - 2 * M - 60 and s > 30: s -= 2
    e = chip_el(text, s); return (e, (W - e.width) // 2, PILL_Y, delay)

def slides_for(sp):
    school = sp['kind'] == 'school'; word = 'school' if school else 'college'
    sc = sp.get('scenes', {}); then = sc.get('then', word + '-friends'); now = sc.get('now', 'college-friends')
    big = lambda t, s=92, c=WHITE, n=2: wrapped(t, 'Bold', s, c, max_lines=n, gap=1.12)
    out = []
    # 1 hook
    it = [(chip_el(f'{word.upper()} FRIENDS'), 26), (big('Did you study here?', 62, WHITE, 1), 2),
          (big(sp['name'], sp.get('name_size', 100), YEL), 2), (wrapped(sp['place'], 'Medium', 46, WHITE, max_lines=1), 0)]
    e = stack(it); e.append(pill(sp.get('hook_te') or f'Since {sp["since"]}')); out.append((e, 3.2, then))
    # 2 fact
    f = sp['fact']; it = [(chip_el(f'SINCE {sp["since"]}'), 20)]
    if f.get('big'): it.append((text_el([f['big']], 'Bold', fit_size(f['big'], 'Bold', 170, W - 2 * M), YEL, gap=1.0), 0))
    it.append((big(f['text'], 58, WHITE, 3), 0)); e = stack(it)
    if f.get('note'): e.append(pill(f['note']))
    out.append((e, 3.4, then))
    # 3 memories
    e = stack([(chip_el('REMEMBER?'), 26)] + [(big(t, 88, YEL if i == len(sp['memory']) - 1 else WHITE, 1), 6) for i, t in enumerate(sp['memory'])])
    e = [(im, x, y, d * 2.2) for im, x, y, d in e]; out.append((e, 3.4, then))
    # 4 the gap
    e = stack([(chip_el('BE HONEST'), 26), (big('No WhatsApp group for your batch?', 84, WHITE, 3), 0)])
    e.append(pill(sp.get('gap_te') or f"Let's find our {word} friends again")); out.append((e, 3.0, now))
    # 5 how
    who = 'Your school + passing year' if school else 'Your college + branch + year'
    e = stack([(chip_el('ON RECONNECTIFLY'), 26), (big('Find your batch', 88, YEL, 1), 12),
               (wrapped('1. Open Groups in the app', 'Medium', 50, WHITE, max_lines=1), 0),
               (wrapped('2. ' + who, 'Medium', 50, WHITE, max_lines=1), 0),
               (wrapped('3. Join and say hi', 'Medium', 50, WHITE, max_lines=1), 0)])
    out.append((e, 3.6, now))
    # 6 question
    e = stack([(chip_el('YOUR TURN'), 26), (big('Which batch are you?', 92, WHITE, 2), 8), (big('Comment your year', 60, YEL, 1), 0)])
    e.append(pill(f'Tag one {word} friend you miss')); out.append((e, 2.8, now))
    out.append((R.end_slide(), 3.4, None))
    return out

def over(bg, prem, inv):
    return cv2.add(cv2.multiply(bg, inv, scale=1 / 255), prem)

def layer(els, t, base, logo_im):
    im = base.copy()
    if logo_im: im.alpha_composite(logo_im, (M, 120))
    for el, x, y, dl in els:
        p = 1.0 if t is None else 1 - (1 - max(0., min(1., (t - dl) / .3))) ** 3
        if p <= 0: continue
        e = el
        if p < 1: e = el.copy(); e.putalpha(el.getchannel('A').point(lambda v, p=p: int(v * p)))
        im.alpha_composite(e, (int(x), int(y + (1 - p) * 50)))
    a = np.asarray(im); al = cv2.merge([a[..., 3]] * 3)
    return cv2.multiply(a[..., :3].copy(), al, scale=1 / 255), 255 - al

def label(base, sp):
    im = base.copy(); d = ImageDraw.Draw(im)
    draw(d, (M, H - 120), 'Illustration, not real students. Source: ' + sp['source'], 'Regular', 27, (190, 200, 245)); return im

def main():
    sp = json.load(open(sys.argv[1])); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
    slides = slides_for(sp); total = sum(s[1] for s in slides)
    scenes = {n: scene(n) for n in {s[2] for s in slides if s[2]}}
    base = label(shade(W, H, 850, 1470), sp); solid = R.background(W, H).convert('RGBA'); lg = logo(210)
    stills = []
    for i, (els, dur, sc) in enumerate(slides):
        prem, inv = layer(els, None, base if sc else solid, lg if sc else None)
        stills.append(over(camera(scenes[sc], .5, i), prem, inv) if sc else prem)
    poster(sp, scenes, os.path.join(out, 'poster.jpg')); thumb(sp, scenes, os.path.join(out, 'thumb.jpg'))
    if ERRORS: print('\n'.join(dict.fromkeys(ERRORS))); sys.exit(2)
    if not 20 <= total <= 29: print(f'duration {total:.1f}s outside 20-29s'); sys.exit(3)
    Image.fromarray(stills[0]).save(os.path.join(out, 'cover.jpg'), quality=92)
    cv2.imwrite(os.path.join(out, 'sheet.png'), cv2.cvtColor(np.hstack([cv2.resize(s, (300, 533), interpolation=cv2.INTER_AREA) for s in stills]), cv2.COLOR_RGB2BGR))
    p = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-i', R.MUSIC,
        '-filter_complex', f'[1:a]atrim=0:{total:.2f},volume={VOLUME},afade=t=in:d=0.6,afade=t=out:st={total - 2.5:.2f}:d=2.5[a]', '-map', '0:v', '-map', '[a]',
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-t', f'{total:.2f}', '-movflags', '+faststart',
        os.path.join(out, 'video.mp4')], stdin=subprocess.PIPE)
    done = 0.
    for i, (els, dur, sc) in enumerate(slides):
        n = round(dur * FPS); last = max(e[3] for e in els) + .32; fixed = None
        for f in range(n):
            t = f / FPS
            if i == 0 or t >= last:
                if fixed is None: fixed = layer(els, None, base if sc else solid, lg if sc else None)
                prem, inv = fixed
            else: prem, inv = layer(els, t, base if sc else solid, lg if sc else None)
            fr = over(camera(scenes[sc], f / n, i), prem, inv) if sc else prem.copy()
            fr[:12] = DARK; fr[:12, :int(W * (done + t) / total)] = YEL
            p.stdin.write(fr.tobytes())
        done += dur
    p.stdin.close(); p.wait()
    if p.returncode: sys.exit('ffmpeg failed')
    print(f'ok: {len(slides)} slides, {total:.1f}s')

def poster(sp, scenes, path):
    w, h, m = 1080, 1350, 70; word = sp['kind']
    src = scenes[sp.get('scenes', {}).get('then', word + '-friends')]
    y0 = int(src.shape[0] * .19); pic = src[y0:y0 + int(src.shape[1] * h / w)]
    im = Image.fromarray(cv2.resize(pic, (w, h), interpolation=cv2.INTER_AREA)).convert('RGBA')
    im.alpha_composite(shade(w, h, 460, 1000)); d = ImageDraw.Draw(im)
    im.alpha_composite(logo(190), (m, 50)); c = chip_el(f'{word.upper()} FRIENDS', 32); im.alpha_composite(c, (w - m - c.width, 66))
    y = 190; draw(d, (m, y), 'Did you study here?', 'Bold', 50, WHITE); y += 70
    for ln in R.wrap(d, sp['name'], 'Bold', 78, w - 2 * m): draw(d, (m, y), ln, 'Bold', 78, YEL); y += 88
    draw(d, (m, y + 16), f'{sp["place"]}  |  Since {sp["since"]}', 'Medium', 34, WHITE); y += 60
    if y > 520: ERRORS.append(f'poster text runs into the picture ({y})')
    draw(d, (m, 1055), "Let's find our " + word + ' friends again', 'Bold', 42, YEL)
    d.rounded_rectangle([m, 1130, w - m, 1260], radius=24, fill=WHITE)
    draw(d, (m + 32, 1150), 'Find your batch on', 'Medium', 30, (60, 70, 150)); draw(d, (m + 32, 1188), 'ReconnectIFly', 'Bold', 46, BLUE)
    bx = w - m - 330; d.rounded_rectangle([bx, 1152, bx + 305, 1238], radius=18, fill=(0, 0, 0))
    d.polygon([(bx + 24, 1171), (bx + 24, 1219), (bx + 66, 1195)], fill=YEL)
    draw(d, (bx + 84, 1158), 'GET IT ON', 'Medium', 20, WHITE); draw(d, (bx + 84, 1180), 'Google Play', 'Bold', 34, WHITE)
    draw(d, (m, 1290), 'Illustration, not real students. Source: ' + sp['source'], 'Regular', 21, (190, 200, 245))
    im.convert('RGB').save(path, quality=92)

def thumb(sp, scenes, path):
    w, h = 1280, 720; word = sp['kind']; src = scenes[sp.get('scenes', {}).get('then', word + '-friends')]
    im = R.background(w, h).convert('RGBA'); y0 = int(src.shape[0] * .40)
    pic = src[y0:y0 + int(src.shape[1] * h / 760)]
    im.paste(Image.fromarray(cv2.resize(pic, (760, h), interpolation=cv2.INTER_AREA)), (w - 760, 0))
    g = np.zeros((h, w, 4), np.uint8); g[..., :3] = np.asarray(im)[:, 510:511, :3]; x = np.arange(w)
    g[..., 3] = (np.clip(1 - (x - 520) / 260, 0, 1) * 255).astype(np.uint8); g[:, :520, 3] = 0
    im.alpha_composite(Image.fromarray(g, 'RGBA')); d = ImageDraw.Draw(im)
    im.alpha_composite(logo(180), (50, 36)); y = 190
    draw(d, (54, y), 'Did you study here?', 'Bold', 46, WHITE); y += 70
    n = 84
    while n > 52 and len(R.wrap(d, sp['name'], 'Bold', n, 600)) > 2: n -= 6
    for ln in R.wrap(d, sp['name'], 'Bold', n, 600): draw(d, (54, y), ln, 'Bold', n, YEL); y += n + 10
    draw(d, (54, y + 8), sp['place'].split(',')[0] + ', since ' + sp['since'], 'Bold', fit_size(sp['place'].split(',')[0] + ', since ' + sp['since'], 'Bold', 46, 560), WHITE); y += 70
    if y > h - 20: ERRORS.append(f'thumbnail overflows ({y})')
    im.convert('RGB').save(path, quality=90)

if __name__ == '__main__':
    main()
