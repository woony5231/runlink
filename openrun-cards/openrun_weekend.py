#!/usr/bin/env python3
"""오픈런 금요일 — 이번 주말 오픈런 총정리 (새 조사 없음)

월요일에 승인·게시한 팝업 데이터 + 수요일 KOPIS 공연 중 토·일에 갈 수 있는 것만 모음.
월요일 승인(=게시)이 없던 주는 쉼 (종료 코드 3).
사용:
  python ~/openrun_weekend.py            # 카드 → 텔레그램 미리보기
  python ~/openrun_weekend.py --no-send
결과: ~/openrun/out/날짜-weekend/
"""
import argparse
import datetime as dt
import glob
import json
import os
import sys

sys.path.insert(0, os.path.expanduser("~"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sincheong_daily as sd
import openrun_daily as od
import openrun_popup as op

HOME = os.path.expanduser("~")
OUT_ROOT = os.path.join(HOME, "openrun", "out")
APPROVED = os.path.join(HOME, "openrun", "approved_week.json")


def approved_week(today):
    try:
        a = json.load(open(APPROVED, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    s, e = op.parse_d(a.get("week_start")), op.parse_d(a.get("week_end"))
    if s and e and s.date() <= today.date() <= e.date():
        return a
    return None


def active_on(it, sat, sun):
    d, e = op.parse_d(it.get("date")), op.parse_d(it.get("end"))
    first, last = d or e, e or d
    return first and last and first.date() <= sun.date() and last.date() >= sat.date()


def kopis_items(sat, sun, today):
    """이번 주 수요일 공연 카드 데이터 중 주말에 볼 수 있는 것"""
    out = []
    for f in sorted(glob.glob(os.path.join(OUT_ROOT, "*-show", "data.json")))[-1:]:
        for r in json.load(open(f, encoding="utf-8")).get("items", []):
            b, e = od.ymd(r.get("prfpdfrom")), od.ymd(r.get("prfpdto"))
            if not b or not (b.date() <= sun.date() and (e or b).date() >= sat.date()):
                continue
            area = r.get("area") or ""
            srcs = [{"name": n or "예매", "url": u} for n, u in zip(r.get("relates") or [], r.get("relateurls") or []) if u]
            srcs.append({"name": "KOPIS", "url": "https://www.kopis.or.kr/por/db/pblprfr/pblprfrView.do?menuId=MNU_00020&mt20Id=" + r.get("mt20id", "")})
            out.append({"type": "ongoing", "name": od.base_title(r.get("prfnm")), "date": b.strftime("%Y-%m-%d"),
                        "end": (e or b).strftime("%Y-%m-%d"), "place": r.get("fcltynm", ""),
                        "region": "공연",
                        "how": r.get("genrenm", ""), "sources": srcs, "verified": True})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--out", default=OUT_ROOT)
    ap.add_argument("--force", action="store_true", help="승인 확인 없이 (시험용, 게시는 안 됨)")
    a = ap.parse_args()

    od.FB, od.FR = sd.find_fonts()
    today = dt.datetime.now()
    sat = (today + dt.timedelta(days=(5 - today.weekday()) % 7)).replace(hour=0, minute=0, second=0, microsecond=0)
    sun = sat + dt.timedelta(days=1)

    ap_week = approved_week(today)
    if not ap_week and not a.force:
        print("[끝] 이번 주 월요일 팝업 승인·게시가 없어서 주말 총정리는 쉬어요")
        sys.exit(3)
    src = (ap_week or {}).get("source_file") or op.latest_data()
    _, ok, _ = op.load_items(src, today)
    items = [it for it in ok if it.get("type") not in op.BIG_TYPES and active_on(it, sat, sun)]
    items += [it for it in ok if it.get("type") in op.BIG_TYPES and op.parse_d(it.get("date"))
              and sat.date() <= op.parse_d(it["date"]).date() <= sun.date()]
    items += kopis_items(sat, sun, today)[:4]
    for it in items:
        if it.get("type") == "closing" and op.parse_d(it.get("end")) and op.parse_d(it["end"]).date() > sun.date():
            it["type"] = "ongoing"
        it.setdefault("region", op.region_of(it))
    # 지역별 하루 코스: 주말에 갈 수 있는 곳이 3곳 이상인 지역 (최대 2개 지역)
    groups = {}
    for it in items:
        if it.get("type") not in op.BIG_TYPES and it["region"] not in ("공연", "전국 매장", "기타 서울"):
            groups.setdefault(it["region"], []).append(it)
    courses, in_course = [], set()
    for r, g in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:2]:
        if len(g) < 3:
            continue
        g = sorted(g, key=lambda x: (x.get("place") or ""))[:5]   # 같은 건물·거리끼리 붙도록 장소 이름순
        in_course.update(id(x) for x in g)
        stops = [{**x, "name": f"{'①②③④⑤'[i]} {x.get('name', '')}"} for i, x in enumerate(g)]
        courses.append(("list", (f"{r} 하루 코스", stops)))
    rest_items = [it for it in items if id(it) not in in_course]
    nbig = min(2, sum(1 for it in rest_items if it.get("type") in op.BIG_TYPES))
    pages, big = op.build_pages(rest_items, max_big=2, budget=op.MAX_IMAGES - 1 - nbig - len(courses))
    if courses:
        bigs = [p for p in pages if p[0] == "big"]
        pages = bigs + courses + [p for p in pages if p[0] != "big"]
    used = op.used_items(pages, big)
    extra = op.leftovers(rest_items, pages, big)
    print(f"[주말] {sat:%m-%d}~{sun:%m-%d} 갈 수 있는 곳 {len(used)}건")
    if len(used) < 3:
        print("[끝] 주말 항목이 3개 미만이에요")
        sys.exit(3)

    op.ART_KIND = "weekend"   # 주말 총정리 그림
    out = os.path.join(a.out, f"{today:%Y-%m-%d}-weekend")
    files = op.render(pages, big, sat, sun, today, out, cover_title="주말 오픈런", tag="FRI · 이번 주말")
    cap = op.caption(pages, big, sat, sun, today, title="이번 주말 오픈런 총정리", extra=extra,
                     tags="#오픈런 #주말에뭐하지 #주말나들이 #서울팝업 #서울데이트 #이번주말")
    open(os.path.join(out, "caption.txt"), "w", encoding="utf-8").write(cap)
    json.dump({"theme": "weekend", "date": f"{today:%Y-%m-%d}",
               "items": [{**it, "SVCID": f"weekend:{it.get('name')}:{sat:%Y-%m-%d}"} for it in used + extra]},
              open(os.path.join(out, "data.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[저장] {out} (카드 {len(files)}장, 캡션 {len(cap)}자)")
    if not a.no_send:
        sd.tg_send(sd.load_env("~/.pajutalk.env"), files,
                   ("[오픈런 주말 총정리 미리보기]\n07:30 자동 게시 예정. 막으려면: ssh note20 \"touch ~/openrun/STOP\"\n\n" + cap)[:4000])


if __name__ == "__main__":
    main()
