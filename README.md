# IPTV — 全球权威新闻播放列表

自动构建的全球新闻 IPTV 播放列表：按媒体权威性排序、同一媒体全语言与全备用线路归入一个频道、线路按实测画质排序。

当前规模：**175 个频道 / 348 条线路**（全球影响力 19 / 地区影响力 139 / 财经影响力 17）。

## 订阅地址

```
https://raw.githubusercontent.com/wongxingke/IPTV/main/GLOBAL_NEWS.m3u
```

备用镜像（同内容）：

```
https://cdn.jsdelivr.net/gh/wongxingke/IPTV@main/GLOBAL_NEWS.m3u
```

体育播放列表（完整版，含已验证与未验证候选线路）：

```
https://raw.githubusercontent.com/wongxingke/IPTV/main/GLOBAL_SPORTS.m3u
```

体育严格版（仅本次 HTTP 校验成功线路）：

```
https://raw.githubusercontent.com/wongxingke/IPTV/main/GLOBAL_SPORTS_VERIFIED_ONLY.m3u
```

在 Stash / VLC / TiviMate / IPTV Smarters 中添加为 M3U 播放列表即可。

## 自动化

`.github/workflows/global-news.yml` 每日 03:20 UTC 重建，内容有变化时自动提交 `GLOBAL_NEWS.m3u`。
`.github/workflows/global-sports.yml` 每日 03:35 UTC 重建，内容有变化时自动提交 `GLOBAL_SPORTS.m3u`。

| 脚本 | 职责 |
|---|---|
| `scripts/global_news/build.py` | 新闻：媒体目录（ID / 国别 / 机构属性 / 匹配规则 / 语言映射）、身份匹配、去重、权威性排序 |
| `scripts/global_news/verify.py` | 新闻：可达性探测（ok / gone / blocked / unclear） |
| `scripts/global_news/quality.py` | 新闻：解析 HLS master 的 RESOLUTION / BANDWIDTH，必要时回退 ffprobe，得到真实分辨率与码率 |
| `scripts/global_news/postprocess.py` | 新闻：展示口径（频道命名 + 线路排序） |
| `scripts/global_news/pins.json` | 新闻：人工核验过的优先线路（目前仅 Bloomberg TV+ 4K） |
| `scripts/global_news/extra.m3u` | 新闻：人工核验的固定线路源（公开订阅源里没有、但实测可播的频道，如蒙古 MNB / MNB2 / UBS / TV5 的 HLS） |
| `scripts/global_sports/build_sports_playlist.py` | 体育：5 个公开订阅源下载、重点体育媒体匹配、频道规范化与去重、多语言线路整合、HTTP 校验、M3U/报告/审计输出 |

手动触发：Actions → 对应工作流 → Run workflow。

## 命名与排序

- **一个媒体 = 一个频道**。频道名就是媒体名（`BBC News`、`DW`、`Al Jazeera`），不带语言后缀、不带状态方括号。
- **线路顺序**：先排能播的（未标记 > 限时 > 地区锁 > 确认失效），同组内按画质 4K → 1440p → 1080p → 720p → 576p → SD，
  同画质再按语言（英语优先）、再按码率从高到低。即线路 1 就是该频道当下最好的一路。
- **频道顺序**：按媒体权威性，分为全球影响力 / 地区影响力 / 财经影响力三组。

### 亚太覆盖（地区影响力）

- **中国内地**：CCTV-13 News。
- **中国香港**：Phoenix InfoNews、RTHK TV 31 / 35、HOY Infotainment。
- **中国澳门**：TDM Information。
- **中国台湾**：TVBS News（含 TVBS Asia 线路）、SET News、TTV News、CTS News、EBC News、FTV。
- **韩国**：SBS News、MBN News、JTBC News、Yonhap News TV、YTN、TV Chosun、Channel A、KTV、Arirang TV。
- **蒙古**：MNB World、MNB（含 MNB2 线路）、UBS、TV5 Mongolia。
- **日本**：NHK World-Japan、NHK General TV。
- **新加坡**：CNA、Channel 5、Channel 8。
- **泰国**：Channel 3、Channel 7、Thai PBS、Thairath TV、Amarin TV、Nation TV、TNN 16、JKN 18、MCOT HD、NBT 2 HD、News1、Top News。
- **马来西亚**：Berita RTM。
- **印尼**：TVRI World、Metro TV、Kompas TV、CNN Indonesia、BeritaSatu、TV One。
- **菲律宾**：Abante TV、SMNI。
- **南亚**：DD News、NDTV 24x7、Times Now、India Today、News18 India、ABP News、Aaj Tak、Mirror Now、Asianet News、India TV、Zee News、Republic TV、News Nation、NDTV India（印度）；WION。

公开源限制（不虚构线路，收不到就不收）：

- **韩国**：KBS / MBC 无公开 HLS；SBS / MBN / JTBC / 韩联社新闻TV 取自 Samsung TV Plus 的 24 小时新闻 FAST 频道（各台自有信号，全球可达，不发地区锁）。
- **中国香港**：TVB（無綫）与 i-CABLE 直播需登录或地区授权，无公开 HLS，未收录；RTHK 与 HOY 为公开源。
- **中国台湾**：中天 / 三立 iNEWS / 年代等仅通过 YouTube 直播，无法成 M3U，未收录。
- **泰国**：Channel 5（皇家陆军台）仅地区内可收，公开地址返回 403，未收录。

### 体育列表（GLOBAL_SPORTS）命名规则

- **一个品牌 = 一个频道，全部区域版本合并**。例如 ESPN 美国 / 巴西 / 拉美 / 阿根廷 / 哥伦比亚 / 墨西哥全部合并为一个 `ESPN` 频道；FOX Sports、TNT Sports、beIN SPORTS、Golf Channel、FUEL TV 等同理。
- **频道名只保留干净台名**：不含括号 `()`、方括号 `[]`、竖线 `｜`，不带语言/来源/画质后缀，不带 `[未验证]` 标记。
- 区域与语言信息保留在 `tvg-country` / `tvg-language` 属性和审计 CSV 中；确需区分的独立频道（如 ESPN2、ESPNU、ESPN Deportes、Sky Sports F1）按编号/专业内容保持独立。
- 频道顺序按媒体权威性与国际影响力排序；频道内已验证线路优先，其次为未验证候选，英语线路最先。

## 4K 现状（2026-12 扫描）

扫了 iptv-org 全量（11,608 个频道）、Free-TV、Pluto / Samsung / Xumo、Streamline 与约 40 个国别列表，
与本列表相关的 4K 新闻/财经频道只有一个：

| 频道 | 分辨率 | 码率 | 编码 |
|---|---|---|---|
| Bloomberg TV+（`Bloomberg.us` 线路 1、2） | 3840×2160 | 10 Mbps | HEVC |

其余权威新闻频道（BBC News、CNN、Al Jazeera、DW、France 24、CGTN、Euronews、NHK World、Sky News 等）
公开 HLS 最高只到 1080p，部分为 720p；TRT Haber / TRT Arabi 是 2560×1440 @ 11.5 Mbps，属全网最高码率的新闻流之一。
发现的其他 4K 流（Rai 4K、IRIB UHD、Clarity 4K、Love Nature 4K、咪咕 4K、Hunan/Hebei/Shenzhen 2160p）均非新闻频道，未收录。

亚太补充扫描（2026-12）：韩国 SBS / MBN / JTBC / 韩联社新闻TV、蒙古 UBS / TV5 / MNB2、泰国 Channel 3 / Amarin、印尼 TVRI World、台湾 TVBS Asia
均为 1080p 或 576p HLS，无 4K。

## 地址筛选

- 仅保留 HLS；DASH（`.mpd`）不兼容 VLC/TiviMate，已剔除（新闻列表）。
- Pluto 的 IP 绑定令牌地址（`ipv4.pluto.tv`、`jwt=`）会过期，已剔除（新闻列表）。
- 竖屏流（高 > 宽）剔除，那是社交平台竖向直播。
- 同一 URL 全局只出现一次。
- 体育列表：失效线路（HTTP 400/404/410 等）自动剔除；403/429/超时等不确定线路保留为候选，构建状态存于 `GLOBAL_SPORTS_STATE.json`，明细见 `GLOBAL_SPORTS_REPORT.md`。
