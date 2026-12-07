#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Probe every URL in GLOBAL_NEWS.m3u.

Status values:
  ok        -> HTTP 200/206
  gone      -> HTTP 404/410/451/500/502/503 (definitively broken)
  blocked   -> HTTP 401/403 (access restricted, usually geo/DNS gated)
  unclear   -> timeout / TLS / DNS from the runner
Only 'gone' is surfaced as [Unverified]; 'blocked' as [Geo-blocked].
"""
import json, os
from concurrent.futures import ThreadPoolExecutor
import urllib.request, urllib.error, ssl

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'GLOBAL_NEWS.m3u')
RES = os.path.join(ROOT, 'verify.json')
UA = 'VLC/3.0.20 LibVLC/3.0.20'
ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
GONE = (404, 410, 451, 500, 502, 503)


def probe(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    try:
        with urllib.request.urlopen(req, timeout=9, context=ctx) as r:
            r.read(2048)
            return 'ok' if r.status in (200, 206) else 'unclear'
    except urllib.error.HTTPError as e:
        if e.code in (200, 206):
            return 'ok'
        if e.code in GONE:
            return 'gone'
        if e.code in (401, 403):
            return 'blocked'
        return 'unclear'
    except Exception:
        return 'unclear'


def main():
    urls = []
    for line in open(OUT, encoding='utf-8'):
        line = line.strip()
        if line.startswith('http') and line not in urls:
            urls.append(line)
    with ThreadPoolExecutor(max_workers=40) as ex:
        res = dict(zip(urls, ex.map(probe, urls)))
    json.dump(res, open(RES, 'w'), indent=0)
    from collections import Counter
    print(dict(Counter(res.values())), 'total=', len(urls))


if __name__ == '__main__':
    main()
