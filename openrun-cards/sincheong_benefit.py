#!/usr/bin/env python3
"""신청런 토요일 — 여행·혜택 지원금 (반값여행, 근로자 휴가지원, 숙박·교통 할인 등)

데이터: Claude 예약 작업이 금요일 밤 웹 조사로 만들어 runlink 저장소 data/benefit/{post_date}.json 에 올림
사용:
  python ~/sincheong_benefit.py                  # 최신 데이터로 카드 → 텔레그램 미리보기(승인 버튼)
  python ~/sincheong_benefit.py --data 파일.json
  python ~/sincheong_benefit.py --no-send
게시: 승인해야만 올라감 → 텔레그램 [✅ 게시 승인] 버튼, 또는 PC에서 ssh note20 "touch ~/sincheong/APPROVE_benefit"
결과: ~/sincheong/out/날짜-benefit/ (01.png ~, caption.txt, data.json)

항목 필드: kind name org who amount apply_start apply_end use_end how region sources[] verified
verified=false 항목은 카드에서 빼고 텔레그램에 '확인 필요'로만 보여 줌
"""
import argparse
import datetime as dt
import glob
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.expanduser("~"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sincheong_daily as sd   # 글꼴·색·줄바꿈·텔레그램
try:   # 코드로 그린 그림 (없으면 그림 없이 예전처럼)
    import card_art
except ImportError:
    card_art = None
try:   # 표지 v2 (없거나 오류면 예전 표지)
    import cover_v2
except Exception:
    cover_v2 = None
COVER_ART = "travel"   # 표지 그림 (gov24에서 "deadline"으로 바꿈)
ART_OF_KIND = {"travel": "travel", "worker": "travel", "stay": "travel", "transport": "travel",
               "local": "money", "voucher": "money"}

HOME = os.path.expanduser("~")
OUT_ROOT = os.path.join(HOME, "sincheong", "out")
LINK_REPO = os.path.join(HOME, "runlink-repo")
POSTED_IDS = os.path.join(HOME, "sincheong", "posted_ids.txt")
MAX_ITEMS = 6
REMIND_DAYS = 10        # 이미 올린 항목도 마감이 이만큼 남았으면 '마감 임박'으로 다시 알림
W, H = sd.W, sd.H
INK, TEAL, TEAL_L, ORANGE, GRAY, WHITE, CREAM = sd.INK, sd.TEAL, sd.TEAL_L, sd.ORANGE, sd.GRAY, sd.WHITE, sd.CREAM
KINDS = {"travel": "여행경비 환급", "worker": "근로자 휴가", "stay": "숙박 할인", "transport": "교통 할인",
         "local": "지자체 지원", "voucher": "바우처·상품권"}
TAGS = "#신청런 #반값여행 #여행지원금 #지역사랑휴가지원 #근로자휴가지원 #국내여행 #여행꿀팁 #정부지원금"


def pd(s):
    try:
        return dt.datetime.strptime((s or "").strip()[:10], "%Y-%m-%d")
    except ValueError:
        return None


def md(d):
    return f"{d.month}.{d.day}({sd.WD[d.weekday()]})"


def latest_data():
    files = sorted(glob.glob(os.path.join(LINK_REPO, "data", "benefit", "*.json")))
    if not files:
        sys.exit(f"[오류] 데이터가 없어요: {LINK_REPO}/data/benefit/  (git pull 했는지 확인)")
    return files[-1]


def item_id(it):
    return f"benefit:{it.get('name', '').strip()}:{it.get('apply_end') or it.get('use_end') or ''}"


def status(it, today):
    """(머리글, 날짜 글, D-day 글, 색, 정렬값) — 지난 것은 None"""
    t = today.replace(hour=0, minute=0, second=0, microsecond=0)
    b, e, u = pd(it.get("apply_start")), pd(it.get("apply_end")), pd(it.get("use_end"))
    if b and b > t:
        n = (b - t).days
        return "신청 시작", md(b), f"D-{n}", ORANGE, n
    if e and e >= t:
        n = (e - t).days
        if n <= 7:
            return "마감 임박 · 신청 마감", md(e), ("오늘" if n == 0 else f"D-{n}"), ORANGE, n
        return "지금 신청 가능 · 마감", md(e), "신청중", TEAL, 100 + n
    if not e and not b and not u:
        return "지금 신청 가능 · 예산 소진 시 마감", "상시", "신청중", TEAL, 300
    if not e and b and b <= t and not u:
        return "지금 신청 가능 · 예산 소진 시 마감", f"{md(b)}부터", "신청중", TEAL, 300
    if u and u >= t:
        n = (u - t).days
        return "받은 혜택 사용 기한", md(u), ("오늘" if n == 0 else f"D-{n}"), ORANGE if n <= 31 else TEAL, 50 + n
    return None


def load_items(path, today):
    raw = json.load(open(path, encoding="utf-8"))
    posted = set()
    if os.path.exists(POSTED_IDS):
        posted = {l.strip() for l in open(POSTED_IDS, encoding="utf-8") if l.strip()}
    ok, check = [], []
    for it in raw.get("items", []):
        st = status(it, today)
        if not st or not it.get("name"):
            continue
        it["_st"] = st
        if not it.get("verified"):
            check.append(it)
            continue
        if item_id(it) in posted and not (st[3] == ORANGE and st[4] <= REMIND_DAYS):
            continue   # 이미 올렸고 마감 임박도 아니면 이번엔 뺌
        ok.append(it)
    ok.sort(key=lambda x: x["_st"][4])
    return raw, ok[:MAX_ITEMS], check


def wwrap(d, text, font, width, max_lines):
    """띄어쓰기 단위 줄바꿈 (한 단어가 너무 길면 글자 단위)"""
    lines, cur = [], ""
    for w in (text or "").split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width:
            cur = t
            continue
        if cur:
            lines.append(cur)
        cur = w
        if d.textlength(w, font=font) > width:
            part = sd.wrap(d, w, font, width, max_lines)
            lines += part[:-1]
            cur = part[-1] if part else ""
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip()[:-1] + "…"
    return lines


def footer(d, today, src):
    d.line([(70, 1225), (W - 70, 1225)], fill=(230, 222, 205), width=2)
    d.text((70, 1250), "@sincheong.run.kr", font=sd.f(30, False), fill=TEAL)
    d.text((W - 70, 1246), f"출처: {src[:22]}", font=sd.f(24, False), fill=GRAY, anchor="ra")
    d.text((W - 70, 1282), f"{today.month}.{today.day} 기준 · 신청 전 공식 공고 확인", font=sd.f(22, False), fill=GRAY, anchor="ra")


def card_cover(items, today, path, pill_text="토요일 · 여행·혜택 지원금", line1="여행 경비", line2="돌려받기",
               sub="지금 챙길 지원", src="각 기관 공식 공고"):
    if cover_v2 and cover_v2.ON:
        try:
            label = ""
            if items:
                label = f"{items[0]['_st'][2]}  {items[0]['name']}"
            img = cover_v2.sincheong(
                sd.f, pill_text, line1, line2, f"{sub} {len(items)}가지 · {md(today)} 기준",
                lambda d: footer(d, today, src), label=label,
                art=(lambda ph, box: card_art.thumb(ph, COVER_ART, box, r=0, **card_art.SINCHEONG)) if card_art else None)
            img.save(path)
            return
        except Exception as ex:
            import traceback; traceback.print_exc()
            print(f"[표지 v2 실패 → 예전 표지] {ex}")
    img = Image.new("RGB", (W, H), CREAM)
    d = ImageDraw.Draw(img)
    sd.pill(d, 70, 80, pill_text, TEAL, WHITE, size=30)
    d.text((70, 170), line1, font=sd.f(92), fill=INK)
    d.text((70, 285), line2, font=sd.f(118), fill=INK)
    d.text((72, 445), f"{sub} {len(items)}가지 · {md(today)} 기준", font=sd.f(40, False), fill=GRAY)
    y = 540
    rows = items
    if card_art:
        card_art.thumb(img, COVER_ART, (70, 520, W - 70, 780), r=30, **card_art.SINCHEONG)
        d = ImageDraw.Draw(img)
        y, rows = 805, items[:3]
    for it in rows:
        head, when, dlab, col, _ = it["_st"]
        d.rounded_rectangle([70, y, W - 70, y + 92], radius=24, fill=WHITE)
        d.rounded_rectangle([90, y + 18, 250, y + 74], radius=28, fill=col)
        d.text((170, y + 46), dlab, font=sd.f(30), fill=WHITE, anchor="mm")
        ln = sd.wrap(d, it["name"], sd.f(36), W - 70 - 280 - 30, 1)
        d.text((280, y + 24), ln[0] if ln else "", font=sd.f(36), fill=INK)
        y += 110
    d.text((W - 70, 1170), "옆으로 넘겨서 확인 →", font=sd.f(34), fill=TEAL, anchor="ra")
    footer(d, today, src)
    img.save(path)


def row(d, y, label, value, accent=INK, lines=2):
    d.text((110, y + 4), label, font=sd.f(30, False), fill=GRAY)
    ls = wwrap(d, value, sd.f(36), 620, lines)
    for i, ln in enumerate(ls):
        d.text((300, y + i * 46), ln, font=sd.f(36), fill=accent)
    return y + 46 * len(ls) + 34


def card_detail(it, idx, total, today, path):
    img = Image.new("RGB", (W, H), CREAM)
    d = ImageDraw.Draw(img)
    d.text((70, 82), f"{idx:02d} / {total:02d}", font=sd.f(32), fill=TEAL)
    x = 250
    for b in [KINDS.get(it.get("kind"), it.get("kind")), it.get("region")]:
        if b and x < W - 260:
            x = sd.pill(d, x, 74, b, TEAL_L, TEAL) + 12
    y = 160
    tw_ = W - 140
    if card_art:
        card_art.thumb(img, ART_OF_KIND.get(it.get("kind"), "money"), (W - 70 - 200, 150, W - 70, 350), **card_art.SINCHEONG,
                       name=f"{it.get('name', '')} {it.get('region', '')}", font=sd.f(22, False), account="sincheong")
        d = ImageDraw.Draw(img)
        tw_ = W - 140 - 220
    if it.get("org"):
        d.text((72, y), sd.wrap(d, it["org"][:30], sd.f(36, False), tw_, 1)[0], font=sd.f(36, False), fill=GRAY)
        y += 56
    for ln in wwrap(d, it["name"], sd.f(62), tw_, 2):
        d.text((70, y), ln, font=sd.f(62), fill=INK)
        y += 78
    y = max(y + 20, 380)

    head, when, dlab, col, _ = it["_st"]
    d.rounded_rectangle([70, y, W - 70, y + 180], radius=28, fill=col)
    d.text((120, y + 26), head, font=sd.f(32, False), fill=WHITE)
    d.text((120, y + 72), when, font=sd.f(60), fill=WHITE)
    d.rounded_rectangle([W - 270, y + 45, W - 110, y + 135], radius=45, fill=WHITE)
    d.text((W - 190, y + 90), dlab, font=sd.f(42), fill=col, anchor="mm")
    y += 215

    d.rounded_rectangle([70, y, W - 70, 1195], radius=28, fill=WHITE)
    y += 36
    if it.get("amount"):
        y = row(d, y, "혜택", it["amount"], ORANGE)
    if it.get("who") and y < 1000:
        y = row(d, y, "대상", it["who"], TEAL)
    if it.get("how") and y < 1050:
        y = row(d, y, "신청", it["how"])
    u = pd(it.get("use_end"))
    if u and y < 1110 and "사용" not in head:
        row(d, y, "사용 기한", md(u), INK, 1)
    src = ((it.get("sources") or [{}])[0].get("name") or "공식 공고")
    footer(d, today, src)
    img.save(path)


def caption(items, today):
    lines = [f"💸 여행 경비, 돌려받을 수 있어요 — 지금 챙길 지원 {len(items)}가지", f"({md(today)} 기준)", ""]
    for i, it in enumerate(items, 1):
        head, when, dlab, _, _ = it["_st"]
        lines.append(f"{i}. {it['name']}")
        info = " · ".join(x for x in [it.get("amount"), f"{head.split(' · ')[-1]} {when}"] if x)
        lines.append(f"   ✅ {info}")
    lines += [
        "",
        "🔗 기관별 공식 신청 바로가기는 프로필 링크에",
        "📌 출처: 각 기관 공식 공고 (문화체육관광부·한국관광공사·지자체 등)",
        "※ 예산이 다 쓰이면 일찍 마감될 수 있어요. 신청 전 공식 공고를 꼭 확인하세요.",
        "",
        TAGS,
    ]
    return "\n".join(lines)[:2100]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--out", default=OUT_ROOT)
    a = ap.parse_args()

    sd.FONT_B, sd.FONT_R = sd.find_fonts()
    if not a.data and os.path.isdir(os.path.join(LINK_REPO, ".git")):
        subprocess.run(["git", "-C", LINK_REPO, "pull", "-q"], capture_output=True)
    path = os.path.expanduser(a.data) if a.data else latest_data()
    today = dt.datetime.now()
    post_day = today + dt.timedelta(days=(5 - today.weekday()) % 7)   # 게시일 = 이번 토요일 (D-day도 이 날 기준)
    raw, ok, check = load_items(path, post_day)
    gen = pd(raw.get("generated_at"))
    if gen and (today - gen).days > 7 and not a.data:
        print(f"[끝] 최신 조사 데이터가 아니에요 ({os.path.basename(path)})")
        sys.exit(3)
    print(f"[데이터] {os.path.basename(path)} · 카드에 {len(ok)}건 · 확인 필요 {len(check)}건")
    if len(ok) < 2:
        print("[끝] 올릴 항목이 2개 미만이에요")
        sys.exit(3)

    out = os.path.join(a.out, f"{post_day:%Y-%m-%d}-benefit")
    os.makedirs(out, exist_ok=True)
    for old in glob.glob(os.path.join(out, "[0-9][0-9].png")):
        os.remove(old)
    files = [os.path.join(out, "01.png")]
    card_cover(ok, post_day, files[0])
    for i, it in enumerate(ok, 1):
        p = os.path.join(out, f"{i + 1:02d}.png")
        card_detail(it, i, len(ok), post_day, p)
        files.append(p)
    cap = caption(ok, post_day)
    open(os.path.join(out, "caption.txt"), "w", encoding="utf-8").write(cap)
    json.dump({"theme": "benefit", "label": "여행·혜택 지원금", "date": f"{post_day:%Y-%m-%d}", "source_file": path,
               "items": [{**{k: v for k, v in it.items() if not k.startswith("_")},
                          "type": "benefit", "date": it.get("apply_start") or "",
                          "end": it.get("apply_end") or it.get("use_end") or "",
                          "place": " · ".join(x for x in [it.get("org"), it.get("region")] if x),
                          "SVCID": item_id(it)} for it in ok]},
              open(os.path.join(out, "data.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[저장] {out} (카드 {len(files)}장, 캡션 {len(cap)}자)")

    if not a.no_send:
        note = ""
        if check:
            note = "\n\n⚠️ 확인 필요(카드 제외):\n" + "\n".join(f"- {c.get('name', '?')}" for c in check[:10])
        tag = f"{post_day:%Y-%m-%d}"
        buttons = None
        try:
            import tg_approve
            tg_approve.mark_pending("sincheong_benefit", tag)
            buttons = sd.approve_buttons("sincheong_benefit", tag)
        except ImportError:
            print("[경고] ~/tg_approve.py 없음 → 버튼 없이 보냄")
        msg = ("괜찮으면 맨 아래 [✅ 게시 승인] 버튼 → 토 08:00 게시\n(PC에서는: ssh note20 \"touch ~/sincheong/APPROVE_benefit\")"
               + note + "\n\n" + cap)
        sd.tg_send(sd.load_env("~/.pajutalk.env"), files, msg, buttons=buttons,
                   head="[신청런 토요일 미리보기 · 승인 필요]")


if __name__ == "__main__":
    main()
