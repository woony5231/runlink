#!/usr/bin/env python3
"""랭킹 게시물 시험: 카드 만들기 → 텔레그램 미리보기로 바로 받기 (게시 아님)

실행:  python ~/rank_try/rank_test.py   (랭킹 파일 4개를 ~/rank_try 에 두고 실행, 기존 파일은 안 건드림)
- 시험 폴더 ~/card_test 를 비우고 새로 만듦 (실제 게시 폴더는 건드리지 않음, --no-send)
- 이번에 새로 만든 파일만 보냄: 움직이는 표지(01.mp4) → 그림 카드(01~04.png)
- 예시 데이터로 디자인만 보려면:  python rank_test.py --sample
"""
import datetime as dt, glob, os, shutil, subprocess, sys, time

HOME = os.path.expanduser("~")
TEST = os.path.join(HOME, "card_test")


def env():
    e = {}
    for line in open(os.path.join(HOME, ".pajutalk.env"), encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            e[k.strip()] = v.strip().strip('"').strip("'")
    return e


def send(e, method, field, path, caption):
    import requests
    tok, chat = e.get("TG_TOKEN"), e.get("TG_CHAT_ID")
    if not tok or not chat:
        print("[건너뜀] ~/.pajutalk.env 에 TG_TOKEN/TG_CHAT_ID 없음"); return
    with open(path, "rb") as fh:
        r = requests.post(f"https://api.telegram.org/bot{tok}/{method}",
                          data={"chat_id": chat, "caption": caption[:1000]}, files={field: fh}, timeout=120)
    print("  [텔레그램]", os.path.basename(path), "보냄" if r.ok else f"실패 {r.status_code} {r.text[:200]}")


def main():
    shutil.rmtree(TEST, ignore_errors=True)
    os.makedirs(TEST, exist_ok=True)
    start = time.time() - 1
    here = os.path.dirname(os.path.abspath(__file__))   # openrun_rank.py 가 있는 폴더
    cmd = [sys.executable, os.path.join(here, "openrun_rank.py"), "--no-send", "--out", TEST] + (["--sample"] if "--sample" in sys.argv else [])
    res = subprocess.run(cmd, cwd=HOME, capture_output=True, text=True)
    out = (res.stdout + res.stderr).strip()
    print(out[-2000:])
    e = env()
    files = sorted(p for p in glob.glob(os.path.join(TEST, "*", "*")) if os.path.getmtime(p) >= start)
    if not any(p.endswith((".mp4", ".png")) for p in files):
        last = out.splitlines()[-1] if out else "출력 없음"
        import requests
        requests.post(f"https://api.telegram.org/bot{e.get('TG_TOKEN')}/sendMessage",
                      data={"chat_id": e.get("TG_CHAT_ID"), "text": f"[랭킹 시험] 결과 없음: {last[:300]}"}, timeout=30)
        return
    now = dt.datetime.now()
    for p in files:
        cap = f"[오픈런 랭킹 시험] {os.path.basename(p)} · {dt.datetime.fromtimestamp(os.path.getmtime(p)):%m-%d %H:%M:%S} 생성 (게시 아님)"
        if p.endswith(".mp4"):
            send(e, "sendVideo", "video", p, cap)
        elif p.endswith(".png"):
            send(e, "sendPhoto", "photo", p, cap)
    capf = [p for p in files if p.endswith("caption.txt")]
    if capf:
        import requests
        requests.post(f"https://api.telegram.org/bot{e.get('TG_TOKEN')}/sendMessage",
                      data={"chat_id": e.get("TG_CHAT_ID"), "text": "[캡션 미리보기]\n" + open(capf[0], encoding="utf-8").read()[:3500]}, timeout=30)
    print(f"[끝] {now:%H:%M} 시험 파일 {len(files)}개 처리")


if __name__ == "__main__":
    main()
