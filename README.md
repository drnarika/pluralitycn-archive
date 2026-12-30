# pluralitycn-archive

`wiki.pluralitycn.com`（多意识体中文百科，MediaWiki 1.43.11）的离线快照与自动归档，最近一次抓取于 **2026-12-09 15:30 UTC**（服务器每 12 小时检查一次源站变动）。

- 在线浏览（GitHub Pages）：https://drnarika.github.io/pluralitycn-archive/
- 存档说明：[README.html](https://drnarika.github.io/pluralitycn-archive/README.html)
- 离线全文搜索：[search.html](https://drnarika.github.io/pluralitycn-archive/search.html)
- 原始数据与历史快照：[GitHub Releases](https://github.com/drnarika/pluralitycn-archive/releases)
- 同步流水线脚本：[`pipeline` 分支](https://github.com/drnarika/pluralitycn-archive/tree/pipeline)

## 当前快照概览

| 项目 | 数量 |
| --- | --- |
| 正文条目 | 192 |
| 重定向存根 | 60 |
| 图片、图标、字体与样式 | 105 |
| 源站页面总数 | 367 |
| 源码导出页面 / 历史修订 | 368 / 1723 |

## 原始数据与 ZIM

大文件（每次快照约 8 MB）不提交进 `main` 分支历史，而是随每次源站更新发布到 [Releases](https://github.com/drnarika/pluralitycn-archive/releases)：

- [`pluralitycn-wiki.zim`](https://github.com/drnarika/pluralitycn-archive/releases/latest/download/pluralitycn-wiki.zim) — Kiwix 离线 ZIM 包，含全文索引（1467 KiB）
- [`pluralitycn-source-dump.tar.gz`](https://github.com/drnarika/pluralitycn-archive/releases/latest/download/pluralitycn-source-dump.tar.gz) — 全量 MediaWiki dump XML（368 页 / 1723 修订）＋全部图片原文件，可用 `importDump.php` 重建站点
- [`SHA256SUMS.txt`](https://github.com/drnarika/pluralitycn-archive/releases/latest/download/SHA256SUMS.txt) — 校验和
- [`CAPTURED.json`](https://github.com/drnarika/pluralitycn-archive/releases/latest/download/CAPTURED.json) — 抓取时间与数量统计

本存档仅按原样保留内容，条目著作权仍归原作者与源站社区所有。
