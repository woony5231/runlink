#!/usr/bin/env python3
"""오픈런(@openrun.now) 수요일 — 이번 주 개막하는 서울·경기 공연 카드 (KOPIS 공연예술통합전산망)

사용:
  python ~/openrun_daily.py              # 수집 → 카드 → 텔레그램 미리보기
  python ~/openrun_daily.py --no-send    # 카드만
  python ~/openrun_daily.py --days 7     # 내일부터 7일 안 개막 (기본 7)
  python ~/openrun_daily.py --stats      # 후보 목록만 보기
  python ~/openrun_daily.py --sample     # API 없이 예시 데이터로 디자인 확인

비밀값: ~/.publicapi.env (KOPIS_KEY), 텔레그램 ~/.pajutalk.env
결과: ~/openrun/out/날짜-show/ (01.png ~, caption.txt, data.json)
출처 표기 필수: (재)예술경영지원센터 공연예술통합전산망(www.kopis.or.kr)
"""
import argparse
import datetime as dt
import json
import os
import random
import re
import sys
import urllib.parse
import subprocess
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFilter, ImageFont

try:   # 표지 v2 (없거나 오류면 예전 표지)
    import cover_v2
except Exception:
    cover_v2 = None

sys.path.insert(0, os.path.expanduser("~"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sincheong_daily as sd  # 글꼴 찾기·텔레그램·날짜 함수 같이 씀
try:   # 코드로 그린 그림 (없으면 그림 없이 예전처럼)
    import card_art
except ImportError:
    card_art = None

HOME = os.path.expanduser("~")
OUT_ROOT = os.path.join(HOME, "openrun", "out")
POSTED_IDS = os.path.join(HOME, "openrun", "posted_ids.txt")
API = "http://www.kopis.or.kr/openApi/restful"
AREAS = {"11": "서울", "41": "경기"}
SKIP_GENRES = ("아동",)          # 아이 공연은 신청런 쪽 성격이라 제외
MAX_ITEMS = 6
SOURCE = "출처: (재)예술경영지원센터 공연예술통합전산망(www.kopis.or.kr)"

# ---------- 수집 ----------

def get_xml(path, **params):
    """KOPIS는 파이썬 기본 요청을 막고 curl은 허용해서 curl로 받음.
    키가 프로세스 목록에 보이지 않게 주소는 표준입력(-K -)으로 넘김."""
    url = f"{API}/{path}?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    r = subprocess.run(["curl", "-s", "--max-time", "30", "-w", "\n%{http_code}", "-K", "-"],
                       input=f'url = "{url}"\n', capture_output=True, text=True)
    body, _, code = r.stdout.rpartition("\n")
    if r.returncode != 0 or code != "200":
        shown = {k: v for k, v in params.items() if k != "service"}
        raise SystemExit(f"[오류] KOPIS {path} HTTP {code or r.returncode} {shown}\n{body[:300]}")
    return ET.fromstring(body.encode("utf-8"))


def rows(root, tag):
    return [{c.tag: (c.text or "").strip() for c in el} | {"_el": el} for el in root.iter(tag)]


def ymd(s):
    s = (s or "").strip()
    for fmt in ("%Y.%m.%d", "%Y%m%d", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s[:10], fmt)
        except ValueError:
            pass
    return None


def fetch_list(key, start, end):
    out = []
    for code in AREAS:
        page = 1
        while True:
            root = get_xml("pblprfr", service=key, stdate=f"{start:%Y%m%d}", eddate=f"{end:%Y%m%d}",
                           cpage=page, rows=100, signgucode=code, prfstate="01")
            got = rows(root, "db")
            out += got
            if len(got) < 100 or page >= 10:
                break
            page += 1
    print(f"[수집] 공연예정 {len(out)}건")
    return out


def fetch_rank(key, today):
    """주간 예매 순위 (서울·경기). 실패해도 계속."""
    rank = {}
    for code in AREAS:
        try:
            root = get_xml("boxoffice", service=key, stdate=f"{today - dt.timedelta(days=7):%Y%m%d}",
                           eddate=f"{today - dt.timedelta(days=1):%Y%m%d}", area=code)
            for b in rows(root, "boxof"):
                r = int(b.get("rnum") or 999)
                mid = b.get("mt20id")
                if mid and r < rank.get(mid, 999):
                    rank[mid] = r
        except Exception as ex:
            print(f"[경고] 예매순위 {AREAS[code]} 실패: {ex}")
    print(f"[수집] 예매순위 {len(rank)}건")
    return rank


def fetch_detail(key, mid):
    root = get_xml(f"pblprfr/{mid}", service=key)
    db = root.find("db")
    if db is None:
        return {}
    d = {c.tag: (c.text or "").strip() for c in db}
    d["relates"] = [(r.findtext("relatenm") or "").strip() for r in db.iter("relate")]
    d["relateurls"] = [(r.findtext("relateurl") or "").strip() for r in db.iter("relate")]
    return d


def base_title(t):
    return re.sub(r"\s*\[[^\]]*\]\s*$", "", t or "").strip()


def pick(items, rank, start, end):
    seen, out = set(), []
    for it in items:
        b = ymd(it.get("prfpdfrom"))
        if not b or not (start.date() <= b.date() <= end.date()):
            continue
        if any(g in (it.get("genrenm") or "") for g in SKIP_GENRES):
            continue
        if it.get("mt20id") in posted():
            continue
        it["_b"], it["_e"] = b, ymd(it.get("prfpdto")) or b
        it["_rank"] = rank.get(it.get("mt20id"), 999)
        out.append(it)
    # 예매 순위 높은 순 → (순위 없으면) 장르 인기 → 공연 기간 긴 것(큰 공연) → 개막 빠른 순
    out.sort(key=lambda x: (x["_rank"], genre_score(x), -(x["_e"] - x["_b"]).days, x["_b"]))
    res = []
    for it in out:
        bt = base_title(it.get("prfnm"))
        if bt in seen:
            continue
        seen.add(bt)
        res.append(it)
    return res


GENRE_ORDER = ("뮤지컬", "대중음악", "복합", "서커스", "연극", "대중무용", "무용", "서양음악", "한국음악")


def genre_score(it):
    g = it.get("genrenm") or ""
    for i, k in enumerate(GENRE_ORDER):
        if k in g:
            return i
    return len(GENRE_ORDER)


_POSTED = None


def posted():
    global _POSTED
    if _POSTED is None:
        try:
            _POSTED = {ln.strip() for ln in open(POSTED_IDS, encoding="utf-8") if ln.strip()}
        except FileNotFoundError:
            _POSTED = set()
    return _POSTED


def price_short(s):
    s = s or ""
    if "무료" in s and not re.search(r"\d{1,3},\d{3}", s):
        return "무료"
    nums = [int(n.replace(",", "")) for n in re.findall(r"(\d{1,3}(?:,\d{3})+)\s*원", s)]
    if not nums:
        return ""
    lo, hi = min(nums), max(nums)

    def man(v):
        return f"{v / 10000:g}만" if v >= 10000 else f"{v:,}"
    return f"{man(lo)}원" if lo == hi else f"{man(lo)}~{man(hi)}원"

# ---------- 카드 ----------

W, H = 1080, 1350
NAVY, NAVY2 = (17, 20, 45), (32, 38, 82)
LIME, PINK = (200, 255, 60), (255, 79, 139)
WHITE, GRAY, CHIP = (255, 255, 255), (170, 176, 210), (36, 42, 90)
FB = FR = None


def f(size, bold=True):
    p, idx = FB if bold else FR
    try:
        return ImageFont.truetype(p, size, index=idx)
    except OSError:
        return ImageFont.truetype(p, size)


def vgrad(c1, c2):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(c1, c2)))
    return img


def person(d, x, y, s, color):
    d.ellipse([x - 14 * s, y - 70 * s, x + 14 * s, y - 42 * s], fill=color)
    d.rounded_rectangle([x - 22 * s, y - 38 * s, x + 22 * s, y + 30 * s], radius=int(16 * s), fill=color)


def md(d):
    return f"{d.month}.{d.day}({sd.WD[d.weekday()]})"


def footer(d, today):
    d.text((70, 1250), "@openrun.now", font=f(30, False), fill=LIME)
    d.text((W - 70, 1246), "출처: KOPIS 공연예술통합전산망", font=f(24, False), fill=GRAY, anchor="ra")
    d.text((W - 70, 1282), f"정보 확인 {today.month}.{today.day} · 예매 전 공식 예매처 확인", font=f(22, False), fill=GRAY, anchor="ra")


def card_cover(items, today, start, end, path):
    if cover_v2 and cover_v2.ON:
        try:
            imgs = [x for x in (cover_v2.image_path(it.get("poster")) for it in items[:8]) if x and cover_v2.looks_like_photo(x)][:3]
            ranked = any(i.get("_rank", 999) < 999 for i in items)
            img = cover_v2.openrun(
                imgs, f, "WED · 서울·경기", "이번 주 개막 공연",
                [("놓치면 ", WHITE), ("매진", PINK), (" 각!", WHITE)],
                [("이번 주 개막", LIME), ("예매 순위 TOP" if ranked else f"{len(items)}편 골라봄", PINK), ("서울·경기", (120, 200, 255))],
                f"{start.month}.{start.day} – {end.month}.{end.day} · {len(items)}편 · 포스터 출처: KOPIS",
                lambda d: footer(d, today),
                art=(lambda ph, box, k=0: card_art.thumb(ph, ["show", "ticket", "calendar"][k % 3], box, r=0, **card_art.OPENRUN)) if card_art else None)
            img.save(path)
            return
        except Exception as ex:
            import traceback; traceback.print_exc()
            print(f"[표지 v2 실패 → 예전 표지] {ex}")
    img = vgrad(NAVY, NAVY2)
    d = ImageDraw.Draw(img)
    random.seed(7)
    for _ in range(60):
        x, y = random.randint(0, W), random.randint(0, 600)
        r = random.choice([1, 2, 2, 3])
        d.ellipse([x - r, y - r, x + r, y + r], fill=(90, 100, 160))
    # 무대 + 커튼 + 조명
    sx0, sx1, sy0, sy1 = 520, 1020, 640, 1100
    d.rounded_rectangle([sx0, sy0, sx1, sy1], radius=18, fill=(46, 54, 110))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.polygon([(770, sy0 + 20), (650, sy1 - 30), (890, sy1 - 30)], fill=(255, 240, 150, 170))
    glow = glow.filter(ImageFilter.GaussianBlur(22))
    img.paste(glow, (0, 0), glow)
    d = ImageDraw.Draw(img)
    for i in range(5):
        d.rounded_rectangle([sx0 + i * 26, sy0, sx0 + i * 26 + 34, sy1 - 20], radius=16, fill=PINK if i % 2 == 0 else (220, 60, 120))
        d.rounded_rectangle([sx1 - 34 - i * 26, sy0, sx1 - i * 26, sy1 - 20], radius=16, fill=PINK if i % 2 == 0 else (220, 60, 120))
    d.rounded_rectangle([sx0 - 10, sy0 - 40, sx1 + 10, sy0 + 20], radius=14, fill=LIME)
    d.text(((sx0 + sx1) / 2, sy0 - 10), "NOW OPEN", font=f(40), fill=NAVY, anchor="mm")
    d.rectangle([0, 1110, W, H], fill=(12, 14, 32))
    cols = [(255, 120, 160), (120, 200, 255), LIME, (255, 190, 90), (180, 140, 255)]
    for i in range(8):
        person(d, 560 - i * 62, 1080, 1.25 - i * 0.03, cols[i % len(cols)])
    d.rounded_rectangle([70, 90, 360, 150], radius=30, fill=PINK)
    d.text((215, 120), "WED · 서울·경기", font=f(30), fill=WHITE, anchor="mm")
    d.text((70, 190), "이번 주 개막", font=f(104), fill=WHITE)
    d.text((70, 320), "공연 오픈런", font=f(124), fill=LIME)
    d.text((72, 480), f"{'예매 순위로' if any(i['_rank'] < 999 for i in items) else '골라본'} {len(items)}편", font=f(44, False), fill=GRAY)
    d.text((72, 545), f"{start.month}.{start.day} – {end.month}.{end.day}", font=f(44), fill=WHITE)
    d.text((W - 70, 1180), "옆으로 넘기기 →", font=f(34), fill=LIME, anchor="ra")
    footer(d, today)
    img.save(path)


def chip(d, y, label, value, accent):
    d.rounded_rectangle([70, y, W - 70, y + 120], radius=22, fill=CHIP)
    d.rounded_rectangle([70, y, 82, y + 120], radius=6, fill=accent)
    d.text((110, y + 20), label, font=f(28, False), fill=GRAY)
    ln = sd.wrap(d, value, f(38), W - 220, 1)
    d.text((110, y + 58), ln[0] if ln else "", font=f(38), fill=WHITE)
    return y + 140


def card_detail(it, idx, total, today, path):
    img = vgrad(NAVY, (24, 28, 62))
    d = ImageDraw.Draw(img)
    d.text((70, 80), f"{idx:02d} / {total:02d}", font=f(32), fill=LIME)
    x = W - 70
    tags = [it.get("genrenm") or ""]
    if it["_rank"] < 999:
        tags.insert(0, f"예매 {it['_rank']}위")
    for t in reversed([t for t in tags if t]):
        tw = d.textlength(t, font=f(28))
        d.rounded_rectangle([x - tw - 48, 72, x, 128], radius=28, fill=PINK if "위" in t else CHIP)
        d.text((x - tw - 24, 84), t, font=f(28), fill=WHITE)
        x -= tw + 60
    y = 160
    tw_, fs = W - 140, 76
    if card_art:
        card_art.thumb(img, "show", (W - 70 - 220, 150, W - 70, 370), **card_art.OPENRUN,
                       name=f"{it.get('prfnm', '')} {it.get('fcltynm', '')}", font=f(22, False), account="openrun",
                       url=it.get("poster"), credit="포스터 출처: KOPIS")
        d = ImageDraw.Draw(img)
        tw_, fs = W - 140 - 240, 64
    for ln in sd.wrap(d, base_title(it.get("prfnm")), f(fs), tw_, 3):
        d.text((70, y), ln, font=f(fs), fill=WHITE)
        y += fs + 18
    area = (it.get("area") or "").replace("특별시", "").replace("광역시", "")
    sub = f"{area} · {it.get('fcltynm', '')}"[:40]
    while y + 6 < 380 and d.textlength(sub, font=f(34, False)) > tw_ and len(sub) > 6:
        sub = sub[:-2].rstrip() + "…"   # 포스터 옆이면 포스터와 겹치지 않게 줄임
        sub = sub.replace("……", "…")
    d.text((72, y + 6), sub, font=f(34, False), fill=GRAY)
    y = max(y + 80, 470)
    dday = (it["_b"].date() - today.date()).days
    y = chip(d, y, "개막", f"{md(it['_b'])}  ·  D-{dday}" if dday > 0 else md(it["_b"]), LIME)
    period = md(it["_b"]) if it["_b"] == it["_e"] else f"{md(it['_b'])} – {md(it['_e'])}"
    y = chip(d, y, "기간", period, PINK)
    info = " · ".join(v for v in [price_short(it.get("pcseguidance")), it.get("prfage")] if v)
    if info:
        y = chip(d, y, "가격 · 관람", info, LIME)
    rel = ", ".join(dict.fromkeys(r for r in it.get("relates", []) if r))
    if rel and y < 1000:
        y = chip(d, y, "예매처", rel, PINK)
    footer(d, today)
    img.save(path)


def caption(items, today, start, end):
    num = "①②③④⑤⑥⑦⑧⑨⑩"
    L = [f"🏃 이번 주 개막하는 공연 {len(items)}편 | {start.month}.{start.day}–{end.month}.{end.day} (서울·경기)", ""]
    for i, it in enumerate(items):
        dday = (it["_b"].date() - today.date()).days
        L.append(f"{num[i]} {base_title(it.get('prfnm'))} (D-{dday} 개막)")
        period = md(it["_b"]) if it["_b"] == it["_e"] else f"{md(it['_b'])} – {md(it['_e'])}"
        L.append(f"📅 {period}")
        L.append(f"📍 {it.get('fcltynm', '')}")
        rel = ", ".join(dict.fromkeys(r for r in it.get("relates", []) if r))
        if rel:
            L.append(f"🎟 {rel}")
        p = price_short(it.get("pcseguidance"))
        if p:
            L.append(f"💸 {p}")
        L.append("")
    L += [
        "💡 지난주 예매 순위 높은 순으로 골랐어" if any(i["_rank"] < 999 for i in items) else "💡 뮤지컬·콘서트 위주로 골랐어",
        "🔗 공연별 예매 링크는 프로필에 모아놨어",
        f"※ 정보 확인 {today.month}.{today.day} · 일정·가격은 바뀔 수 있으니 예매 전 공식 예매처 확인",
        SOURCE,
        "",
        "#오픈런 #이번주공연 #서울공연 #뮤지컬추천 #콘서트일정 #공연예매",
    ]
    return "\n".join(L)

def approved_tickets(today, end):
    """월요일에 승인된 주간 데이터에서, 내일~이번 주 안에 열리는 예약·티켓 오픈"""
    try:
        aw = json.load(open(os.path.join(HOME, "openrun", "approved_week.json"), encoding="utf-8"))
        import openrun_popup as op
        _, ok, _ = op.load_items(aw["source_file"], today)
    except Exception:
        return []
    out = []
    for it in ok:
        d = ymd(it.get("date"))
        if it.get("type") in ("reserve", "ticket") and d and today.date() < d.date() <= end.date():
            out.append(it)
    return sorted(out, key=lambda x: (x.get("date", ""), x.get("time", "")))


# ---------- 예시 ----------

SAMPLE = [
    {"mt20id": "PF000001", "prfnm": "뮤지컬 〈겨울 서커스〉 [서울]", "prfpdfrom": "2026.12.10", "prfpdto": "2027.02.28",
     "fcltynm": "샤롯데씨어터", "genrenm": "뮤지컬", "area": "서울특별시", "pcseguidance": "VIP석 150,000원, R석 130,000원, S석 90,000원",
     "prfage": "만 8세 이상", "relates": ["인터파크", "예스24"]},
    {"mt20id": "PF000002", "prfnm": "OO 단독 콘서트: WINTER [서울]", "prfpdfrom": "2026.12.12", "prfpdto": "2026.12.13",
     "fcltynm": "올림픽공원 핸드볼경기장", "genrenm": "대중음악", "area": "서울특별시", "pcseguidance": "전석 132,000원",
     "prfage": "만 7세 이상", "relates": ["멜론티켓"]},
    {"mt20id": "PF000003", "prfnm": "연극 〈작은 방〉", "prfpdfrom": "2026.12.15", "prfpdto": "2027.01.31",
     "fcltynm": "대학로 자유극장", "genrenm": "연극", "area": "서울특별시", "pcseguidance": "전석 50,000원",
     "prfage": "만 13세 이상", "relates": ["NOL 티켓"]},
]

# ---------- 실행 ----------

def main():
    global FB, FR
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--out", default=OUT_ROOT)
    a = ap.parse_args()

    FB, FR = sd.find_fonts()
    today = dt.datetime.now()
    if a.sample:
        today = dt.datetime(2026, 12, 9, 7, 0)
    start = (today + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + dt.timedelta(days=a.days - 1)

    if a.sample:
        items = []
        for i, s in enumerate(SAMPLE):
            s = dict(s)
            s["_b"], s["_e"], s["_rank"] = ymd(s["prfpdfrom"]), ymd(s["prfpdto"]), i * 3 + 1
            items.append(s)
    else:
        key = sd.load_env("~/.publicapi.env").get("KOPIS_KEY")
        if not key:
            sys.exit("[오류] ~/.publicapi.env 에 KOPIS_KEY 가 없어요")
        cands = pick(fetch_list(key, start, end), fetch_rank(key, today), start, end)
        print(f"[선택] {start:%m-%d}~{end:%m-%d} 개막 후보: {len(cands)}건 (순위 있는 것 {sum(c['_rank'] < 999 for c in cands)}건)")
        if a.stats:
            for c in cands[:20]:
                rk = f"{c['_rank']:>3}위" if c["_rank"] < 999 else "  -  "
                print(f"  {rk} {c['_b']:%m-%d} {c.get('genrenm','')[:6]:6} {c.get('area','')[:2]} {(c.get('prfnm') or '')[:30]}")
            return
        items = cands[:MAX_ITEMS]
        for it in items:  # 상세 (가격·관람연령·예매처)
            try:
                det = fetch_detail(key, it["mt20id"])
                for k in ("pcseguidance", "prfage", "relates", "relateurls", "fcltynm", "area", "genrenm", "poster"):
                    if det.get(k):
                        it[k] = det[k]
            except Exception as ex:
                print(f"[경고] 상세 {it['mt20id']} 실패: {ex}")
    if len(items) < 2:
        print("[끝] 올릴 공연이 2개 미만이에요")
        sys.exit(3)

    tickets = []   # 예약·티켓 오픈은 월요일 21:00 게시물로 따로 올려서 수요일엔 다시 넣지 않음
    items = items[:MAX_ITEMS - min(len(tickets), 3)] if tickets else items
    out = os.path.join(a.out, f"{today:%Y-%m-%d}-show")
    os.makedirs(out, exist_ok=True)
    files = [os.path.join(out, "01.png")]
    card_cover(items, today, start, end, files[0])
    n = 2
    if tickets:
        import openrun_popup as op
        for t in tickets[:3]:
            p = os.path.join(out, f"{n:02d}.png")
            op.card_big(t, today, p)
            files.append(p)
            n += 1
    for i, it in enumerate(items, 1):
        p = os.path.join(out, f"{n:02d}.png")
        card_detail(it, i, len(items), today, p)
        files.append(p)
        n += 1
    cap = caption(items, today, start, end)
    if tickets:
        import openrun_popup as op
        tl = ["🎟 이번 주 예약·티켓 오픈"] + [f"· {t.get('name', '')} — {op.when_text(t)}" for t in tickets[:3]] + [""]
        cap = "\n".join(cap.split("\n")[:2] + tl + cap.split("\n")[2:])
    with open(os.path.join(out, "caption.txt"), "w", encoding="utf-8") as fh:
        fh.write(cap)
    with open(os.path.join(out, "data.json"), "w", encoding="utf-8") as fh:
        json.dump({"theme": "show", "date": f"{today:%Y-%m-%d}",
                   "items": [{**{k: v for k, v in it.items() if not k.startswith("_")}, "SVCID": it.get("mt20id")} for it in items]
                   + [{**t, "SVCID": f"popup:{t.get('name')}:{t.get('date')}"} for t in tickets[:3]]},
                  fh, ensure_ascii=False, indent=1, default=str)
    print(f"[저장] {out} (카드 {len(files)}장)")
    if not a.no_send:
        sd.tg_send(sd.load_env("~/.pajutalk.env"), files, "[오픈런 미리보기]\n" + cap)


if __name__ == "__main__":
    main()
