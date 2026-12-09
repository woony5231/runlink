"""표지 v2 (2026-12-09) — 파주톡·오픈런·신청런 공통 표지 그리기

- 파주톡: 사진 꽉 채움 + 아래 어둡게 + 주제 태그 + 제목 2줄
- 오픈런: 흰 테두리 사진/포스터 3장 기울여 겹치기 + 테두리 둥근 글씨(Jua)
- 신청런: 테두리·그림자 큰 제목(Black Han Sans) + 날짜 알약 + 아래 사진 또는 코드 그림
글꼴: ~/fonts/title/Jua-Regular.ttf, ~/fonts/title/BlackHanSans-Regular.ttf (없으면 각 스크립트 굵은 글꼴로 대신)
  ※ ~/fonts 바로 아래에 두면 다른 스크립트의 글꼴 자동 찾기가 이 글꼴을 본문용으로 잡아버려서 title 폴더에 따로 둠
끄기: COVER_V2=0 으로 실행하면 예전 표지
사진은 픽셀만 새 이미지로 복사해서 메타데이터(EXIF·C2PA 등)가 남지 않음. AI 이미지 안 씀.
"""
import os
from PIL import Image, ImageDraw, ImageFont

ON = os.environ.get("COVER_V2", "1") != "0"
W, H = 1080, 1350
FONT_DIR = os.path.expanduser("~/fonts/title")
try:
    import card_art
except Exception:
    card_art = None


def _title_font(name, size, fallback):
    p = os.path.join(FONT_DIR, name)
    if os.path.exists(p):
        return ImageFont.truetype(p, size)
    return fallback(size)


def fit(path, w, h):
    with Image.open(path) as src:
        src = src.convert("RGB")
        k = max(w / src.width, h / src.height)
        src = src.resize((max(w, round(src.width * k)), max(h, round(src.height * k))), Image.LANCZOS)
        l, t = (src.width - w) // 2, (src.height - h) // 2
        out = Image.new("RGB", (w, h))
        out.paste(src.crop((l, t, l + w, t + h)))
    return out


def vgrad(c1, c2, w=W, h=H):
    im = Image.new("RGB", (w, h)); d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / (h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    return im


def _shade(im, start, alpha, top=0):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    s = int(H * start)
    for y in range(s, H):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(255 * alpha * (y - s) / (H - s))))
    for y in range(top):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(110 * (1 - y / top))))
    return Image.alpha_composite(im.convert("RGBA"), ov)


def _tsafe(t):
    """제목 글꼴(Jua·Black Han Sans)에 없는 기호를 바꿈"""
    return str(t).replace("·", " ").replace("–", "-").replace("—", "-").replace("…", "...")


def looks_like_photo(path):
    """로고·글자만 있는 이미지(흰 바탕이 대부분)나 너무 길쭉한 배너는 표지 사진에서 뺌"""
    try:
        with Image.open(path) as im:
            if max(im.width / im.height, im.height / im.width) > 2.6:
                return False
            px = list(im.convert("L").resize((48, 48)).getdata())
        light = sum(1 for v in px if v > 235) / len(px)
        dark = sum(1 for v in px if v < 20) / len(px)
        return light < 0.6 and dark < 0.75
    except Exception:
        return False


def _stroked(d, xy, txt, font, fill, stroke, sw, anchor="mm", shadow=None):
    """테두리를 먼저 다 그리고 글자를 위에 덮음 (옆 글자 테두리가 글자를 가리지 않게)"""
    txt = _tsafe(txt)
    if shadow:
        d.text((xy[0], xy[1] + shadow), txt, font=font, fill=stroke, stroke_width=sw, stroke_fill=stroke, anchor=anchor)
    d.text(xy, txt, font=font, fill=stroke, stroke_width=sw, stroke_fill=stroke, anchor=anchor)
    d.text(xy, txt, font=font, fill=fill, anchor=anchor)


def _pill(d, x, y, txt, bg, fg, font, center=False, pad=24):
    w = d.textlength(txt, font=font); h = font.size + 26
    if center:
        x = x - (w + pad * 2) / 2
    d.rounded_rectangle([x, y, x + w + pad * 2, y + h], radius=h // 2, fill=bg)
    d.text((x + pad, y + h / 2), txt, font=font, fill=fg, anchor="lm")
    return w + pad * 2


def _shrink(d, txt, make, size, maxw, low=40):
    txt = _tsafe(txt)
    f = make(size)
    while size > low and d.textlength(txt, font=f) > maxw:
        size -= 4; f = make(size)
    return f


def _one_line(d, txt, font, maxw):
    txt = " ".join(str(txt or "").split())
    if d.textlength(txt, font=font) <= maxw:
        return txt
    while txt and d.textlength(txt + "…", font=font) > maxw:
        txt = txt[:-1]
    return txt.rstrip() + "…"


def image_path(url_or_path):
    """주소면 card_art 로 받아 저장한 경로, 파일 경로면 그대로. 실패하면 None"""
    if not url_or_path:
        return None
    if os.path.isfile(str(url_or_path)):
        return url_or_path
    if card_art:
        try:
            return card_art.fetch_image(url_or_path)
        except Exception:
            return None
    return None


# ---------------- 파주톡 ----------------
def paju(photo, font, accent, pill_text, t1, t2, small, credit, swipe=True):
    """font(size, weight) = 파주톡 스크립트의 글꼴 함수"""
    im = _shade(fit(photo, W, H), 0.40, 0.9, top=220)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([60, 60, 300, 122], radius=31, fill="white")
    d.text((180, 91), "PAJU TALK", font=font(30, "Black"), fill=accent, anchor="mm")
    _pill(d, 60, 790, pill_text, accent, (35, 35, 35), font(32, "Bold"))
    d.text((60, 880), small, font=font(38, "Medium"), fill="white")
    f1 = _shrink(d, t1, lambda s: font(s, "Black"), 96, W - 120)
    f2 = _shrink(d, t2, lambda s: font(s, "Black"), 96, W - 120)
    d.text((60, 940), t1, font=f1, fill="white")
    d.text((60, 1055), t2, font=f2, fill=accent)
    d.text((60, H - 70), _one_line(d, credit, font(24, "Medium"), 760), font=font(24, "Medium"), fill=(235, 235, 235), anchor="ls")
    if swipe:
        d.text((W - 60, H - 70), "SWIPE  →", font=font(34, "Black"), fill="white", anchor="rs")
    return im.convert("RGB")


# ---------------- 오픈런 ----------------
NAVY, NAVY2 = (17, 20, 45), (32, 38, 82)
LIME, PINK, SKY = (200, 255, 60), (255, 79, 139), (120, 200, 255)


def openrun(images, f, tag, line1, parts, chips, sub, footer, art=None):
    """images: 사진 경로 최대 3개 / f(size, bold) = 오픈런 글꼴 / parts: [(글자, 색)] / footer(d)
    art(img, box): 사진이 모자랄 때 그 칸을 채우는 그림 함수"""
    im = vgrad(NAVY, NAVY2).convert("RGBA")
    jua = lambda s: _title_font("Jua-Regular.ttf", s, lambda z: f(z))
    frames = [((50, 150), (310, 420), -6), ((375, 110), (310, 440), 3), ((700, 170), (310, 420), 7)]
    for i, ((x, y), (w, h), rot) in enumerate(frames):
        fr = Image.new("RGBA", (w + 24, h + 24), (255, 255, 255, 255))
        if i < len(images):
            fr.paste(fit(images[i], w, h), (12, 12))
        else:
            ph = Image.new("RGB", (w, h), (36, 42, 90))
            if art:
                try:
                    try:
                        art(ph, (0, 0, w, h), i - len(images))   # 빈 칸마다 다른 그림
                    except TypeError:
                        art(ph, (0, 0, w, h))
                except Exception:
                    pass
            fr.paste(ph, (12, 12))
        fr = fr.rotate(rot, expand=True, resample=Image.BICUBIC)
        im.paste(fr, (x, y), fr)
    d = ImageDraw.Draw(im)
    tw = d.textlength(tag, font=f(30))
    d.rounded_rectangle([60, 50, 100 + tw, 106], radius=28, fill=PINK)
    d.text((80, 78), tag, font=f(30), fill="white", anchor="lm")
    d.text((W / 2, 715), _one_line(d, sub, f(36), W - 120), font=f(36), fill=(210, 215, 240), anchor="mm")
    _stroked(d, (W / 2, 830), line1, _shrink(d, line1, jua, 118, W - 120), LIME, NAVY, 10)
    pf = jua(96)
    parts = [(_tsafe(t), c) for t, c in parts]
    total = sum(d.textlength(t, font=pf) for t, _ in parts)
    if total > W - 120:
        pf = jua(int(96 * (W - 120) / total)); total = sum(d.textlength(t, font=pf) for t, _ in parts)
    x = (W - total) / 2
    for t, c in parts:
        _stroked(d, (x, 955), t, pf, c, NAVY, 10, anchor="lm"); x += d.textlength(t, font=pf)
    cf = f(30); widths = [d.textlength(t, font=cf) + 48 for t, _ in chips]
    x = (W - sum(widths) - 28 * (len(chips) - 1)) / 2
    for (t, c), w in zip(chips, widths):
        _pill(d, x, 1060, t, c, NAVY, cf); x += w + 28
    footer(d)
    return im.convert("RGB")


# ---------------- 신청런 ----------------
CREAM, TEAL, ORANGE, INK = (255, 248, 236), (0, 150, 128), (255, 107, 53), (31, 42, 68)


def _drawn_money(d):
    d.rounded_rectangle([340, 860, 740, 1150], radius=40, fill=ORANGE)
    d.polygon([(340, 900), (540, 1030), (740, 900)], fill=(220, 80, 35))
    for cx, cy, r in [(220, 1080, 78), (270, 960, 52)]:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 210, 80))
        d.ellipse([cx - r + 14, cy - r + 14, cx + r - 14, cy + r - 14], outline=(230, 170, 40), width=6)


def sincheong(f, top_line, line1, line2, date_pill, footer, photo=None, label="", credit="", art=None):
    """f(size, bold) = 신청런 글꼴 / footer(d) / photo 없으면 art(img, box) 또는 봉투·동전 그림"""
    im = vgrad(CREAM, (190, 232, 222)).convert("RGBA")
    d = ImageDraw.Draw(im)
    bhs = lambda s: _title_font("BlackHanSans-Regular.ttf", s, lambda z: f(z))
    d.text((70, 70), "신청런", font=f(34), fill=TEAL)
    d.text((W / 2, 190), _one_line(d, top_line, f(42), W - 140), font=f(42), fill=INK, anchor="mm")
    _stroked(d, (W / 2, 315), line1, _shrink(d, line1, bhs, 140, W - 140), (255, 255, 255), TEAL, 12, shadow=12)
    _stroked(d, (W / 2, 465), line2, _shrink(d, line2, bhs, 140, W - 140), (255, 220, 120), ORANGE, 12, shadow=12)
    _pill(d, W / 2, 575, _one_line(d, date_pill, f(34), W - 220), (255, 255, 255), TEAL, f(34), center=True)
    box = (140, 690, W - 140, 1120)
    bw, bh = box[2] - box[0], box[3] - box[1]
    if photo:
        d.rounded_rectangle([box[0] + 12, box[1] + 14, box[2] + 12, box[3] + 14], radius=36, fill=(150, 200, 190))
        ph = fit(photo, bw, bh)
        m = Image.new("L", ph.size, 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, bw, bh], radius=36, fill=255)
        im.paste(ph, box[:2], m); d = ImageDraw.Draw(im)
    elif art:
        ph = Image.new("RGB", (bw, bh), CREAM)
        try:
            art(ph, (0, 0, bw, bh))
            m = Image.new("L", ph.size, 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, bw, bh], radius=36, fill=255)
            im.paste(ph, box[:2], m)
        except Exception:
            _drawn_money(d)
        d = ImageDraw.Draw(im)
    else:
        _drawn_money(d)
    if label:
        lf = f(30); lab = _one_line(d, label, lf, bw - 80)
        d.rounded_rectangle([box[0] + 20, box[3] - 74, box[0] + 60 + d.textlength(lab, font=lf), box[3] - 20], radius=26, fill="white")
        d.text((box[0] + 40, box[3] - 47), lab, font=lf, fill=INK, anchor="lm")
    if photo and credit:
        d.text((box[2], box[3] + 40), credit, font=f(24, False), fill=(90, 110, 110), anchor="rm")
    d.text((W - 70, 1185), "옆으로 넘겨서 확인 →", font=f(34), fill=TEAL, anchor="ra")
    footer(d)
    return im.convert("RGB")
