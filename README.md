# pluralitycn-archive Pipeline (`pipeline` 分支)

本分支保存 `wiki.pluralitycn.com`（多意识体中文百科）自动归档服务的全部运维脚本与 systemd 单元，运行在独立 Linux 主机 `/srv/pluralitycn-archive` 上，将渲染静态站点发布至本仓库 `main` 分支（GitHub Pages），并将大型归档包发布至 [GitHub Releases](https://github.com/drnarika/pluralitycn-archive/releases)。

## 工作流程

`pluralitycn-sync.timer` 每 12 小时触发一次 `sync.sh`：

1. **变更探测**：请求 `wiki.pluralitycn.com/api.php` 获取 `edits:pages` 签名；未变动则直接退出并刷新 `last-check.json`。
2. **限速代理**：启动本地 TLS 限速代理 `pacer.py`（`172.17.0.1:443`）。
3. **ZIM 抓取与校验**：Docker 运行 `mwoffliner` 生成 ZIM，并用 `zim-tools` 执行 `zimcheck -A`。
4. **种子标题与全量源码导出**：分页拉取 `ns 0/4/12/14` 标题，运行 `master-dump.py` 导出全量修订历史 XML 与全部上传图片原文件。
5. **静态镜像构建与校验**：
   - `make-mirror.py` 提取静态 HTML 与资源，改写全部站内链接并避免 Windows/macOS 大小写文件名冲突；
   - `add-search.py` 生成离线搜索索引 `search-data.json`（跳过 `index.html`、`README.html`、`search.html` 与重定向存根）；
   - `apply-style.py` 补齐 Citizen 皮肤设计变量表与统一顶部导航栏；
   - `render-readme.py` 同步生成 `README.html` 与仓库首页 `README.md`；
   - `check-mirror.py` 执行断链、源站外链、大小写冲突与非法文件名门禁校验。
6. **发布与留存**：
   - 渲染内容有变化时提交推送 `main` 并按需触发 `git gc --auto`；
   - 无论渲染页是否变动（例如仅讨论页有修订），只要上游 `edits:pages` 变化即打 `snapshot-*` 标签并通过 `publish-release.py` 发布 ZIM 与源码包至 Releases（保留最新 12 版）；
   - 本地快照目录 `snapshots/` 保留 14 天。

## 宿主机目录结构（`/srv/pluralitycn-archive`）

| 路径 | 用途 |
| --- | --- |
| `bin/` | 由 `setup-service.sh` 安装的正式运行脚本 |
| `staging/` | 待部署脚本暂存区（与本分支对应） |
| `venv/` | Python 虚拟环境（含 `libzim`） |
| `site-repo/` | 本仓库 `main` 分支克隆（用于推送 Pages） |
| `master/` | 最新一次全量 XML 导出与原图 |
| `out/` | 最新一次 ZIM 文件 |
| `assets/` | 最近一次 Release 上传资产暂存 |
| `snapshots/` | 本地 14 天历史冷备 |
| `state.json` | 上次同步完成的 `edits:pages` 签名 |
| `last-check.json` | 最近一次定时检查的状态、时间、连续失败次数与上次成功时间 |
| `github_token` | 权限 `600` 的 GitHub PAT（仅用于 Release API，需定期关注到期时间） |
| `notify_webhook` | 可选；写入任意 Webhook URL 后，`sync.sh` 失败时会自动发送 JSON 告警 |

## 部署与维护

```bash
# 1. 将本分支脚本同步至 /srv/pluralitycn-archive/staging/
# 2. 安装或更新脚本与 systemd 单元
bash /srv/pluralitycn-archive/staging/setup-service.sh

# 查看定时任务与最近健康状态
systemctl list-timers 'pluralitycn-sync*' --no-pager
cat /srv/pluralitycn-archive/last-check.json
journalctl -u pluralitycn-sync.service -n 50 --no-pager
```

## 凭据维护提醒

- `/srv/pluralitycn-archive/github_token` 为 Fine-grained PAT，需在到期前于 GitHub Settings 续期替换（仅需目标仓库 `Contents: Read and write` 权限）。
- `/root/.ssh/id_ed25519` 用于经 `ssh.github.com:443` 推送 `main` 与 `refs/tags/*`。
