# IPTV — 全球权威新闻与体育播放列表

自动构建的全球新闻与体育 IPTV 播放列表：按媒体权威性排序、同一媒体全语言与全备用线路归入一个频道、覆盖全球主要经济体与重点体育媒体。

## 订阅地址

新闻播放列表：

```
https://raw.githubusercontent.com/wongxingke/IPTV/main/GLOBAL_NEWS.m3u
```

体育播放列表（完整版，含已验证与未验证候选线路）：

```
https://raw.githubusercontent.com/wongxingke/IPTV/main/GLOBAL_SPORTS.m3u
```

体育播放列表（严格版，仅含本次 HTTP 校验成功的线路）：

```
https://raw.githubusercontent.com/wongxingke/IPTV/main/GLOBAL_SPORTS_VERIFIED_ONLY.m3u
```

备用镜像（jsDelivr，同内容）：

```
https://cdn.jsdelivr.net/gh/wongxingke/IPTV@main/GLOBAL_NEWS.m3u
https://cdn.jsdelivr.net/gh/wongxingke/IPTV@main/GLOBAL_SPORTS.m3u
```

在 Stash / VLC / TiviMate / IPTV Smarters 中添加为 M3U 播放列表即可。

## 自动化

- `.github/workflows/global-news.yml` 每日 03:20 UTC 重建 `GLOBAL_NEWS.m3u`，内容有变化时自动提交。
- `.github/workflows/global-sports.yml` 每日 03:35 UTC 重建 `GLOBAL_SPORTS.m3u`，内容有变化时自动提交。

| 脚本 | 职责 |
|---|---|
| `scripts/global_news/build.py` | 新闻：媒体目录、身份匹配、去重、权威性排序 |
| `scripts/global_news/verify.py` | 新闻：线路可达性探测（ok / gone / blocked / unclear） |
| `scripts/global_news/postprocess.py` | 新闻：展示层频道命名与线路顺序 |
| `scripts/global_sports/build_sports_playlist.py` | 体育：5 个公开订阅源下载、69 项重点体育媒体匹配规则、频道规范化与去重、多语言线路整合、HTTP 校验、M3U/报告/审计输出 |

手动触发：Actions → 对应工作流 → Run workflow。

## 命名与排序

- **一个媒体 = 一个频道**。频道名就是媒体名（`BBC News`、`DW`、`ESPN (USA)`、`Eurosport 1`），不带语言后缀、不带状态方括号。
- **线路顺序**：英语最先 → 西语 → 法语 → 德语 → 意语 → 葡语 → 其他；同一语言内已验证线路靠前，未验证候选靠后（体育列表中未验证线路带 `[未验证]` 标记）。
- **频道顺序**：按媒体权威性与国际影响力排序（全球影响力 → 地区影响力），不按字母顺序。

## 体育列表说明

- 数据源：Pluto TV、Streamline IPTV、IPTV-org、Samsung TV Plus、Xumo Play。
- 分类：综合体育 / 足球 / 篮球 / 赛车 / 网球 / 高尔夫 / 格斗 / 棒球 / 冰球 / 板球 / 橄榄球 / 其他体育。
- 失效线路（HTTP 400/404/410 等）自动剔除；403/429/超时等不确定线路保留并标注，详见 `GLOBAL_SPORTS_REPORT.md`。
- 构建状态存于 `GLOBAL_SPORTS_STATE.json`，用于跨版本差异对比。

## 地址筛选

- 仅保留 HLS；DASH（`.mpd`）不兼容 VLC/TiviMate，已剔除（新闻列表）。
- Pluto 的 IP 绑定令牌地址（`ipv4.pluto.tv`、`jwt=`）会过期，已剔除（新闻列表）。
- 同一 URL 全局只出现一次，不做重复收录。
