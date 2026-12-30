#!/usr/bin/env python3
"""Write README.html and README.md for the mirror using figures from the current
build, so both the Pages site and the GitHub repository landing page stay current."""
import json, os, sys

ROOT = sys.argv[1]
STATS = json.load(open(sys.argv[2], encoding='utf-8'))
PAGES_URL = STATS.get('pages_url', 'https://drnarika.github.io/pluralitycn-archive/').rstrip('/')
REPO_URL = STATS['release_base'].removesuffix('/releases').rstrip('/')
STATS = dict(STATS, pages_url=PAGES_URL, repo_url=REPO_URL)

HEAD = """<!DOCTYPE html>
<html lang="zh-Hans">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>存档说明 - 多意识体中文百科离线存档</title>
<link rel="stylesheet" href="_mw_/site.styles.css">
<link rel="stylesheet" href="_mw_/skins.citizen.codex.styles.css">
<link rel="stylesheet" href="_mw_/skins.citizen.tokens.css">
<link rel="stylesheet" href="_mw_/skins.citizen.styles.css">
<link rel="stylesheet" href="_res_/archive.css">
</head>
<body>
<div class="pw-navbar"><a class="pw-brand" href="index.html">多意识体中文百科 · 离线存档</a><a href="search.html">搜索</a><a href="README.html">存档说明</a></div>
<main class="pw-page">
"""

BODY = """<h1>关于这份存档</h1>
<p>本站点是 <code>wiki.pluralitycn.com</code>（多意识体中文百科）的离线快照，
抓取于 <b>{captured}</b>（源站 {generator}）。快照不依赖源站，页面、样式、图片与图标
都在本仓库内；服务器每 12 小时检查一次源站是否有改动。</p>

<p><a href="index.html">回到首页</a> · <a href="search.html">全文搜索</a></p>

<h2>内容范围</h2>
<table>
<tr><th>项目</th><th>数量</th></tr>
<tr><td>正文条目</td><td>{articles}</td></tr>
<tr><td>重定向存根</td><td>{stubs}</td></tr>
<tr><td>图片、图标、字体与样式</td><td>{assets}</td></tr>
<tr><td>源站页面总数</td><td>{live_pages}</td></tr>
</table>

<h2>原始数据与 ZIM</h2>
<p>大文件不放在本仓库的历史里（每次快照约 8.5 MB，几个月就会顶到仓库体积上限），
而是发布在 <a href="{release_base}">Releases</a>。每次源站有实际改动就会新增一个
<code>snapshot-时间戳</code> 标签，历史快照都在那里；下面链接始终指向最新一版。</p>
<table>
<tr><th>文件</th><th>内容</th></tr>
<tr><td><a href="{release_base}/latest/download/pluralitycn-wiki.zim">pluralitycn-wiki.zim</a></td>
<td>ZIM 归档，含全文索引，可用 Kiwix 桌面版／安卓版打开（{zim_kib} KiB）</td></tr>
<tr><td><a href="{release_base}/latest/download/pluralitycn-source-dump.tar.gz">pluralitycn-source-dump.tar.gz</a></td>
<td>维基源码导出：{dump_pages} 个页面、{dump_revisions} 个历史版本的 dump XML ＋全部图片原文件，可用 <code>importDump.php</code> 重建站点</td></tr>
<tr><td><a href="{release_base}/latest/download/SHA256SUMS.txt">SHA256SUMS.txt</a></td>
<td>上述文件的校验和</td></tr>
<tr><td><a href="{release_base}/latest/download/CAPTURED.json">CAPTURED.json</a></td>
<td>本次快照的抓取时间与数量统计</td></tr>
</table>
<p>本仓库的 git 历史保留的是<b>渲染站点</b>的逐次快照（HTML／CSS／图片，体积小、可对比），
原始数据的时间线则由 Releases 承担。</p>

<h2>已知取舍</h2>
<ul>
<li>页面为服务端渲染结果，脚本已移除，因此只有浏览与搜索，没有编辑、历史对比、用户页面等功能。</li>
<li>样式沿用源站皮肤 Citizen 的设计变量（抓取工具会漏掉这份变量表，同步流程会补回来）；深色模式随系统偏好切换。</li>
<li>指向 wiki.pluralitycn.com 的链接已全部改写为站内地址；指向外部网站的链接保持原样。</li>
<li>搜索是本地子串匹配（标题加权），不是源站的分词引擎；结果顺序可能与线上不同。</li>
<li>没有任何条目链接的孤立页面与孤儿图片不会出现在渲染页里，但都在源码包内。</li>
</ul>

<p style="margin-top:2.5em">本存档仅按原样保留内容，条目著作权仍归原作者与源站社区所有。</p>
</main>
</body>
</html>
"""

MD = """# pluralitycn-archive

`wiki.pluralitycn.com`（多意识体中文百科，{generator}）的离线快照与自动归档，最近一次抓取于 **{captured}**（服务器每 12 小时检查一次源站变动）。

- 在线浏览（GitHub Pages）：{pages_url}/
- 存档说明：[README.html]({pages_url}/README.html)
- 离线全文搜索：[search.html]({pages_url}/search.html)
- 原始数据与历史快照：[GitHub Releases]({release_base})
- 同步流水线脚本：[`pipeline` 分支]({repo_url}/tree/pipeline)

## 当前快照概览

| 项目 | 数量 |
| --- | --- |
| 正文条目 | {articles} |
| 重定向存根 | {stubs} |
| 图片、图标、字体与样式 | {assets} |
| 源站页面总数 | {live_pages} |
| 源码导出页面 / 历史修订 | {dump_pages} / {dump_revisions} |

## 原始数据与 ZIM

大文件（每次快照约 8 MB）不提交进 `main` 分支历史，而是随每次源站更新发布到 [Releases]({release_base})：

- [`pluralitycn-wiki.zim`]({release_base}/latest/download/pluralitycn-wiki.zim) — Kiwix 离线 ZIM 包，含全文索引（{zim_kib} KiB）
- [`pluralitycn-source-dump.tar.gz`]({release_base}/latest/download/pluralitycn-source-dump.tar.gz) — 全量 MediaWiki dump XML（{dump_pages} 页 / {dump_revisions} 修订）＋全部图片原文件，可用 `importDump.php` 重建站点
- [`SHA256SUMS.txt`]({release_base}/latest/download/SHA256SUMS.txt) — 校验和
- [`CAPTURED.json`]({release_base}/latest/download/CAPTURED.json) — 抓取时间与数量统计

本存档仅按原样保留内容，条目著作权仍归原作者与源站社区所有。
"""

open(os.path.join(ROOT, 'README.html'), 'w', encoding='utf-8').write(HEAD + BODY.format(**STATS))
open(os.path.join(ROOT, 'README.md'), 'w', encoding='utf-8').write(MD.format(**STATS))
print('README.html and README.md written for capture', STATS['captured'])
