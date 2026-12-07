# IPTV — 全球权威新闻播放列表

自动构建的全球新闻 IPTV 播放列表：按媒体权威性排序、同一媒体多语言线路归并、覆盖全球 GDP 前 30 经济体。

## 订阅地址

```
https://raw.githubusercontent.com/wongxingke/IPTV/main/GLOBAL_NEWS.m3u
```

在 Stash / VLC / TiviMate / IPTV Smarters 中添加为 M3U 播放列表即可。

## 自动化

`.github/workflows/global-news.yml` 每日 03:20 UTC 重建，内容有变化时自动提交 `GLOBAL_NEWS.m3u`。

- `scripts/global_news/build.py` — 媒体目录、身份匹配、语言归并、权威性排序、M3U 输出
- `scripts/global_news/verify.py` — 线路可达性探测（ok / gone / blocked / unclear）

手动触发：Actions → GLOBAL_NEWS 播放列表构建 → Run workflow。

## 规则摘要

- 同一媒体不同语言频道合并为一个频道，共用一个 `tvg-id`，线路名标注语言。
- 语言顺序：English → German → French → Spanish → Arabic → 其他。
- 同一语言多条有效线路全部保留（每语言 ≤ 4，每频道 ≤ 18），全局 URL 不重复。
- 仅保留 HLS；DASH（`.mpd`）与 Pluto 的 IP 绑定令牌地址已剔除。
- 三个分类：全球影响力 / 地区影响力 / 财经影响力，按媒体权威性而非字母或国名排序。
