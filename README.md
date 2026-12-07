# IPTV — 全球权威新闻播放列表

自动构建的全球新闻 IPTV 播放列表：按媒体权威性排序、同一媒体全语言与全备用线路归入一个频道、覆盖全球 GDP 前 30 经济体。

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
| `verify.py` | 线路可达性探测（ok / gone / blocked / unclear） |
| `postprocess.py` | 展示层：频道命名与线路顺序 |

手动触发：Actions → GLOBAL_NEWS 播放列表构建 → Run workflow。

## 命名与排序

- **一个媒体 = 一个频道**。频道名就是媒体名（`BBC News`、`DW`、`Al Jazeera`），不带语言后缀、不带状态方括号。
  BBC News 的英语、阿语、波斯语，加全部备用地址，在播放器里全部显示为 `BBC News`，反复排列即多条线路。
- **线路顺序**：英语最先 → 德语 → 法语 → 西语 → 阿语 → 其他；同语言内可播的靠前，探测有问题的靠后。
- **频道顺序**：按媒体权威性，分为全球影响力 / 地区影响力 / 财经影响力三组，不按字母或国名。

## 地址筛选

- 仅保留 HLS；DASH（`.mpd`）不兼容 VLC/TiviMate，已剔除。
- Pluto 的 IP 绑定令牌地址（`ipv4.pluto.tv`、`jwt=`）会过期，已剔除。
- 同一 URL 全局只出现一次，不做重复收录。
