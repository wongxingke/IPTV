#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GLOBAL_NEWS.m3u 展示层整理。

分工：build.py 决定「收录哪些媒体、哪些地址」，本脚本只决定「怎么显示」。
不删任何线路，不改任何 URL。

1. 频道名 = tvg-name，去掉语言后缀和状态方括号。
   同一媒体的全部语言线路、全部备用地址名称完全相同 —— 观众眼里只有一个频道。
2. 线路顺序：先按语言优先级（English 最先），同语言内可播的排前面、有问题的排后面。
3. 频道之间先后保持生成器给出的权威性顺序。

用法：python3 postprocess.py    （原地重写 GLOBAL_NEWS.m3u）
"""
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'GLOBAL_NEWS.m3u')

LANG_ORDER = ['English', 'German', 'French', 'Spanish', 'Arabic']

# 目录名里带括号会跟「语言后缀」混淆，显式改名
RENAME = {
    'ABC News (US)': 'ABC News',
    'ABC News (Australia)': 'ABC News Australia',
}

TAG_RANK = {'Not 24/7': 1, 'Geo-blocked': 2, 'Unverified': 3}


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


def rebuild(attrs, name):
    parts = [f'tvg-id="{attrs.get("tvg-id", "")}"', f'tvg-name="{name}"']
    if attrs.get('tvg-logo'):
        parts.append(f'tvg-logo="{attrs["tvg-logo"]}"')
    if attrs.get('group-title'):
        parts.append(f'group-title="{attrs["group-title"]}"')
    return '#EXTINF:-1 ' + ' '.join(parts) + ',' + name


def flush(block):
    block.sort(key=lambda t: t[0])
    out = []
    for _, ext, url in block:
        out.append(ext)
        out.append(url)
    return out


def main():
    lines = open(OUT, encoding='utf-8').read().splitlines()
    out = ['#EXTM3U']
    block = []
    cur_id = None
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
            out.extend(flush(block))
            block = []
        cur_id = tid

        base, lang, tags = split_display(display)
        name = RENAME.get(attrs.get('tvg-name') or base, attrs.get('tvg-name') or base)
        block.append(((lang_priority(lang), tag_rank(tags), len(block)), rebuild(attrs, name), url))

    if block:
        out.extend(flush(block))

    open(OUT, 'w', encoding='utf-8').write('\n'.join(out) + '\n')

    exts = [l for l in out if l.startswith('#EXTINF')]
    ids = {re.search(r'tvg-id="([^"]+)"', l).group(1) for l in exts if 'tvg-id=' in l}
    print('postprocess: %d lines / %d channels' % (len(exts), len(ids)))


if __name__ == '__main__':
    main()
