#!/data/data/com.termux/files/usr/bin/python
# 파주톡 매일 자동 캐러셀 (요일별 주제, A 비비드 스타일: 표지 1장 + 항목별 1장씩)
#   월: 이번 주 행사 / 화: 생활 정보 / 수: 아이와 갈 곳 / 목: 주말 나들이 / 금: 주말 행사 / 토: 맛집(paju_food.py) / 일: 쉼
# 1) FreeLLMAPI 검색  2) Gemini로 정리  3) 코드로 검증(제외목록·날짜·출처·최근 소개)
# 4) 카드 이미지 생성  5) 텔레그램으로 앨범 + 캡션 + 출처 전송
# 실행: python ~/paju_daily.py             (오늘 요일 주제, 텔레그램 전송까지)
#       python ~/paju_daily.py --no-send   (카드만 만들고 전송 안 함)
#       python ~/paju_daily.py --day 수    (다른 요일 주제로 시험: 월 화 수 목 금 토)
#       python ~/paju_daily.py --no-photo  (사진 없이 예전처럼)
# 사진: 한국관광공사 TourAPI 사진 중 '공공누리 제1유형'만 사용 (~/paju_photo_fetch.py)
#       장소(수·목)는 장소 이름, 행사(월·금)는 행사 장소 이름으로 찾음. 생활정보(화)는 사진 없음
#       못 찾으면 예전 디자인 그대로. AI 이미지·AI 표시 옵션 사용 안 함
import os, sys, json, re, datetime, subprocess, urllib.request, urllib.parse

HOME = os.path.expanduser("~")
FONT = f"{HOME}/pajutalk/fonts/NotoSansKR.ttf"
API = "http://localhost:3001/v1"
MODELS = ["gemini-3.5-flash-lite", "auto"]   # 앞 모델이 막히면 다음 모델로
MAX_ITEMS = 5
SEND = "--no-send" not in sys.argv
HIST_FILE = f"{HOME}/pajutalk/history.json"  # 장소 소개 기록 (같은 곳 반복 방지)
REPEAT_DAYS = 28

today = datetime.date.today()
WEEK = "월화수목금토일"
WEEK_EN = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
wd = today.weekday()
if "--day" in sys.argv:
    i = sys.argv.index("--day")
    wd = WEEK.index(sys.argv[i + 1][0])
M = today.month
season = {12: "겨울", 1: "겨울", 2: "겨울", 3: "봄", 4: "봄", 5: "봄",
          6: "여름", 7: "여름", 8: "여름"}.get(M, "가을")

# ---------- 요일별 주제표 ----------
TOPICS = {
    0: dict(key="event", kind="event", title=("이번 주", "파주 뭐하지?"), sub="주민 추천 행사",
            queries=[f"파주 행사 {M}월", f"파주 축제 {M}월", "파주 이번주 공연 전시 무료"],
            color=((255, 94, 98), (255, 175, 64)),
            head="이번 주 파주 행사, 뭐하지? 🤔 파주 가볼만한 곳 모음",
            tags="#파주행사 #파주가볼만한곳 #파주주말 #운정 #파주톡"),
    1: dict(key="notice", kind="notice", title=("놓치면 손해", "파주 생활 꿀정보"), sub="신청·지원·모집",
            queries=[f"파주시 지원금 신청 {M}월", "파주시 모집 공고 접수", "파주시 무료 강좌 교육 모집"],
            color=((58, 123, 213), (0, 210, 255)),
            head="파주 생활 꿀정보 💡 지원금·모집 마감 전에 확인하세요",
            tags="#파주시 #파주생활 #파주지원금 #운정 #파주톡"),
    2: dict(key="kids", kind="place", title=("이번 주엔", "아이랑 어디 가지?"), sub="아이와 가볼 만한 곳",
            queries=["파주 아이와 가볼만한곳 실내", "파주 어린이 체험 놀이", f"파주 아이랑 {season} 나들이"],
            color=((17, 153, 142), (56, 239, 125)),
            head="파주 아이와 가볼만한 곳 👧🧒 주말 계획 여기서 끝!",
            tags="#파주아이와가볼만한곳 #파주가족나들이 #운정맘 #파주키즈 #파주톡"),
    3: dict(key="outing", kind="place", title=("이번 주말", "파주 나들이"), sub="산책·명소·코스",
            queries=[f"파주 가볼만한곳 {season}", "파주 산책 명소", "파주 나들이 코스 헤이리 출판도시"],
            color=((131, 96, 195), (46, 191, 145)),
            head=f"이번 주말 파주 나들이 🚶 {season}에 가기 좋은 곳",
            tags="#파주가볼만한곳 #파주나들이 #파주데이트 #헤이리 #파주톡"),
    4: dict(key="weekend", kind="event", title=("주말에", "파주 뭐하지?"), sub="이번 주말 행사",
            queries=[f"파주 주말 행사 {M}월", "파주 이번주말 축제 체험", "파주 주말 공연 가족"],
            color=((247, 121, 125), (251, 215, 134)),
            head="이번 주말 파주 행사 🎉 저장해두고 주말에 꺼내 보세요",
            tags="#파주주말 #파주행사 #파주축제 #운정 #파주톡"),
}
if wd == 5:                                   # 토요일: 맛집 (paju_food.py 가 담당)
    os.execvp("python", ["python", f"{HOME}/paju_food.py", "card"] + sys.argv[1:])
if wd not in TOPICS:
    sys.exit(f"{WEEK[wd]}요일은 쉬는 날이라 게시하지 않습니다.")
T = TOPICS[wd]
print(f"오늘 주제: {WEEK[wd]}요일 - {T['sub']}")

OUT_DIR = f"{HOME}/pajutalk/out/{today.isoformat()}"
os.makedirs(OUT_DIR, exist_ok=True)
for f in os.listdir(OUT_DIR):                # 같은 날 다시 돌리면 이전 카드 지움
    if f.endswith(".png"):
        os.remove(os.path.join(OUT_DIR, f))

# ---------- 설정 읽기 ----------
env = {}
for l in open(f"{HOME}/.pajutalk.env"):
    if "=" in l:
        k, v = l.strip().split("=", 1)
        env[k] = v


def post(path, body, timeout=120):
    req = urllib.request.Request(
        API + path, data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {env['FREELLM_KEY']}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


# ---------- 1. 검색 ----------
def search(q):
    try:
        data = post("/search", {"query": q})
    except Exception as e:
        print("검색 실패:", q, e)
        return []
    items = data.get("results")
    if not isinstance(items, list):
        items = next((v for v in data.values() if isinstance(v, list)), [])
    return [i for i in items if isinstance(i, dict) and i.get("url")]


results, seen = [], set()
for q in T["queries"]:
    for it in search(q):
        if it["url"] not in seen:
            seen.add(it["url"])
            results.append(it)
print(f"검색 결과 {len(results)}건")
if not results:
    sys.exit("검색 결과가 없어 종료합니다.")

# ---------- 2. AI로 정리 ----------
docs = "\n\n".join(
    f"[{n}] URL: {r['url']}\n제목: {r.get('title','')}\n내용: {str(r.get('content',''))[:1500]}"
    for n, r in enumerate(results[:12], 1))

COMMON = """규칙:
- 검색 결과에 적힌 내용만 쓰세요. 없는 정보를 지어내지 마세요.
- url은 그 내용이 적혀 있던 검색 결과의 URL을 그대로 쓰세요.
- 날짜는 YYYY-MM-DD 형식. 모르는 값은 빈 문자열로.
- short_place는 장소·지역을 12자 이내로 줄인 이름.
- summary는 30자 이내 한 줄, desc는 주민에게 소개하듯 2~3문장(120자 이내).
- 다른 설명 없이 JSON만 출력."""

if T["kind"] == "event":
    extra = ""
    if T["key"] == "weekend":
        sat = today + datetime.timedelta(days=(5 - today.weekday()) % 7)
        extra = f"\n- 이번 주말({sat.isoformat()}~{(sat + datetime.timedelta(days=1)).isoformat()})에 열리는 행사를 우선하세요."
    ask = f"""경기도 파주시에서 열리는 행사 중 '끝나는 날이 오늘 이후'인 것만 골라 최대 {MAX_ITEMS + 2}개.{extra}
- 하루짜리 행사면 start와 end를 같게. time은 시작 시각(예: 19:30).
- category는 공연/전시/축제/체험/교육/기타 중 하나.
형식: {{"items":[{{"name":"","start":"","end":"","time":"","category":"","place":"","short_place":"","fee":"","summary":"","desc":"","url":""}}]}}"""
elif T["kind"] == "notice":
    ask = f"""파주시민이 신청할 수 있는 지원금·모집·교육·공고 중 '신청 마감일이 오늘 이후'인 것만 골라 최대 {MAX_ITEMS + 2}개.
- end는 신청 마감일, start는 접수 시작일(모르면 빈 문자열).
- target은 신청 대상(20자 이내), how는 신청 방법(20자 이내).
- category는 지원금/모집/교육/안내 중 하나.
형식: {{"items":[{{"name":"","start":"","end":"","category":"","target":"","how":"","short_place":"","summary":"","desc":"","url":""}}]}}"""
else:
    ask = f"""경기도 파주시 안에 있는 {T['sub']} 장소를 최대 {MAX_ITEMS + 3}개.
- 폐업·종료된 곳, 파주가 아닌 곳은 빼세요.
- place는 주소나 동네, hours는 운영시간(20자 이내), fee는 요금(20자 이내).
- category는 실내/야외/체험/공원/카페/문화 중 하나.
형식: {{"items":[{{"name":"","category":"","place":"","short_place":"","hours":"","fee":"","summary":"","desc":"","url":""}}]}}"""

prompt = f"오늘은 {today.isoformat()} 입니다.\n아래 검색 결과에서 {ask}\n\n{COMMON}\n\n검색 결과:\n{docs}"

def parse_items(text):
    """AI 답에서 JSON 꺼내기. 키에 따옴표가 빠진 답(name:"..")도 고쳐서 읽음."""
    raw = re.search(r"\{.*\}", text, re.S).group(0)
    try:
        data = json.loads(raw)
    except ValueError:
        fixed = re.sub(r'([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:', r'\1"\2":', raw)
        data = json.loads(fixed)
    return data.get("items") or data.get("events") or []


answer, items = None, None
for m in MODELS:
    try:
        r = post("/chat/completions", {"model": m, "messages": [{"role": "user", "content": prompt}]})
        answer = r["choices"][0]["message"]["content"]
        print("사용 모델:", m)
    except Exception as e:
        print("모델 실패:", m, e)
        continue
    try:
        items = parse_items(answer)
        break
    except Exception:
        print("AI 응답 해석 실패 -> 다음 모델로:", m)
if not answer:
    sys.exit("AI 응답이 없어 종료합니다.")
if items is None:
    print("AI 응답:\n", answer)
    sys.exit("AI 응답을 해석하지 못했습니다.")

# ---------- 3. 코드로 검증 ----------
EX_FILE = f"{HOME}/pajutalk/exclude.txt"
if not os.path.exists(EX_FILE):
    open(EX_FILE, "w").write("불꽃축제\n")
excludes = [l.strip() for l in open(EX_FILE) if l.strip() and not l.startswith("#")]

try:
    history = json.load(open(HIST_FILE))
except Exception:
    history = {}
recent = {n for n, d in history.items()
          if (today - datetime.date.fromisoformat(d)).days < REPEAT_DAYS}


def to_date(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def official(url):
    host = urllib.parse.urlparse(url).netloc.lower()
    return host.endswith(".go.kr") or host.endswith("gov.kr") or "paju" in host


valid, names = [], set()
for e in items:
    name = str(e.get("name", "")).strip()
    if not name or name in names:
        continue
    if any(x in name for x in excludes):
        print("제외(목록):", name); continue
    if e.get("url") not in seen:
        print("제외(출처):", name); continue
    if T["kind"] in ("event", "notice"):
        s, en = to_date(e.get("start")), to_date(e.get("end"))
        en = en or s
        if not en or en < today:
            print("제외(날짜):", name); continue
        e["_s"], e["_e"] = s or (today if T["kind"] == "notice" else en), en
    if T["kind"] == "notice" and not official(e["url"]):
        print("제외(공식 출처 아님):", name); continue
    if T["kind"] == "place" and name in recent:
        print("제외(최근 소개):", name); continue
    names.add(name)
    e["name"] = name
    e["_src"] = urllib.parse.urlparse(e["url"]).netloc
    valid.append(e)

if T["kind"] == "event":
    valid.sort(key=lambda e: e["_s"])
    if T["key"] == "weekend":
        sat = today + datetime.timedelta(days=(5 - today.weekday()) % 7)
        sun = sat + datetime.timedelta(days=1)
        wk = [e for e in valid if e["_s"] <= sun and e["_e"] >= sat]
        valid = wk or valid
elif T["kind"] == "notice":
    valid.sort(key=lambda e: e["_e"])
pool = valid                      # 사진 있는 곳을 먼저 고르려고 후보 전체를 남겨 둠
valid = valid[:MAX_ITEMS]
print(f"검증 통과 {len(pool)}건")


def fmt(d):
    return f"{d.month}.{d.day}({WEEK[d.weekday()]})"


def when(e):
    if T["kind"] == "place":
        return e.get("hours") or e.get("short_place") or ""
    s, en = e["_s"], e["_e"]
    if T["kind"] == "notice":
        return f"~{fmt(en)} 마감"
    if s < today:
        t = f"~{fmt(en)}까지"
    else:
        t = fmt(s) if s == en else f"{fmt(s)}~{fmt(en)}"
    return t + (f" {e['time']}" if e.get("time") and s == en else "")


def big_line(e):
    """항목 페이지의 큰 글씨와 그 아래 작은 줄"""
    if T["kind"] == "notice":
        left = (e["_e"] - today).days
        return ("D-DAY" if left == 0 else f"D-{left}"), f"{e['_e'].month}.{e['_e'].day} {WEEK_EN[e['_e'].weekday()]} 마감"
    if T["kind"] == "place":
        return (e.get("short_place") or "파주"), (e.get("hours") or e.get("category") or "")
    s, en = e["_s"], e["_e"]
    if s == en:
        return f"{s.month}.{s.day}", f"{WEEK_EN[s.weekday()]}" + (f"  {e['time']}" if e.get("time") else "")
    if s < today:
        return f"~{en.month}.{en.day}", f"{WEEK_EN[en.weekday()]}까지 · 지금 진행 중"
    return f"{s.month}.{s.day}", f"~ {en.month}.{en.day} {WEEK_EN[en.weekday()]}까지"


def short_when(e):
    if T["kind"] == "place":
        return e.get("short_place") or e.get("category") or ""
    s, en = e["_s"], e["_e"]
    if T["kind"] == "notice":
        return f"~{en.month}.{en.day} 마감"
    if s == en:
        return f"{s.month}.{s.day} {WEEK[s.weekday()]}"
    if s < today:
        return f"~{en.month}.{en.day}"
    return f"{s.month}.{s.day}~{en.month}.{en.day}"

# ---------- 3-1. 사진 찾기 (관광공사 공공누리 제1유형만) ----------
from PIL import Image, ImageDraw, ImageFont

PHOTO_CREDIT = "사진: 한국관광공사 (공공누리 제1유형)"
USE_PHOTO = "--no-photo" not in sys.argv and T["kind"] in ("place", "event")
if USE_PHOTO:
    try:
        sys.path.insert(0, HOME)
        import paju_photo_fetch as ppf
        _tkey = ppf.load_key()
    except (Exception, SystemExit) as ex:
        print("사진 기능 끔:", ex)
        USE_PHOTO = False

def clean_name(n):
    """'파주 나비나라 박물관' -> '나비나라 박물관' (관광공사 검색이 잘 되게)"""
    n = re.sub(r"^(경기도\s*)?파주(시)?\s*", "", str(n).strip())
    return n or str(n).strip()


# 장소(수·목)는 후보 전체에서 사진을 찾고, 사진 있는 곳을 앞으로 (날짜 순서가 중요한 행사는 그대로)
targets = pool[:MAX_ITEMS + 3] if T["kind"] == "place" else valid
for e in targets:
    e["_photo"] = None
    if not USE_PHOTO:
        continue
    if T["kind"] == "place":
        names_to_try = list(dict.fromkeys([clean_name(e["name"]), e["name"]]))
    else:  # 행사: 행사 장소 이름으로 (포스터는 저작권 때문에 안 씀)
        names_to_try = [x for x in (e.get("short_place"), e.get("place")) if x]
    for nm in names_to_try:
        try:
            e["_photo"] = ppf.get_photo(str(nm).strip(), _tkey)
        except Exception as ex:
            print("사진 찾기 실패:", nm, ex)
        if e["_photo"]:
            break
if T["kind"] == "place" and USE_PHOTO:
    valid = sorted(targets, key=lambda e: e.get("_photo") is None)[:MAX_ITEMS]
print(f"사진 {sum(1 for e in valid if e.get('_photo'))}/{len(valid)}장 찾음")
HAS_PHOTO = any(e.get("_photo") for e in valid)


def photo_fit(path, w, h):
    """사진을 w x h 로 가운데 잘라 맞춤 (픽셀만 새 이미지로 -> 메타데이터 없음)"""
    src = Image.open(path).convert("RGB")
    sc = max(w / src.width, h / src.height)
    src = src.resize((int(src.width * sc + 0.5), int(src.height * sc + 0.5)), Image.LANCZOS)
    x, y = (src.width - w) // 2, (src.height - h) // 2
    out = Image.new("RGB", (w, h))
    out.paste(src.crop((x, y, x + w, y + h)))
    return out


def paste_round(base, im, xy, r):
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=r, fill=255)
    base.paste(im, xy, m)


# ---------- 4. 카드 만들기 (A 비비드, 주제별 색) ----------

_fc = {}
def font(size, weight="Regular"):
    key = (size, weight)
    if key not in _fc:
        f = ImageFont.truetype(FONT, size)
        try:
            f.set_variation_by_name(weight)
        except Exception:
            pass
        _fc[key] = f
    return _fc[key]


def wrap(text, f, width):
    lines, cur = [], ""
    for ch in str(text):
        if f.getlength(cur + ch) > width:
            lines.append(cur)
            cur = ch.lstrip()
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def one_line(text, f, width):
    parts = wrap(text, f, width)
    return parts[0] if len(parts) <= 1 else parts[0][:-1] + "…"


W, H = 1080, 1350
C1, C2 = T["color"]
INK, SUB, LINE = (35, 35, 35), (150, 150, 150), (235, 235, 235)
TOTAL = 1 + len(valid)


def gradient():
    v = Image.linear_gradient("L").resize((W, H))
    h = Image.linear_gradient("L").rotate(90, expand=True).transpose(Image.FLIP_LEFT_RIGHT).resize((W, H))
    mask = Image.blend(v, h, 0.4)
    return Image.composite(Image.new("RGB", (W, H), C2), Image.new("RGB", (W, H), C1), mask)

BG = gradient()


def bubbles(img):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for cx, cy, r, a in [(900, 250, 260, 40), (120, 1150, 300, 30), (950, 1100, 120, 50)]:
        od.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, a))
    img.paste(ov, (0, 0), ov)


def tag_of(e):
    cat = e.get("category") or T["sub"]
    return cat + (" · 무료" if "무료" in str(e.get("fee", "")) else "")


files = []

# --- 표지 ---
cover_photo = next((e["_photo"] for e in valid if e.get("_photo")), None)
cover_item = next((e for e in valid if e.get("_photo")), None)
v2_done = False
try:   # 표지 v2: 사진 꽉 채움 + 아래 어둡게 (사진 있을 때만, 오류면 예전 표지)
    import cover_v2
except Exception:
    cover_v2 = None
if cover_photo and cover_v2 and cover_v2.ON:
    try:
        nth = ["첫째", "둘째", "셋째", "넷째", "다섯째"][(today.day - 1) // 7]
        t1, t2 = T["title"]
        where = (cover_item.get("short_place") or cover_item.get("name") or "").strip()
        img = cover_v2.paju(
            cover_photo, font, C2, T["sub"], t1, t2,
            f"{today.month}월 {nth} 주 · {len(valid)}곳 소개",
            f"사진: {where} · 한국관광공사 (공공누리 제1유형)" if where else PHOTO_CREDIT)
        p = f"{OUT_DIR}/01.png"; img.save(p); files.append(p)
        v2_done = True
    except Exception as ex:
        print(f"[표지 v2 실패 → 예전 표지] {ex}")
if not v2_done:
    img = BG.copy(); bubbles(img)
    if cover_photo:
        # 위쪽 660px에 사진, 아래로 갈수록 주제색으로 덮어서 흰 글씨가 잘 보이게
        PH = 680
        ph = photo_fit(cover_photo, W, PH)
        # 글씨가 잘 보이게 사진을 살짝 어둡게
        ph = Image.blend(ph, Image.new("RGB", (W, PH), (0, 0, 0)), 0.35)
        # 아래쪽으로 갈수록 배경 그라데이션에 자연스럽게 섞이게 (경계선 없음)
        m = Image.new("L", (1, PH))
        for yy in range(PH):
            m.putpixel((0, yy), int(255 * (1 - (yy / (PH - 1)) ** 2.5)))
        img.paste(ph, (0, 0), m.resize((W, PH)))
    d = ImageDraw.Draw(img)
    if cover_photo:
        d.text((W - 40, 40), PHOTO_CREDIT, font=font(22, "Medium"), fill="white", anchor="ra",
               stroke_width=2, stroke_fill=(0, 0, 0))
    d.rounded_rectangle([70, 110, 360, 180], radius=35, fill="white")
    d.text((215, 145), "PAJU TALK", font=font(34, "Black"), fill=C1, anchor="mm")
    t1, t2 = T["title"]
    d.text((70, 250), t1, font=font(120, "Black"), fill="white")
    tf = font(120, "Black")
    while tf.getlength(t2) > W - 140 and tf.size > 70:
        tf = font(tf.size - 6, "Black")
    d.text((70, 400), t2, font=tf, fill="white")
    nth = ["첫째", "둘째", "셋째", "넷째", "다섯째"][(today.day - 1) // 7]
    d.text((75, 575), f"{today.month}월 {nth} 주 · {T['sub']} {len(valid)}",
           font=font(44, "Medium"), fill="white")
    if not valid:
        d.rounded_rectangle([70, 720, W - 70, 850], radius=36, fill="white")
        d.text((W // 2, 785), "오늘은 새로 찾은 정보가 없어요", font=font(40, "Bold"), fill=INK, anchor="mm")
    top, bottom = 690, 1230
    step = min(150, (bottom - top) // max(len(valid), 1))
    ch = step - 20
    y = top
    for i, e in enumerate(valid, 1):
        d.rounded_rectangle([70, y, W - 70, y + ch], radius=36, fill="white")
        d.text((120, y + ch // 2), f"{i:02d}", font=font(50, "Black"), fill=C1, anchor="lm")
        d.text((220, y + ch // 2 - 22), one_line(e["name"], font(40, "Bold"), 690),
               font=font(40, "Bold"), fill=INK, anchor="lm")
        sp = e.get("short_place") or e.get("place") or ""
        sub = short_when(e)
        if T["kind"] == "event" and sp:
            sub += f"  ·  {sp}"
        if T["kind"] == "notice" and e.get("target"):
            sub += f"  ·  {e['target']}"
        d.text((220, y + ch // 2 + 26), one_line(sub, font(30, "Medium"), 690),
               font=font(30, "Medium"), fill=SUB, anchor="lm")
        y += step
    if valid:
        d.text((W - 70, H - 70), "SWIPE  →", font=font(36, "Black"), fill="white", anchor="rm")
    p = f"{OUT_DIR}/01.png"; img.save(p); files.append(p)

# --- 항목별 ---
for i, e in enumerate(valid, 1):
    img = BG.copy(); d = ImageDraw.Draw(img)
    d.rounded_rectangle([60, 60, W - 60, H - 60], radius=60, fill="white")
    tag = tag_of(e)
    tw = font(32, "Bold").getlength(tag) + 60
    d.rounded_rectangle([110, 120, 110 + tw, 190], radius=35, fill=C1)
    d.text((110 + tw / 2, 155), tag, font=font(32, "Bold"), fill="white", anchor="mm")
    d.text((W - 110, 155), f"{i + 1:02d} / {TOTAL:02d}", font=font(32, "Bold"), fill=(200, 200, 200), anchor="rm")

    big, small = big_line(e)
    if e.get("_photo"):
        # 사진 카드: 큰 글씨 자리에 사진, 날짜/장소는 사진 아래 한 줄로
        paste_round(img, photo_fit(e["_photo"], W - 220, 430), (110, 220), 36)
        d = ImageDraw.Draw(img)
        d.text((W - 110, 662), PHOTO_CREDIT, font=font(22, "Medium"), fill=(170, 170, 170), anchor="ra")
        line = big if not small else f"{big}  ·  {small}"
        d.text((110, 700), one_line(line, font(46, "Black"), W - 230), font=font(46, "Black"), fill=C1)
        y = 775
        nf = font(64, "Black")
        for ln in wrap(e["name"], nf, W - 230)[:2]:
            d.text((110, y), ln, font=nf, fill=(30, 30, 30)); y += 84
    else:
        bf = font(190 if T["kind"] != "place" else 130, "Black")
        while bf.getlength(big) > W - 220 and bf.size > 70:
            bf = font(bf.size - 10, "Black")
        d.text((110, 230), big, font=bf, fill=C1)
        d.text((115, 470), one_line(small, font(48, "Black"), W - 230), font=font(48, "Black"), fill=C2)

        y = 580
        nf = font(70, "Black")
        for ln in wrap(e["name"], nf, W - 230)[:3]:
            d.text((110, y), ln, font=nf, fill=(30, 30, 30)); y += 92
    y += 20
    desc = e.get("desc") or e.get("summary", "")
    for ln in wrap(desc, font(40), W - 230):
        if y > H - 300:
            break
        d.text((110, y), ln, font=font(40), fill=(90, 90, 90)); y += 62

    d.line([110, H - 230, W - 110, H - 230], fill=LINE, width=3)
    d.ellipse([110, H - 190, 150, H - 150], fill=C1)
    if T["kind"] == "notice":
        bottom_txt = " · ".join(x for x in (e.get("target"), e.get("how")) if x) or "자세한 내용은 출처에서 확인"
    else:
        bottom_txt = e.get("place") or e.get("short_place") or "장소는 출처에서 확인"
    d.text((175, H - 170), one_line(bottom_txt, font(40, "Bold"), W - 300),
           font=font(40, "Bold"), fill=INK, anchor="lm")
    d.text((110, H - 110), f"출처: {e['_src']}", font=font(26), fill=(170, 170, 170))
    d.text((W - 110, H - 110), "@pajutalk", font=font(30, "Black"), fill=C1, anchor="rm")
    p = f"{OUT_DIR}/{i + 1:02d}.png"; img.save(p); files.append(p)

print(f"카드 {len(files)}장 저장:", OUT_DIR)

# 장소 소개 기록 (같은 곳 4주 안에 반복 안 함)
if T["kind"] == "place" and valid and "--day" not in sys.argv:
    for e in valid:
        history[e["name"]] = today.isoformat()
    json.dump(history, open(HIST_FILE, "w"), ensure_ascii=False, indent=1)

# ---------- 5. 캡션 + 텔레그램 ----------
cap = [T["head"], "👉 넘겨서 자세히 확인하세요", ""]
for i, e in enumerate(valid, 1):
    cap.append(f"{i}. {e['name']}")
    if T["kind"] == "event":
        cap.append(f"   🗓 {when(e)}" + (f" | 📍 {e['place']}" if e.get("place") else ""))
    elif T["kind"] == "notice":
        cap.append(f"   ⏰ {when(e)}" + (f" | 대상: {e['target']}" if e.get("target") else ""))
    else:
        cap.append(f"   📍 {e.get('place') or e.get('short_place', '')}" + (f" | {e['hours']}" if e.get("hours") else ""))
cap += ["", "📌 저장해두고 필요할 때 꺼내 보세요!"]
if T["kind"] == "notice":
    cap.append("※ 신청 전 반드시 공식 공고에서 자격·마감일을 확인하세요.")
elif T["kind"] == "place":
    cap.append("※ 운영시간·요금은 바뀔 수 있으니 방문 전 확인하세요.")
else:
    cap.append("※ 일정은 바뀔 수 있으니 방문 전 주최 측 공지를 꼭 확인하세요.")
if HAS_PHOTO:
    cap.append("📷 " + PHOTO_CREDIT)
cap.append(T["tags"])
caption = "\n".join(cap)
sources = "\n".join(f"{i}. {e['name']}: {e['url']}" for i, e in enumerate(valid, 1)) or "- 없음"

json.dump({"date": today.isoformat(), "topic": T["key"], "tags": T["tags"],
           "events": valid, "caption": caption, "photo_credit": PHOTO_CREDIT if HAS_PHOTO else ""},
          open(f"{OUT_DIR}/data.json", "w"), ensure_ascii=False, indent=2, default=str)

print("\n----- 인스타 캡션 -----\n" + caption)
print("\n----- 출처(검수용) -----\n" + sources)

if SEND:
    tg = f"https://api.telegram.org/bot{env['TG_TOKEN']}"
    if len(files) == 1:
        cmd = ["curl", "-s", "-F", f"chat_id={env['TG_CHAT_ID']}", "-F", f"photo=@{files[0]}",
               f"{tg}/sendPhoto"]
    else:
        media = [{"type": "photo", "media": f"attach://p{n}"} for n in range(len(files))]
        media[0]["caption"] = f"파주톡 오늘의 캐러셀 ({WEEK[wd]}: {T['sub']})"
        cmd = ["curl", "-s", "--form-string", f"chat_id={env['TG_CHAT_ID']}",
               "--form-string", f"media={json.dumps(media, ensure_ascii=False)}"]
        for n, f in enumerate(files):
            cmd += ["-F", f"p{n}=@{f}"]
        cmd.append(f"{tg}/sendMediaGroup")
    r1 = subprocess.run(cmd, capture_output=True, text=True)
    msg = caption + "\n\n━━ 출처(검수용, 인스타엔 올리지 마세요) ━━\n" + sources
    r2 = subprocess.run(["curl", "-s", "--form-string", f"chat_id={env['TG_CHAT_ID']}",
                         "--form-string", f"text={msg[:4000]}",
                         "--form-string", "disable_web_page_preview=true",
                         f"{tg}/sendMessage"], capture_output=True, text=True)
    print("\n텔레그램 앨범:", '"ok":true' in r1.stdout, "/ 캡션:", '"ok":true' in r2.stdout)
    if '"ok":true' not in r1.stdout:
        print(r1.stdout[:300])
