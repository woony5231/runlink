# -*- coding: utf-8 -*-
"""
파주톡 '사진 들어간 카드' 샘플 렌더러 (1080x1350, 표지 + 장소별 상세)

- 글자·도형은 전부 코드(PIL)로 그림. AI 생성 이미지 사용 안 함.
- 사진은 '공공누리 제1유형' (출처표시만 하면 자르기·글씨 얹기 가능) 사진만 넣는다.
  place["photo"] 에 파일 경로, place["credit"] 에 출처 문구를 넣으면 그 자리에 들어감.
  사진이 없으면: 샘플 모드에서는 '사진 자리' 표시, 실제 운영에서는 코드로 그린 그림 카드로 대체.
- 사진을 불러올 때 픽셀만 새 이미지로 옮겨 저장 -> EXIF/XMP/IPTC/C2PA 메타데이터가 따라오지 않음.

실행:  python3 paju_photo_card.py [data.json] [출력폴더]
폰트:  PAJU_FONT_DIR 환경변수 (기본 ~/fonts). Pretendard-*.otf 필요.
"""
import json, os, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1080, 1350
FONT_DIR = os.environ.get("PAJU_FONT_DIR", os.path.expanduser("~/fonts"))

# 수요일(아이와 갈 곳) 초록 테마
G1 = (22, 163, 74)
G2 = (13, 110, 95)
DARK = (17, 38, 30)
BG = (244, 250, 246)
WHITE = (255, 255, 255)
GRAY = (110, 125, 118)
LIGHT = (220, 236, 226)
YELLOW = (253, 224, 71)


def font(size, weight="Bold"):
    return ImageFont.truetype(os.path.join(FONT_DIR, f"Pretendard-{weight}.otf"), size)


def tw(d, s, f):
    return d.textlength(s, font=f)


def vgrad(w, h, top, bottom):
    g = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(h - 1, 1)
        g.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return g.resize((w, h))


def load_photo(path, w, h):
    """사진을 w x h 로 가운데 잘라 맞춤. 픽셀만 복사해서 메타데이터 제거."""
    src = Image.open(path)
    src = src.convert("RGB")
    clean = Image.new("RGB", src.size)
    clean.paste(src)                      # 픽셀만 옮김 (info/exif/icc 없음)
    sw, sh = clean.size
    scale = max(w / sw, h / sh)
    clean = clean.resize((int(sw * scale + 0.5), int(sh * scale + 0.5)), Image.LANCZOS)
    x = (clean.width - w) // 2
    y = (clean.height - h) // 2
    return clean.crop((x, y, x + w, y + h))


def placeholder(w, h, label):
    """샘플용 '사진 자리'. 실제 게시엔 절대 쓰지 않음."""
    im = Image.new("RGB", (w, h), (205, 214, 209))
    d = ImageDraw.Draw(im)
    for k in range(-h, w, 36):
        d.line([(k, 0), (k + h, h)], fill=(196, 206, 200), width=14)
    cx, cy = w // 2, h // 2 - 40
    d.rounded_rectangle((cx - 90, cy - 60, cx + 90, cy + 65), 22, outline=(120, 135, 128), width=8)
    d.rounded_rectangle((cx - 40, cy - 82, cx + 30, cy - 58), 8, fill=(120, 135, 128))
    d.ellipse((cx - 38, cy - 32, cx + 38, cy + 44), outline=(120, 135, 128), width=8)
    f = font(34, "SemiBold")
    for i, line in enumerate(label.split("\n")):
        d.text(((w - tw(d, line, f)) / 2, cy + 100 + i * 46), line, font=f, fill=(85, 100, 93))
    return im


def drawn_scene(w, h, kind="nature"):
    """공공누리 1유형 사진이 없을 때 쓰는 '코드로 그린 그림' (AI 아님)."""
    im = vgrad(w, h, (187, 236, 208), (120, 200, 160))
    d = ImageDraw.Draw(im)
    d.ellipse((w - 260, 70, w - 120, 210), fill=(255, 236, 150))
    d.polygon([(0, h * .72), (w * .28, h * .38), (w * .55, h * .72)], fill=(52, 150, 100))
    d.polygon([(w * .35, h * .72), (w * .68, h * .30), (w, h * .72)], fill=(30, 120, 85))
    d.rectangle((0, h * .70, w, h), fill=(80, 170, 120))
    if kind == "water":
        d.ellipse((w * .15, h * .76, w * .85, h * .96), fill=(120, 190, 230))
    for tx in (120, 200, w - 220, w - 140):
        d.polygon([(tx, h * .62), (tx - 34, h * .78), (tx + 34, h * .78)], fill=(20, 100, 70))
    return im


def paste_round(base, im, xy, r):
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), r, fill=255)
    base.paste(im, xy, mask)


def get_photo(place, w, h, sample):
    p = place.get("photo")
    if p and os.path.exists(p):
        return load_photo(p, w, h), place.get("credit", "")
    if sample and place.get("sample_slot", True):
        return placeholder(w, h, "실제 사진 자리\n(관광공사 공공누리 제1유형)"), "사진: 한국관광공사 (공공누리 제1유형)"
    return drawn_scene(w, h, place.get("scene", "nature")), ""


def credit_text(d, xy_right, text, fill, size=22, outline=None):
    if not text:
        return
    f = font(size, "Medium")
    x, y = xy_right
    kw = {"stroke_width": 2, "stroke_fill": outline} if outline else {}
    d.text((x - tw(d, text, f), y), text, font=f, fill=fill, **kw)


def cover(data, sample):
    ph_h = 780
    im = Image.new("RGB", (W, H), G2)
    im.paste(vgrad(W, H - ph_h, (16, 128, 88), G2), (0, ph_h))
    photo, credit = get_photo(data["places"][0], W, ph_h, sample)
    im.paste(photo, (0, 0))
    # 사진 아래쪽을 초록으로 자연스럽게 덮기
    fade = Image.new("RGBA", (W, 300))
    fd = ImageDraw.Draw(fade)
    for y in range(300):
        a = int(255 * (y / 299) ** 1.6)
        fd.line([(0, y), (W, y)], fill=(16, 128, 88, a))
    im.paste(fade, (0, ph_h - 300), fade)
    d = ImageDraw.Draw(im)

    # 상단 라벨
    f = font(30, "Bold")
    tag = f"{data['weekday']}요일 · {data['topic']}"
    d.rounded_rectangle((56, 56, 56 + tw(d, tag, f) + 48, 116), 30, fill=(255, 255, 255))
    d.text((80, 67), tag, font=f, fill=G2)
    credit_text(d, (W - 40, 50), credit, (255, 255, 255), 22, outline=(0, 0, 0))  # 밝은 사진 위에서도 읽히게

    # 제목
    y = 790
    for line in data["title"]:
        d.text((60, y), line, font=font(92, "ExtraBold"), fill=WHITE)
        y += 112
    d.text((62, y + 6), data["date"], font=font(34, "SemiBold"), fill=(210, 245, 225))

    # 장소 칩 (반투명은 RGBA 레이어에 그려서 합성)
    x, y = 60, y + 76
    f = font(30, "SemiBold")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for i, p in enumerate(data["places"], 1):
        s = f"{i} {p['name']}"
        cw = tw(d, s, f) + 44
        if x + cw > W - 60:
            x, y = 60, y + 66
        ld.rounded_rectangle((x, y, x + cw, y + 54), 27, fill=(255, 255, 255, 46), outline=(255, 255, 255, 200), width=2)
        ld.text((x + 22, y + 9), s, font=f, fill=WHITE)
        x += cw + 14
    im = Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")
    d = ImageDraw.Draw(im)

    f = font(28, "Medium")
    d.text((60, H - 72), "@pajutalk", font=font(28, "Bold"), fill=YELLOW)
    s = "옆으로 넘겨보세요  →"
    d.text((W - 60 - tw(d, s, f), H - 72), s, font=f, fill=WHITE)
    return im


def detail(data, idx, sample):
    p = data["places"][idx]
    total = len(data["places"])
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)

    # 머리줄
    d.text((60, 46), data["topic"], font=font(30, "Bold"), fill=G2)
    s = f"{idx + 1} / {total}"
    f = font(30, "SemiBold")
    d.text((W - 60 - tw(d, s, f), 46), s, font=f, fill=GRAY)

    # 사진
    px, py, pw, phh = 60, 110, 960, 620
    sh = Image.new("RGBA", (pw + 40, phh + 40), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((20, 26, pw + 20, phh + 20), 36, fill=(0, 60, 30, 60))
    im.paste(sh.filter(ImageFilter.GaussianBlur(12)), (px - 20, py - 20), sh.filter(ImageFilter.GaussianBlur(12)))
    photo, credit = get_photo(p, pw, phh, sample)
    paste_round(im, photo, (px, py), 36)
    d = ImageDraw.Draw(im)
    credit_text(d, (px + pw, py + phh + 14), credit, GRAY, 22)

    # 번호 동그라미
    cx, cy = px + 70, py + phh
    d.ellipse((cx - 52, cy - 52, cx + 52, cy + 52), fill=G1, outline=BG, width=8)
    n = str(idx + 1)
    fn = font(52, "ExtraBold")
    d.text((cx - tw(d, n, fn) / 2, cy - 33), n, font=fn, fill=WHITE)

    # 이름 + 지역
    y = py + phh + 74
    d.text((60, y), p["name"], font=font(66, "ExtraBold"), fill=DARK)
    y += 88
    d.text((62, y), p["area"], font=font(32, "Medium"), fill=GRAY)
    y += 64

    # 정보 줄
    for label, key in (("이런 점이 좋아요", "good"), ("알아두면 좋아요", "tip")):
        if not p.get(key):
            continue
        d.rounded_rectangle((60, y, W - 60, y + 112), 24, fill=WHITE, outline=LIGHT, width=2)
        d.ellipse((88, y + 26, 104, y + 42), fill=G1)
        d.text((118, y + 16), label, font=font(26, "Bold"), fill=G2)
        d.text((88, y + 56), p[key], font=font(32, "SemiBold"), fill=DARK)
        y += 128

    d.text((60, H - 72), "@pajutalk", font=font(28, "Bold"), fill=G1)
    s = "저장해두고 주말에 가보세요"
    f = font(26, "Medium")
    d.text((W - 60 - tw(d, s, f), H - 70), s, font=f, fill=GRAY)
    return im


def save_clean(im, path):
    out = Image.new("RGB", im.size)
    out.paste(im.convert("RGB"))
    out.save(path, "PNG", optimize=True)  # exif/icc/pnginfo 넘기지 않음


def main():
    data_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "sample_data.json")
    out = sys.argv[2] if len(sys.argv) > 2 else "out"
    sample = "--real" not in sys.argv
    os.makedirs(out, exist_ok=True)
    data = json.load(open(data_path, encoding="utf-8"))
    save_clean(cover(data, sample), os.path.join(out, "paju_01_cover.png"))
    for i in range(len(data["places"])):
        save_clean(detail(data, i, sample), os.path.join(out, f"paju_{i + 2:02d}.png"))
    print("done:", out)


if __name__ == "__main__":
    main()
