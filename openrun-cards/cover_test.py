#!/usr/bin/env python3
"""표지 시험 한 번에: 시험 카드 만들기 → 표지(01.png)를 텔레그램 미리보기로 바로 받기

실행:  cd ~ && python cover_test.py
- 시험 폴더 ~/card_test 를 비우고 새로 만듦 (실제 게시 폴더·posted.json 은 건드리지 않음, 모두 --no-send)
- 이번 실행에서 새로 만든 표지만 보냄 (예전 파일이 섞일 수 없음)
- 사진 설명에 계정 · 주제 · 만든 시각이 들어감
- 파주톡까지 보려면:  python cover_test.py --paju   (파주톡은 --out 옵션이 없어 ~/pajutalk/out/오늘/ 에 만들어짐, 게시는 안 함)
"""
import datetime as dt, glob, json, os, shutil, subprocess, sys, time

HOME = os.path.expanduser("~")
TEST = os.path.join(HOME, "card_test")
RUNS = [  # (계정, 주제, 명령)
    ("신청런", "주간 강좌·문화행사", ["sincheong_daily.py", "--no-send", "--theme", "weekly", "--out", TEST]),
    ("신청런", "아이 체험", ["sincheong_daily.py", "--no-send", "--theme", "kids", "--out", TEST]),
    ("신청런", "마감 임박 지원금(gov24)", ["sincheong_gov24.py", "--no-send", "--out", TEST]),
    ("오픈런", "팝업스토어", ["openrun_popup.py", "--no-send", "--only", "popup", "--out", TEST]),
    ("오픈런", "축제·마켓", ["openrun_popup.py", "--no-send", "--only", "festival", "--out", TEST]),
    ("오픈런", "예약·티켓", ["openrun_popup.py", "--no-send", "--only", "ticket", "--out", TEST]),
    ("오픈런", "이번 주 개막 공연", ["openrun_daily.py", "--no-send", "--out", TEST]),
]


def env():
    e = {}
    p = os.path.join(HOME, ".pajutalk.env")
    for line in open(p, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            e[k.strip()] = v.strip().strip('"').strip("'")
    return e


def send_photo(e, path, caption):
    import requests
    tok, chat = e.get("TG_TOKEN"), e.get("TG_CHAT_ID")
    if not tok or not chat:
        print("[건너뜀] ~/.pajutalk.env 에 TG_TOKEN/TG_CHAT_ID 없음"); return
    with open(path, "rb") as fh:
        r = requests.post(f"https://api.telegram.org/bot{tok}/sendPhoto",
                          data={"chat_id": chat, "caption": caption[:1000]}, files={"photo": fh}, timeout=60)
    print("  [텔레그램]", "보냄" if r.ok else f"실패 {r.status_code}")


def send_text(e, text):
    import requests
    tok, chat = e.get("TG_TOKEN"), e.get("TG_CHAT_ID")
    if tok and chat:
        requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", data={"chat_id": chat, "text": text}, timeout=30)


def main():
    shutil.rmtree(TEST, ignore_errors=True)
    os.makedirs(TEST, exist_ok=True)
    runs = list(RUNS)
    if "--paju" in sys.argv:
        runs.append(("파주톡", "목요일 나들이", ["paju_daily.py", "--no-send", "--day", "목"]))
    e = env()
    send_text(e, f"[표지 시험 시작] {dt.datetime.now():%m-%d %H:%M} · {len(runs)}개 (게시 아님)")
    for acc, theme, cmd in runs:
        start = time.time() - 1
        print(f"\n=== {acc} · {theme} ===")
        res = subprocess.run([sys.executable] + cmd, cwd=HOME, capture_output=True, text=True)
        out = (res.stdout + res.stderr).strip()
        print(out[-1500:])
        if acc == "파주톡":
            cands = glob.glob(os.path.join(HOME, "pajutalk", "out", "*", "01.png"))
        else:
            cands = glob.glob(os.path.join(TEST, "*", "01.png"))
        new = [p for p in cands if os.path.getmtime(p) >= start]
        v2 = "예전 표지(v2 실패)" if "표지 v2 실패" in out else "v2"
        if not new:
            last = out.splitlines()[-1] if out else "출력 없음"
            send_text(e, f"[{acc} · {theme}] 표지 없음: {last[:300]}")
            continue
        for p in new:
            made = dt.datetime.fromtimestamp(os.path.getmtime(p))
            send_photo(e, p, f"[{acc} · {theme}] {made:%m-%d %H:%M:%S} 생성 · {v2}\n{os.path.basename(os.path.dirname(p))}")
    send_text(e, "[표지 시험 끝]")


if __name__ == "__main__":
    main()
