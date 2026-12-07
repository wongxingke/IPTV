#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GLOBAL_NEWS.m3u 展示层整理。

分工：
  build.py      决定收录哪些媒体、哪些地址（媒体身份、去重、权威排序）
  quality.py    测量每条线路真实分辨率与码率
  本脚本        决定显示名 + 线路顺序；不改 URL、不删频道

规则：
1. 频道名 = tvg-name，无语言后缀、无状态方括号；一个媒体在播放器里只有一个名字。
2. 线路顺序：先排可播的（未标记 > 限时 > 地区锁 > 确认失效），
   同组内再按画质 4K → 1440p → 1080p → 720p → 576p → SD → 未知，
   同画质再按语言（英语优先）、再按码率从高到低。
3. 竖屏流（高 > 宽）剔除，那是社交平台竖向直播，不是电视信号。
4. pins.json 可给指定频道插入人工核验过的优先线路（放在最前）。

用法：python3 postprocess.py
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'GLOBAL_NEWS.m3u')
QUALITY = os.path.join(ROOT, 'quality.json')
PINS = os.path.join(ROOT, 'pins.json')

LANG_ORDER = ['English', 'German', 'French', 'Spanish', 'Arabic']
# 未测到的排在 1080p 之后、720p 之前：多半是被机房 IP 挡住的官方高清流，不能当低画质处理
TIER_RANK = {'4K': 0, '2K': 1, '1080p': 2, 'unknown': 3, '720p': 4, '576p': 5, 'SD': 6}
TAG_RANK = {'Not 24/7': 1, 'Geo-blocked': 2, 'Unverified': 3}

RENAME = {
    'ABC News (US)': 'ABC News',
    'ABC News (Australia)': 'ABC News Australia',
}


def split_display(display):
    """'BBC News (English (Europe)) [Geo-blocked]' -> ('BBC News', 'English (Europe)', ['Geo-blocked'])"""
    tags = re.findall(r'\[([^\]]+)\]', display)
    body = re.sub(r'\s*\[[^\]]*\]', '', display).strip()
    if not body.endswith(')'):
        return body, '', tags
    depth = 0
    for i in range(len(body) - 1, -1, -1):
        if body[i] == ')':
            depth += 1
        elif body[i] == '(':
            depth -= 1
            if depth == 0:
                return body[:i].strip(), body[i + 1:-1].strip(), tags
    return body, '', tags


def lang_priority(lang):
    base = lang.split(' (')[0].strip()
    return LANG_ORDER.index(base) if base in LANG_ORDER else len(LANG_ORDER)


def tag_rank(tags):
    return min((TAG_RANK.get(t, 0) for t in tags), default=0)


def qinfo(quality, url):
    q = quality.get(url) or {}
    return (TIER_RANK.get(q.get('tier', 'unknown'), 3),
            int(q.get('bw') or 0), int(q.get('h') or 0), int(q.get('w') or 0))


HINT = re.compile(r'\((\d{3,4})p\)')


def tier_of_height(h):
    for t, lo in (('4K', 2000), ('2K', 1400), ('1080p', 1000), ('720p', 700), ('576p', 500)):
        if h >= lo:
            return t
    return 'SD' if h else 'unknown'


def hint_tier(display):
    """源站名字里带的 (1080p) 之类标注，探测不到时用作兜底。"""
    m = HINT.search(display)
    return tier_of_height(int(m.group(1))) if m else 'unknown'


def rebuild(attrs, name):
    parts = ['tvg-id="%s"' % attrs.get('tvg-id', ''), 'tvg-name="%s"' % name]
    if attrs.get('tvg-logo'):
        parts.append('tvg-logo="%s"' % attrs['tvg-logo'])
    if attrs.get('group-title'):
        parts.append('group-title="%s"' % attrs['group-title'])
    return '#EXTINF:-1 ' + ' '.join(parts) + ',' + name


def main():
    quality = json.load(open(QUALITY)) if os.path.exists(QUALITY) else {}
    pins = json.load(open(PINS)) if os.path.exists(PINS) else {}

    lines = open(OUT, encoding='utf-8').read().splitlines()
    out = ['#EXTM3U']
    block = []
    cur_id = None
    seen_urls = set()
    portrait = []
    pinned = 0

    def flush(items):
        items.sort(key=lambda t: t[0])
        for _, ext, url in items:
            out.append(ext)
            out.append(url)

    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.startswith('#EXTINF'):
            i += 1
            continue
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', line))
        display = line.rsplit(',', 1)[1] if ',' in line else ''
        url = lines[i + 1].strip() if i + 1 < len(lines) else ''
        i += 2

        tid = attrs.get('tvg-id', '')
        if tid != cur_id and block:
            flush(block)
            block = []
        cur_id = tid

        tier, bw, h, w = qinfo(quality, url)
        if h and w and h > w:
            portrait.append(display)
            continue
        if tier == 3:                      # 探测不到，退回源站标注
            tier = TIER_RANK.get(hint_tier(display), 3)

        base, lang, tags = split_display(display)
        name = RENAME.get(attrs.get('tvg-name') or base, attrs.get('tvg-name') or base)
        # 先看能不能播（未被标记 / 限时 / 地区锁 / 失效），再比画质
        block.append(((tag_rank(tags), tier, lang_priority(lang), -bw, len(block)),
                      rebuild(attrs, name), url))
        seen_urls.add(url)

        # 该频道人工核验过的优先线路
        for extra in pins.get(tid, []):
            if extra in seen_urls:
                continue
            etier, ebw, eh, ew = qinfo(quality, extra)
            if eh and ew and eh > ew:
                continue
            seen_urls.add(extra)
            pinned += 1
            block.append(((0, etier, -1, -ebw, -1), rebuild(attrs, name), extra))

    if block:
        flush(block)

    open(OUT, 'w', encoding='utf-8').write('\n'.join(out) + '\n')

    exts = [l for l in out if l.startswith('#EXTINF')]
    ids = {re.search(r'tvg-id="([^"]+)"', l).group(1) for l in exts if 'tvg-id=' in l}
    print('postprocess: %d lines / %d channels' % (len(exts), len(ids)))
    if pinned:
        print('  pinned extra lines: %d' % pinned)
    if portrait:
        print('  dropped portrait streams: %d %s' % (len(portrait), portrait[:4]))


if __name__ == '__main__':
    main()
