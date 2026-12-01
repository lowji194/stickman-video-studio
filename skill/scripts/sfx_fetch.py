# -*- coding: utf-8 -*-
"""
Tìm và tải hiệu ứng âm thanh từ myinstants.com
==============================================
search(q)            -> [{"name", "slug", "url"}]   (theo thứ tự phổ biến của trang)
download(url, path)  -> tải mp3 gốc rồi chuẩn hoá: cắt khoảng lặng đầu/cuối, đưa về cùng độ to,
                        giới hạn độ dài, ghi mp3 48 kHz stereo. Trả về {"path", "duration"}.

Trang không có API: đọc HTML, lấy đường dẫn trong onclick="play('/media/sounds/x.mp3', ...)".

Dùng thử:  python sfx_fetch.py "vine boom"
"""
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

import imageio_ffmpeg

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
BASE = "https://www.myinstants.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
TARGET_RMS_DB = -18.0       # mọi tiếng về cùng độ to (đo RMS phần có tiếng)
PEAK_DB = -1.0              # nhưng đỉnh không vượt -1 dBFS
MAX_SEC = 12.0              # tiếng dài hơn bị cắt (kèm mờ dần) — sfx chỉ điểm xuyết

_ITEM = re.compile(
    r"""onclick="play\('(?P<url>/media/sounds/[^']+)'[^"]*"[^>]*>.*?"""
    r"""<a href="/[a-z]{2}/instant/(?P<slug>[^/"]+)/"[^>]*class="instant-link[^"]*">(?P<name>[^<]*)</a>""",
    re.S)


class FetchError(Exception):
    pass


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except Exception as exc:  # mạng / 404 / timeout
        raise FetchError("Không tải được %s: %s" % (url, exc)) from exc


def parse(page_html):
    out, seen = [], set()
    for m in _ITEM.finditer(page_html):
        url = BASE + m.group("url")
        if url in seen:
            continue
        seen.add(url)
        out.append({"name": html.unescape(m.group("name")).strip(),
                    "slug": m.group("slug"), "url": url})
    return out


def search(q, page=1):
    """Tìm theo tên. Trang trả ~36 kết quả mỗi trang."""
    qs = urllib.parse.urlencode({"name": q, "page": page} if page > 1 else {"name": q})
    return parse(_get("%s/en/search/?%s" % (BASE, qs)).decode("utf-8", "ignore"))


_GOOD = ("sound", "sfx", "effect", "tiếng", "realistic")
_BAD = ("song", "rap", "remix", "phonk", "music", "nhạc", "theme", "ost", "autotune", "bass", "earrape",
        "loud", "edit", "full", "ringtone", "lyrics", "cover")


def _words(s):
    import unicodedata
    s = unicodedata.normalize("NFC", s).lower()
    return set(re.findall(r"\w+", s))


def rank(q, hits):
    """Xếp kết quả tìm cho một truy vấn tự động: tên phải chứa từ của truy vấn; ưu tiên tên kiểu hiệu ứng,
    tránh bài hát / remix; giữ thứ tự phổ biến của trang khi ngang điểm. Bỏ kết quả không khớp từ nào."""
    qw = _words(q) - set(_GOOD) - {"of", "the", "a", "con", "cái"}
    need = max(1, (len(qw) + 1) // 2)              # khớp ít nhất nửa số từ có nghĩa của truy vấn
    out = []
    for i, h in enumerate(hits):
        nw = _words(h["name"])
        hit = len(qw & nw)
        if hit < need:
            continue
        score = hit * 3 - i * 0.4
        score += 1.5 * any(w in h["name"].lower() for w in _GOOD)
        score -= 4 * len(nw & set(_BAD))
        out.append((score, i, h))
    return [h for _, _, h in sorted(out, key=lambda x: (-x[0], x[1]))]


def auto_download(q, dst, max_sec=8.0, tries=3):
    """Tìm q, tải ứng viên tốt nhất (thử tối đa `tries` ứng viên). Trả về (kết quả tìm, {"path", "duration"})."""
    last = None
    for h in rank(q, search(q))[:tries]:
        try:
            return h, download(h["url"], dst, max_sec=max_sec, max_raw=15.0)
        except FetchError as exc:
            last = exc
    raise last or FetchError("Không có kết quả khớp \"%s\"" % q)


def trending(region="vn", page=1):
    """Danh sách phổ biến theo vùng (mặc định Việt Nam)."""
    url = "%s/en/index/%s/" % (BASE, region) + ("?page=%d" % page if page > 1 else "")
    return parse(_get(url).decode("utf-8", "ignore"))


def _run(cmd):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r.returncode != 0:
        raise FetchError("ffmpeg lỗi: " + r.stderr.decode("utf-8", "ignore")[-800:])
    return r


def _levels(path, af=""):
    """(rms_db, peak_db, duration) phần âm thanh sau bộ lọc af. Bỏ luồng ảnh bìa (-vn): có ảnh bìa thì
    'time=' của ffmpeg đo theo khung ảnh, nên độ dài tính từ số mẫu."""
    chain = (af + "," if af else "") + "astats=metadata=0:reset=0"
    r = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", path, "-vn", "-af", chain, "-f", "null", "-"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    err = r.stderr.decode("utf-8", "ignore")
    overall = err.split("Overall")[-1]

    def num(key):
        m = re.search(key + r":\s*(-?[\d.]+|-inf)", overall)
        return float(m.group(1)) if m and m.group(1) != "-inf" else -120.0
    sr = re.search(r"Audio: .*?(\d+) Hz", err)
    n = re.search(r"Number of samples:\s*(\d+)", overall)
    secs = int(n.group(1)) / float(sr.group(1)) if (n and sr) else 0.0
    return num("RMS level dB"), num("Peak level dB"), secs


def _trim(peak_db):
    """Cắt lặng hai đầu (đảo ngược để cắt đuôi bằng cùng bộ lọc). Ngưỡng tính theo đỉnh của tệp, để
    không ăn mất đoạn vào dần của tiếng vút hay phần ngân của chuông."""
    th = min(-60.0, peak_db - 50.0)
    return ("silenceremove=start_periods=1:start_threshold={0}dB:start_silence=0.02,"
            "areverse,silenceremove=start_periods=1:start_threshold={0}dB:start_silence=0.1,areverse"
            ).format("%.1f" % th)


def normalize(src, dst, max_sec=MAX_SEC, max_raw=None):
    """max_raw: tệp gốc dài hơn mức này (giây) thì từ chối — thường là cả bài hát chứ không phải hiệu ứng."""
    _, peak0, raw = _levels(src)
    if max_raw and raw > max_raw:
        raise FetchError("Tệp dài %.0f giây, không giống một hiệu ứng" % raw)
    trim = _trim(peak0)
    rms, peak, dur = _levels(src, trim)
    if dur <= 0.02:
        raise FetchError("Tệp không có tiếng")
    gain = TARGET_RMS_DB - rms
    gain = min(gain, PEAK_DB - peak)              # không để vỡ tiếng
    fade = ""
    if dur > max_sec:
        fade = ",atrim=0:%.3f,afade=t=out:st=%.3f:d=0.6" % (max_sec, max_sec - 0.6)
        dur = max_sec
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    _run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", src,
          "-vn", "-af", "%s,volume=%.2fdB%s,aresample=48000" % (trim, gain, fade),
          "-ac", "2", "-c:a", "libmp3lame", "-b:a", "160k", dst])
    return round(dur, 3)


def download(url, dst, max_sec=MAX_SEC, max_raw=None):
    if not url.startswith(BASE + "/media/sounds/"):
        raise FetchError("Chỉ nhận tệp từ myinstants.com/media/sounds/")
    data = _get(url, timeout=60)
    if len(data) > 15 * 1024 * 1024:
        raise FetchError("Tệp quá lớn")
    fd, tmp = tempfile.mkstemp(suffix=os.path.splitext(url)[1] or ".mp3")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        return {"path": dst, "duration": normalize(tmp, dst, max_sec, max_raw)}
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "pop"
    print(json.dumps(search(q)[:10], ensure_ascii=False, indent=1))
