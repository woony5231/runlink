#!/usr/bin/env python3
"""오픈런 목요일 — 제일복권(이치방쿠지) 위클리: 일본 발매 + 국내 입고 + 다음 달 예고

데이터: Claude 예약 작업이 수요일 밤 1kuji.com(공식)과 국내 공식 판매점 공지를 조사해
        runlink 저장소 data/kuji/{post_date}.json 에 올림
사용:
  python ~/openrun_kuji.py                  # 최신 데이터 → 카드 → 텔레그램 미리보기(승인 버튼)
  python ~/openrun_kuji.py --data 파일.json --no-send
게시: 승인해야만 올라감 → 텔레그램 [✅ 게시 승인] 또는 PC에서 ssh note20 "touch ~/openrun/APPROVE_kuji"
결과: ~/openrun/out/날짜-kuji/

이미지: 2026-12-09 사용 허락 받음 → 공식 배너 + 경품 사진을 상품별 카드에 넣음
  끄기: KUJI_USE_IMAGES=0 python ~/openrun_kuji.py   (끄면 예전처럼 글자 카드)
  받는 곳: assets.1kuji.com 주소만, 저장 ~/openrun/kuji_img/ (메타데이터 없이 새로 그려 저장)
  출처 문구: 아래 IMG_CREDIT (권리자가 지정한 문구가 있으면 그대로 바꾸세요)
"""
import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import subprocess
import sys
import urllib.request

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.expanduser("~"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sincheong_daily as sd   # 글꼴·텔레그램
import openrun_daily as od     # 색·그라데이션
import openrun_popup as op     # 줄무늬·푸터·줄바꿈

HOME = os.path.expanduser("~")
OUT_ROOT = os.path.join(HOME, "openrun", "out")
LINK_REPO = os.path.join(HOME, "runlink-repo")
W, H = od.W, od.H
GOLD = (255, 214, 90)
SKY = (120, 200, 255)
WD = "월화수목금토일"
SRC = "一番くじ 공식(1kuji.com)"
TAGS = "#제일복권 #이치방쿠지 #一番くじ #쿠지 #애니굿즈 #굿즈 #오픈런"
IMG_ON = os.environ.get("KUJI_USE_IMAGES", "1") != "0"
IMG_CREDIT = "이미지 제공: BANDAI SPIRITS"   # 권리자가 지정한 문구로 바꾸세요
IMG_DIR = os.path.join(HOME, "openrun", "kuji_img")
IMG_HOSTS = ("https://assets.1kuji.com/",)
STORES = "용산 아이파크몰 · 홍대 AK PLAZA · 잠실 롯데월드 · 해운대 신세계센텀"


def pd(s):
    try:
        return dt.datetime.strptime((s or "").strip()[:10], "%Y-%m-%d")
    except ValueError:
        return None


def md(d):
    return f"{d.month}.{d.day}({WD[d.weekday()]})"


def won(jpy, fx):
    if not jpy or not fx:
        return ""
    v = round(jpy * fx / 100) * 100
    return f"약 {v:,}원"


def price_text(it, fx):
    p = it.get("price_jpy")
    if not p:
        return ""
    w = won(p, fx)
    return f"1회 {p:,}엔" + (f" ({w})" if w else "")


def latest_data():
    files = sorted(glob.glob(os.path.join(LINK_REPO, "data", "kuji", "*.json")))
    if not files:
        sys.exit(f"[오류] 데이터가 없어요: {LINK_REPO}/data/kuji/  (git pull 했는지 확인)")
    return files[-1]


def load(path, ref):
    raw = json.load(open(path, encoding="utf-8"))
    t = ref.replace(hour=0, minute=0, second=0, microsecond=0)
    jp, check = [], []
    for it in raw.get("jp", []):
        d = pd(it.get("store_date"))
        if not d or not it.get("name_ko"):
            continue
        if not (t - dt.timedelta(days=3) <= d <= t + dt.timedelta(days=13)):
            continue
        (jp if it.get("verified") else check).append(it)
    jp.sort(key=lambda x: (x["store_date"], x.get("name_ko")))
    kr = []
    for it in raw.get("kr", []):
        d = pd(it.get("date"))
        if it.get("verified") and d and d >= t - dt.timedelta(days=10) and it.get("name_ko"):
            kr.append(it)
        elif not it.get("verified") and it.get("name_ko"):
            check.append(it)
    kr.sort(key=lambda x: x["date"])
    nxt = [n for n in raw.get("next", []) if n.get("name_ko")][:12]
    return raw, jp, kr, nxt, check


def header(d, title, sub, color=GOLD):
    op.awning(d)
    size = 72
    while d.textlength(title, font=od.f(size)) > W - 140 and size > 40:
        size -= 4
    d.text((70, 78 + (72 - size) // 2), title, font=od.f(size), fill=color)
    if sub:
        d.text((72, 175), sub, font=od.f(32, False), fill=od.GRAY)


def pill(d, x, y, text, col, size=24, outline=False):
    tw = d.textlength(text, font=od.f(size))
    if outline:
        d.rounded_rectangle([x, y, x + tw + 36, y + size + 22], radius=(size + 22) // 2, outline=col, width=3)
        d.text((x + 18, y + 9), text, font=od.f(size), fill=col)
    else:
        d.rounded_rectangle([x, y, x + tw + 36, y + size + 22], radius=(size + 22) // 2, fill=col)
        d.text((x + 18, y + 9), text, font=od.f(size), fill=od.NAVY)
    return x + tw + 36


def card_cover(jp, kr, ref, path):
    img = od.vgrad(od.NAVY, (24, 28, 62))
    d = ImageDraw.Draw(img)
    op.awning(d)
    pill(d, 70, 70, "THU · 제일복권 위클리", GOLD, 28)
    d.text((70, 160), "이번 주", font=od.f(92), fill=od.WHITE)
    d.text((70, 275), "제일복권", font=od.f(118), fill=GOLD)
    d.text((72, 430), f"일본 발매 {len(jp)}종 · 국내 입고 {len(kr)}종 · {md(ref)} 기준", font=od.f(34, False), fill=od.GRAY)
    y = 510
    withimg = [it for it in jp if has_imgs(it)][:3]
    if withimg:
        gap = 16
        bw = (W - 140 - gap * (len(withimg) - 1)) // len(withimg)
        bh = min(round(bw * 9 / 16), 260)
        for k, it in enumerate(withimg):
            bx = 70 + k * (bw + gap)
            paste(img, (bx, y, bx + bw, y + bh), get_img(it.get("image")), 18)
        y += bh + 24
    for it in jp[:7 if not withimg else 5]:
        d.rounded_rectangle([70, y, W - 70, y + 82], radius=20, fill=od.CHIP)
        dd = pd(it["store_date"])
        d.text((100, y + 22), f"{dd.month}.{dd.day}", font=od.f(32), fill=GOLD)
        nm = op.wrap_words(d, it["name_ko"], od.f(32), W - 330, 1)
        d.text((230, y + 22), nm[0] if nm else "", font=od.f(32), fill=od.WHITE)
        y += 94
    d.text((W - 70, 1170), "옆으로 넘겨서 확인 →", font=od.f(34), fill=GOLD, anchor="ra")
    op.footer(d, ref, SRC)
    img.save(path)


def card_jp(items, idx, total, fx, ref, path):
    img = od.vgrad(od.NAVY, (24, 28, 62))
    d = ImageDraw.Draw(img)
    header(d, "일본 발매", f"일본 매장 기준 · {idx}/{total}")
    y = 235
    for it in items[:3]:
        d.rounded_rectangle([70, y, W - 70, y + 290], radius=24, fill=od.CHIP)
        d.rounded_rectangle([70, y, 82, y + 290], radius=6, fill=GOLD)
        bx = pill(d, 104, y + 22, "일본 발매", GOLD)
        if it.get("rerelease"):
            pill(d, bx + 10, y + 22, "재판매", SKY, outline=True)
        dd = pd(it["store_date"])
        d.text((W - 100, y + 26), f"{md(dd)}~", font=od.f(30), fill=od.LIME, anchor="ra")
        nm = op.wrap_words(d, it["name_ko"], od.f(40), W - 230, 1)
        d.text((104, y + 76), nm[0] if nm else "", font=od.f(40), fill=od.WHITE)
        ja = op.wrap_words(d, it.get("name_ja", ""), od.f(24, False), W - 230, 1)
        if ja:
            d.text((106, y + 128), ja[0], font=od.f(24, False), fill=od.GRAY)
        yy = y + 176
        for lab, val, col in [("가격", price_text(it, fx), GOLD),
                              ("온라인", (it.get("online_start") or "") + (" (일본 이치방쿠지 ONLINE)" if it.get("online_start") else ""), od.WHITE)]:
            if not val:
                continue
            d.text((104, yy + 4), lab, font=od.f(24, False), fill=od.GRAY)
            ln = op.wrap_words(d, val, od.f(30, False), W - 330, 1)
            d.text((200, yy), ln[0] if ln else "", font=od.f(30, False), fill=col)
            yy += 46
        y += 310
    op.footer(d, ref, SRC)
    img.save(path)


def card_kr(items, ref, path):
    img = od.vgrad(od.NAVY, (24, 28, 62))
    d = ImageDraw.Draw(img)
    header(d, "국내 입고", "공식 판매점 공지 기준", SKY)
    y = 235
    for it in items[:3]:
        d.rounded_rectangle([70, y, W - 70, y + 290], radius=24, fill=od.CHIP)
        d.rounded_rectangle([70, y, 82, y + 290], radius=6, fill=SKY)
        pill(d, 104, y + 22, it.get("store") or "공식 판매점", SKY)
        dd = pd(it["date"])
        d.text((W - 100, y + 26), f"{md(dd)} 입고", font=od.f(30), fill=od.LIME, anchor="ra")
        nm = op.wrap_words(d, it["name_ko"], od.f(40), W - 230, 2)
        for i, ln in enumerate(nm):
            d.text((104, y + 76 + i * 52), ln, font=od.f(40), fill=od.WHITE)
        yy = y + 196
        if it.get("price_krw"):
            d.text((104, yy + 4), "가격", font=od.f(24, False), fill=od.GRAY)
            d.text((200, yy), f"1회 {int(it['price_krw']):,}원 (매장 공지)", font=od.f(30, False), fill=GOLD)
        y += 310
    srcs = []
    for it in items[:3]:
        n = (it.get("source") or {}).get("name")
        if n and n not in srcs:
            srcs.append(n)
    op.footer(d, ref, ", ".join(srcs) or "공식 판매점 공지")
    img.save(path)


def card_next(nxt, ref, path):
    img = od.vgrad(od.NAVY, (24, 28, 62))
    d = ImageDraw.Draw(img)
    month = (nxt[0].get("month") or "")[-2:].lstrip("0") if nxt else ""
    header(d, f"다음 달 일본 예정" + (f" ({month}월)" if month else ""), "날짜 미정 · 월 단위 공지", od.PINK)
    y = 240
    for n in nxt[:12]:
        nm = op.wrap_words(d, n["name_ko"], od.f(34), W - 200, 1)
        d.text((90, y), "·", font=od.f(34), fill=od.PINK)
        d.text((120, y), nm[0] if nm else "", font=od.f(34), fill=od.WHITE)
        y += 76
    op.footer(d, ref, SRC)
    img.save(path)


# ---------- 이미지 ----------

def get_img(url):
    """1kuji 공식 이미지 주소만 받아서 경로 반환. 실패·끔이면 None"""
    if not (IMG_ON and url and url.startswith(IMG_HOSTS)):
        return None
    os.makedirs(IMG_DIR, exist_ok=True)
    path = os.path.join(IMG_DIR, hashlib.sha1(url.encode()).hexdigest()[:16] + ".img")
    if os.path.isfile(path) and os.path.getsize(path) > 0:
        return path
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Linux; Android 13)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = r.read(8_000_001)
        if len(data) > 8_000_000:
            raise ValueError("8MB 넘음")
        open(path, "wb").write(data)
        with Image.open(path) as im:
            im.verify()
        return path
    except Exception as e:
        print("[이미지 실패]", url[-60:], e)
        if os.path.exists(path):
            os.remove(path)
        return None


def fill_from_page(it):
    """조사 데이터에 이미지 주소가 없으면 노트20이 공식 상품 페이지에서 직접 찾음 (배너·경품 사진·© 표기)"""
    if not IMG_ON or it.get("image") or not (it.get("url") or "").startswith("https://1kuji.com/products/"):
        return
    import re
    try:
        req = urllib.request.Request(it["url"], headers={"User-Agent": "Mozilla/5.0 (Linux; Android 13)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            html = r.read(3_000_000).decode("utf-8", "ignore")
    except Exception as e:
        print("[상품 페이지 실패]", it["url"], e)
        return
    m = re.search(r'https://assets\.1kuji\.com/uploads/product/top_banner/\d+/[^"\' )>]+', html)
    if m:
        it["image"] = m.group(0)
    gal = []
    for u in re.findall(r'https://assets\.1kuji\.com/uploads/product_gallery/image/[^"\' )>]+', html):
        if u not in gal:
            gal.append(u)
    if gal and not it.get("gallery"):
        it["gallery"] = gal[:4]
    if not it.get("copyright"):
        # 상품 페이지 본문의 "…ページはこちら" 뒤에 나오는 첫 © 줄 (사이트 공통 권리표기 목록은 제외)
        text = re.sub(r"<[^>]+>", "\n", re.sub(r"<script.*?</script>", "", html, flags=re.S))
        cut = text.find("権利表記一覧")
        for ln in (text[:cut] if cut > 0 else text).split("\n"):
            ln = ln.strip()
            if ln.startswith(("©", "ⓒ", "(C)", "（C）")) and "BANDAI SPIRITS 2008" not in ln:
                it["copyright"] = ln[:120]
    print(f"[이미지 주소] {it.get('name_ko')}: 배너 {'O' if it.get('image') else 'X'} · 경품 {len(it.get('gallery') or [])}장")


def paste(img, box, path, r=20):
    """box 를 꽉 채우게 잘라 둥근 모서리로 붙임 (픽셀만 복사 → EXIF·C2PA 등 메타데이터 없음).
    이미지가 없으면 어두운 칸만 그림. 붙였으면 True"""
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, y1 - y0
    d = ImageDraw.Draw(img)
    if not path:
        d.rounded_rectangle(box, radius=r, fill=od.CHIP)
        return False
    try:
        with Image.open(path) as src:
            src = src.convert("RGB")
            k = max(w / src.width, h / src.height)
            src = src.resize((max(w, round(src.width * k)), max(h, round(src.height * k))), Image.LANCZOS)
            l, t = (src.width - w) // 2, (src.height - h) // 2
            src = src.crop((l, t, l + w, t + h))
            art = Image.new("RGB", (w, h))
            art.paste(src)
    except Exception as e:
        print("[이미지 열기 실패]", e)
        d.rounded_rectangle(box, radius=r, fill=od.CHIP)
        return False
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    img.paste(art, (x0, y0), m)
    return True


def has_imgs(it):
    return IMG_ON and bool(it.get("image"))


def kr_for(it, kr):
    """일본 상품과 같은 작품의 국내 입고 공지 찾기 (이름 앞부분이 겹치면)"""
    key = (it.get("name_ko") or "").replace(" ", "")[:4]
    for k in kr:
        if key and key in (k.get("name_ko") or "").replace(" ", ""):
            return k
    return None


def card_item(it, idx, total, fx, kr, ref, path):
    """상품 1개 카드: 공식 배너 + 경품 사진 2x2 + 발매 정보"""
    img = od.vgrad(od.NAVY, (24, 28, 62))
    d = ImageDraw.Draw(img)
    op.awning(d)
    d.text((70, 52), "제일복권 위클리", font=od.f(30), fill=GOLD)
    d.text((W - 70, 52), f"{idx}/{total}", font=od.f(28, False), fill=od.GRAY, anchor="ra")
    top, bw = 110, 620
    bh = round(bw * 9 / 16)
    paste(img, (70, top, 70 + bw, top + bh), get_img(it.get("image")), 22)
    gx0 = 70 + bw + 14
    sq = (W - 70 - gx0 - 10) // 2
    gal = [get_img(u) for u in (it.get("gallery") or [])[:4]]
    for k in range(4):
        gx, gy = gx0 + (k % 2) * (sq + 10), top + (k // 2) * (sq + 10)
        paste(img, (gx, gy, gx + sq, gy + sq), gal[k] if k < len(gal) else None, 16)
    y = top + max(bh, sq * 2 + 10) + 10
    cr = " / ".join(x for x in [(it.get("copyright") or "").strip(), IMG_CREDIT] if x)
    ln = op.wrap_words(d, cr, od.f(18, False), W - 140, 1)
    d.text((70, y), ln[0] if ln else "", font=od.f(18, False), fill=od.GRAY)
    y += 40
    bx = pill(d, 70, y, "일본 발매", GOLD, 24)
    if it.get("rerelease"):
        pill(d, bx + 10, y, "재판매", SKY, 24, outline=True)
    y += 62
    for ln in op.wrap_words(d, it["name_ko"], od.f(46), W - 140, 2):
        d.text((70, y), ln, font=od.f(46), fill=od.WHITE)
        y += 58
    ja = op.wrap_words(d, it.get("name_ja", ""), od.f(24, False), W - 140, 1)
    if ja:
        d.text((72, y + 2), ja[0], font=od.f(24, False), fill=od.GRAY)
        y += 40
    y += 12
    dd = pd(it["store_date"])
    k = kr_for(it, kr)
    rows = [("일본 매장", f"{md(dd)}부터", od.WHITE),
            ("온라인", (f"{md(pd(it['online_start']))} {it['online_start'][11:16]}".strip()
                       if pd(it.get("online_start")) else (it.get("online_start") or "일본 온라인 판매 정보 없음")), od.WHITE),
            ("1회 가격", price_text(it, fx) or "가격 미정", GOLD),
            ("국내 입고", (f"{k.get('store', '')} {md(pd(k['date']))}" if k else "공식 판매점 공지 확인 중"), SKY)]
    for lab, val, col in rows:
        if y > 1150:
            break
        d.line([70, y, W - 70, y], fill=(60, 66, 110), width=2)
        d.text((70, y + 16), lab, font=od.f(26, False), fill=od.GRAY)
        v = op.wrap_words(d, val, od.f(32), W - 330, 1)
        d.text((260, y + 12), v[0] if v else "", font=od.f(32), fill=col)
        y += 66
    op.footer(d, ref, SRC)
    img.save(path)


def caption(jp, kr, nxt, fx, fx_date, ref):
    L = [f"🎰 이번 주 제일복권(이치방쿠지) | {md(ref)} 기준", ""]
    L.append("🇯🇵 일본 발매 (일본 매장 기준)")
    for it in jp:
        dd = pd(it["store_date"])
        re_ = " [재판매]" if it.get("rerelease") else ""
        pr = price_text(it, fx)
        L.append(f"· {it['name_ko']}{re_} — {md(dd)}~" + (f" · {pr}" if pr else ""))
    L.append("")
    L.append("🇰🇷 국내 입고 (공식 판매점 공지)")
    if kr:
        for it in kr:
            dd = pd(it["date"])
            pr = f" · 1회 {int(it['price_krw']):,}원" if it.get("price_krw") else ""
            L.append(f"· {it['name_ko']} — {it.get('store', '')} {md(dd)}{pr}")
    else:
        L.append("· 이번 주 확인된 입고 공지는 아직 없어")
    L.append("")
    if nxt:
        L.append("🗓 다음 달 일본 예정: " + ", ".join(n["name_ko"] for n in nxt[:10]))
        L.append("")
    L += [
        "※ 일본 발매일·일본 가격 기준이야. 국내 입고일·가격은 매장마다 달라서 공식 판매점 공지를 꼭 확인해줘",
        f"※ 공식 판매점: {STORES}",
    ]
    if fx:
        L.append(f"※ 원화는 {fx_date} 환율(100엔≈{fx * 100:,.0f}원)로 계산한 참고 금액")
    if any(has_imgs(it) for it in jp):
        L.append(f"📷 {IMG_CREDIT} (사용 허락) · 각 상품 권리 표기는 카드에")
    L += ["🔗 상품 정보는 공식 사이트(1kuji.com) — 바로가기는 프로필 링크에", "", TAGS]
    cap = "\n".join(L)
    if len(cap) > 2100:
        cap = cap[:1950].rsplit("\n", 1)[0] + "\n…\n\n🔗 전체 목록은 프로필 링크에\n" + TAGS
    return cap


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--out", default=OUT_ROOT)
    a = ap.parse_args()

    od.FB, od.FR = sd.find_fonts()
    if not a.data and os.path.isdir(os.path.join(LINK_REPO, ".git")):
        subprocess.run(["git", "-C", LINK_REPO, "pull", "-q"], capture_output=True)
    path = os.path.expanduser(a.data) if a.data else latest_data()
    today = dt.datetime.now()
    post_day = today + dt.timedelta(days=(3 - today.weekday()) % 7)   # 게시일 = 이번 목요일
    raw, jp, kr, nxt, check = load(path, post_day)
    gen = pd(raw.get("generated_at"))
    if gen and (today - gen).days > 7 and not a.data:
        print(f"[끝] 최신 조사 데이터가 아니에요 ({os.path.basename(path)})")
        sys.exit(3)
    fx = (raw.get("fx") or {}).get("jpy_krw")
    fx_date = (raw.get("fx") or {}).get("date") or ""
    print(f"[데이터] {os.path.basename(path)} · 일본 {len(jp)}종 · 국내 {len(kr)}종 · 예고 {len(nxt)}종 · 확인 필요 {len(check)}건")
    if len(jp) < 2:
        print("[끝] 일본 발매가 2종 미만이에요")
        sys.exit(3)

    out = os.path.join(a.out, f"{post_day:%Y-%m-%d}-kuji")
    os.makedirs(out, exist_ok=True)
    for old in glob.glob(os.path.join(out, "[0-9][0-9].png")):
        os.remove(old)
    jp_pages = [jp[k:k + 3] for k in range(0, len(jp), 3)]
    kr_pages = [kr[k:k + 3] for k in range(0, len(kr), 3)][:2]
    room = 10 - 1 - len(kr_pages) - (1 if nxt else 0)
    jp_pages = jp_pages[:max(1, room)]
    shown_jp = [x for p in jp_pages for x in p]
    for it in jp:
        fill_from_page(it)
    one_each = any(has_imgs(it) for it in jp)
    if one_each:   # 이미지 있으면 상품 1개 = 카드 1장
        shown_jp = jp[:max(1, room)]
    files = [os.path.join(out, "01.png")]
    card_cover(shown_jp, kr, post_day, files[0])
    n = 2
    if one_each:
        for i, it in enumerate(shown_jp, 1):
            p = os.path.join(out, f"{n:02d}.png"); card_item(it, i, len(shown_jp), fx, kr, post_day, p); files.append(p); n += 1
    else:
      for i, pg in enumerate(jp_pages, 1):
        p = os.path.join(out, f"{n:02d}.png"); card_jp(pg, i, len(jp_pages), fx, post_day, p); files.append(p); n += 1
    for pg in kr_pages:
        p = os.path.join(out, f"{n:02d}.png"); card_kr(pg, post_day, p); files.append(p); n += 1
    if nxt and n <= 10:
        p = os.path.join(out, f"{n:02d}.png"); card_next(nxt, post_day, p); files.append(p)
    cap = caption(jp, kr, nxt, fx, fx_date, post_day)
    open(os.path.join(out, "caption.txt"), "w", encoding="utf-8").write(cap)
    items = []
    for it in jp:
        items.append({"type": "kuji", "name": it["name_ko"], "date": it["store_date"], "end": it["store_date"],
                      "place": "일본 발매 · " + price_text(it, fx),
                      "sources": [{"name": "一番くじ 공식", "url": it.get("url", "")}],
                      "SVCID": f"kuji:{it.get('code') or it['name_ko']}"})
    for it in kr:
        s = it.get("source") or {}
        items.append({"type": "kuji_kr", "name": it["name_ko"], "date": it["date"], "end": it["date"],
                      "place": f"국내 입고 · {it.get('store', '')}",
                      "sources": [{"name": s.get("name") or "공식 판매점 공지", "url": s.get("url", "")}],
                      "SVCID": f"kujikr:{it['name_ko']}:{it.get('store', '')}"})
    json.dump({"theme": "kuji", "date": f"{post_day:%Y-%m-%d}", "source_file": path, "items": items},
              open(os.path.join(out, "data.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[저장] {out} (카드 {len(files)}장, 캡션 {len(cap)}자)")

    if not a.no_send:
        note = ""
        if check:
            note = "\n\n⚠️ 확인 필요(카드 제외):\n" + "\n".join(f"- {c.get('name_ko', '?')}" for c in check[:10])
        tag = f"{post_day:%Y-%m-%d}"
        buttons = None
        try:
            import tg_approve
            tg_approve.mark_pending("openrun_kuji", tag)
            buttons = sd.approve_buttons("openrun_kuji", tag)
        except ImportError:
            print("[경고] ~/tg_approve.py 없음 → 버튼 없이 보냄")
        msg = ("괜찮으면 맨 아래 [✅ 게시 승인] 버튼 → 목 08:00 게시\n(PC에서는: ssh note20 \"touch ~/openrun/APPROVE_kuji\")"
               + note + "\n\n" + cap)
        sd.tg_send(sd.load_env("~/.pajutalk.env"), files, msg, buttons=buttons,
                   head="[오픈런 제일복권 위클리 미리보기 · 승인 필요]")


if __name__ == "__main__":
    main()
