# 外链健康核验（2026-11-12）

> 日期化网络快照，不是链接永久有效性的证明，也不改变研究报告中当时引用的历史结论。  
> 执行：`python -B scripts/check_external_links.py --timeout 5 --workers 16`（本机网络，HEAD 失败后回退 GET）。  
> 复核负责人：待认领。

## 1. 范围

- 仓库内 62 个 Markdown 文件中的外部 HTTP(S) 链接，去重后 **158** 个。
- 跳过代码块内示例链接、本地相对链接、锚点与 `mailto:`。
- 未访问任何需要登录、Cookie 或私有凭据的页面。

## 2. 结果

| 判定 | 数量 | 含义 |
|---|---|---|
| OK | 59 | 返回 2xx/3xx |
| UNVERIFIED | 8 | 401/403/405/429/5xx，或 GitHub 404（私有仓库无法与不存在区分） |
| BROKEN | 3 | 明确 404/410 |
| UNREACHABLE | 88 | 超时、TLS 握手失败或连接错误；不代表链接失效 |

> 同日首轮运行（旧分类、5 秒超时）得到 88 OK / 35 UNREACHABLE；超时数量随本机网络波动。两次运行都只发现同样的 3 个明确 404。

### 明确失效（3）

| URL | 状态 | 所在内容 |
|---|---|---|
| `https://developers.weixin.qq.com/doc/offiaccount/Asset_Management/Adding_Permanent_Assets.html` | 404 | 公众号研究/来源 |
| `https://developers.weixin.qq.com/doc/offiaccount/Draft_Box/Add_draft.html` | 404 | 公众号研究/来源 |
| `https://e.bilibili.com/observe/observe_1.html` | 404 | B站研究/来源 |

### 待核验中的主要类别

- **GitHub 404**：包括本仓 PR #20/#21、OPC/Personal OS/执行仓及其文件引用。私有仓库在未认证访问下统一返回 404；本轮部分 GitHub 请求直接超时，同样不能判定仓库或 PR 不存在。
- **403/429 等**：Spotify、Reddit Help、Edelman、SEC、腾讯广告培训 PDF 等站点对自动请求返回拒绝。
- **5xx**：`www.baseec.com` 返回 502，属服务端瞬时错误。

### UNREACHABLE 的主要类别

Google 支持页、TikTok/YouTube 帮助页、Medium、Substack、Facebook 帮助页、McKinsey 等在本机网络下超时或 TLS 握手失败。它们是**环境限制**，需要换网络或人工浏览器复核，不能据此删除引用。

## 3. 结论与后续

1. 3 个官方文档 404 需要在人工浏览器确认是否迁移；确认替代地址后再更新对应研究/Playbook，并把旧结论保留为历史快照。
2. GitHub 类链接的可用性依赖凭据；请 Owner 重新认证 `gh` 或提供只读 token，再运行 `scripts/check_repo_refs.py`。
3. 外链检查已接入每月定时工作流，结果仅作为当时快照；不作为 PR 门禁，也不自动修改文档。
4. 网络超时条目在换网络后复跑；未复核前保持“待核验”。
