#!/usr/bin/env python3
"""신청런 화요일 — 이번 주 마감 지원금 (행정안전부 대한민국 공공서비스(혜택) 정보 = 정부24 혜택)

사용:
  python ~/sincheong_gov24.py --stats        # 건수만 보기 (카드 안 만듦, 처음 시험용)
  python ~/sincheong_gov24.py                # 수집 → 카드 → 텔레그램 미리보기
  python ~/sincheong_gov24.py --no-send --days 14
비밀값: ~/.publicapi.env (DATA_GO_KR_KEY = 공공데이터포털 Decoding 키)
결과: ~/sincheong/out/날짜-gov24/ (01.png ~, caption.txt, data.json)

고르는 기준: 신청 마감이 오늘~N일(기본 7일) / 전국·서울·경기 / 개인·가구 대상 / 같은 기관 1개 / 조회수 순 / 최대 6개
신청기한은 글로 적혀 있어서 날짜를 읽을 수 있는 것만 씀 ("상시", "예산 소진 시"는 제외)
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

import requests

sys.path.insert(0, os.path.expanduser("~"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sincheong_daily as sd
import sincheong_benefit as sb

HOME = os.path.expanduser("~")
OUT_ROOT = os.path.join(HOME, "sincheong", "out")
POSTED_IDS = os.path.join(HOME, "sincheong", "posted_ids.txt")
API = "https://api.odcloud.kr/api/gov24/v3/serviceList"
MAX_ITEMS = 6
TAGS = "#신청런 #정부지원금 #마감임박 #정부24 #지원금신청 #복지혜택 #놓치면손해"
LOCAL_OK = ("서울", "경기")
GG_CITIES = ("수원", "성남", "고양", "용인", "부천", "안산", "안양", "남양주", "화성", "평택", "의정부", "시흥", "파주",
             "김포", "광명", "광주시", "군포", "하남", "오산", "이천", "안성", "의왕", "양주", "구리", "포천", "동두천",
             "과천", "여주", "양평", "가평", "연천")


def fetch_all(key):
    rows, page = [], 1
    while True:
        r = requests.get(API, params={"page": page, "perPage": 1000, "returnType": "JSON", "serviceKey": key}, timeout=60)
        if r.status_code != 200:
            sys.exit(f"[오류] API HTTP {r.status_code}: {r.text[:200]}")
        j = r.json()
        data = j.get("data") or []
        rows += data
        total = j.get("totalCount") or j.get("matchCount") or 0
        print(f"[수집] {page}쪽 {len(data)}건 (누적 {len(rows)}/{total})")
        if not data or len(rows) >= total or page >= 30:
            break
        page += 1
    return rows


DATE_RE = [
    re.compile(r"(20\d\d)\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})"),   # 2026.12.15 / 2026년 12월 15일
]
# 연도 없는 날짜는 "~12.15", "~ 12월 15일", "12.15까지", "12월 15일까지" 처럼 마감 표시가 붙은 것만
MD_RE = re.compile(r"(?:~\s*(\d{1,2})\s*[.월/]\s*(\d{1,2})\s*일?\.?(?!\d))|(?:(?<![\d.])(\d{1,2})\s*[.월/]\s*(\d{1,2})\s*일?\.?\s*까지)")
REPEAT_WORDS = ("매년", "매월", "매주", "매일", "연중", "수시")
SKIP_WORDS = ("어업", "수산", "농업인", "축산", "경영인", "사업자", "법인", "소상공인")   # 개인 생활과 먼 것


def deadline(text, today):
    """신청기한 글에서 마지막 날짜(마감일)를 읽음. 못 읽으면 None"""
    t = (text or "").replace(" ", " ")
    if not t or "상시" in t or any(w in t for w in REPEAT_WORDS):
        return None
    found = []
    for rx in DATE_RE:
        for y, m, d in rx.findall(t):
            try:
                found.append(dt.datetime(int(y), int(m), int(d)))
            except ValueError:
                pass
    if not found:   # 연도 없는 "~12.15", "12월 15일까지"
        for g in MD_RE.findall(t):
            m, d = (g[0], g[1]) if g[0] else (g[2], g[3])
            try:
                c = dt.datetime(today.year, int(m), int(d))
            except ValueError:
                continue
            if c < today - dt.timedelta(days=60):
                c = c.replace(year=today.year + 1)
            found.append(c)
    return max(found) if found else None


def region_of(r):
    org = (r.get("소관기관명") or "").strip()
    typ = r.get("소관기관유형") or ""
    if "지방자치단체" in typ or "교육청" in typ or org.endswith(("시", "군", "구", "도")) or "교육청" in org:
        if org.startswith("서울"):
            return "서울"
        if org.startswith("경기") or any(c in org for c in GG_CITIES):
            m = re.search(r"경기도\s*(\S+?[시군])", org)
            return f"경기 {m.group(1)}" if m else "경기"
        return None   # 다른 지역은 제외
    return "전국"


def clean(s, n=80):
    s = re.sub(r"[○●◦▪■□•ㆍ※\-]+\s*", " ", s or "")
    s = re.sub(r"\s+", " ", s).strip()
    return s[:n]


def pick(rows, today, days):
    posted = set()
    if os.path.exists(POSTED_IDS):
        posted = {l.strip() for l in open(POSTED_IDS, encoding="utf-8") if l.strip()}
    t = today.replace(hour=0, minute=0, second=0, microsecond=0)
    until = t + dt.timedelta(days=days)
    out = []
    for r in rows:
        who = r.get("사용자구분") or ""
        if who and not any(k in who for k in ("개인", "가구")):
            continue
        if any(w in (r.get("서비스명") or "") for w in SKIP_WORDS):
            continue
        e = deadline(r.get("신청기한"), t)
        if not e or not (t <= e <= until):
            continue
        reg = region_of(r)
        if not reg:
            continue
        sid = f"gov24:{r.get('서비스ID')}:{e:%Y-%m-%d}"
        if sid in posted:
            continue
        out.append({"_raw": r, "_e": e, "SVCID": sid, "region": reg})
    out.sort(key=lambda x: -int(x["_raw"].get("조회수") or 0))
    seen, res = set(), []
    for x in out:
        org = x["_raw"].get("소관기관명")
        if org in seen:
            continue
        seen.add(org)
        res.append(x)
    return res, out


def to_item(x):
    r = x["_raw"]
    return {"kind": (r.get("서비스분야") or "").split("·")[0][:8] or "지원금",
            "name": clean(r.get("서비스명"), 40), "org": clean(r.get("소관기관명"), 30),
            "who": clean(r.get("지원대상"), 90), "amount": clean(r.get("지원내용"), 90),
            "apply_start": "", "apply_end": f"{x['_e']:%Y-%m-%d}", "use_end": "",
            "how": clean(r.get("신청방법"), 60), "region": x["region"],
            "deadline_text": clean(r.get("신청기한"), 60),
            "sources": [{"name": "정부24", "url": r.get("상세조회URL") or ""}],
            "verified": True, "SVCID": x["SVCID"]}


def caption(items, today):
    L = [f"⏰ 이번 주 마감되는 지원금 {len(items)}가지", f"({sb.md(today)} 기준)", ""]
    for i, it in enumerate(items, 1):
        e = sb.pd(it["apply_end"])
        L.append(f"{i}. {it['name']} ({it['region']})")
        L.append(f"   📅 신청 마감 {sb.md(e)} · {it['org']}")
    L += ["",
          "🔎 신청: 정부24(gov.kr)에서 서비스 이름으로 검색",
          "🔗 지원금별 정부24 바로가기는 프로필 링크에",
          "📌 출처: 행정안전부 대한민국 공공서비스(혜택) 정보 (정부24)",
          "※ 마감일은 신청기한 안내를 기준으로 정리했어요. 대상·조건이 맞는지 신청 전 공식 안내를 꼭 확인하세요.",
          "", TAGS]
    return "\n".join(L)[:2100]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--out", default=OUT_ROOT)
    a = ap.parse_args()

    key = sd.load_env("~/.publicapi.env").get("DATA_GO_KR_KEY")
    if not key:
        sys.exit("[오류] ~/.publicapi.env 에 DATA_GO_KR_KEY 가 없어요")
    today = dt.datetime.now()
    rows = fetch_all(key)

    if a.stats:
        t = today.replace(hour=0, minute=0, second=0, microsecond=0)
        n_read = sum(1 for r in rows if deadline(r.get("신청기한"), t))
        n_always = sum(1 for r in rows if "상시" in (r.get("신청기한") or ""))
        print(f"\n전체 {len(rows)}건 · 상시 {n_always}건 · 마감일 읽힘 {n_read}건")
        for days in (7, 14, 30):
            res, allx = pick(rows, today, days)
            print(f"\n== {days}일 안 마감 (전국·서울·경기, 개인·가구): {len(allx)}건 → 기관 중복 빼면 {len(res)}건")
            for x in res[:8]:
                r = x["_raw"]
                print(f"  {x['_e']:%m-%d} [{x['region']}] {clean(r.get('서비스명'), 30)} · 조회 {r.get('조회수')} · 기한: {clean(r.get('신청기한'), 30)}")
        return

    res, _ = pick(rows, today, a.days)
    items = [to_item(x) for x in res[:MAX_ITEMS]]
    print(f"[선택] {a.days}일 안 마감 {len(res)}건 → {len(items)}건")
    if len(items) < 2:
        print("[끝] 올릴 항목이 2개 미만이에요")
        sys.exit(3)
    sb.sd.FONT_B, sb.sd.FONT_R = sd.find_fonts()
    sb.COVER_ART = "deadline"   # 표지: 마감 임박 자명종 그림
    for it in items:
        it["_st"] = sb.status(it, today)
    out = os.path.join(a.out, f"{today:%Y-%m-%d}-gov24")
    os.makedirs(out, exist_ok=True)
    files = [os.path.join(out, "01.png")]
    sb.card_cover(items, today, files[0], pill_text="화요일 · 마감 임박 지원금", line1="이번 주",
                  line2="마감 지원금", sub="놓치면 끝나는 지원", src="정부24 공공서비스(혜택) 정보")
    for i, it in enumerate(items, 1):
        p = os.path.join(out, f"{i + 1:02d}.png")
        sb.card_detail(it, i, len(items), today, p)
        files.append(p)
    cap = caption(items, today)
    open(os.path.join(out, "caption.txt"), "w", encoding="utf-8").write(cap)
    json.dump({"theme": "gov24", "label": "이번 주 마감 지원금", "date": f"{today:%Y-%m-%d}",
               "items": [{**{k: v for k, v in it.items() if not k.startswith("_")}, "type": "benefit",
                          "date": "", "end": it["apply_end"], "place": f"{it['org']} · {it['region']}"} for it in items]},
              open(os.path.join(out, "data.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[저장] {out} (카드 {len(files)}장, 캡션 {len(cap)}자)")
    if not a.no_send:
        sd.tg_send(sd.load_env("~/.pajutalk.env"), files,
                   "07:30 자동 게시 예정. 막으려면: ssh note20 \"touch ~/sincheong/STOP\"\n\n" + cap,
                   head="[신청런 화요일 미리보기 · 마감 지원금]")


if __name__ == "__main__":
    main()
