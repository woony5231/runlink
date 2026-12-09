# -*- coding: utf-8 -*-
"""
장소 이름 -> 한국관광공사 TourAPI(KorService2) 사진 찾기 -> 공공누리 제1유형(Type1)만 저장.

- 키: ~/.pajutalk.env 의 TOURAPI_KEY (공공데이터포털 '디코딩' 키 권장. 인코딩 키도 자동 처리)
- 제1유형이 아니거나 저작권 유형 값이 없는 사진은 쓰지 않음 (모르면 안 씀)
- 받은 사진은 픽셀만 새로 저장 -> EXIF/IPTC/XMP/C2PA 메타데이터 제거
- 저장 위치: ~/pajutalk/photos/<contentid>.jpg  (다음엔 다시 안 받음)

실행:  python paju_photo_fetch.py sample_data.json      -> sample_data.real.json 생성 후 카드 렌더
      python paju_photo_fetch.py --test 마장호수        -> 사진 검색 결과만 확인
키 값은 화면/로그에 절대 출력하지 않음.
"""
import json, os, sys, io, subprocess, urllib.parse, urllib.request
from PIL import Image

BASE = "https://apis.data.go.kr/B551011/KorService2"
HOME = os.path.expanduser("~")
PHOTO_DIR = os.path.join(HOME, "pajutalk", "photos")
CREDIT = "사진: 한국관광공사 (공공누리 제1유형)"


def load_key():
    key = os.environ.get("TOURAPI_KEY")
    if not key:
        try:
            for line in open(os.path.join(HOME, ".pajutalk.env"), encoding="utf-8"):
                line = line.strip()
                if line.startswith("TOURAPI_KEY="):
                    key = line.split("=", 1)[1].strip().strip('"').strip("'")
        except FileNotFoundError:
            pass
    if not key:
        sys.exit("TOURAPI_KEY 가 ~/.pajutalk.env 에 없어요")
    if "%" in key:                      # 인코딩 키를 넣은 경우
        key = urllib.parse.unquote(key)
    return key


def call(op, key, **params):
    q = {"serviceKey": key, "MobileOS": "ETC", "MobileApp": "pajutalk", "_type": "json",
         "numOfRows": 20, "pageNo": 1}
    q.update(params)
    url = f"{BASE}/{op}?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"User-Agent": "pajutalk"})
    raw = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
    try:
        js = json.loads(raw)
    except ValueError:
        # 키 오류 등은 XML로 옴. 키가 섞이지 않게 앞부분만 보여줌
        raise RuntimeError(f"{op} 응답이 JSON이 아님: {raw[:200]}")
    hdr = js.get("response", {}).get("header", {})
    if hdr.get("resultCode") not in ("0000", "00", None):
        raise RuntimeError(f"{op} 오류: {hdr}")
    items = js.get("response", {}).get("body", {}).get("items") or {}
    items = items.get("item", []) if isinstance(items, dict) else []
    return items if isinstance(items, list) else [items]


def find_place(name, key, search=None):
    """이름으로 검색해서 주소에 '파주'가 들어간 장소.
    전체 이름으로 못 찾으면 짧은 이름(예: '임진각')으로 다시 찾되,
    엉뚱한 곳(예: '임진각 수풀누리')이 걸리지 않게 제목에 이름의 단어가 모두 들어간 것만 인정."""
    words = [w for w in name.split() if w]
    def paju(items):
        return [it for it in items if "파주" in (it.get("addr1", "") + it.get("addr2", ""))]
    def same_place(title):
        t = title.replace(" ", "")
        return name.replace(" ", "") in t or all(w in t for w in words)
    # 1) 직접 지정한 검색어 / 전체 이름
    for kw in [search, name]:
        if kw:
            hit = paju(call("searchKeyword2", key, keyword=kw))
            if hit:
                return hit[0]
    # 2) 띄어쓰기 없앤 이름, 첫 단어 -> 제목이 같은 장소인지 확인
    for kw in dict.fromkeys([name.replace(" ", ""), words[0]]):
        for it in paju(call("searchKeyword2", key, keyword=kw)):
            if same_place(it.get("title", "")):
                print(f"  ('{kw}'(으)로 찾음: {it.get('title')})")
                return it
    return None


def type1_photos(place, key):
    """제1유형 사진 URL 목록 (대표사진 + 추가사진)."""
    urls = []
    if place.get("firstimage") and place.get("cpyrhtDivCd") == "Type1":
        urls.append(place["firstimage"])
    try:
        for im in call("detailImage2", key, contentId=place["contentid"], imageYN="Y"):
            if im.get("cpyrhtDivCd") == "Type1" and im.get("originimgurl"):
                urls.append(im["originimgurl"])
    except Exception as e:
        print("  추가사진 조회 실패:", e)
    seen, out = set(), []
    for u in urls:
        if u not in seen:
            seen.add(u); out.append(u)
    return out


def download_clean(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": "pajutalk"})
    data = urllib.request.urlopen(req, timeout=30).read()
    src = Image.open(io.BytesIO(data)).convert("RGB")
    clean = Image.new("RGB", src.size)
    clean.paste(src)                    # 픽셀만 -> 메타데이터 없음
    clean.save(path, "JPEG", quality=92)
    return clean.size


def get_photo(name, key, search=None):
    os.makedirs(PHOTO_DIR, exist_ok=True)
    place = find_place(name, key, search)
    if not place:
        print(f"- {name}: 관광공사에 파주 장소로 없음 -> 그림 카드")
        return None
    cid = place["contentid"]
    path = os.path.join(PHOTO_DIR, f"{cid}.jpg")
    if os.path.exists(path):
        print(f"- {name}: 저장된 사진 사용 ({cid})")
        return path
    urls = type1_photos(place, key)
    if not urls:
        print(f"- {name}: 제1유형 사진 없음 (제3유형 등은 안 씀) -> 그림 카드")
        return None
    size = download_clean(urls[0], path)
    print(f"- {name}: 제1유형 사진 저장 {size} ({cid}, 후보 {len(urls)}장)")
    return path


def main():
    key = load_key()
    if len(sys.argv) > 2 and sys.argv[1] == "--test":
        get_photo(sys.argv[2], key)
        return
    src = sys.argv[1] if len(sys.argv) > 1 else "sample_data.json"
    data = json.load(open(src, encoding="utf-8"))
    for p in data["places"]:
        try:
            path = get_photo(p["name"], key, p.get("search"))
        except Exception as e:
            print(f"- {p['name']}: 실패 {e}")
            path = None
        if path:
            p["photo"], p["credit"] = path, CREDIT
    dst = src.replace(".json", ".real.json")
    json.dump(data, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    out = os.path.join(HOME, "pajutalk", "photo_sample")
    here = os.path.dirname(os.path.abspath(__file__))
    subprocess.run([sys.executable, os.path.join(here, "paju_photo_card.py"), dst, out, "--real"], check=True)


if __name__ == "__main__":
    main()
