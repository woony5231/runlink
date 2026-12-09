"""오픈런 랭킹 — 움직이는 표지(MP4) 만들기

막대가 5위부터 1위까지 차례로 차오르는 랭킹 차트 (뮤지컬 → 연극 → 콘서트 순서로 바뀜)
- 그림은 전부 PIL로 직접 그림 (AI 영상·AI 이미지 안 씀)
- 프레임을 파일로 만들지 않고 ffmpeg 에 바로 넣음 (노트20 저장공간 아낌)
- ffmpeg 저장 때 메타데이터 지움(-map_metadata -1, bitexact) · 인스타 규격: H.264 + yuv420p + AAC(무음) + faststart, 4:5, 30fps
- 막대 길이는 순위를 보여주는 표시일 뿐 실제 예매 수가 아님 (KOPIS 예매상황판은 순위만 줌) → 영상에도 적어 둠
"""
import os
import subprocess

from PIL import Image, ImageDraw

W, H, FPS = 1080, 1350, 30
SEG = 4.2          # 장르 하나 보여주는 시간(초)
INTRO = 0.6        # 처음 제목 나오는 시간
HOLD = 1.6         # 마지막 멈춤


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def mix(c1, c2, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


class Painter:
    def __init__(self, od, cover_v2, card_art, data, genres, st, ed, area, today, basis):
        self.od, self.cv, self.ca = od, cover_v2, card_art
        self.f = od.f
        self.jua = lambda s: cover_v2._title_font("Jua-Regular.ttf", s, lambda z: od.f(z))
        self.data, self.st, self.ed, self.area, self.today = data, st, ed, area, today
        self.genres = [g for g in genres if data.get(g[0])]
        self.basis = basis
        self.bg = self._background()
        self.thumbs = {g[0]: [self._thumb(r, g[2]) for r in data[g[0]]] for g in self.genres}
        self.used_poster = False

    # ---- 한 번만 그리는 것 ----
    def _background(self):
        od, f = self.od, self.f
        img = od.vgrad(od.NAVY, od.NAVY2)
        d = ImageDraw.Draw(img)
        tag = f"RANKING · {self.area}"
        tw = d.textlength(tag, font=f(30))
        d.rounded_rectangle([60, 50, 100 + tw, 106], radius=28, fill=od.PINK)
        d.text((80, 78), tag, font=f(30), fill="white", anchor="lm")
        d.text((W - 60, 78), "WEEKLY", font=f(30), fill=od.LIME, anchor="rm")
        d.text((W / 2, 1210), "막대 길이는 순위 표시예요 (예매 수 아님) · 옆으로 넘겨서 자세히 →",
               font=f(24, False), fill=od.GRAY, anchor="mm")
        od.footer(d, self.today)
        return img

    def _thumb(self, r, kind):
        w, h = 84, 112
        if self.ca and r.get("poster"):
            p = self.ca.fetch_image(r["poster"])
            if p:
                try:
                    self.used_poster = True
                    return self.ca._clean_photo(p, w, h)
                except Exception:
                    pass
        if self.ca:
            return self.ca.draw_art(kind, w, h, **self.ca.OPENRUN)
        return Image.new("RGB", (w, h), self.od.CHIP)

    # ---- 프레임마다 ----
    def frame(self, t):
        od, f = self.od, self.f
        img = self.bg.copy()
        d = ImageDraw.Draw(img)
        # 제목 (처음에 아래에서 올라옴)
        k = ease(t / INTRO)
        ty = 190 + (1 - k) * 40
        self.cv._stroked(d, (W / 2, ty), "이번 주 예매 TOP 5", self.jua(104), od.LIME, od.NAVY, 9)
        d.text((W / 2, 280), self.basis + (" · 포스터 출처: KOPIS" if self.used_poster else ""),
               font=f(28, False), fill=(210, 215, 240), anchor="mm")
        # 지금 보여줄 장르
        tt = max(0.0, t - INTRO)
        gi = min(int(tt // SEG), len(self.genres) - 1)
        lt = tt - gi * SEG
        # 장르 탭
        tabs = [g[0] for g in self.genres]
        tf = f(34)
        widths = [d.textlength(x, font=tf) + 60 for x in tabs]
        x = (W - sum(widths) - 24 * (len(tabs) - 1)) / 2
        for i, (name, wd) in enumerate(zip(tabs, widths)):
            col = self.genres[i][3]
            if i == gi:
                d.rounded_rectangle([x, 330, x + wd, 394], radius=32, fill=col)
                d.text((x + wd / 2, 362), name, font=tf, fill=od.NAVY, anchor="mm")
            else:
                d.rounded_rectangle([x, 330, x + wd, 394], radius=32, outline=(90, 100, 160), width=3)
                d.text((x + wd / 2, 362), name, font=tf, fill=od.GRAY, anchor="mm")
            x += wd + 24
        self._chart(img, d, gi, lt)
        return img

    def _chart(self, img, d, gi, lt):
        od, f = self.od, self.f
        name, _, kind, color = self.genres[gi]
        rows = self.data[name]
        n = len(rows)
        top, rowh = 430, 150
        bx0, bmax = 300, W - 70 - 300 - 70   # 오른쪽에 "1위" 글자 자리
        fade_out = ease((lt - (SEG - 0.25)) / 0.25) if gi < len(self.genres) - 1 else 0
        for i, r in enumerate(rows):
            order = n - 1 - i                       # 5위가 먼저, 1위가 마지막
            start = 0.25 + order * 0.5
            p = ease((lt - start) / 0.55)
            if p <= 0:
                continue
            p = p * (1 - fade_out)
            y = top + i * rowh
            slide = int((1 - p) * 60)
            # 순위 동그라미
            medal = {1: (255, 205, 70), 2: (215, 222, 240), 3: (230, 150, 90)}.get(r["rank"])
            cx, cy = 115 - slide, y + 62
            if medal:
                d.ellipse([cx - 42, cy - 42, cx + 42, cy + 42], fill=mix(od.NAVY, medal, p))
                d.text((cx, cy + 2), str(r["rank"]), font=f(48), fill=od.NAVY, anchor="mm")
            else:
                d.ellipse([cx - 42, cy - 42, cx + 42, cy + 42], outline=mix(od.NAVY, (90, 100, 160), p), width=4)
                d.text((cx, cy + 2), str(r["rank"]), font=f(46), fill=mix(od.NAVY, (255, 255, 255), p), anchor="mm")
            # 포스터(또는 그림) 작은 칸
            th = self.thumbs[name][i]
            if p > 0.05:
                m = Image.new("L", th.size, 0)
                ImageDraw.Draw(m).rounded_rectangle([0, 0, th.width - 1, th.height - 1], 10, fill=int(255 * p))
                img.paste(th, (186 - slide, y + 6), m)
            # 공연 이름
            tf = f(36)
            title = self.cv._one_line(d, r["title"], tf, W - 70 - bx0)
            d.text((bx0, y + 8), title, font=tf, fill=mix(od.NAVY, (255, 255, 255), p))
            # 막대: 1위가 가장 길게 (순위 표시)
            full = bmax * (1 - (r["rank"] - 1) * 0.15)
            bw = max(10, full * p)
            bc = color if r["rank"] == 1 else mix(color, od.CHIP, 0.35 + 0.08 * (r["rank"] - 2))
            d.rounded_rectangle([bx0, y + 62, bx0 + bw, y + 108], radius=23, fill=mix(od.NAVY, bc, p))
            # 공연장 (막대 안쪽, 공간 있을 때)
            if p > 0.9 and r.get("place"):
                pf = f(24)
                pl = self.cv._one_line(d, r["place"], pf, max(0, bw - 40))
                if len(pl) > 2:
                    d.text((bx0 + 20, y + 85), pl, font=pf, fill=od.NAVY, anchor="lm")
            # 1위 반짝 (다 차오른 뒤)
            if r["rank"] == 1 and lt > start + 0.55 and fade_out == 0:
                k = (lt - start - 0.55) * 2.5
                if k < 1.2:
                    a = int(255 * max(0, 1 - abs(k - 0.4) * 1.8))
                    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                    ImageDraw.Draw(ov).rounded_rectangle([bx0 - 8, y + 54, bx0 + bw + 8, y + 116], radius=31,
                                                         outline=(255, 255, 255, a), width=5)
                    img.paste(ov, (0, 0), ov)
                    d = ImageDraw.Draw(img)
                d.text((bx0 + bw + 16, y + 85), "1위", font=f(30), fill=(255, 205, 70), anchor="lm")

    def total(self):
        return INTRO + SEG * len(self.genres) + HOLD


def make(painter, out_mp4, still_png=None):
    total = painter.total()
    n = int(total * FPS)
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
           "-shortest", "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-preset", "medium", "-crf", "20",
           "-c:a", "aac", "-b:a", "128k",
           "-map_metadata", "-1", "-map_chapters", "-1", "-fflags", "+bitexact",
           "-flags:v", "+bitexact", "-flags:a", "+bitexact",
           "-movflags", "+faststart", out_mp4]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    last = None
    for i in range(n):
        last = painter.frame(i / FPS)
        pr.stdin.write(last.tobytes())
    pr.stdin.close()
    if pr.wait() != 0:
        raise RuntimeError("ffmpeg 실패")
    if still_png and last is not None:
        # 마지막 장면을 그림으로도 저장 (영상 못 올릴 때 표지로 씀)
        Image.frombytes("RGB", last.size, last.tobytes()).save(still_png)
    return out_mp4
