# IPTV — 全球权威新闻播放列表

自动构建的全球新闻 IPTV 播放列表：按媒体权威性排序、同一媒体全语言与全备用线路归入一个频道、线路按实测画质排序。

## 订阅地址

```
https://raw.githubusercontent.com/wongxingke/IPTV/main/GLOBAL_NEWS.m3u
```

备用镜像（同内容）：

```
https://cdn.jsdelivr.net/gh/wongxingke/IPTV@main/GLOBAL_NEWS.m3u
```

在 Stash / VLC / TiviMate / IPTV Smarters 中添加为 M3U 播放列表即可。

## 自动化

`.github/workflows/global-news.yml` 每日 03:20 UTC 重建，内容有变化时自动提交 `GLOBAL_NEWS.m3u`。

| 脚本 | 职责 |
|---|---|
| `build.py` | 媒体目录（ID / 国别 / 机构属性 / 匹配规则 / 语言映射）、身份匹配、去重、权威性排序 |
| `verify.py` | 可达性探测（ok / gone / blocked / unclear） |
| `quality.py` | 解析 HLS master 的 RESOLUTION / BANDWIDTH，必要时回退 ffprobe，得到真实分辨率与码率 |
| `postprocess.py` | 展示口径：频道命名 + 线路排序 |
| `pins.json` | 人工核验过的优先线路（目前仅 Bloomberg TV+ 4K） |

手动触发：Actions → GLOBAL_NEWS 播放列表构建 → Run workflow。

## 命名与排序

- **一个媒体 = 一个频道**。频道名就是媒体名（`BBC News`、`DW`、`Al Jazeera`），不带语言后缀、不带状态方括号。
- **线路顺序**：先排能播的（未标记 > 限时 > 地区锁 > 确认失效），同组内按画质 4K → 1440p → 1080p → 720p → 576p → SD，
  同画质再按语言（英语优先）、再按码率从高到低。即线路 1 就是该频道当下最好的一路。
- **频道顺序**：按媒体权威性，分为全球影响力 / 地区影响力 / 财经影响力三组。

## 4K 现状（2026-12 扫描）

扫了 iptv-org 全量（11,608 个频道）、Free-TV、Pluto / Samsung / Xumo、Streamline 与约 40 个国别列表，
与本列表相关的 4K 新闻/财经频道只有一个：

| 频道 | 分辨率 | 码率 | 编码 |
|---|---|---|---|
| Bloomberg TV+（`Bloomberg.us` 线路 1、2） | 3840×2160 | 10 Mbps | HEVC |

其余权威新闻频道（BBC News、CNN、Al Jazeera、DW、France 24、CGTN、Euronews、NHK World、Sky News 等）
公开 HLS 最高只到 1080p，部分为 720p；TRT Haber / TRT Arabi 是 2560×1440 @ 11.5 Mbps，属全网最高码率的新闻流之一。
发现的其他 4K 流（Rai 4K、IRIB UHD、Clarity 4K、Love Nature 4K、咪咕 4K、Hunan/Hebei/Shenzhen 2160p）均非新闻频道，未收录。

## 地址筛选

- 仅保留 HLS；DASH（`.mpd`）不兼容 VLC/TiviMate，已剔除。
- Pluto 的 IP 绑定令牌地址（`ipv4.pluto.tv`、`jwt=`）会过期，已剔除。
- 竖屏流（高 > 宽）剔除，那是社交平台竖向直播。
- 同一 URL 全局只出现一次。
