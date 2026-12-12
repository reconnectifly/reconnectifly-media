#!/usr/bin/env python3
"""ReconnectIFly animated reel + cover + thumbnail + poster generator.

Usage:  python3 tools/rif_reel.py spec.json OUT_DIR
Writes OUT_DIR/{video.mp4, cover.jpg, thumb.jpg, poster.jpg, sheet.png}.
Exits non-zero (and prints why) if any text overflows or uses a glyph the fonts lack.

spec.json:
{
  "category": "AP GOVT JOBS",              # chip on the hook slide
  "hook": {
    "top":   "AP DSC 2026",                 # small line above the big text
    "big":   "16,347",                      # huge yellow number/word (keep <= 8 chars)
    "label": "teacher posts",               # under the big text
    "sub":   "Apply by 20 December",        # white line
    "telugu": "టీచర్ ఉద్యోగాలు"               # optional Telugu line (no punctuation needed)
  },
  "slides": [                                # 5-8 slides, ONE fact each
    {"kicker": "SALARY", "big": "Rs 45,000+", "text": "Starting pay for SGT (approx.)", "telugu": "..."}
  ],
  "question": "Which post are you applying for?",   # last content slide (comment prompt)
  "source": "apdsc.apcfss.in",
  "poster": {"headline": "...", "sub": "...", "cards": [["Head", "Body"], ["Head", "Body"], ["Head", "Body"]]}
}
"""
import json, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POP = '/usr/share/fonts/truetype/google-fonts/Poppins-%s.ttf'
TEL = os.path.join(REPO, 'brand/fonts/NotoSansTelugu-%s.ttf')
MUSIC = os.path.join(REPO, 'brand/reconnectifly-music.mp3')
LOGO_W = os.path.join(REPO, 'brand/logo-white-transparent.png')
PLAY = 'play.google.com/store/apps/details?id=com.heeltech.appreconnectifly'

BLUE = (4, 15, 169); DARK = (2, 6, 90); WHITE = (255, 255, 255)
YEL = (255, 204, 0); LIGHT = (215, 222, 255); CARD = (22, 36, 200); RING = (38, 52, 205)
FPS = 30
ERRORS = []

_fc = {}
def F(weight, size, telugu=False):
    key = (weight, size, telugu)
    if key not in _fc:
        if telugu:
            _fc[key] = ImageFont.truetype(TEL % ('700' if weight in ('Bold', 'SemiBold') else '400'), size,
                                          layout_engine=ImageFont.Layout.RAQM)
        else:
            _fc[key] = ImageFont.truetype(POP % weight, size)
    return _fc[key]

_cmaps = {}
def cmap(path):
    if path not in _cmaps:
        _cmaps[path] = set(TTFont(path).getBestCmap())
    return _cmaps[path]

def is_te(ch): return 0x0C00 <= ord(ch) <= 0x0C7F or ch in '‌‍'

def runs(text):
    out, cur, te = [], '', None
    for ch in text:
        t = is_te(ch) if not ch.isspace() else te
        if te is None: te = t
        if t != te and cur:
            out.append((cur, te)); cur = ''
        te = t; cur += ch
    if cur: out.append((cur, bool(te)))
    return out

def check_glyphs(text):
    pop = cmap(POP % 'Bold'); tel = cmap(TEL % '700')
    for ch in text:
        if ch.isspace(): continue
        if ord(ch) not in (tel if is_te(ch) else pop):
            ERRORS.append(f'missing glyph {ch!r} (U+{ord(ch):04X}) in: {text}')

def tw(d, text, weight, size):
    return sum(d.textlength(r, font=F(weight, size, te)) for r, te in runs(text))

def draw(d, xy, text, weight, size, fill):
    check_glyphs(text)
    x, y = xy
    for r, te in runs(text):
        f = F(weight, size, te)
        d.text((x, y + (int(size * -0.12) if te else 0)), r, font=f, fill=fill)
        x += d.textlength(r, font=f)

def wrap(d, text, weight, size, maxw):
    lines, cur = [], ''
    for w in text.split():
        t = (cur + ' ' + w).strip()
        if tw(d, t, weight, size) <= maxw: cur = t
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    for ln in lines:
        if tw(d, ln, weight, size) > maxw: ERRORS.append(f'word too wide: {ln}')
    return lines

def logo(width):
    im = Image.open(LOGO_W).convert('RGBA')
    a = im.split()[3].point(lambda v: 0 if v < 12 else v)
    im.putalpha(a); im = im.crop(a.getbbox())
    return im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)

def background(w, h, phase=0.0):
    im = Image.new('RGB', (w, h), BLUE); d = ImageDraw.Draw(im)
    for y in range(0, h, 2):
        t = y / h
        d.rectangle([0, y, w, y + 2], fill=tuple(int(BLUE[i] * (1 - t) + DARK[i] * t) for i in range(3)))
    dx = int(30 * phase)
    d.ellipse([w - 380 + dx, -220, w + 260 + dx, 420], outline=RING, width=40)
    d.ellipse([-260 - dx, h - 360, 300 - dx, h + 200], outline=RING, width=36)
    return im

# ---------- layered slides: list of (RGBA element image, x, y, delay) ----------
W, H, M = 1080, 1920, 84

class Layer:
    def __init__(self, w, h):
        self.im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); self.d = ImageDraw.Draw(self.im)

def text_el(lines, weight, size, fill, gap=1.15, maxw=W - 2 * M, center=False):
    probe = ImageDraw.Draw(Image.new('RGB', (1, 1)))
    lh = int(size * gap)
    L = Layer(maxw, lh * len(lines) + int(size * 0.35))
    for i, ln in enumerate(lines):
        x = (maxw - tw(probe, ln, weight, size)) / 2 if center else 0
        draw(L.d, (x, i * lh), ln, weight, size, fill)
    return L.im

def wrapped(text, weight, size, fill, maxw=W - 2 * M, gap=1.15, center=False, max_lines=None):
    probe = ImageDraw.Draw(Image.new('RGB', (1, 1)))
    lines = wrap(probe, text, weight, size, maxw)
    if max_lines and len(lines) > max_lines: ERRORS.append(f'too many lines ({len(lines)}): {text}')
    return text_el(lines, weight, size, fill, gap, maxw, center)

def chip_el(label, size=40, fg=BLUE, bg=YEL):
    probe = ImageDraw.Draw(Image.new('RGB', (1, 1)))
    w = int(tw(probe, label, 'Bold', size)) + 60; h = size + 36
    L = Layer(w, h); L.d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=bg)
    draw(L.d, (30, 13), label, 'Bold', size, fg)
    return L.im

def fit_size(text, weight, start, maxw):
    probe = ImageDraw.Draw(Image.new('RGB', (1, 1))); s = start
    while s > 60 and tw(probe, text, weight, s) > maxw: s -= 4
    return s

def center(els, y0, y1, top=330, bottom=1720):
    """Shift elements so the block y0..y1 sits in the middle of top..bottom."""
    off = int((top + bottom) / 2 - (y0 + y1) / 2)
    off = max(top - y0, off)
    return [(e, x, y + off, dl) for e, x, y, dl in els]

def hook_slide(spec):
    h = spec['hook']; els = []; y = 420
    els.append((chip_el(spec.get('category', 'TRENDING'), 44), M, y, 0.0)); y += 130
    if h.get('top'):
        im = wrapped(h['top'], 'Bold', 80, WHITE, max_lines=2); els.append((im, M, y, 0.1)); y += im.height + 10
    s = fit_size(h['big'], 'Bold', 250, W - 2 * M)
    im = text_el([h['big']], 'Bold', s, YEL, gap=1.0); els.append((im, M, y, 0.25)); y += im.height
    if h.get('label'):
        im = wrapped(h['label'], 'Bold', 72, WHITE, max_lines=2); els.append((im, M, y, 0.4)); y += im.height + 30
    if h.get('sub'):
        im = wrapped(h['sub'], 'Medium', 56, LIGHT, max_lines=2); els.append((im, M, y, 0.55)); y += im.height + 20
    if h.get('telugu'):
        im = wrapped(h['telugu'], 'Bold', 62, YEL, max_lines=2); els.append((im, M, y, 0.7)); y += im.height
    if y - 420 > 1720 - 330: ERRORS.append(f'hook slide overflows ({y})')
    return center(els, 420, y)

def fact_slide(s, idx, total):
    els = []; y = 470
    els.append((chip_el(s['kicker']), M, y, 0.0)); y += 140
    if s.get('big'):
        sz = fit_size(s['big'], 'Bold', 190, W - 2 * M)
        im = text_el([s['big']], 'Bold', sz, YEL, gap=1.0); els.append((im, M, y, 0.12)); y += im.height + 10
    im = wrapped(s['text'], 'Bold', 88 if not s.get('big') else 72, WHITE, max_lines=5)
    els.append((im, M, y, 0.28)); y += im.height + 30
    if s.get('note'):
        im = wrapped(s['note'], 'Regular', 50, LIGHT, max_lines=3); els.append((im, M, y, 0.42)); y += im.height + 20
    if s.get('telugu'):
        im = wrapped(s['telugu'], 'Bold', 60, YEL, max_lines=2); els.append((im, M, y, 0.55)); y += im.height
    if y - 470 > 1720 - 330: ERRORS.append(f'slide {idx} overflows ({y}): {s["text"]}')
    els = center(els, 470, y)
    # step counter top-right
    els.append((chip_el(f'{idx}/{total}', 34, WHITE, CARD), W - M - 150, 150, 0.0))
    return els

def question_slide(q):
    els = []; y = 640
    els.append((chip_el('YOUR TURN'), M, y, 0.0)); y += 150
    im = wrapped(q, 'Bold', 92, WHITE, max_lines=5); els.append((im, M, y, 0.15)); y += im.height + 40
    im = wrapped('Tell us in the comments', 'Medium', 58, YEL); els.append((im, M, y, 0.35)); y += im.height
    return center(els, 640, y)

def end_slide():
    els = []
    lg = logo(700); els.append((lg, (W - lg.width) // 2, 330, 0.0)); y = 330 + lg.height + 90
    im = wrapped('Download ReconnectIFly', 'Bold', 76, WHITE, center=True); els.append((im, M, y, 0.1)); y += im.height + 40
    bw, bh = 640, 150; L = Layer(bw, bh)
    L.d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=30, fill=(0, 0, 0), outline=WHITE, width=3)
    L.d.polygon([(60, 35), (60, 115), (130, 75)], fill=YEL)
    draw(L.d, (165, 22), 'GET IT ON', 'Medium', 32, WHITE); draw(L.d, (165, 58), 'Google Play', 'Bold', 58, WHITE)
    els.append((L.im, (W - bw) // 2, y, 0.2)); y += bh + 80
    els.append((text_el(['play.google.com/store/apps/details?', 'id=com.heeltech.appreconnectifly'], 'Regular', 36, LIGHT, gap=1.35, center=True), M, y, 0.3)); y += 140
    els.append((wrapped('www.reconnectifly.com', 'Bold', 52, YEL, center=True), M, y, 0.35))
    return els

def compose(els, bg, t=None, small_logo=True, source=None):
    """t=None: final state. Otherwise animate each element in after its delay."""
    im = bg.copy().convert('RGBA')
    if small_logo:
        lg = logo(230); im.alpha_composite(lg, (M, 110))
    for el, x, y, delay in els:
        if t is None: a, off = 1.0, 0
        else:
            p = max(0.0, min(1.0, (t - delay) / 0.3)); p = 1 - (1 - p) ** 3
            a, off = p, int((1 - p) * 60)
        if a <= 0: continue
        if a >= 1: e = el
        else:
            e = el.copy(); e.putalpha(el.getchannel('A').point(lambda v, a=a: int(v * a)))
        im.alpha_composite(e, (int(x), int(y + off)))
    if source:
        d = ImageDraw.Draw(im); draw(d, (M, H - 130), 'Source: ' + source, 'Regular', 30, (170, 180, 240))
    return im.convert('RGB')

def render_video(slides, out):
    total = sum(dur for _, dur, _ in slides)
    cmd = ['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
           '-i', '-', '-i', MUSIC, '-filter_complex',
           f'[1:a]atrim=0:{total:.2f},afade=t=in:d=0.4,afade=t=out:st={total - 2.5:.2f}:d=2.5[a]',
           '-map', '0:v', '-map', '[a]', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-b:a', '160k', '-t', f'{total:.2f}', '-movflags', '+faststart', out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    elapsed = 0.0; n = len(slides)
    for si, (els, dur, kw) in enumerate(slides):
        frames = int(round(dur * FPS))
        bgs = {}
        for f in range(frames):
            t = f / FPS
            ph = round(((elapsed + t) / total), 2)
            if ph not in bgs: bgs = {ph: background(W, H, ph)}
            fr = compose(els, bgs[ph], None if si == 0 else t, **kw)  # hook is fully visible from frame 1
            d = ImageDraw.Draw(fr)  # progress bar
            prog = (elapsed + t) / total
            d.rectangle([0, 0, W, 12], fill=DARK); d.rectangle([0, 0, int(W * prog), 12], fill=YEL)
            p.stdin.write(fr.tobytes())
        elapsed += dur
    p.stdin.close(); p.wait()
    if p.returncode: sys.exit('ffmpeg failed')
    return total

def poster(spec, out):
    P = spec['poster']; w, h, m = 1080, 1350, 70
    im = background(w, h).convert('RGBA'); d = ImageDraw.Draw(im)
    lg = logo(200); im.alpha_composite(lg, (m, 60))
    c = chip_el('TRENDING', 36); im.alpha_composite(c, (w - m - c.width, 80))
    y = 230
    for ln in wrap(d, P['headline'], 'Bold', 68, w - 2 * m):
        draw(d, (m, y), ln, 'Bold', 68, WHITE); y += 78
    y += 10
    for ln in wrap(d, P['sub'], 'Medium', 34, w - 2 * m):
        draw(d, (m, y), ln, 'Medium', 34, YEL); y += 44
    y += 24
    for head, body in P['cards']:
        bl = wrap(d, body, 'Regular', 34, w - 2 * m - 70); hgt = 56 + len(bl) * 46 + 50
        d.rounded_rectangle([m, y, w - m, y + hgt], radius=26, fill=CARD, outline=(110, 125, 255), width=3)
        d.rounded_rectangle([m, y, m + 14, y + hgt], radius=7, fill=YEL)
        draw(d, (m + 42, y + 22), head, 'Bold', 44, WHITE); yy = y + 84
        for ln in bl: draw(d, (m + 42, yy), ln, 'Regular', 34, LIGHT); yy += 46
        y += hgt + 20
    if y > h - 190: ERRORS.append(f'poster overflows ({y})')
    by = h - 170
    d.rounded_rectangle([m, by, w - m, by + 120], radius=24, fill=WHITE)
    draw(d, (m + 36, by + 20), 'Download ReconnectIFly', 'Bold', 40, BLUE)
    draw(d, (m + 36, by + 70), 'www.reconnectifly.com', 'Medium', 28, (60, 70, 150))
    bx = w - m - 330
    d.rounded_rectangle([bx, by + 18, bx + 310, by + 102], radius=18, fill=(0, 0, 0))
    d.polygon([(bx + 24, by + 36), (bx + 24, by + 84), (bx + 66, by + 60)], fill=YEL)
    draw(d, (bx + 84, by + 24), 'GET IT ON', 'Medium', 20, WHITE); draw(d, (bx + 84, by + 46), 'Google Play', 'Bold', 34, WHITE)
    draw(d, (m, h - 40), 'Source: ' + spec['source'], 'Regular', 22, (170, 180, 240))
    im.convert('RGB').save(out, quality=92)

def thumbnail(spec, out):
    """1280x720 landscape thumbnail for YouTube search/channel pages (must be < 2 MB)."""
    h = spec['hook']; w, hh = 1280, 720
    im = background(w, hh).convert('RGBA'); d = ImageDraw.Draw(im)
    lg = logo(190); im.alpha_composite(lg, (50, 40))
    c = chip_el(spec.get('category', 'TRENDING'), 34); im.alpha_composite(c, (w - 50 - c.width, 50))
    y = 190
    if h.get('top'):
        draw(d, (60, y), h['top'], 'Bold', fit_size(h['top'], 'Bold', 72, w - 120), WHITE); y += 95
    s = fit_size(h['big'], 'Bold', 230, w - 120)
    draw(d, (60, y - 20), h['big'], 'Bold', s, YEL); y += int(s * 1.0)
    lab = h.get('label') or h.get('sub', '')
    if lab:
        draw(d, (60, y), lab, 'Bold', fit_size(lab, 'Bold', 64, w - 120), WHITE); y += 80
    if y > hh - 20: ERRORS.append(f'thumbnail overflows ({y})')
    im.convert('RGB').save(out, quality=90)

def main():
    spec = json.load(open(sys.argv[1])); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
    src = spec['source']
    facts = spec['slides']
    slides = [(hook_slide(spec), 2.6, dict(source=None))]
    for i, s in enumerate(facts, 1):
        slides.append((fact_slide(s, i, len(facts)), s.get('seconds', 2.8), dict(source=src)))
    if spec.get('question'):
        slides.append((question_slide(spec['question']), 2.4, dict(source=None)))
    slides.append((end_slide(), 3.6, dict(small_logo=False, source=None)))
    # still frames for checking, cover and contact sheet
    stills = [compose(els, background(W, H), None, **kw) for els, _, kw in slides]
    poster(spec, os.path.join(out, 'poster.jpg')); thumbnail(spec, os.path.join(out, 'thumb.jpg'))
    if ERRORS:
        print('\n'.join(ERRORS)); sys.exit(2)
    stills[0].save(os.path.join(out, 'cover.jpg'), quality=92)
    tw_ = 300; sheet = Image.new('RGB', (len(stills) * (tw_ + 10), int(tw_ * 16 / 9)), 'white')
    for i, s in enumerate(stills): sheet.paste(s.resize((tw_, int(tw_ * 16 / 9))), (i * (tw_ + 10), 0))
    sheet.save(os.path.join(out, 'sheet.png'))
    total = sum(dur for _, dur, _ in slides)
    if not 20 <= total <= 29: print(f'WARNING: duration {total:.1f}s outside 20-29s; adjust slide count/seconds'); sys.exit(3)
    render_video(slides, os.path.join(out, 'video.mp4'))
    print(f'ok: {len(slides)} slides, {total:.1f}s')

if __name__ == '__main__':
    main()
