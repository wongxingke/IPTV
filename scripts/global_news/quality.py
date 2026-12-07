#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测量每条线路的真实分辨率与码率，输出 quality.json。

优先解析 HLS master 里的 EXT-X-STREAM-INF（RESOLUTION / BANDWIDTH）；
若该地址是直连 media playlist，则用 ffprobe 读实际流参数。
"""
import json
import os
import re
import subprocess
import ssl
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
M3U = os.path.join(ROOT, 'GLOBAL_NEWS.m3u')
OUT = os.path.join(ROOT, 'quality.json')
UA = 'VLC/3.0.20 LibVLC/3.0.20'
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def tier(h):
    if h >= 2000:
        return '4K'
    if h >= 1400:
        return '2K'
    if h >= 1000:
        return '1080p'
    if h >= 700:
        return '720p'
    if h >= 500:
        return '576p'
    if h > 0:
        return 'SD'
    return 'unknown'


def from_master(text):
    """返回 (height, width, bandwidth)，取分辨率最高、码率最大的一档。"""
    best = (0, 0, 0)
    for m in re.finditer(r'#EXT-X-STREAM-INF:([^\n]+)', text):
        attrs = m.group(1)
        rm = re.search(r'RESOLUTION=(\d+)x(\d+)', attrs)
        bm = re.search(r'BANDWIDTH=(\d+)', attrs)
        bw = int(bm.group(1)) if bm else 0
        if not rm:
            continue
        w, h = int(rm.group(1)), int(rm.group(2))
        if (h, bw) > (best[0], best[2]):
            best = (h, w, bw)
    return best


def ffprobe(url):
    try:
        p = subprocess.run(
            ['ffprobe', '-v', 'error', '-rw_timeout', '9000000', '-select_streams', 'v:0',
             '-show_entries', 'stream=width,height,bit_rate:format=bit_rate',
             '-of', 'json', url],
            capture_output=True, text=True, timeout=25)
        d = json.loads(p.stdout or '{}')
        st = (d.get('streams') or [{}])[0]
        h = int(st.get('height') or 0)
        w = int(st.get('width') or 0)
        bw = int(st.get('bit_rate') or 0) or int((d.get('format') or {}).get('bit_rate') or 0)
        return w, h, bw
    except Exception:
        return 0, 0, 0


def probe(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
        with urllib.request.urlopen(req, timeout=10, context=CTX) as r:
            text = r.read(65536).decode('utf-8', 'ignore')
        if '#EXT-X-STREAM-INF' in text:
            h, w, bw = from_master(text)
            if h:
                return {'w': w, 'h': h, 'bw': bw, 'tier': tier(h), 'how': 'master'}
    except Exception:
        pass
    w, h, bw = ffprobe(url)
    return {'w': w, 'h': h, 'bw': bw, 'tier': tier(h), 'how': 'ffprobe' if h else 'none'}


def main():
    urls = []
    for line in open(M3U, encoding='utf-8'):
        line = line.strip()
        if line.startswith('http') and line not in urls:
            urls.append(line)
    # pins.json 里的优先线路还没进 m3u，一并测量
    pins_path = os.path.join(ROOT, 'pins.json')
    if os.path.exists(pins_path):
        for group in json.load(open(pins_path)).values():
            for u in group:
                if u not in urls:
                    urls.append(u)
    with ThreadPoolExecutor(max_workers=24) as ex:
        res = dict(zip(urls, ex.map(probe, urls)))
    json.dump(res, open(OUT, 'w'), indent=0)

    from collections import Counter
    print(dict(Counter(v['tier'] for v in res.values())), 'total=', len(urls))
    top = sorted(((v['h'], v['bw'], u) for u, v in res.items() if v['h'] >= 2000), reverse=True)
    print('4K candidates:', len(top))
    for h, bw, u in top[:15]:
        print('  %sp %dkbps %s' % (h, bw // 1000, u[:95]))


if __name__ == '__main__':
    main()
