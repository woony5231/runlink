#!/usr/bin/env python3
"""신청런(@sincheong.run.kr) — 서울 공공서비스예약에서 '곧 접수 시작' 프로그램을 모아 카드로 만든다.

사용:
  python ~/sincheong_daily.py              # 수집 → 카드 → 텔레그램 미리보기
  python ~/sincheong_daily.py --no-send    # 텔레그램 안 보냄 (카드만 만듦)
  python ~/sincheong_daily.py --days 10    # 내일부터 10일 안에 접수 시작 (기본 14)
    ※ 오늘 접수 시작하는 것과 이미 게시한 항목은 빼요
  python ~/sincheong_daily.py --sample     # API 없이 예시 데이터로 디자인 확인
  python ~/sincheong_daily.py --stats      # 주제별 건수만 보기 (카드 안 만듦)
  python ~/sincheong_daily.py --theme weekly # 주제 지정 (weekly/kids/adult/culture, 기본 auto)
    auto: 월요일=weekly(어른 강좌·문화), 수요일=kids(아이·가족 체험). 다른 요일은 게시 안 함

비밀값: ~/.publicapi.env (SEOUL_API_KEY), 텔레그램은 ~/.pajutalk.env (TG_TOKEN, TG_CHAT_ID)
결과: ~/sincheong/out/날짜-주제/ (01.png ~, caption.txt, data.json)
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys
import urllib.request

from PIL import Image, ImageDraw, ImageFont
try:   # 표지 v2 (없거나 오류면 예전 표지)
    import cover_v2
except Exception:
    cover_v2 = None
try:   # 코드로 그린 그림 (없으면 그림 없이 예전처럼)
    import card_art
except ImportError:
    card_art = None
ART_OF_THEME = {"weekly": "class", "adult": "class", "kids": "kids", "culture": "show"}

HOME = os.path.expanduser("~")
OUT_ROOT = os.path.join(HOME, "sincheong", "out")
SERVICES = [
    ("ListPublicReservationEducation", "교육"),
    ("ListPublicReservationCulture", "문화행사"),
]
MAX_ITEMS = 6           # 상세 카드 최대 개수 (표지 포함 캐러셀 최대 10장)
MAX_OPEN_DAYS = 45      # 접수 기간이 이보다 길면 '상시 접수'로 보고 제외
SKIP_STATUS = ("접수종료", "예약마감", "마감", "취소")
# 상시 예약·시설 이용은 '접수 오픈' 정보가 아니라서 제외
EXCLUDE_WORDS = ("키즈카페", "대관", "시설이용", "시설 이용", "사용신청", "사용 신청", "개인레슨", "주차")
KIDS_AGES = ("가족", "영유아", "어린이", "청소년")
WEEKDAY_THEME = {0: "weekly", 2: "kids"}  # 월=어른 강좌·문화(아이 체험 제외), 수=아이·가족 체험
MIN_LEAD_DAYS = 1       # 접수 시작이 최소 내일 이후인 것만 (미리 알려야 의미가 있음)
POSTED_IDS = os.path.join(HOME, "sincheong", "posted_ids.txt")  # 이미 게시한 항목 (sincheong_post.py가 기록)


def item_id(r):
    return (r.get("SVCID") or r.get("SVCNM") or "").strip()


def load_posted():
    try:
        with open(POSTED_IDS, encoding="utf-8") as fh:
            return {ln.strip() for ln in fh if ln.strip()}
    except FileNotFoundError:
        return set()
THEMES = {
    "weekly": {"label": "강좌·문화행사", "big": "2주 안에", "color": (0, 150, 128),
               "tags": "#신청런 #서울공공서비스예약 #서울체험 #아이랑갈만한곳 #서울강좌 #서울문화행사 #접수일정"},
    "kids": {"label": "아이·가족 체험", "big": "아이 체험", "color": (255, 107, 53),
             "tags": "#신청런 #아이랑갈만한곳 #서울체험 #방학체험 #어린이체험 #가족체험 #서울공공서비스예약"},
    "adult": {"label": "어른 강좌", "big": "어른 강좌", "color": (0, 150, 128),
              "tags": "#신청런 #서울강좌 #평생학습 #취미생활 #원데이클래스 #무료강좌 #서울공공서비스예약"},
    "culture": {"label": "문화행사", "big": "문화행사", "color": (108, 92, 231),
                "tags": "#신청런 #서울문화행사 #서울공연 #서울전시 #주말에뭐하지 #서울공공서비스예약"},
}

# ---------- 공통 ----------

def load_env(path):
    env = {}
    path = os.path.expanduser(path)
    if not os.path.exists(path):
        return env
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def parse_dt(s):
    s = (s or "").strip()[:19]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s[: len(fmt) + 2].strip(), fmt)
        except ValueError:
            continue
    try:
        return dt.datetime.strptime(s[:10], "%Y-%m-%d")
    except ValueError:
        return None


WD = "월화수목금토일"


def md(d):  # 12.16(수)
    return f"{d.month}.{d.day}({WD[d.weekday()]})"


def hm(d):  # 오전 10:00
    ap = "오전" if d.hour < 12 else "오후"
    h = d.hour if d.hour <= 12 else d.hour - 12
    return f"{ap} {h}:{d.minute:02d}"

# ---------- 수집 ----------

def fetch_service(key, name):
    rows, start, total = [], 1, None
    while True:
        end = start + 999
        url = f"http://openapi.seoul.go.kr:8088/{key}/json/{name}/{start}/{end}/"
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.load(r)
        body = data.get(name)
        if not body:  # 서비스명 오류 등
            msg = data.get("RESULT", {}).get("MESSAGE", "알 수 없는 응답")
            print(f"[경고] {name}: {msg}")
            return []
        total = body.get("list_total_count", 0)
        for r in body.get("row", []):
            r["_svc"] = name
            rows.append(r)
        if end >= total:
            break
        start = end + 1
    print(f"[수집] {name}: {len(rows)}건")
    return rows


def theme_of(r):
    if r.get("_svc") == "ListPublicReservationCulture":
        return "kids" if age_badge(r) in KIDS_AGES else "culture"
    return "kids" if age_badge(r) in KIDS_AGES else "adult"


def group_key(r):
    org, title = clean_name(r.get("SVCNM"))
    return org or re.sub(r"[^가-힣A-Za-z0-9]", "", title)[:8]


def pick(rows, now, days):
    """앞으로 접수가 열리는 것만 (지금 이후 시작), 상시 예약 제외."""
    until = now + dt.timedelta(days=days)
    first_day = (now + dt.timedelta(days=MIN_LEAD_DAYS)).date()
    posted = load_posted()
    picked, seen = [], set()
    for r in rows:
        b, e = parse_dt(r.get("RCPTBGNDT")), parse_dt(r.get("RCPTENDDT"))
        if not b or not e:
            continue
        if not (first_day <= b.date() <= until.date()):
            continue
        if item_id(r) in posted:
            continue
        text = " ".join(r.get(k) or "" for k in ("SVCNM", "MAXCLASSNM", "MINCLASSNM"))
        if any(w in text for w in EXCLUDE_WORDS):
            continue
        if (e - b).days > MAX_OPEN_DAYS:
            continue
        if any(s in (r.get("SVCSTATNM") or "") for s in SKIP_STATUS):
            continue
        name = (r.get("SVCNM") or "").strip()
        if name in seen:
            continue
        seen.add(name)
        r["_b"], r["_e"] = b, e
        picked.append(r)
    picked.sort(key=lambda r: (r["_b"], r.get("AREANM", "")))
    return picked


def diverse(items, n):
    """같은 기관·같은 시리즈는 1개만."""
    out, groups = [], set()
    for r in items:
        g = group_key(r)
        if g in groups:
            continue
        groups.add(g)
        out.append(r)
        if len(out) == n:
            break
    return out


def age_badge(r):
    t = " ".join([r.get("USETGTINFO") or "", r.get("SVCNM") or ""])
    rules = [
        (("가족",), "가족"),
        (("영유아", "유아", "개월", "미취학"), "영유아"),
        (("초등", "어린이", "아동", "키즈"), "어린이"),
        (("청소년", "중학", "고등"), "청소년"),
        (("어르신", "노인", "시니어", "60세", "65세"), "시니어"),
        (("성인", "19세 이상", "만19세"), "성인"),
    ]
    for keys, label in rules:
        if any(k in t for k in keys):
            return label
    return "누구나" if "제한없음" in t.replace(" ", "") else "대상 확인"


def how_badge(r):
    t = (r.get("DTLCONT") or "") + (r.get("SVCNM") or "")
    if "추첨" in t:
        return "추첨"
    if "선착순" in t:
        return "선착순"
    return None


def clean_name(s):
    s = re.sub(r"\s+", " ", s or "").strip()
    m = re.match(r"^\[(.+?)\]\s*(.*)$", s)  # [기관] 제목
    return (m.group(1), m.group(2)) if m else ("", s)

# ---------- 카드 ----------

W, H = 1080, 1350
CREAM = (255, 248, 236)
INK = (31, 42, 68)
TEAL = (0, 150, 128)
TEAL_L = (214, 240, 234)
ORANGE = (255, 107, 53)
GRAY = (120, 128, 145)
WHITE = (255, 255, 255)


def find_fonts():
    """(굵게, 보통) 글꼴 경로와 ttc 번호를 찾는다. 환경변수 SC_FONT_BOLD / SC_FONT_REG 로 직접 지정 가능."""
    b, r = os.environ.get("SC_FONT_BOLD"), os.environ.get("SC_FONT_REG")
    if b and r:
        return (b, 0), (r, 0)
    cands = [
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 1),
    ]
    for pat in ("~/fonts", "~/.fonts", "~/pajutalk", "~/pajutalk/fonts", "~"):
        d = os.path.expanduser(pat)
        skip = ("BlackHanSans", "Jua")   # 표지 제목 전용 글꼴은 본문 글꼴로 쓰지 않음
        bold = sorted(p for p in glob.glob(os.path.join(d, "*[Bb]old*.[ot]t[fc]")) + glob.glob(os.path.join(d, "*[Bb]lack*.[ot]t[fc]"))
                      if not any(k in os.path.basename(p) for k in skip))
        reg = sorted(p for p in glob.glob(os.path.join(d, "*[Rr]egular*.[ot]t[fc]")) + glob.glob(os.path.join(d, "*[Mm]edium*.[ot]t[fc]"))
                     if not any(k in os.path.basename(p) for k in skip))
        if bold and reg:
            idx = 1 if bold[0].endswith(".ttc") else 0
            cands.append((bold[0], reg[0], idx))
    cands.append(("/system/fonts/NotoSansCJK-Regular.ttc", "/system/fonts/NotoSansCJK-Regular.ttc", 1))
    for bp, rp, idx in cands:
        if os.path.exists(bp) and os.path.exists(rp):
            return (bp, idx), (rp, idx)
    sys.exit("[오류] 한글 글꼴을 못 찾았어요. SC_FONT_BOLD, SC_FONT_REG 환경변수로 글꼴 경로를 지정하세요.")


FONT_B, FONT_R = None, None


def f(size, bold=True):
    p, idx = FONT_B if bold else FONT_R
    try:
        return ImageFont.truetype(p, size, index=idx)
    except OSError:
        return ImageFont.truetype(p, size)


def wrap(d, text, font, width, max_lines):
    lines, cur = [], ""
    for ch in text:
        if d.textlength(cur + ch, font=font) <= width:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
            if len(lines) == max_lines:
                break
    if len(lines) < max_lines and cur:
        lines.append(cur)
    if len(lines) == max_lines and "".join(lines) != text:
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def pill(d, x, y, text, bg, fg, size=28, pad=24):
    tw = d.textlength(text, font=f(size))
    d.rounded_rectangle([x, y, x + tw + pad * 2, y + size + 28], radius=(size + 28) // 2, fill=bg)
    d.text((x + pad, y + 12), text, font=f(size), fill=fg)
    return x + tw + pad * 2


def footer(d, today):
    d.line([(70, 1225), (W - 70, 1225)], fill=(230, 222, 205), width=2)
    d.text((70, 1250), "@sincheong.run.kr", font=f(30, False), fill=TEAL)
    d.text((W - 70, 1246), "출처: 서울시 공공서비스예약", font=f(24, False), fill=GRAY, anchor="ra")
    d.text((W - 70, 1282), f"정보 확인 {today.month}.{today.day} · 신청 전 공식 공고 확인", font=f(22, False), fill=GRAY, anchor="ra")


def card_cover(items, today, days, path, th):
    if cover_v2 and cover_v2.ON:
        try:
            photo, label = None, ""
            for r in items:
                photo = cover_v2.image_path(r.get("IMGURL"))
                if photo:
                    org, title = clean_name(r.get("SVCNM", ""))
                    org = org or (r.get("PLACENM") or "").strip()
                    label = f"{org} · {title}" if org else title
                    break
            first = min((r["_b"] for r in items), default=None)
            pill_txt = f"가장 빠른 접수 {md(first)} {hm(first)}" if first else f"{md(today)} 기준"
            img = cover_v2.sincheong(
                f, f"{days}일 안에 열리는 {th['label']} {len(items)}곳", th["big"], "접수 오픈", pill_txt,
                lambda d: footer(d, today), photo=photo, label=label,
                credit="사진: 서울시 공공서비스예약" if photo else "",
                art=(lambda ph, box: card_art.thumb(ph, ART_OF_THEME.get(next((k for k, v in THEMES.items() if v is th), ""), "class"),
                                                    box, r=0, **card_art.SINCHEONG)) if card_art else None)
            img.save(path)
            return
        except Exception as ex:
            import traceback; traceback.print_exc()
            print(f"[표지 v2 실패 → 예전 표지] {ex}")
    img = Image.new("RGB", (W, H), CREAM)
    d = ImageDraw.Draw(img)
    pill(d, 70, 80, f"서울 공공 · {th['label']}", th["color"], WHITE, size=30)
    d.text((70, 170), th["big"], font=f(92), fill=INK)
    d.text((70, 285), "접수 오픈", font=f(118), fill=INK)
    d.text((72, 445), f"{days}일 안에 열리는 {len(items)}곳 · {md(today)} 기준", font=f(40, False), fill=GRAY)

    # 달력: 이번 주 일요일부터 2주
    start = today - dt.timedelta(days=(today.weekday() + 1) % 7)
    marks = {}
    for r in items:
        marks.setdefault(r["_b"].date(), r["_b"])
    cx0, cy0, cx1, cy1 = 120, 560, 960, 1100
    d.rounded_rectangle([cx0 + 14, cy0 + 14, cx1 + 14, cy1 + 14], radius=36, fill=(235, 225, 205))
    d.rounded_rectangle([cx0, cy0, cx1, cy1], radius=36, fill=WHITE)
    d.rounded_rectangle([cx0, cy0, cx1, cy0 + 120], radius=36, fill=TEAL)
    d.rectangle([cx0, cy0 + 80, cx1, cy0 + 120], fill=TEAL)
    for rx in (cx0 + 170, cx1 - 170):
        d.rounded_rectangle([rx - 14, cy0 - 30, rx + 14, cy0 + 40], radius=14, fill=INK)
    d.text(((cx0 + cx1) / 2, cy0 + 62), f"{start.year} · {start.month}", font=f(50), fill=WHITE, anchor="mm")
    gx = [cx0 + 70 + i * ((cx1 - cx0 - 140) / 6) for i in range(7)]
    for i, dd in enumerate("일월화수목금토"):
        d.text((gx[i], cy0 + 165), dd, font=f(30, False), fill=ORANGE if i == 0 else GRAY, anchor="mm")
    for wk in range(2):
        yy = cy0 + 260 + wk * 150
        for i in range(7):
            day = (start + dt.timedelta(days=wk * 7 + i)).date()
            if day in marks:
                d.ellipse([gx[i] - 52, yy - 52, gx[i] + 52, yy + 52], fill=ORANGE)
                d.text((gx[i], yy - 6), str(day.day), font=f(44), fill=WHITE, anchor="mm")
                if marks[day].hour or marks[day].minute:
                    d.text((gx[i], yy + 70), f"{marks[day].hour}시", font=f(26, False), fill=ORANGE, anchor="mm")
            else:
                past = day < today.date()
                col = (200, 204, 214) if past else (ORANGE if i == 0 else INK)
                d.text((gx[i], yy), str(day.day), font=f(44, False), fill=col, anchor="mm")
    d.text((W - 70, 1170), "옆으로 넘겨서 확인 →", font=f(34), fill=TEAL, anchor="ra")
    footer(d, today)
    img.save(path)


def row(d, y, label, value, accent=INK, width=620):
    d.text((110, y + 4), label, font=f(30, False), fill=GRAY)
    lines = wrap(d, value, f(36), width, 2)
    for i, ln in enumerate(lines):
        d.text((300, y + i * 46), ln, font=f(36), fill=accent)
    return y + 46 * len(lines) + 34


def card_detail(r, idx, total, today, path):
    img = Image.new("RGB", (W, H), CREAM)
    d = ImageDraw.Draw(img)
    org, title = clean_name(r.get("SVCNM"))

    d.text((70, 82), f"{idx:02d} / {total:02d}", font=f(32), fill=TEAL)
    x = 250
    for b in ["문화행사" if theme_of(r) == "culture" else None, age_badge(r), how_badge(r), r.get("PAYATNM")]:
        if b and x < W - 260:
            x = pill(d, x, 74, b, TEAL_L, TEAL) + 12

    y = 160
    tw_ = W - 140
    if card_art:
        card_art.thumb(img, ART_OF_THEME.get(theme_of(r), "class"), (W - 70 - 200, 150, W - 70, 350), **card_art.SINCHEONG,
                       name=f"{r.get('SVCNM', '')} {r.get('PLACENM', '')}", font=f(22, False), account="sincheong",
                       url=r.get("IMGURL"), credit="사진: 서울시 공공예약")
        d = ImageDraw.Draw(img)
        tw_ = W - 140 - 220
    if org:
        d.text((72, y), wrap(d, org, f(36, False), tw_, 1)[0], font=f(36, False), fill=GRAY)
        y += 56
    for ln in wrap(d, title, f(62), tw_, 3):
        d.text((70, y), ln, font=f(62), fill=INK)
        y += 78
    y = max(y + 20, 400)

    # 접수 시작 박스 (이미 시작했으면 '지금 접수 중 + 마감')
    b, e = r["_b"], r["_e"]
    started = b <= today
    dday = (b.date() - today.date()).days
    if started:
        head, when, dlabel, box = "지금 접수 중 · 마감", f"{md(e)} {hm(e)}", "접수중", TEAL
    else:
        head, when, dlabel, box = "접수 시작", f"{md(b)} {hm(b)}", ("오늘" if dday == 0 else f"D-{dday}"), ORANGE
    d.rounded_rectangle([70, y, W - 70, y + 180], radius=28, fill=box)
    d.text((120, y + 26), head, font=f(32, False), fill=WHITE)
    d.text((120, y + 72), when, font=f(60), fill=WHITE)
    d.rounded_rectangle([W - 270, y + 45, W - 110, y + 135], radius=45, fill=WHITE)
    d.text((W - 190, y + 90), dlabel, font=f(42), fill=box, anchor="mm")
    y += 215

    # 정보 표
    box_top = y
    d.rounded_rectangle([70, box_top, W - 70, 1195], radius=28, fill=WHITE)
    y = box_top + 36
    if started:
        y = row(d, y, "접수 시작", f"{md(b)} {hm(b)}")
    else:
        y = row(d, y, "접수 마감", f"{md(e)} {hm(e)}")
    o1, o2 = parse_dt(r.get("SVCOPNBGNDT")), parse_dt(r.get("SVCOPNENDDT"))
    if o1 and o2:
        y = row(d, y, "진행", f"{md(o1)} – {md(o2)}" if o1.date() != o2.date() else md(o1))
    place = " · ".join(x for x in [r.get("AREANM"), r.get("PLACENM")] if x)
    if place:
        y = row(d, y, "장소", place)
    tgt = (r.get("USETGTINFO") or "").strip()
    if tgt and y < 1060:
        y = row(d, y, "대상", tgt, TEAL)
    if y < 1110:
        row(d, y, "검색어", title[:18], INK)
    footer(d, today)
    img.save(path)


def caption(items, today, days, th):
    lines = [f"📅 {days}일 안에 접수 여는 서울 공공 {th['label']} {len(items)}곳", f"({md(today)} 기준)", ""]
    for i, r in enumerate(items, 1):
        org, title = clean_name(r.get("SVCNM"))
        b, e = r["_b"], r["_e"]
        lines.append(f"{i}. {title}")
        when = f"접수 중 ~{md(e)}" if b <= today else f"접수 {md(b)} {hm(b)}"
        lines.append(f"   ⏰ {when} · 📍 {r.get('AREANM', '')}")
    lines += [
        "",
        "🔎 신청: 서울시 공공서비스예약(yeyak.seoul.go.kr)에서 카드의 '검색어'로 검색",
        "🔗 강좌별 공식 신청 바로가기는 프로필 링크에",
        "📌 출처: 서울시 공공서비스예약 (서울 열린데이터광장)",
        "※ 일정은 바뀔 수 있어요. 신청 전 공식 공고를 꼭 확인하세요.",
        "",
        th["tags"],
    ]
    return "\n".join(lines)

# ---------- 텔레그램 ----------

def approve_buttons(key, tag):
    """텔레그램 승인 버튼. 누르면 paju_food.py inbox(tg_approve.py)가 처리"""
    return {"inline_keyboard": [[{"text": "✅ 게시 승인", "callback_data": f"ok:{key}:{tag}"},
                                 {"text": "⏸ 이번 주 쉬기", "callback_data": f"no:{key}:{tag}"}]]}


def tg_send(env, files, text, buttons=None, head="[신청런 미리보기]"):
    import requests  # pip install requests
    tok, chat = env.get("TG_TOKEN"), env.get("TG_CHAT_ID")
    if not tok or not chat:
        print("[건너뜀] TG_TOKEN/TG_CHAT_ID 없음")
        return
    base = f"https://api.telegram.org/bot{tok}"
    for i in range(0, len(files), 10):
        chunk = files[i : i + 10]
        media = [{"type": "photo", "media": f"attach://p{j}"} for j in range(len(chunk))]
        up = {f"p{j}": open(p, "rb") for j, p in enumerate(chunk)}
        r = requests.post(f"{base}/sendMediaGroup", data={"chat_id": chat, "media": json.dumps(media)}, files=up, timeout=60)
        for fh in up.values():
            fh.close()
        print("[텔레그램] 사진", "성공" if r.ok else f"실패 {r.status_code}")
    data = {"chat_id": chat, "text": (head + "\n\n" + text)[:4000]}
    if buttons:
        data["reply_markup"] = json.dumps(buttons)
    r = requests.post(f"{base}/sendMessage", data=data, timeout=30)
    print("[텔레그램] 캡션", "성공" if r.ok else f"실패 {r.status_code}")

# ---------- 예시 데이터 ----------

SAMPLE = [
    {"SVCNM": "[한양도성박물관] 2027년 겨울방학-옛 지도 속 한양 탐험", "AREANM": "종로구", "PLACENM": "한양도성박물관", "USETGTINFO": "초등학생 3~6학년", "PAYATNM": "무료", "DTLCONT": "선착순 접수", "RCPTBGNDT": "2026-12-07 10:00:00.0", "RCPTENDDT": "2026-12-20 18:00:00.0", "SVCOPNBGNDT": "2027-01-06 00:00:00.0", "SVCOPNENDDT": "2027-01-29 00:00:00.0"},
    {"SVCNM": "[2027 겨울방학 교육 프로그램] 겨울방학 특강", "AREANM": "노원구", "PLACENM": "노원구 평생학습관", "USETGTINFO": "초등학생", "PAYATNM": "유료", "DTLCONT": "추첨", "RCPTBGNDT": "2026-12-10 10:00:00.0", "RCPTENDDT": "2026-12-17 18:00:00.0", "SVCOPNBGNDT": "2027-01-05 00:00:00.0", "SVCOPNENDDT": "2027-01-23 00:00:00.0"},
    {"SVCNM": "12/19(토)~20(일) 서울어린이대공원 크리스마스 가족 체험", "AREANM": "광진구", "PLACENM": "서울어린이대공원", "USETGTINFO": "가족(유아 동반 가능)", "PAYATNM": "무료", "DTLCONT": "", "RCPTBGNDT": "2026-12-11 10:00:00.0", "RCPTENDDT": "2026-12-18 18:00:00.0", "SVCOPNBGNDT": "2026-12-19 00:00:00.0", "SVCOPNENDDT": "2026-12-20 00:00:00.0"},
]

# ---------- 실행 ----------

def main():
    global FONT_B, FONT_R
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--out", default=OUT_ROOT)
    ap.add_argument("--theme", default="auto", choices=["auto", *THEMES])
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()

    FONT_B, FONT_R = find_fonts()
    print("[글꼴]", FONT_B[0], "| 표지 v2:", "켜짐" if (cover_v2 and cover_v2.ON) else "꺼짐(cover_v2.py 없음 또는 COVER_V2=0)")
    today = dt.datetime.now()

    if a.sample:
        today = dt.datetime(2026, 12, 7, 12, 30)
        rows = SAMPLE
    else:
        env = load_env("~/.publicapi.env")
        key = env.get("SEOUL_API_KEY")
        if not key:
            sys.exit("[오류] ~/.publicapi.env 에 SEOUL_API_KEY 가 없어요")
        rows = []
        for name, _ in SERVICES:
            try:
                rows += fetch_service(key, name)
            except Exception as ex:  # 한 서비스가 실패해도 계속
                print(f"[경고] {name} 실패: {ex}")

    now = today - dt.timedelta(days=1) if a.sample else today
    allp = pick(rows, now, a.days)
    print(f"[선택] {a.days}일 안 접수 시작 (상시 예약 제외): {len(allp)}건")

    if a.stats:
        for t, th in [(k, v) for k, v in THEMES.items() if k != "weekly"]:
            lst = [r for r in allp if theme_of(r) == t]
            dv = diverse(lst, 99)
            print(f"\n== {t} {th['label']}: {len(lst)}건 (기관 중복 빼면 {len(dv)}건)")
            for r in dv[:10]:
                print(f"  {r['_b']:%m-%d %H:%M} {r.get('AREANM','')} {(r.get('SVCNM') or '')[:34]}")
        return

    theme = a.theme
    if theme == "auto":
        theme = WEEKDAY_THEME.get(today.weekday())
        if not theme:
            print("[끝] 오늘은 게시 요일이 아니에요 (월·수). 직접 하려면 --theme weekly 또는 --theme kids")
            return
    th = THEMES[theme]
    pool = [r for r in allp if theme_of(r) != "kids"] if theme == "weekly" else [r for r in allp if theme_of(r) == theme]   # 아이 체험은 수요일
    items = diverse(pool, MAX_ITEMS)
    print(f"[주제] {theme} {th['label']}: {len(items)}건")
    if len(items) < 2:
        print("[끝] 올릴 항목이 2개 미만이에요")
        sys.exit(3)

    out = os.path.join(a.out, f"{today:%Y-%m-%d}-{theme}")
    os.makedirs(out, exist_ok=True)
    files = [os.path.join(out, "01.png")]
    card_cover(items, today, a.days, files[0], th)
    for i, r in enumerate(items, 1):
        p = os.path.join(out, f"{i + 1:02d}.png")
        card_detail(r, i, len(items), today, p)
        files.append(p)
    cap = caption(items, today, a.days, th)
    with open(os.path.join(out, "caption.txt"), "w", encoding="utf-8") as fh:
        fh.write(cap)
    with open(os.path.join(out, "data.json"), "w", encoding="utf-8") as fh:
        json.dump({"theme": theme, "label": th["label"], "date": f"{today:%Y-%m-%d}",
                   "items": [{k: v for k, v in r.items() if not k.startswith("_")} for r in items]},
                  fh, ensure_ascii=False, indent=1)
    print(f"[저장] {out} (카드 {len(files)}장)")

    if not a.no_send:
        tg_send(load_env("~/.pajutalk.env"), files, f"[{th['label']}]\n" + cap)


if __name__ == "__main__":
    main()
