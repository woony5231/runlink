#!/usr/bin/env python3
"""오픈런(@openrun.now) — 이번 주 예매 순위 TOP 5 (KOPIS 예매상황판)

사용:
  python ~/openrun_rank.py                      # 수집 → 카드 → 텔레그램 미리보기 (게시 아님)
  python ~/openrun_rank.py --no-send --out ~/card_test   # 카드만 시험 폴더에
  python ~/openrun_rank.py --stats              # 순위 목록만 화면에 보기 (카드 안 만듦)
  python ~/openrun_rank.py --sample             # API 없이 예시 데이터로 디자인 확인
  python ~/openrun_rank.py --area 전국          # 지역 (서울 기본, 경기, 전국)
  python ~/openrun_rank.py --no-video           # 움직이는 표지(01.mp4) 빼고 그림만

순위 기준: KOPIS 예매상황판, 어제까지 7일 예매 기준. 카드마다 기준·기간을 적음.
비밀값: ~/.publicapi.env (KOPIS_KEY), 텔레그램 ~/.pajutalk.env
결과: (out)/날짜-rank/ 01.mp4(움직이는 표지) 01.png(그림 표지) 02.png ~, caption.txt, data.json
출처 표기: (재)예술경영지원센터 공연예술통합전산망(www.kopis.or.kr) · 포스터 출처: KOPIS
AI 이미지 안 씀. 그림은 PIL로 직접 그리고, 포스터는 픽셀만 복사해 메타데이터 없이 저장.
"""
import argparse
import datetime as dt
import json
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.expanduser("~"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sincheong_daily as sd          # 글꼴·텔레그램·글자 줄바꿈
import openrun_daily as od            # KOPIS 받기(get_xml)·글꼴(f)·색·바닥글
try:
    import cover_v2
except Exception:
    cover_v2 = None
try:
    import card_art
except ImportError:
    card_art = None

W, H = 1080, 1350
NAVY, NAVY2, LIME, PINK, SKY = od.NAVY, od.NAVY2, od.LIME, od.PINK, (120, 200, 255)
WHITE, GRAY, CHIP = od.WHITE, od.GRAY, od.CHIP
GOLD, SILVER, BRONZE = (255, 205, 70), (215, 222, 240), (230, 150, 90)
AREAS = {"서울": "11", "경기": "41", "전국": None}
# (이름, KOPIS 장르 코드, 그림 종류, 색)
GENRES = [("뮤지컬", "GGGA", "show", PINK), ("연극", "AAAA", "theater", LIME), ("콘서트", "CCCD", "music", SKY)]
TOP = 5


def md(d):
    return f"{d.month}.{d.day}({sd.WD[d.weekday()]})"


# ---------- 수집 ----------
def fetch_box(key, st, ed, cate, area):
    """KOPIS 예매상황판. 기간(stdate~eddate) 방식이 안 되면 주간(ststype=week) 방식으로 다시 시도."""
    tries = [dict(stdate=f"{st:%Y%m%d}", eddate=f"{ed:%Y%m%d}"),
             dict(ststype="week", date=f"{ed:%Y%m%d}")]
    last = None
    for t in tries:
        try:
            root = od.get_xml("boxoffice", service=key, catecode=cate, area=area, **t)
            got = od.rows(root, "boxof")
            if got:
                return got
        except SystemExit as ex:      # get_xml 은 오류 때 SystemExit 을 냄
            last = ex
        except Exception as ex:
            last = ex
    print(f"[경고] 예매상황판 {cate} 받기 실패/0건: {last}")
    return []


def clean(b):
    poster = b.get("poster") or ""
    if poster.startswith("/"):
        poster = "http://www.kopis.or.kr" + poster
    return {"rank": int(b.get("rnum") or 99), "title": od.base_title(b.get("prfnm")), "place": b.get("prfplcnm", ""),
            "period": (b.get("prfpd") or "").replace("~", " – "), "area": b.get("area", ""),
            "poster": poster, "mt20id": b.get("mt20id", "")}


def collect(key, st, ed, area):
    out = {}
    for name, cate, _, _ in GENRES:
        rows = sorted((clean(b) for b in fetch_box(key, st, ed, cate, AREAS[area])), key=lambda x: x["rank"])
        seen, top = set(), []
        for r in rows:                      # 같은 공연이 여러 줄이면 한 번만
            if r["title"] in seen:
                continue
            seen.add(r["title"]); top.append(r)
        out[name] = top[:TOP]
        print(f"[수집] {name} {len(rows)}건 → TOP {len(out[name])}")
    return out


# ---------- 카드 ----------
def basis(st, ed, area):
    return f"KOPIS 예매 기준 · {md(st)} – {md(ed)} · {area}"


def card_cover(data, st, ed, area, today, path):
    f = od.f
    posters = []
    for name, *_ in GENRES:              # 장르별 1위 포스터 우선
        for r in data.get(name, [])[:1]:
            p = cover_v2.image_path(r["poster"]) if cover_v2 else None
            if p and cover_v2.looks_like_photo(p):
                posters.append(p)
    art = None
    if card_art:
        kinds = [g[2] for g in GENRES]
        art = lambda ph, box, k=0: card_art.thumb(ph, kinds[k % 3], box, r=0, **card_art.OPENRUN)
    img = cover_v2.openrun(
        posters[:3], f, f"RANKING · {area}", "이번 주 예매 TOP 5",
        [("뮤지컬", PINK), (" · ", WHITE), ("연극", LIME), (" · ", WHITE), ("콘서트", SKY)],
        [("1위부터 5위", LIME), ("장르별 순위", PINK), (area, SKY)],
        basis(st, ed, area) + (" · 포스터 출처: KOPIS" if posters else ""),
        lambda d: od.footer(d, today), art=art)
    # 표지 맨 아래에 "숫자 순위" 느낌 메달 3개
    d = ImageDraw.Draw(img)
    for i, c in enumerate([GOLD, SILVER, BRONZE]):
        cx = W / 2 + (i - 1) * 110
        d.ellipse([cx - 40, 1150, cx + 40, 1230], fill=c, outline=NAVY, width=6)
        d.text((cx, 1190), str(i + 1), font=f(44), fill=NAVY, anchor="mm")
    img.save(path)


def rank_badge(d, x, y, n):
    col = {1: GOLD, 2: SILVER, 3: BRONZE}.get(n)
    if col:
        d.ellipse([x, y, x + 92, y + 92], fill=col)
        d.text((x + 46, y + 47), str(n), font=od.f(54), fill=NAVY, anchor="mm")
    else:
        d.ellipse([x, y, x + 92, y + 92], outline=(90, 100, 160), width=4)
        d.text((x + 46, y + 47), str(n), font=od.f(50), fill=WHITE, anchor="mm")


def card_genre(name, kind, color, rows, idx, total, st, ed, area, today, path):
    f = od.f
    img = od.vgrad(NAVY, (24, 28, 62))
    d = ImageDraw.Draw(img)
    d.text((70, 78), f"{idx:02d} / {total:02d}", font=f(32), fill=LIME)
    tw = d.textlength(name, font=f(30))
    d.rounded_rectangle([W - 70 - tw - 48, 70, W - 70, 126], radius=28, fill=color)
    d.text((W - 70 - tw - 24, 98), name, font=f(30), fill=NAVY, anchor="lm")
    jua = lambda s: cover_v2._title_font("Jua-Regular.ttf", s, lambda z: f(z)) if cover_v2 else f(s)
    title = f"{name} 예매 TOP {len(rows)}"
    if cover_v2:
        cover_v2._stroked(d, (70, 205), title, jua(92), WHITE, NAVY, 8, anchor="lm")
    else:
        d.text((70, 205), title, font=f(88), fill=WHITE, anchor="lm")
    # 순위 기준 (꼭 표시)
    d.rounded_rectangle([70, 268, W - 70, 322], radius=14, fill=CHIP)
    d.text((92, 295), "기준", font=f(24), fill=color, anchor="lm")
    d.text((160, 295), basis(st, ed, area), font=f(26, False), fill=WHITE, anchor="lm")

    y, rowh = 350, 166
    for r in rows:
        if r["rank"] <= 3:
            d.rounded_rectangle([70, y, W - 70, y + rowh - 16], radius=22, fill=CHIP)
        rank_badge(d, 92, y + (rowh - 16 - 92) // 2, r["rank"])
        px0, py0 = 210, y + 12
        pbox = (px0, py0, px0 + 100, py0 + rowh - 40)
        if card_art:
            card_art.thumb(img, kind, pbox, r=12, **card_art.OPENRUN, url=r.get("poster"))
            d = ImageDraw.Draw(img)
        tx = px0 + 130
        lines = sd.wrap(d, r["title"], f(40), W - 100 - tx, 2)
        ty = y + 18 if len(lines) > 1 else y + 30
        for ln in lines:
            d.text((tx, ty), ln, font=f(40), fill=WHITE); ty += 50
        sub = " · ".join(v for v in [r.get("place"), r.get("period")] if v)
        d.text((tx, ty + 6), cover_v2._one_line(d, sub, f(26, False), W - 100 - tx) if cover_v2 else sub[:40],
               font=f(26, False), fill=GRAY)
        y += rowh
    if not rows:
        d.text((W / 2, 700), "이번 주 순위 자료가 없어요", font=f(44), fill=GRAY, anchor="mm")
    if card_art and card_art.USED_CREDITS:
        d.text((70, 1212), "포스터 출처: KOPIS", font=f(22, False), fill=GRAY)
    od.footer(d, today)
    img.save(path)


def caption(data, st, ed, area):
    L = [f"🏆 이번 주 공연 예매 TOP 5 | {area}", f"기준: KOPIS 예매상황판 {st.month}.{st.day}–{ed.month}.{ed.day} 예매 순위", ""]
    for name, *_ in GENRES:
        rows = data.get(name) or []
        if not rows:
            continue
        L.append(f"🎭 {name}")
        L += [f"{r['rank']}위 {r['title']} — {r['place']}" for r in rows]
        L.append("")
    L += ["보고 싶은 공연 저장해두고 예매 오픈 놓치지 마세요 🏃",
          "※ 예매 전 공식 예매처에서 일정·가격 꼭 확인",
          "", od.SOURCE,
          "", "#공연추천 #뮤지컬 #연극 #콘서트 #예매순위 #이번주공연 #오픈런"]
    return "\n".join(L)


SAMPLE = {
    "뮤지컬": [("예시 뮤지컬 A", "샤롯데씨어터"), ("예시 뮤지컬 B (대극장 앙코르)", "블루스퀘어 신한카드홀"),
            ("예시 뮤지컬 C", "충무아트센터 대극장"), ("예시 뮤지컬 D", "디큐브 링크아트센터"), ("예시 뮤지컬 E", "대학로 TOM 1관")],
    "연극": [("예시 연극 A", "예술의전당 CJ토월극장"), ("예시 연극 B", "대학로 아트원씨어터"), ("예시 연극 C", "국립극장 달오름"),
           ("예시 연극 D", "세종문화회관 S씨어터"), ("예시 연극 E", "두산아트센터")],
    "콘서트": [("예시 콘서트 A 전국투어 서울", "KSPO DOME"), ("예시 콘서트 B", "올림픽공원 핸드볼경기장"), ("예시 콘서트 C", "블루스퀘어 SOL트래블홀"),
            ("예시 콘서트 D 연말 공연", "고려대 화정체육관"), ("예시 콘서트 E", "YES24 LIVE HALL")],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--no-video", action="store_true", help="움직이는 표지(01.mp4) 안 만듦")
    ap.add_argument("--area", default="서울", choices=list(AREAS))
    ap.add_argument("--out", default=od.OUT_ROOT)
    a = ap.parse_args()

    od.FB, od.FR = sd.find_fonts()
    today = dt.datetime.now()
    ed = (today - dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    st = ed - dt.timedelta(days=6)

    if a.sample:
        data = {g: [{"rank": i + 1, "title": t, "place": p, "period": "2026.11.01 – 2027.02.28", "poster": ""}
                    for i, (t, p) in enumerate(rows)] for g, rows in SAMPLE.items()}
    else:
        key = sd.load_env("~/.publicapi.env").get("KOPIS_KEY")
        if not key:
            sys.exit("[오류] ~/.publicapi.env 에 KOPIS_KEY 가 없어요")
        data = collect(key, st, ed, a.area)
    if a.stats:
        for name, *_ in GENRES:
            print(f"\n[{name}] {basis(st, ed, a.area)}")
            for r in data.get(name, []):
                print(f"  {r['rank']:>2}위 {r['title'][:30]} | {r['place'][:20]} | {r['period']}")
        return
    if sum(len(v) for v in data.values()) < 3:
        print("[끝] 순위 자료가 너무 적어요 (3건 미만)")
        sys.exit(3)

    out = os.path.join(a.out, f"{today:%Y-%m-%d}-rank")
    os.makedirs(out, exist_ok=True)
    files = [os.path.join(out, "01.png")]
    card_cover(data, st, ed, a.area, today, files[0])
    if not a.no_video:       # 움직이는 표지: 01.mp4 (실패하면 01.png 만 씀)
        try:
            import rank_video
            pt = rank_video.Painter(od, cover_v2, card_art, data, GENRES, st, ed, a.area, today, basis(st, ed, a.area))
            files.insert(0, rank_video.make(pt, os.path.join(out, "01.mp4")))
            print(f"[영상] 01.mp4 ({pt.total():.1f}초)")
        except Exception as ex:
            print(f"[영상 실패 → 그림 표지만] {ex}")
    genres = [g for g in GENRES if data.get(g[0])]
    for i, (name, _, kind, color) in enumerate(genres, 1):
        p = os.path.join(out, f"{i + 1:02d}.png")
        card_genre(name, kind, color, data[name], i, len(genres), st, ed, a.area, today, p)
        files.append(p)
    cap = caption(data, st, ed, a.area)
    with open(os.path.join(out, "caption.txt"), "w", encoding="utf-8") as fh:
        fh.write(cap)
    with open(os.path.join(out, "data.json"), "w", encoding="utf-8") as fh:
        json.dump({"theme": "rank", "date": f"{today:%Y-%m-%d}", "basis": basis(st, ed, a.area),
                   "items": [{**r, "genre": g, "SVCID": f"rank:{today:%Y%m%d}:{r.get('mt20id') or r['title']}"}
                             for g, rows in data.items() for r in rows]},
                  fh, ensure_ascii=False, indent=1)
    print(f"[저장] {out} (카드 {len(files)}장)")
    if not a.no_send:
        sd.tg_send(sd.load_env("~/.pajutalk.env"), files, "[오픈런 미리보기]\n" + cap, head="[오픈런 미리보기]")


if __name__ == "__main__":
    main()
