# -*- coding: utf-8 -*-
"""
카드용 그림을 코드로 직접 그리는 모듈 (AI 이미지 아님, 외부 사진 아님 -> 저작권·AI 라벨 걱정 없음)

사용:
    from card_art import draw_art, KINDS
    im = draw_art("popup", 960, 540, bg=(30, 34, 80), accent=(200, 255, 60))
    card.paste(im, (60, 200))

종류(KINDS):
    popup    팝업스토어 (가게 차양 + 쇼핑백)
    goods    굿즈·한정 메뉴 (선물 상자 + 컵)
    festival 축제·마켓 (가랜드 깃발 + 천막)
    ticket   예약·티켓 오픈 (티켓 + 시계)
    show     공연 (무대 + 조명)
    kuji     제일복권 (뽑기 상자 + 번호표)
    weekend  주말 총정리 (달력 + 별)
    money    지원금 (동전 더미 + 원 표시)
    deadline 마감 임박 (자명종)
    class    강좌·교육 (책 + 연필)
    kids     아이 체험 (블록)
    travel   여행 지원금 (여행 가방 + 비행기)
    calendar 일정 (달력)
"""
from PIL import Image, ImageDraw, ImageFilter

SS = 2  # 2배로 그린 뒤 줄여서 테두리를 부드럽게


def _mix(c, t, k):
    return tuple(int(c[i] + (t[i] - c[i]) * k) for i in range(3))


def _bg(w, h, bg, accent):
    im = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(im)
    light = _mix(bg, (255, 255, 255), 0.10)
    d.ellipse((w * .55, -h * .35, w * 1.25, h * .75), fill=light)
    d.ellipse((-w * .2, h * .55, w * .35, h * 1.4), fill=_mix(bg, accent, 0.12))
    for x, y, r in ((.12, .18, .012), (.88, .82, .010), (.30, .88, .008), (.75, .12, .009)):
        d.ellipse((w * x - w * r, h * y - w * r, w * x + w * r, h * y + w * r), fill=_mix(bg, accent, 0.6))
    return im, d


def _shadow(base, box, r, off=10):
    x0, y0, x1, y1 = [int(v) for v in box]
    sh = Image.new("L", base.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle((x0 + off, y0 + off * 2, x1 + off, y1 + off * 2), r, fill=90)
    sh = sh.filter(ImageFilter.GaussianBlur(off * 1.5))
    base.paste((0, 0, 0), (0, 0), sh)


def draw_art(kind, w, h, bg=(30, 34, 80), accent=(200, 255, 60), accent2=(255, 110, 170)):
    W, H = w * SS, h * SS
    im, d = _bg(W, H, bg, accent)
    cx, cy, u = W / 2, H / 2, min(W, H) / 10
    white = (255, 255, 255)
    soft = _mix(bg, white, 0.85)
    light_bg = sum(bg) > 450
    dark = (35, 45, 70) if light_bg else _mix(bg, (0, 0, 0), 0.35)
    if light_bg:
        soft = _mix(accent, (255, 255, 255), 0.75)
    lw = max(int(u * .18), 2)

    def rr(b, r, fill, outline=None, width=0, shadow=True):
        if shadow:
            _shadow(im, b, r, int(u * .25))
        ImageDraw.Draw(im).rounded_rectangle(b, r, fill=fill, outline=outline, width=width)

    if kind == "popup":
        rr((cx - 4 * u, cy - 1.2 * u, cx + 1.6 * u, cy + 3.6 * u), u * .3, soft)
        d = ImageDraw.Draw(im)
        for i in range(6):  # 줄무늬 차양
            x0 = cx - 4.3 * u + i * 1.0 * u
            d.polygon([(x0, cy - 2.6 * u), (x0 + u, cy - 2.6 * u), (x0 + u, cy - 1.2 * u), (x0, cy - 1.2 * u)],
                      fill=accent2 if i % 2 == 0 else white)
            d.pieslice((x0, cy - 1.7 * u, x0 + u, cy - .7 * u), 0, 180, fill=accent2 if i % 2 == 0 else white)
        d.rounded_rectangle((cx - 3.4 * u, cy - .2 * u, cx - 1.4 * u, cy + 3.6 * u), u * .2, fill=dark)
        d.rounded_rectangle((cx - 1 * u, cy - .2 * u, cx + 1 * u, cy + 1.6 * u), u * .2, fill=_mix(accent, white, .5))
        rr((cx + 1.6 * u, cy + .2 * u, cx + 4.4 * u, cy + 3.8 * u), u * .25, accent)  # 쇼핑백
        d = ImageDraw.Draw(im)
        d.arc((cx + 2.3 * u, cy - .8 * u, cx + 3.7 * u, cy + 1.0 * u), 180, 360, fill=dark, width=lw)
        d.text((cx + 3.0 * u, cy + 2.0 * u), "", fill=dark)

    elif kind == "goods":
        rr((cx - 3.8 * u, cy - .6 * u, cx + .4 * u, cy + 3.4 * u), u * .25, accent2)
        d = ImageDraw.Draw(im)
        d.rectangle((cx - 4.1 * u, cy - 1.3 * u, cx + .7 * u, cy - .3 * u), fill=_mix(accent2, white, .25))
        d.rectangle((cx - 2.0 * u, cy - 1.3 * u, cx - 1.4 * u, cy + 3.4 * u), fill=accent)
        d.ellipse((cx - 2.9 * u, cy - 2.4 * u, cx - 1.7 * u, cy - 1.2 * u), outline=accent, width=lw)
        d.ellipse((cx - 1.7 * u, cy - 2.4 * u, cx - .5 * u, cy - 1.2 * u), outline=accent, width=lw)
        rr((cx + 1.2 * u, cy - .4 * u, cx + 3.6 * u, cy + 3.4 * u), u * .5, white)  # 컵
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((cx + 1.0 * u, cy - 1.0 * u, cx + 3.8 * u, cy - .3 * u), u * .2, fill=dark)
        d.rectangle((cx + 1.2 * u, cy + .8 * u, cx + 3.6 * u, cy + 1.8 * u), fill=accent)
        d.line((cx + 2.9 * u, cy - 1.0 * u, cx + 3.4 * u, cy - 2.6 * u), fill=accent2, width=lw)

    elif kind == "festival":
        d.line((cx - 4.6 * u, cy - 3.0 * u, cx, cy - 1.8 * u, cx + 4.6 * u, cy - 3.0 * u), fill=soft, width=lw // 2)
        for i in range(9):
            t = i / 8
            x = cx - 4.3 * u + t * 8.6 * u
            y = cy - 3.0 * u + (1 - abs(t - .5) * 2) * 1.2 * u
            col = (accent, accent2, white)[i % 3]
            d.polygon([(x - .45 * u, y), (x + .45 * u, y), (x, y + 1.0 * u)], fill=col)
        rr((cx - 3.6 * u, cy + .2 * u, cx + 3.6 * u, cy + 3.6 * u), u * .2, soft)
        d = ImageDraw.Draw(im)
        d.polygon([(cx - 4.0 * u, cy + .4 * u), (cx, cy - 1.4 * u), (cx + 4.0 * u, cy + .4 * u)], fill=accent2)
        for i in range(4):
            x = cx - 3.0 * u + i * 1.6 * u
            d.rounded_rectangle((x, cy + 1.2 * u, x + 1.2 * u, cy + 3.6 * u), u * .2, fill=_mix(accent, white, .3) if i % 2 else dark)

    elif kind == "ticket":
        rr((cx - 4.2 * u, cy - 1.8 * u, cx + 2.4 * u, cy + 2.2 * u), u * .4, accent)
        d = ImageDraw.Draw(im)
        for yy in (cy - 1.8 * u, cy + 2.2 * u):
            d.ellipse((cx + .1 * u, yy - .45 * u, cx + 1.0 * u, yy + .45 * u), fill=bg)
        for k in range(6):
            yy = cy - 1.2 * u + k * .6 * u
            d.line((cx + .55 * u, yy, cx + .55 * u, yy + .3 * u), fill=dark, width=lw // 2)
        d.rounded_rectangle((cx - 3.5 * u, cy - .9 * u, cx - .6 * u, cy - .3 * u), u * .15, fill=dark)
        d.rounded_rectangle((cx - 3.5 * u, cy + .1 * u, cx - 1.4 * u, cy + .6 * u), u * .15, fill=_mix(dark, accent, .5))
        rr((cx + 1.6 * u, cy - .2 * u, cx + 4.6 * u, cy + 2.8 * u), u * 1.5, white)  # 시계
        d = ImageDraw.Draw(im)
        c2 = (cx + 3.1 * u, cy + 1.3 * u)
        d.line((c2[0], c2[1], c2[0], c2[1] - 1.0 * u), fill=dark, width=lw)
        d.line((c2[0], c2[1], c2[0] + .7 * u, c2[1] + .3 * u), fill=accent2, width=lw)

    elif kind == "show":
        d.polygon([(cx - 3.8 * u, cy - 3.6 * u), (cx - 2.0 * u, cy + 2.8 * u), (cx - 5.0 * u, cy + 2.8 * u)],
                  fill=_mix(bg, accent, .35))
        d.polygon([(cx + 3.8 * u, cy - 3.6 * u), (cx + 5.0 * u, cy + 2.8 * u), (cx + 2.0 * u, cy + 2.8 * u)],
                  fill=_mix(bg, accent2, .35))
        rr((cx - 4.6 * u, cy + 2.2 * u, cx + 4.6 * u, cy + 3.6 * u), u * .2, dark)
        d = ImageDraw.Draw(im)
        d.rectangle((cx - 4.6 * u, cy - 3.4 * u, cx - 3.6 * u, cy + 2.2 * u), fill=accent2)
        d.rectangle((cx + 3.6 * u, cy - 3.4 * u, cx + 4.6 * u, cy + 2.2 * u), fill=accent2)
        d.ellipse((cx - .9 * u, cy - 1.3 * u, cx + .9 * u, cy + .5 * u), fill=white)  # 마이크
        d.rounded_rectangle((cx - .25 * u, cy + .4 * u, cx + .25 * u, cy + 2.2 * u), u * .1, fill=soft)
        for k in range(5):
            d.ellipse((cx - .9 * u + k * .4 * u, cy - 1.0 * u, cx - .7 * u + k * .4 * u, cy - .8 * u), fill=dark)

    elif kind == "kuji":
        rr((cx - 3.4 * u, cy - 1.6 * u, cx + 1.4 * u, cy + 3.4 * u), u * .3, accent2)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((cx - 2.2 * u, cy - 1.0 * u, cx + .2 * u, cy - .4 * u), u * .3, fill=dark)
        d.ellipse((cx - 2.0 * u, cy + .4 * u, cx - .0 * u, cy + 2.4 * u), fill=white)
        d.ellipse((cx - 1.5 * u, cy + .9 * u, cx - .5 * u, cy + 1.9 * u), fill=accent)
        for i, (dx, dy, rot) in enumerate(((2.6, -1.8, 0), (3.2, .2, 0), (2.2, 1.9, 0))):
            b = (cx + dx * u - .9 * u, cy + dy * u - .6 * u, cx + dx * u + .9 * u, cy + dy * u + .6 * u)
            rr(b, u * .15, (white, accent, white)[i])
            d = ImageDraw.Draw(im)
            d.text((b[0] + .3 * u, b[1] + .1 * u), "", fill=dark)
            d.rectangle((b[0] + .3 * u, b[1] + .45 * u, b[2] - .3 * u, b[1] + .65 * u), fill=dark)

    elif kind in ("weekend", "calendar"):
        rr((cx - 3.2 * u, cy - 2.6 * u, cx + 3.2 * u, cy + 3.4 * u), u * .4, white)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((cx - 3.2 * u, cy - 2.6 * u, cx + 3.2 * u, cy - 1.2 * u), u * .4, fill=accent2)
        d.rectangle((cx - 3.2 * u, cy - 1.6 * u, cx + 3.2 * u, cy - 1.2 * u), fill=accent2)
        for x in (-1.8, 1.8):
            d.rounded_rectangle((cx + x * u - .2 * u, cy - 3.2 * u, cx + x * u + .2 * u, cy - 2.0 * u), u * .1, fill=dark)
        for r_ in range(3):
            for c_ in range(5):
                x = cx - 2.6 * u + c_ * 1.15 * u
                y = cy - .6 * u + r_ * 1.2 * u
                hot = kind == "weekend" and c_ >= 3 and r_ == 1
                d.rounded_rectangle((x, y, x + .8 * u, y + .8 * u), u * .15,
                                    fill=accent if hot else _mix(white, (200, 205, 215), .45))
        if kind == "weekend":
            sx, sy, s = cx + 3.4 * u, cy - 2.6 * u, 1.1 * u
            pts = []
            import math
            for k in range(10):
                a = -math.pi / 2 + k * math.pi / 5
                r = s if k % 2 == 0 else s * .45
                pts.append((sx + r * math.cos(a), sy + r * math.sin(a)))
            d.polygon(pts, fill=accent)

    elif kind == "money":
        for i in range(5):  # 동전 더미
            y = cy + 2.6 * u - i * .6 * u
            _shadow(im, (cx - 3.8 * u, y - .5 * u, cx - .2 * u, y + .7 * u), u, int(u * .1))
            d = ImageDraw.Draw(im)
            d.ellipse((cx - 3.8 * u, y - .5 * u, cx - .2 * u, y + .7 * u), fill=_mix(accent, dark, .25))
            d.ellipse((cx - 3.8 * u, y - .8 * u, cx - .2 * u, y + .4 * u), fill=accent)
        rr((cx + .2 * u, cy - 2.0 * u, cx + 4.0 * u, cy + 1.8 * u), u * 1.9, accent)  # 큰 동전
        d = ImageDraw.Draw(im)
        d.ellipse((cx + .7 * u, cy - 1.5 * u, cx + 3.5 * u, cy + 1.3 * u), outline=_mix(accent, dark, .3), width=lw)
        x0 = cx + 2.1 * u  # ₩ 모양
        d.line([(x0 - .9 * u, cy - .8 * u), (x0 - .45 * u, cy + .7 * u), (x0, cy - .4 * u),
                (x0 + .45 * u, cy + .7 * u), (x0 + .9 * u, cy - .8 * u)], fill=dark, width=lw, joint="curve")
        d.line((x0 - 1.0 * u, cy - .05 * u, x0 + 1.0 * u, cy - .05 * u), fill=dark, width=lw // 2)

    elif kind == "deadline":
        rr((cx - 2.6 * u, cy - 2.2 * u, cx + 2.6 * u, cy + 3.0 * u), u * 2.6, white)
        d = ImageDraw.Draw(im)
        d.ellipse((cx - 3.4 * u, cy - 3.4 * u, cx - 1.6 * u, cy - 1.6 * u), fill=accent2)
        d.ellipse((cx + 1.6 * u, cy - 3.4 * u, cx + 3.4 * u, cy - 1.6 * u), fill=accent2)
        d.ellipse((cx - 2.0 * u, cy - 1.6 * u, cx + 2.0 * u, cy + 2.4 * u), outline=_mix(white, bg, .2), width=lw)
        d.line((cx, cy + .4 * u, cx, cy - 1.0 * u), fill=dark, width=lw)
        d.line((cx, cy + .4 * u, cx + 1.2 * u, cy + .4 * u), fill=accent2, width=lw)
        d.line((cx - 2.0 * u, cy + 2.8 * u, cx - 2.6 * u, cy + 3.6 * u), fill=dark, width=lw)
        d.line((cx + 2.0 * u, cy + 2.8 * u, cx + 2.6 * u, cy + 3.6 * u), fill=dark, width=lw)

    elif kind == "class":
        rr((cx - 4.0 * u, cy - 1.6 * u, cx, cy + 3.0 * u), u * .3, accent)
        rr((cx, cy - 1.6 * u, cx + 4.0 * u, cy + 3.0 * u), u * .3, white, shadow=False)
        d = ImageDraw.Draw(im)
        for k in range(4):
            y = cy - .8 * u + k * .8 * u
            d.line((cx + .6 * u, y, cx + 3.4 * u, y), fill=_mix(white, bg, .25), width=lw // 2)
            d.line((cx - 3.4 * u, y, cx - .6 * u, y), fill=_mix(accent, dark, .25), width=lw // 2)
        d.polygon([(cx + 2.2 * u, cy - 3.2 * u), (cx + 3.2 * u, cy - 3.2 * u), (cx + 3.2 * u, cy + .2 * u),
                   (cx + 2.7 * u, cy + 1.0 * u), (cx + 2.2 * u, cy + .2 * u)], fill=accent2)
        d.rectangle((cx + 2.2 * u, cy - 3.2 * u, cx + 3.2 * u, cy - 2.6 * u), fill=soft)

    elif kind == "kids":
        blocks = [(-3.6, 1.2, accent), (-1.2, 1.2, accent2), (1.2, 1.2, white), (-2.4, -1.2, white), (0, -1.2, accent)]
        for bx, by, col in blocks:
            b = (cx + bx * u, cy + by * u, cx + (bx + 2.2) * u, cy + (by + 2.2) * u)
            rr(b, u * .25, col)
            d = ImageDraw.Draw(im)
            d.ellipse((b[0] + .7 * u, b[1] + .7 * u, b[2] - .7 * u, b[3] - .7 * u), outline=dark, width=lw // 2)
        d.ellipse((cx + 2.0 * u, cy - 3.0 * u, cx + 3.6 * u, cy - 1.4 * u), fill=accent2)  # 공

    elif kind == "travel":
        rr((cx - 3.4 * u, cy - 1.0 * u, cx + 1.4 * u, cy + 3.4 * u), u * .5, accent2)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((cx - 1.8 * u, cy - 2.0 * u, cx - .2 * u, cy - .9 * u), u * .3, outline=dark, width=lw)
        for x in (-2.4, .4):
            d.rectangle((cx + x * u, cy - 1.0 * u, cx + (x + .3) * u, cy + 3.4 * u), fill=_mix(accent2, dark, .25))
        d.ellipse((cx - 3.0 * u, cy + 3.3 * u, cx - 2.4 * u, cy + 3.9 * u), fill=dark)
        d.ellipse((cx + .4 * u, cy + 3.3 * u, cx + 1.0 * u, cy + 3.9 * u), fill=dark)
        px, py = cx + 3.0 * u, cy - 1.8 * u  # 비행기
        d.polygon([(px - 1.8 * u, py + .2 * u), (px + 1.8 * u, py - .2 * u), (px + 1.8 * u, py + .2 * u),
                   (px - 1.8 * u, py + .6 * u)], fill=white)
        d.polygon([(px - .2 * u, py + .1 * u), (px + .6 * u, py - 1.4 * u), (px + 1.0 * u, py - 1.4 * u),
                   (px + .6 * u, py + .1 * u)], fill=accent)
        d.polygon([(px - .2 * u, py + .4 * u), (px + .6 * u, py + 1.8 * u), (px + 1.0 * u, py + 1.8 * u),
                   (px + .6 * u, py + .4 * u)], fill=accent)
        d.line((cx + .5 * u, cy - .2 * u, cx + 1.6 * u, cy - 1.0 * u), fill=soft, width=lw // 2)

    out = im.resize((w, h), Image.LANCZOS)
    clean = Image.new("RGB", (w, h))
    clean.paste(out)  # 메타데이터 없는 새 이미지
    return clean


KINDS = ["popup", "goods", "festival", "ticket", "show", "kuji", "weekend",
         "money", "deadline", "class", "kids", "travel", "calendar"]

if __name__ == "__main__":
    import sys, os
    out = sys.argv[1] if len(sys.argv) > 1 else "art_preview.png"
    tw, th = 480, 300
    sheet = Image.new("RGB", (tw * 4 + 50, th * 4 + 50), (240, 240, 240))
    themes = [((30, 34, 80), (200, 255, 60), (255, 110, 170)),   # 오픈런 남색
              ((250, 246, 236), (20, 160, 150), (255, 140, 60))]  # 신청런 크림
    for i, k in enumerate(KINDS):
        bg, a1, a2 = themes[0] if i < 7 else themes[1]
        sheet.paste(draw_art(k, tw, th, bg, a1, a2), (10 + (i % 4) * (tw + 10), 10 + (i // 4) * (th + 10)))
    sheet.save(out)
    print("saved", out)


# ---------------------------------------------------------------
# 허락받은 업체 이미지 (허락 목록에 있는 업체만, 없으면 그림)
#   목록 파일: ~/openrun_permits.json   이미지 폴더: ~/permitted_images/
#   허락 증거(DM·메일 캡처)가 있는 업체만 목록에 넣을 것
# ---------------------------------------------------------------
import os, json, datetime

PERMIT_FILE = os.path.expanduser("~/openrun_permits.json")
USED_CREDITS = []   # 이번 실행에서 실제로 넣은 사진의 출처 문구 (캡션에 쓸 수 있음)
_permits = None


def _load_permits():
    global _permits
    if _permits is None:
        _permits = []
        try:
            with open(PERMIT_FILE, encoding="utf-8") as fp:
                _permits = json.load(fp).get("permits", [])
        except FileNotFoundError:
            pass
        except Exception as e:
            print("허락 목록 읽기 실패(그림으로 대체):", e)
    return _permits


def find_permit(name, account=None):
    """name(행사·장소 이름)에 목록의 키워드가 들어 있고, 기간 안이고, 파일이 있으면 그 항목"""
    if not name:
        return None
    today = datetime.date.today().isoformat()
    low = name.replace(" ", "").lower()
    for p in _load_permits():
        if account and p.get("accounts") and account not in p["accounts"]:
            continue
        if p.get("expires") and p["expires"] < today:
            continue
        img = os.path.expanduser(p.get("image", ""))
        if not os.path.isfile(img):
            continue
        for kw in p.get("match", []):
            if kw and kw.replace(" ", "").lower() in low:
                return dict(p, image=img)
    return None


# ---------------------------------------------------------------
# 자동 가져오기 (사용자 결정 2026-12-09: 출처 표기하고 먼저 쓰고, 허락은 나중에 받음)
#   끄기: 실행할 때 AUTO_IMAGES=0  (예: AUTO_IMAGES=0 python openrun_popup.py ...)
#   저장 위치: ~/auto_images/  (주소별로 한 번만 받음)
# ---------------------------------------------------------------
import hashlib, re, urllib.request

AUTO_ON = os.environ.get("AUTO_IMAGES", "1") != "0"
AUTO_DIR = os.path.expanduser("~/auto_images")
_UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"}


def _get(url, limit):
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read(limit + 1)


def fetch_image(url):
    """이미지 주소를 받아 ~/auto_images/ 에 저장하고 경로를 돌려줌. 실패하면 None"""
    if not (AUTO_ON and url and url.startswith(("http://", "https://"))):
        return None
    os.makedirs(AUTO_DIR, exist_ok=True)
    path = os.path.join(AUTO_DIR, hashlib.sha1(url.encode()).hexdigest()[:16] + ".img")
    if os.path.isfile(path):
        return path if os.path.getsize(path) > 0 else None
    try:
        data = _get(url, 8_000_000)
        if len(data) > 8_000_000:
            raise ValueError("8MB 넘음")
        with open(path, "wb") as fp:
            fp.write(data)
        with Image.open(path) as im:
            im.verify()
            if min(im.size) < 150:
                raise ValueError("너무 작은 이미지")
        return path
    except Exception as e:
        print("이미지 받기 실패(그림으로 대체):", url[:80], e)
        open(path, "wb").close()   # 다음에 다시 시도하지 않게 빈 파일 표시
        return None


def og_image(page_url):
    """웹페이지의 대표 이미지(og:image) 주소. 없으면 None (결과는 ~/auto_images/og.json 에 기억)"""
    if not (AUTO_ON and page_url and page_url.startswith(("http://", "https://"))):
        return None
    memo_p = os.path.join(AUTO_DIR, "og.json")
    try:
        memo = json.load(open(memo_p, encoding="utf-8"))
    except Exception:
        memo = {}
    if page_url in memo:
        return memo[page_url]
    found = None
    try:
        html = _get(page_url, 400_000).decode("utf-8", "ignore")
        for pat in (r'<meta[^>]+property=["\']og:image(?::secure_url)?["\'][^>]+content=["\']([^"\']+)',
                    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
                    r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)'):
            m = re.search(pat, html, re.I)
            if m:
                found = urllib.request.urljoin(page_url, m.group(1).replace("&amp;", "&"))
                break
        if found and re.search(r"logo|favicon|default|noimage|no_image|blank", found, re.I):
            found = None   # 사이트 로고·기본 이미지는 버림
    except Exception as e:
        print("대표 이미지 찾기 실패:", page_url[:80], e)
    os.makedirs(AUTO_DIR, exist_ok=True)
    memo[page_url] = found
    json.dump(memo, open(memo_p, "w", encoding="utf-8"), ensure_ascii=False)
    return found


def _clean_photo(path, w, h):
    """사진을 칸에 꽉 차게 자르고, 메타데이터(EXIF·C2PA 등) 없이 픽셀만 새로 복사"""
    with Image.open(path) as src:
        src = src.convert("RGB")
        k = max(w / src.width, h / src.height)
        src = src.resize((max(w, round(src.width * k)), max(h, round(src.height * k))), Image.LANCZOS)
        l, t = (src.width - w) // 2, (src.height - h) // 2
        src = src.crop((l, t, l + w, t + h))
        out = Image.new("RGB", (w, h))
        out.paste(src)
    return out


def thumb(img, kind, box, bg=(36, 42, 90), accent=(200, 255, 60), accent2=(255, 79, 139), r=28,
          name=None, font=None, account=None, url=None, credit=None):
    """카드(img)의 box 자리에 둥근 모서리 그림을 붙임.
    name 이 허락 목록과 맞으면 그림 대신 허락받은 사진 + 출처 문구. 사진 넣었으면 출처 문구를 돌려줌."""
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, y1 - y0
    p = find_permit(name, account)
    art = None
    if p:
        try:
            art = _clean_photo(p["image"], w, h)
            credit = p.get("credit") or ("사진: " + p.get("company", ""))
        except Exception as e:
            print("허락 이미지 열기 실패(그림으로 대체):", e)
    if art is None and url:
        path = fetch_image(url)
        if path:
            try:
                art = _clean_photo(path, w, h)
                credit = credit or "사진: 출처 사이트"
            except Exception as e:
                print("이미지 열기 실패(그림으로 대체):", e)
    if art is None:
        credit = None
        art = draw_art(kind, w, h, bg, accent, accent2)
    else:
        if font is not None:
            d = ImageDraw.Draw(art)
            tw = d.textlength(credit, font=font)
            while tw > w - 24 and font.size > 14:   # 업체명이 잘리지 않게 글자부터 줄임
                font = font.font_variant(size=font.size - 2)
                tw = d.textlength(credit, font=font)
            while tw > w - 24 and len(credit) > 4:
                credit = credit[:-2] + "…"
                tw = d.textlength(credit, font=font)
            bh = font.size + 14
            d.rectangle((0, h - bh, w, h), fill=(0, 0, 0))
            d.text((w - 12, h - bh // 2), credit, font=font, fill=(255, 255, 255), anchor="rm")
        if credit not in USED_CREDITS:
            USED_CREDITS.append(credit)
    m = Image.new("L", art.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, art.width - 1, art.height - 1), r, fill=255)
    img.paste(art, (x0, y0), m)
    return credit


# 오픈런(남색) / 신청런(크림) 색 묶음
OPENRUN = dict(bg=(36, 42, 90), accent=(200, 255, 60), accent2=(255, 79, 139))
SINCHEONG = dict(bg=(214, 240, 234), accent=(0, 150, 128), accent2=(255, 107, 53))
