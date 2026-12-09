#!/usr/bin/env python3
"""오픈런 월요일 — 종류별 4개 게시물: 07:30 팝업스토어 / 12:00 굿즈·한정 메뉴 / 18:00 축제·마켓 / 21:00 예약·티켓 오픈

데이터: Claude 예약 작업이 일요일 밤 웹 조사로 만들어 runlink 저장소 data/popup/{week_start}.json 에 올림
사용:
  python ~/openrun_popup.py                     # 최신 데이터로 카드 → 텔레그램 미리보기
  python ~/openrun_popup.py --data 파일.json
  python ~/openrun_popup.py --no-send
게시: 승인해야만 올라감 → 텔레그램 미리보기의 [✅ 게시 승인] 버튼, 또는 PC에서  ssh note20 "touch ~/openrun/APPROVE_popup"
결과: ~/openrun/out/월요일날짜-{popup,goods,festival,ticket}/ (2건 미만인 종류는 건너뜀)

항목 type: reserve(예약 오픈) ticket(티켓 오픈) open(개막) new(신규 매장) ongoing(진행 중) closing(마감 임박) limited(한정 메뉴·굿즈 출시)
항목 필드: name date time end place area region how benefit tip brand_ig sources[] verified
verified=false 항목은 카드에서 빼고 텔레그램에 '확인 필요'로만 보여 줌
"""
import argparse
import datetime as dt
import glob
import json
import os
import random
import re
import subprocess
import sys

from PIL import ImageDraw

sys.path.insert(0, os.path.expanduser("~"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sincheong_daily as sd   # 글꼴·텔레그램·줄바꿈
import openrun_daily as od     # 색·그라데이션·칩
try:   # 코드로 그린 그림 (없으면 그림 없이 예전처럼)
    import card_art
except ImportError:
    card_art = None
try:   # 표지 v2 (없거나 오류면 예전 표지)
    import cover_v2
except Exception:
    cover_v2 = None
ART_KIND = "popup"   # 지금 만드는 게시물 종류의 그림 (main·주말에서 바꿈)
ART_OF = {"popup": "popup", "goods": "goods", "festival": "festival", "ticket": "ticket"}


def item_image(it):
    """항목의 이미지 주소와 출처: image_url 필드 > 출처 페이지 대표 이미지(og:image)"""
    if not card_art:
        return None, None
    if it.get("image_url"):
        return it["image_url"], it.get("image_credit") or ("사진 출처: " + ((it.get("sources") or [{}])[0].get("name") or "출처"))
    for s in it.get("sources", []):
        u = card_art.og_image(s.get("url"))
        if u:
            return u, "사진 출처: " + (s.get("name") or "출처")
    return None, None


def art(img, kind, box, r=28, name=None, it=None):
    if card_art:
        url, credit = item_image(it) if it else (None, None)
        card_art.thumb(img, kind or ART_KIND, box, r=r, name=name, font=od.f(22, False),
                       account="openrun", url=url, credit=credit, **card_art.OPENRUN)

HOME = os.path.expanduser("~")
OUT_ROOT = os.path.join(HOME, "openrun", "out")
LINK_REPO = os.path.join(HOME, "runlink-repo")
MAX_IMAGES = 10                      # 인스타 캐러셀 최대
BIG_TYPES = ("reserve", "ticket")    # 한 장씩 크게
ORANGE = (255, 170, 60)
SKY = (120, 200, 255)
TYPES = {"reserve": ("예약 오픈", od.PINK), "ticket": ("티켓 오픈", od.PINK), "open": ("새로 오픈", od.LIME),
         "new": ("신규 매장", SKY), "ongoing": ("진행 중", (180, 140, 255)), "closing": ("마감 임박", ORANGE),
         "limited": ("한정 출시", (255, 214, 90))}
REGION_ORDER = ["성수", "여의도", "용산", "잠실·강남", "홍대·연남", "압구정·한남", "명동·종로", "경기", "전국 매장", "공연"]
W, H = od.W, od.H

# 월요일 종류별 게시물: (표지 제목, 게시 시각, 해시태그)
CATS = {
    "popup": ("팝업스토어", "07:30", "#오픈런 #팝업스토어 #이번주팝업 #성수팝업 #서울팝업 #주말에뭐하지"),
    "goods": ("굿즈·한정 메뉴", "12:00", "#오픈런 #한정판 #굿즈 #캐릭터굿즈 #한정메뉴 #신상굿즈"),
    "festival": ("축제·마켓", "18:00", "#오픈런 #서울축제 #서울마켓 #시즌행사 #주말나들이 #서울데이트"),
    "ticket": ("예약·티켓 오픈", "21:00", "#오픈런 #티켓오픈 #선예매 #콘서트 #뮤지컬 #예약오픈"),
}
FEST_WORDS = ("마켓", "축제", "페스티벌", "스케이트", "빛", "일루미네이션", "불꽃", "트리", "빌리지", "카운트다운", "타종")


def category_of(it):
    """조사 데이터의 category 칸 우선, 없으면 종류·이름으로 분류"""
    c = (it.get("category") or "").strip()
    if c in CATS:
        return c
    t = it.get("type")
    if t in ("reserve", "ticket") or it.get("region") == "공연":
        return "ticket"
    if t == "limited" or it.get("region") == "전국 매장":
        return "goods"
    name = it.get("name") or ""
    if "팝업" in name:
        return "popup"
    if any(w in name for w in FEST_WORDS):
        return "festival"
    return "popup"


# ---------- 공통 ----------

def parse_d(s):
    try:
        return dt.datetime.strptime((s or "")[:10], "%Y-%m-%d")
    except ValueError:
        return None


def md(d):
    return f"{d.month}.{d.day}({sd.WD[d.weekday()]})"


def short(d):
    return f"{d.month}.{d.day}"


def when_text(it):
    d, e = parse_d(it.get("date")), parse_d(it.get("end"))
    t = it.get("type")
    if t in BIG_TYPES and d:
        return md(d) + (f" {it['time']}" if it.get("time") else "")
    if t == "closing" and (e or d):
        return f"~{md(e or d)} 마감"
    if d and e:
        return f"{short(d)} – {short(e)}"
    if e:
        return f"~{short(e)}"
    return md(d) if d else ""


def region_of(it):
    r = (it.get("region") or "").strip()
    if r:
        return r
    a = (it.get("area") or "") + " " + (it.get("place") or "")
    rules = [("성수", "성수"), ("여의도", "여의도"), ("더현대 서울", "여의도"), ("용산", "용산"), ("잠실", "잠실·강남"),
             ("강남", "잠실·강남"), ("코엑스", "잠실·강남"), ("홍대", "홍대·연남"), ("연남", "홍대·연남"), ("마포", "홍대·연남"),
             ("압구정", "압구정·한남"), ("한남", "압구정·한남"), ("명동", "명동·종로"), ("종로", "명동·종로"), ("중구", "명동·종로"),
             ("경기", "경기"), ("하남", "경기"), ("판교", "경기"), ("고양", "경기"), ("수원", "경기")]
    for k, v in rules:
        if k in a:
            return v
    return "기타 서울"


def latest_data():
    if os.path.isdir(os.path.join(LINK_REPO, ".git")):
        subprocess.run(["git", "-C", LINK_REPO, "pull", "--ff-only", "-q"], capture_output=True)
    files = sorted(glob.glob(os.path.join(LINK_REPO, "data", "popup", "*.json")))
    if not files:
        sys.exit(f"[오류] 데이터가 없어요: {LINK_REPO}/data/popup/")
    return files[-1]


def load_items(path, today):
    raw = json.load(open(path, encoding="utf-8"))
    ok, check = [], []
    for it in raw.get("items", []):
        d, e = parse_d(it.get("date")), parse_d(it.get("end"))
        if not it.get("name") or not it.get("sources") or not (d or e):
            check.append(it)
            continue
        last = e or d
        if last.date() < today.date():             # 이미 끝난 것
            continue
        if it.get("type") in BIG_TYPES and d and d.date() < today.date():   # 이미 열린 예약
            continue
        it["region"] = region_of(it)
        (ok if it.get("verified") else check).append(it)
    return raw, ok, check


def wrap_words(d, text, font, width, max_lines):
    lines, cur = [], ""
    for w in (text or "").split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width:
            cur = t
            continue
        if cur:
            lines.append(cur)
        cur = w
        while d.textlength(cur, font=font) > width:
            part = sd.wrap(d, cur, font, width, 1)[0].rstrip("…")
            lines.append(part)
            cur = cur[len(part):]
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def footer(d, today, src=""):
    if src:
        d.text((70, 1205), f"출처: {src}"[:48], font=od.f(22, False), fill=od.GRAY)
    d.text((70, 1250), "@openrun.now", font=od.f(30, False), fill=od.LIME)
    d.text((W - 70, 1250), f"정보 확인 {today.month}.{today.day} · 방문 전 공식 계정 확인", font=od.f(24, False), fill=od.GRAY, anchor="ra")


def badge(d, x, y, t, size=26):
    label, col = TYPES.get(t, ("일정", od.LIME))
    tw = d.textlength(label, font=od.f(size))
    d.rounded_rectangle([x, y, x + tw + 36, y + size + 22], radius=(size + 22) // 2, fill=col)
    d.text((x + 18, y + 9), label, font=od.f(size), fill=od.NAVY)
    return x + tw + 36


def awning(d):
    sw = W / 12
    for i in range(12):
        d.rectangle([i * sw, 0, (i + 1) * sw, 26], fill=od.PINK if i % 2 == 0 else od.WHITE)


# ---------- 카드 ----------

def card_cover(title2, sub, highlights, today, path, tag="MON · 서울·경기"):
    if cover_v2 and cover_v2.ON:
        try:
            imgs, credits = [], []
            for h in highlights[:12]:
                url, cr = item_image(h)
                pth = cover_v2.image_path(url)
                if pth and cover_v2.looks_like_photo(pth):
                    imgs.append(pth)
                    credits.append((cr or "").replace("사진 출처: ", ""))
                if len(imgs) == 3:
                    break
            cnt = {}
            for h in highlights:
                if h.get("type") in TYPES:
                    cnt[h["type"]] = cnt.get(h["type"], 0) + 1
            chips = [(f"{TYPES[t][0]} {n}", TYPES[t][1]) for t, n in sorted(cnt.items(), key=lambda x: -x[1])[:3]]
            chips = chips or [("서울·경기", SKY)]
            src = ("사진 출처: " + " · ".join(dict.fromkeys(c for c in credits if c)))[:46] if credits else ""
            line1 = title2 if title2.startswith(("이번 주", "주말")) else f"이번 주 {title2}"
            img = cover_v2.openrun(
                imgs, od.f, tag, line1, [("놓치면 ", od.WHITE), ("품절", od.PINK), (" 각!", od.WHITE)],
                chips, sub, lambda d: footer(d, today, src.replace("사진 출처: ", "사진 ") if src else ""),
                art=(lambda ph, box, k=0: card_art.thumb(ph, [ART_KIND, "calendar", "weekend"][k % 3], box, r=0, **card_art.OPENRUN)) if card_art else None)
            img.save(path)
            return
        except Exception as ex:
            import traceback; traceback.print_exc()
            print(f"[표지 v2 실패 → 예전 표지] {ex}")
    img = od.vgrad(od.NAVY, od.NAVY2)
    d = ImageDraw.Draw(img)
    random.seed(3)
    for _ in range(50):
        x, y = random.randint(0, W), random.randint(0, 300)
        r = random.choice([1, 2, 3])
        d.ellipse([x - r, y - r, x + r, y + r], fill=(90, 100, 160))
    tw = d.textlength(tag, font=od.f(30))
    d.rounded_rectangle([70, 90, 110 + tw, 150], radius=30, fill=od.PINK)
    d.text((90, 103), tag, font=od.f(30), fill=od.WHITE)
    d.text((70, 185), "이번 주", font=od.f(100), fill=od.WHITE)
    ts = 112
    while d.textlength(title2, font=od.f(ts)) > W - 140 and ts > 60:
        ts -= 6
    d.text((70, 305 + (112 - ts) // 2), title2, font=od.f(ts), fill=od.LIME)
    d.text((72, 455), sub, font=od.f(42, False), fill=od.GRAY)
    y = 540
    rows = 7
    if card_art:
        # 표지: 이미지가 있는 첫 항목의 사진 (없으면 그림)
        top = next((h for h in highlights[:5] if item_image(h)[0]), None)
        art(img, ART_KIND, (70, 530, W - 70, 850), r=30, name=(top or {}).get("name"), it=top)
        d = ImageDraw.Draw(img)
        y, rows = 880, 3
    for it in highlights[:rows]:
        d.rounded_rectangle([70, y, W - 70, y + 82], radius=20, fill=od.CHIP)
        badge(d, 90, y + 16, it.get("type"))
        dd = parse_d(it.get("date")) or parse_d(it.get("end"))
        if it.get("type") == "closing":
            dd = parse_d(it.get("end")) or dd
        d.text((300, y + 22), short(dd) if dd else "", font=od.f(34), fill=od.WHITE)
        nm = sd.wrap(d, re.sub(r"^[①②③④⑤⑥⑦⑧⑨⑩]\s*", "", it.get("name", "")), od.f(34, False), W - 560, 1)
        d.text((420, y + 22), nm[0] if nm else "", font=od.f(34, False), fill=od.WHITE)
        y += 96
    d.text((W - 70, 1185), "옆으로 넘기기 →", font=od.f(34), fill=od.LIME, anchor="ra")
    footer(d, today)
    img.save(path)


def card_big(it, today, path):
    """예약·티켓 오픈 1건을 크게"""
    img = od.vgrad(od.NAVY, (24, 28, 62))
    d = ImageDraw.Draw(img)
    awning(d)
    bx = badge(d, 70, 70, it.get("type"), 30)
    if it.get("offline_only") is True:
        tw = d.textlength("현장 한정", font=od.f(28))
        d.rounded_rectangle([bx + 14, 70, bx + tw + 50, 122], radius=26, outline=od.PINK, width=3)
        d.text((bx + 32, 79), "현장 한정", font=od.f(28), fill=od.PINK)
    if it.get("region"):
        d.text((W - 70, 78), it["region"], font=od.f(32, False), fill=od.GRAY, anchor="ra")
    y = 160
    tw_ = W - 140
    if card_art:
        art(img, "ticket", (W - 70 - 220, 150, W - 70, 370),
            name=" ".join(str(it.get(k) or "") for k in ("name", "place", "venue", "region")), it=it)
        d = ImageDraw.Draw(img)
        tw_ = W - 140 - 240
    for ln in wrap_words(d, it.get("name", ""), od.f(76 if not card_art else 64), tw_, 3):
        d.text((70, y), ln, font=od.f(76 if not card_art else 64), fill=od.WHITE)
        y += 94 if not card_art else 80
    y = max(y + 40, 430)
    d.rounded_rectangle([70, y, W - 70, y + 200], radius=30, fill=od.PINK)
    head = "예약 열리는 날" if it.get("type") == "reserve" else "티켓 오픈"
    d.text((110, y + 26), head, font=od.f(32, False), fill=od.WHITE)
    d.text((110, y + 78), when_text(it), font=od.f(70), fill=od.WHITE)
    dd = parse_d(it.get("date"))
    if dd:
        n = (dd.date() - today.date()).days
        lab = "오늘" if n == 0 else f"D-{n}"
        d.rounded_rectangle([W - 270, y + 60, W - 110, y + 140], radius=40, fill=od.WHITE)
        d.text((W - 190, y + 100), lab, font=od.f(40), fill=od.PINK, anchor="mm")
    y += 235
    if it.get("place"):
        y = od.chip(d, y, "장소", it["place"], od.LIME)
    if it.get("how"):
        y = od.chip(d, y, "방법", it["how"], od.PINK)
    tip = it.get("tip") or it.get("benefit")
    if tip and y < 1020:
        y = od.chip(d, y, "오픈런 TIP", tip, od.LIME)
    footer(d, today, ", ".join(s.get("name", "") for s in it.get("sources", []) if s.get("name")))
    img.save(path)


def card_mid(title, items, today, path, color=od.LIME, total=None):
    """반상세 카드: 한 장에 최대 3곳 — 기간·장소·입장 방법·혜택/TIP"""
    img = od.vgrad(od.NAVY, (24, 28, 62))
    d = ImageDraw.Draw(img)
    awning(d)
    tmax = W - 140
    if card_art:
        art(img, None, (W - 70 - 170, 50, W - 70, 220), r=24)
        d = ImageDraw.Draw(img)
        tmax = W - 140 - 190
    size = 72
    while d.textlength(title, font=od.f(size)) > tmax and size > 40:
        size -= 4
    d.text((70, 78 + (72 - size) // 2), title, font=od.f(size), fill=color)
    if total:
        d.text((72, 175), total, font=od.f(32, False), fill=od.GRAY)
    y = 235
    for it in items[:3]:
        d.rounded_rectangle([70, y, W - 70, y + 290], radius=24, fill=od.CHIP)
        d.rounded_rectangle([70, y, 82, y + 290], radius=6, fill=color)
        bx = badge(d, 104, y + 22, it.get("type"), 24)
        if it.get("offline_only") is True:
            tw = d.textlength("현장 한정", font=od.f(22))
            d.rounded_rectangle([bx + 10, y + 24, bx + tw + 38, y + 62], radius=19, outline=od.PINK, width=3)
            d.text((bx + 24, y + 30), "현장 한정", font=od.f(22), fill=od.PINK)
        d.text((W - 100, y + 26), when_text(it), font=od.f(28), fill=od.LIME, anchor="ra")
        nm = wrap_words(d, it.get("name", ""), od.f(42), W - 230, 1)
        d.text((104, y + 76), nm[0] if nm else "", font=od.f(42), fill=od.WHITE)
        yy = y + 140
        rows = [("장소", it.get("place"), od.WHITE), ("방법", it.get("how"), od.WHITE)]
        if it.get("benefit"):
            rows.append(("혜택", it["benefit"], od.LIME))
        if it.get("tip"):
            rows.append(("TIP", it["tip"], od.PINK))
        for lab, val, col in [r for r in rows if r[1]][:3]:
            d.text((104, yy + 4), lab, font=od.f(24, False), fill=od.GRAY)
            ln = wrap_words(d, val, od.f(30, False), W - 330, 1)
            d.text((190, yy), ln[0] if ln else "", font=od.f(30, False), fill=col)
            yy += 46
        y += 310
    srcs = []
    for it in items[:3]:
        for s in it.get("sources", []):
            if s.get("name") and s["name"] not in srcs:
                srcs.append(s["name"])
    footer(d, today, ", ".join(srcs[:3]))
    img.save(path)


def card_list(title, items, today, path, color=od.LIME):
    """지역별(또는 마감 임박) 목록 카드, 최대 6곳"""
    img = od.vgrad(od.NAVY, (24, 28, 62))
    d = ImageDraw.Draw(img)
    awning(d)
    tmax = W - 140
    if card_art:
        art(img, None, (W - 70 - 170, 50, W - 70, 220), r=24)
        d = ImageDraw.Draw(img)
        tmax = W - 140 - 190
    size = 72
    while d.textlength(title, font=od.f(size)) > tmax and size > 40:
        size -= 4
    d.text((70, 78 + (72 - size) // 2), title, font=od.f(size), fill=color)
    d.text((72, 175), f"{len(items[:6])}곳", font=od.f(32, False), fill=od.GRAY)
    y = 240
    rowh = 155
    for it in items[:6]:
        d.rounded_rectangle([70, y, W - 70, y + rowh - 16], radius=22, fill=od.CHIP)
        bx = badge(d, 96, y + 18, it.get("type"), 24)
        if it.get("offline_only") is True:
            tw = d.textlength("현장 한정", font=od.f(22))
            d.rounded_rectangle([bx + 10, y + 20, bx + tw + 38, y + 58], radius=19, outline=od.PINK, width=3)
            d.text((bx + 24, y + 26), "현장 한정", font=od.f(22), fill=od.PINK)
            bx += tw + 40
        d.text((bx + 16, y + 20), when_text(it), font=od.f(28), fill=od.LIME)
        nm = wrap_words(d, it.get("name", ""), od.f(38), W - 200, 1)
        d.text((96, y + 64), nm[0] if nm else "", font=od.f(38), fill=od.WHITE)
        sub = it.get("tip") or it.get("benefit") or it.get("place") or ""
        sb = sd.wrap(d, sub, od.f(26, False), W - 200, 1)
        d.text((98, y + 108), sb[0] if sb else "", font=od.f(26, False), fill=od.GRAY)
        y += rowh
    srcs = []
    for it in items[:6]:
        for s in it.get("sources", []):
            if s.get("name") and s["name"] not in srcs:
                srcs.append(s["name"])
    footer(d, today, ", ".join(srcs[:4]))
    img.save(path)


# ---------- 구성 ----------

def hot_key(it):
    """화제성 순: TIP 있음 → 현장 한정 → 새로 오픈·한정 → 날짜"""
    pri = {"open": 0, "new": 0, "limited": 0, "ongoing": 2, "closing": 3}
    return (0 if it.get("tip") else 1, 0 if it.get("offline_only") is True else 1,
            pri.get(it.get("type"), 5), it.get("date") or "", it.get("end") or "")


def build_pages(items, max_big=3, budget=None):
    """카드 구성: 큰 카드(예약·티켓) → 지역별 반상세(한 장 3곳) → 마감 임박. 표지 포함 10장 이내
    장 수가 넘치면 지역마다 첫 장부터 고르게 남기고, 못 담은 곳은 캡션·링크 페이지에만 넣음"""
    big = sorted([i for i in items if i.get("type") in BIG_TYPES], key=lambda x: (x.get("date", ""), x.get("time", "")))[:max_big]
    closing = sorted([i for i in items if i.get("type") == "closing"], key=hot_key)
    rest = [i for i in items if i.get("type") not in BIG_TYPES and i.get("type") != "closing"]
    groups = {}
    for i in rest:
        groups.setdefault(i["region"], []).append(i)
    for g in groups.values():
        g.sort(key=hot_key)
    order = [r for r in REGION_ORDER if r in groups] + [r for r in groups if r not in REGION_ORDER]
    special = {"전국 매장": "한정 메뉴·굿즈 출시", "공연": "주말 공연"}
    # 지역별 묶음: 3곳 이상 지역은 단독, 적은 지역들은 모아서 3곳씩 (빈자리 없게)
    blocks, smalls = [], []
    for r in order:
        g = groups[r]
        if r in special:
            blocks.append((special[r], g))
        elif len(g) >= 3:
            blocks.append((f"{r} 팝업", g))
        else:
            smalls.extend(g)
    for k in range(0, len(smalls), 3):
        part = smalls[k:k + 3]
        names = []
        for it in part:
            if it["region"] not in names:
                names.append(it["region"])
        blocks.append((" · ".join(names) + " 팝업", part))
    chunks = [[(t, its[k:k + 3]) for k in range(0, len(its), 3)] for t, its in blocks]
    if closing:
        chunks.append([("이번 주 끝나요", closing[k:k + 3]) for k in range(0, len(closing), 3)])
    if budget is None:
        budget = MAX_IMAGES - 1 - len(big)
    # 장 수 제한: 1바퀴째는 묶음마다 첫 장, 남으면 두 번째 장 …
    keep = [0] * len(chunks)
    left, rnd = budget, 0
    while left > 0 and any(keep[i] < len(c) for i, c in enumerate(chunks)):
        for i, c in enumerate(chunks):
            if left and keep[i] == rnd and rnd < len(c):
                keep[i] += 1; left -= 1
        rnd += 1
    pages = [("big", it) for it in big]
    for i, c in enumerate(chunks):
        for j, (t, its) in enumerate(c[:keep[i]]):
            kind = "closing" if t == "이번 주 끝나요" else "mid"
            pages.append((kind, (t + (f" {j + 1}" if len(c) > 1 and keep[i] > 1 else ""), its)))
    return pages, big


def build_simple(items, title, budget=MAX_IMAGES - 1):
    """굿즈·축제: 화제성 순으로 한 장 3곳씩"""
    its = sorted(items, key=hot_key)
    chunks = [its[k:k + 3] for k in range(0, len(its), 3)][:budget]
    return [("mid", (title + (f" {i}" if len(chunks) > 1 else ""), c)) for i, c in enumerate(chunks, 1)], []


def build_ticket(items, budget=MAX_IMAGES - 1):
    big = sorted(items, key=lambda x: (x.get("date") or "", x.get("time") or ""))[:budget]
    return [("big", it) for it in big], big


def leftovers(items, pages, big):
    """카드에 못 담은 확인된 항목 (캡션·링크 페이지용)"""
    used = {id(x) for x in used_items(pages, big)}
    return sorted([i for i in items if id(i) not in used], key=lambda x: (x.get("region") or "", hot_key(x)))


def caption(pages, big, start, end, today, title="이번 주 오픈런 캘린더", extra=None,
            tags="#오픈런 #팝업스토어 #이번주팝업 #성수팝업 #서울팝업 #주말에뭐하지"):
    num = "①②③④⑤⑥⑦⑧⑨⑩"
    L = [f"🏃 {title} | {start.month}.{start.day}–{end.month}.{end.day} (서울·경기)", ""]
    if big:
        L.append("🎟 예약·티켓 오픈")
        for i, it in enumerate(big):
            mark = " (현장 한정)" if it.get("offline_only") is True else ""
            L.append(f"{num[i]} {it.get('name', '')} — {when_text(it)}{mark}")
            ig = (it.get("brand_ig") or "").strip()
            if re.match(r"^@[A-Za-z0-9._]{1,30}$", ig):
                L.append(f"   📷 {ig}")
        L.append("")
    for kind, val in pages:
        if kind == "big":
            continue
        t, its = val
        L.append(f"⏳ {t}" if kind == "closing" else f"📍 {t}")
        for it in its:
            mark = " · 현장 한정" if it.get("offline_only") is True else ""
            L.append(f"· {it.get('name', '')} ({when_text(it)}{mark})")
        L.append("")
    if extra:
        L.append("➕ 카드에 다 못 담은 곳")
        for it in extra:
            L.append(f"· {it.get('name', '')} ({it.get('region', '')} · {when_text(it)})")
        L.append("")
    L += [
        "🔗 공식 링크·출처는 프로필에 모아놨어",
        f"※ 정보 확인 {today.month}.{today.day} · 일정·혜택은 바뀔 수 있으니 방문 전 공식 계정 확인",
        "",
        tags,
    ]
    cap = "\n".join(L)
    if len(cap) > 2100:   # 인스타 2200자 제한
        cap = cap[:1950].rsplit("\n", 1)[0] + "\n…\n\n🔗 전체 목록은 프로필 링크에\n" + tags
    return cap


def render(pages, big, start, end, today, out, cover_title="오픈런 캘린더", tag="MON · 서울·경기"):
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, "[0-9][0-9].png")):
        os.remove(f)
    n_items = sum(1 if k == "big" else len(v[1]) for k, v in pages)
    listed = [it for k, v in pages if k != "big" for it in v[1]]
    highlights = big + [it for it in listed if it.get("type") in ("open", "new", "closing")]
    files = [os.path.join(out, "01.png")]
    card_cover(cover_title, f"{start.month}.{start.day} – {end.month}.{end.day} · {n_items}곳",
               highlights or listed, today, files[0], tag)
    for i, (kind, val) in enumerate(pages, 2):
        p = os.path.join(out, f"{i:02d}.png")
        if kind == "big":
            card_big(val, today, p)
        elif kind in ("mid", "closing"):
            card_mid(val[0], val[1], today, p, od.LIME if kind == "mid" else ORANGE)
        else:   # 주말 하루 코스 등 목록형
            card_list(val[0], val[1], today, p, od.LIME)
        files.append(p)
    return files


def used_items(pages, big):
    return big + [it for k, v in pages if k != "big" for it in v[1]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--out", default=OUT_ROOT)
    ap.add_argument("--only", choices=list(CATS), help="한 종류만 만들기 (시험용)")
    a = ap.parse_args()

    od.FB, od.FR = sd.find_fonts()
    path = os.path.expanduser(a.data) if a.data else latest_data()
    today = dt.datetime.now()
    raw, ok, check = load_items(path, today)
    start, end = parse_d(raw.get("week_start")), parse_d(raw.get("week_end"))
    if not start or not end:
        sys.exit("[오류] week_start / week_end 가 없어요")
    post_day = start   # 게시일 = 그 주 월요일 (일요일 밤 미리보기 → 월요일 게시)

    made = []   # (cat, files, cap)
    for cat, (label, when, tags) in CATS.items():
        if a.only and cat != a.only:
            continue
        global ART_KIND
        ART_KIND = ART_OF.get(cat, "popup")
        out = os.path.join(a.out, f"{post_day:%Y-%m-%d}-{cat}")
        items = [it for it in ok if category_of(it) == cat]
        if cat == "popup":
            pages, big = build_pages(items, max_big=0)
        elif cat == "ticket":
            pages, big = build_ticket(items)
        else:
            pages, big = build_simple(items, label)
        used = used_items(pages, big)
        extra = leftovers(items, pages, big)
        print(f"[{label}] {len(items)}건 → 카드 {len(used)}건 + 캡션만 {len(extra)}건")
        if len(used) < 2:
            for old in glob.glob(os.path.join(out, "*")):   # 지난 미리보기 흔적이 게시되지 않게
                if os.path.isfile(old):
                    os.remove(old)
            print(f"  → 2건 미만이라 이번 주는 건너뜀")
            continue
        files = render(pages, big, start, end, today, out, cover_title=label, tag=f"MON {when} · 서울·경기")
        cap = caption(pages, big, start, end, today, title=f"이번 주 {label}", extra=extra, tags=tags)
        open(os.path.join(out, "caption.txt"), "w", encoding="utf-8").write(cap)
        json.dump({"theme": cat, "date": f"{post_day:%Y-%m-%d}", "week_start": raw.get("week_start"),
                   "week_end": raw.get("week_end"), "source_file": path,
                   "items": [{**it, "SVCID": f"popup:{it.get('name')}:{it.get('date') or it.get('end')}"} for it in used + extra]},
                  open(os.path.join(out, "data.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"  [저장] {out} (카드 {len(files)}장, 캡션 {len(cap)}자)")
        made.append((cat, files, cap))

    if not made:
        print("[끝] 올릴 종류가 하나도 없어요")
        sys.exit(3)

    if not a.no_send:
        env = sd.load_env("~/.pajutalk.env")
        for cat, files, cap in made:
            label, when, _ = CATS[cat]
            sd.tg_send(env, files, cap, head=f"[오픈런 월 {when} · {label}]")
        note = ""
        if check:
            note = "\n\n⚠️ 확인 필요(카드 제외):\n" + "\n".join(f"- {c.get('name', '?')} {c.get('date') or c.get('end') or ''}" for c in check[:15])
        plan = "\n".join(f"· {CATS[c][1]} {CATS[c][0]} ({len(f)}장)" for c, f, _ in made)
        skipped = [CATS[c][0] for c in CATS if c not in [m[0] for m in made] and not a.only]
        msg = ("월요일 게시 순서\n" + plan + (f"\n· 건너뜀: {', '.join(skipped)}" if skipped else "")
               + "\n\n승인 한 번이면 4개 모두 + 금 주말 총정리까지 이 데이터로 나가요."
               + "\n(PC에서는: ssh note20 \"touch ~/openrun/APPROVE_popup\")" + note)
        buttons = None
        try:
            import tg_approve
            tag = str(raw.get("week_start"))
            tg_approve.mark_pending("openrun_popup", tag)
            buttons = sd.approve_buttons("openrun_popup", tag)
        except ImportError:
            print("[경고] ~/tg_approve.py 없음 → 버튼 없이 보냄")
        sd.tg_send(env, [], msg, buttons=buttons, head="[오픈런 월요일 미리보기 · 승인 필요]")


if __name__ == "__main__":
    main()
