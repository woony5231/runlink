#!/usr/bin/env python3
"""표지 시안 v2 샘플 — 실제 이미지 넣어서 3장 만들기 (노트20 전용, 게시 안 함)

- 파주톡: 한국관광공사 공공누리 제1유형 사진 (paju_photo_fetch.py 사용, 키 ~/.pajutalk.env TOURAPI_KEY)
- 오픈런: KOPIS 공연 포스터 3장 (openrun_daily.py 사용, 키 ~/.publicapi.env KOPIS_KEY)
- 신청런: 서울시 공공서비스예약 이미지 1장 (sincheong_daily.py 사용, 키 ~/.publicapi.env SEOUL_API_KEY)
이미지를 못 받으면 그 자리는 코드로 그린 그림으로 대신함. 메타데이터는 픽셀만 복사해서 없앰.
결과: ~/card_test/v2/  (실제 게시 폴더는 건드리지 않음)
--send 를 붙이면 텔레그램으로 미리보기 3장을 보냄 (게시 아님)
"""
import os, sys, random, datetime as dt
from PIL import Image, ImageDraw, ImageFont
HOME = os.path.expanduser("~")
sys.path.insert(0, HOME)
OUT = os.path.join(HOME, "card_test", "v2")
W, H = 1080, 1350

def _font(names, size):
    for n in names:
        p = os.path.join(HOME, "fonts", n)
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    for p in (f"{HOME}/pajutalk/fonts/NotoSansKR.ttf",):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    sys.exit("[오류] ~/fonts 에 글꼴이 없어요")
def F(s, w="Bold"): return _font([f"Pretendard-{w}.otf", "Pretendard-Bold.otf"], s)
def JUA(s): return _font(["Jua-Regular.ttf", "Pretendard-ExtraBold.otf"], s)
def BHS(s): return _font(["BlackHanSans-Regular.ttf", "Pretendard-Black.otf"], s)

def vgrad(c1, c2, w=W, h=H):
    im = Image.new("RGB", (w, h)); d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / (h - 1); d.line([(0, y), (w, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    return im
def cover_fit(path, w, h):
    """사진을 칸에 꽉 차게 자르고 픽셀만 새로 복사 (EXIF·C2PA 등 메타데이터 없음)"""
    with Image.open(path) as src:
        src = src.convert("RGB")
        k = max(w / src.width, h / src.height)
        src = src.resize((max(w, round(src.width * k)), max(h, round(src.height * k))), Image.LANCZOS)
        l, t = (src.width - w) // 2, (src.height - h) // 2
        out = Image.new("RGB", (w, h)); out.paste(src.crop((l, t, l + w, t + h)))
    return out
def drawn(c1, c2, w, h, seed=1):
    random.seed(seed); base = vgrad(c1, c2, w, h).convert("RGBA")
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    for i in range(3):
        y = int(h * (0.45 + 0.12 * i))
        d.polygon([(0, h)] + [(x, y + int(40 * ((x // 180) % 2) - 20 * i)) for x in range(0, w + 180, 180)] + [(w, h)], fill=(30, 70, 40, 150))
    return Image.alpha_composite(base, ov).convert("RGB")
def shade(im, start=0.38, alpha=0.72):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov); s = int(H * start)
    for y in range(s, H): d.line([(0, y), (W, y)], fill=(0, 0, 0, int(255 * alpha * (y - s) / (H - s))))
    return Image.alpha_composite(im.convert("RGBA"), ov)
def stroked(d, xy, txt, font, fill, stroke, sw, anchor="mm", shadow=None):
    if shadow: d.text((xy[0], xy[1] + shadow), txt, font=font, fill=stroke, stroke_width=sw, stroke_fill=stroke, anchor=anchor)
    d.text(xy, txt, font=font, fill=fill, stroke_width=sw, stroke_fill=stroke, anchor=anchor)
def pill(d, x, y, txt, bg, fg, size=34, center=False):
    f = F(size, "ExtraBold"); w = d.textlength(txt, font=f); h = size + 26
    if center: x = x - (w + 48) / 2
    d.rounded_rectangle([x, y, x + w + 48, y + h], radius=h // 2, fill=bg); d.text((x + 24, y + h / 2), txt, font=f, fill=fg, anchor="lm")
def fit_text(d, txt, font_fn, size, maxw):
    while size > 30 and d.textlength(txt, font=font_fn(size)) > maxw: size -= 4
    return font_fn(size)

# ---------- 이미지 가져오기 ----------
def paju_photo():
    try:
        import paju_photo_fetch as pf
        key = pf.load_key()
        for name in ("마장호수", "벽초지수목원", "헤이리예술마을", "임진각"):
            p = pf.get_photo(name, key)
            if p: return p, name
    except Exception as e:
        print("[파주톡] 사진 실패:", e)
    return None, "마장호수"
def openrun_posters():
    try:
        import openrun_daily as od, sincheong_daily as sd, card_art as ca
        key = sd.load_env("~/.publicapi.env").get("KOPIS_KEY")
        today = dt.date.today()
        items = od.fetch_list(key, today, today + dt.timedelta(days=14))
        out = []
        for it in items:
            p = ca.fetch_image(it.get("poster"))
            if p: out.append((p, it.get("prfnm", "")))
            if len(out) == 3: break
        return out
    except Exception as e:
        print("[오픈런] 포스터 실패:", e); return []
def seoul_image():
    try:
        import sincheong_daily as sd, card_art as ca
        key = sd.load_env("~/.publicapi.env").get("SEOUL_API_KEY")
        for name, _ in sd.SERVICES:
            for r in sd.fetch_service(key, name):
                p = ca.fetch_image(r.get("IMGURL"))
                if p:
                    org, title = sd.clean_name(r.get("SVCNM", ""))
                    org = org or (r.get("PLACENM") or "").strip()
                    return p, (f"{org} · {title}" if org else title)
    except Exception as e:
        print("[신청런] 이미지 실패:", e)
    return None, ""

# ---------- 카드 ----------
def paju():
    p, name = paju_photo()
    bg = cover_fit(p, W, H) if p else drawn((255, 196, 150), (120, 150, 110), W, H)
    im = shade(bg, start=0.42, alpha=0.9)
    top = Image.new("RGBA", (W, H), (0, 0, 0, 0)); td = ImageDraw.Draw(top)
    for y in range(220): td.line([(0, y), (W, y)], fill=(0, 0, 0, int(110 * (1 - y / 220))))
    im = Image.alpha_composite(im, top); d = ImageDraw.Draw(im)
    d.text((60, 60), "파주톡", font=F(34, "ExtraBold"), fill="white", stroke_width=2, stroke_fill=(0, 0, 0))
    pill(d, 60, 830, "광탄", (255, 175, 64), (35, 35, 35), 32)
    d.text((60, 915), "주차 쉽고, 한 바퀴 1시간이면 충분해요", font=F(36, "Medium"), fill="white")
    d.text((60, 975), "이번 주말 산책", font=F(84, "ExtraBold"), fill="white")
    d.text((60, 1075), name, font=fit_text(d, name, lambda s: F(s, "ExtraBold"), 84, W - 120), fill=(255, 175, 64))
    d.text((60, 1250), "목요일 · 나들이", font=F(30, "SemiBold"), fill="white")
    d.text((W - 60, 1250), "사진: 한국관광공사 (공공누리 제1유형)" if p else "그림: 파주톡", font=F(24, "Medium"), fill=(235, 235, 235), anchor="ra")
    return im.convert("RGB")

def openrun():
    NAVY, NAVY2, LIME, PINK, SKY = (17, 20, 45), (32, 38, 82), (200, 255, 60), (255, 79, 139), (120, 200, 255)
    posters = openrun_posters()
    im = vgrad(NAVY, NAVY2).convert("RGBA")
    frames = [((50, 110), (310, 440), -6), ((375, 70), (310, 460), 3), ((700, 130), (310, 440), 7)]
    for i, ((x, y), (w, h), rot) in enumerate(frames):
        fr = Image.new("RGBA", (w + 24, h + 24), (255, 255, 255, 255))
        ph = cover_fit(posters[i][0], w, h) if i < len(posters) else drawn((140, 120, 200), (40, 40, 70), w, h, i)
        fr.paste(ph, (12, 12)); fr = fr.rotate(rot, expand=True, resample=Image.BICUBIC); im.paste(fr, (x, y), fr)
    d = ImageDraw.Draw(im)
    d.text((W / 2, 720), "VOL.12 · 서울·경기 이번 주 개막 공연", font=F(36, "Bold"), fill=(210, 215, 240), anchor="mm")
    stroked(d, (W / 2, 850), "이번 주 오픈런", JUA(118), LIME, NAVY, 10)
    f = JUA(96); parts = [("놓치면 ", (255, 255, 255)), ("매진", PINK), (" 각!", (255, 255, 255))]
    x = (W - sum(d.textlength(t, font=f) for t, _ in parts)) / 2
    for t, c in parts:
        stroked(d, (x, 980), t, f, c, NAVY, 10, anchor="lm"); x += d.textlength(t, font=f)
    chips = [("이번 주 개막", LIME), ("예매 순위 TOP", PINK), ("서울·경기", SKY)]
    widths = [d.textlength(t, font=F(30, "ExtraBold")) + 48 for t, _ in chips]
    gap = 28; x = (W - sum(widths) - gap * (len(chips) - 1)) / 2      # 가운데 정렬, 같은 간격
    for (t, c), w in zip(chips, widths):
        pill(d, x, 1090, t, c, NAVY, 30); x += w + gap
    d.text((60, 1260), "@openrun.now", font=F(30), fill=LIME)
    d.text((W - 60, 1260), "포스터 출처: KOPIS" if posters else "그림: 오픈런", font=F(26, "Medium"), fill=(170, 175, 210), anchor="ra")
    return im.convert("RGB")

def sincheong():
    CREAM, TEAL, ORANGE, INK = (255, 248, 236), (0, 150, 128), (255, 107, 53), (31, 42, 68)
    p, name = seoul_image()
    im = vgrad(CREAM, (190, 232, 222)).convert("RGBA"); d = ImageDraw.Draw(im)
    d.text((60, 60), "신청런", font=F(34, "ExtraBold"), fill=TEAL)
    d.text((W / 2, 200), "2주 안에 접수 시작", font=F(44, "Bold"), fill=INK, anchor="mm")
    stroked(d, (W / 2, 330), "서울 공공 강좌", BHS(140), (255, 255, 255), TEAL, 12, shadow=12)
    stroked(d, (W / 2, 485), "선착순 신청", BHS(140), (255, 220, 120), ORANGE, 12, shadow=12)
    pill(d, W / 2, 600, "접수 놓치기 전에 저장하기", (255, 255, 255), TEAL, 36, center=True)
    box = (140, 720, W - 140, 1180)
    if p:
        ph = cover_fit(p, box[2] - box[0], box[3] - box[1])
        m = Image.new("L", ph.size, 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, ph.width, ph.height], radius=36, fill=255)
        d.rounded_rectangle([box[0] + 12, box[1] + 14, box[2] + 12, box[3] + 14], radius=36, fill=(150, 200, 190))
        im.paste(ph, box[:2], m); d = ImageDraw.Draw(im)
        label = " ".join(name.split())               # 줄바꿈이 섞이면 글자 길이 재기에서 오류가 나서 한 줄로 정리
        while label and d.textlength(label, font=F(30)) > 700:
            label = label[:-2].rstrip() + "…" if not label.endswith("…") else label[:-2].rstrip() + "…"
        if label:
            try:
                lw = d.textlength(label, font=F(30))
            except Exception:
                lw = 30 * len(label)
            d.rounded_rectangle([box[0] + 20, box[3] - 70, box[0] + 20 + min(640, int(lw + 40)), box[3] - 20], radius=24, fill=(255, 255, 255))
            d.text((box[0] + 40, box[3] - 45), label, font=F(30), fill=INK, anchor="lm")
    else:
        d.rounded_rectangle([340, 860, 740, 1180], radius=40, fill=ORANGE)
    d.text((W / 2, 1240), "사진: 서울시 공공서비스예약" if p else "그림: 신청런", font=F(24, "Medium"), fill=(90, 110, 110), anchor="mm")
    d.text((W / 2, 1285), "넘겨서 날짜·대상·신청 방법 보기 →", font=F(30, "SemiBold"), fill=INK, anchor="mm")
    return im.convert("RGB")

def main():
    os.makedirs(OUT, exist_ok=True)
    files = []
    for n, fn in (("v2_pajutalk", paju), ("v2_openrun", openrun), ("v2_sincheong", sincheong)):
        path = os.path.join(OUT, n + ".png"); fn().save(path, optimize=True); files.append(path); print("[완성]", path)
    if "--send" in sys.argv:
        import sincheong_daily as sd
        sd.tg_send(sd.load_env("~/.pajutalk.env"), files, "표지 시안 v2 샘플 (게시 아님)", head="[디자인 샘플]")
        print("[텔레그램] 보냄")
main()
