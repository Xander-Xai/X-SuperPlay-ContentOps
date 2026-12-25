# 今日头条（1024）全链路交付与问题台账

> 账号专项技术记录。当前获准的通道、账号和实跑验收见[平台交付 Spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md)。本页现象供对照排查，实收状态由对应的授权回执记录。

## 唯一主链路

- 排版与硬门禁：[toutiao_theme.py](../src/contentops/graphic/toutiao_theme.py)
- 统一交付入口：[toutiao_deliver.py](../scripts/toutiao_deliver.py)
- 浏览器桥接基座：[wcs_bridge.py](../src/contentops/platforms/wcs_bridge.py)
- 单元测试：[test_toutiao_deliver.py](../tests/test_toutiao_deliver.py)

```bash
# 离线门禁 + 本地移动端预览截图
python scripts/toutiao_deliver.py --project projects/toutiao-1024-script-gates

# 实跑：鉴权探测 -> 站内图片直传 -> 草稿写入 -> 单图封面挂载 -> 后台回读核验
# 真通道许可和账号由本人核实，先具名确认实际预览
python scripts/graphic_daily.py handoff-review --manifest projects/_local/<batch>/daily-manifest.json --platform toutiao --account x-superplay-1024 --reviewer "<姓名>" --confirm
# 非 X 旧原生 direct execute 已关闭
python scripts/batch_deliver.py --manifest projects/_local/<batch>/daily-manifest.json --platforms toutiao --account x-superplay-1024 --confirm-account "toutiao:<actual-handle>" --confirmed-by "<姓名>" --execute
```

## 工程坑与根治台账

| # | 现象 | 根因 | 根治位置 |
|---|---|---|---|
| 1 | `Wechatsync` 同步报 `图片上传完成: 0 成功, 3 失败` / `图片uri非法,请重新上传` | CLI 默认以扩展/跨源方式上传图片，头条 `spice/image` 校验 CSRF 与同源 Cookie | 在 `toutiao_deliver.py` 中改为通过已登录的 `mp.toutiao.com` 页面上下文直传 `spice/image`，替换为站内 CDN URL 后再推送 |
| 2 | 头条草稿接口返回 `err_no: 7050, message: 保存失败` | Playwright 默认开启 `--enable-automation`，暴露 `navigator.webdriver=true` 触发字节系风控拦截 | 在 `wcs_bridge.py` 中启用 `ignore_default_args=["--enable-automation"]` 与 `--disable-blink-features=AutomationControlled` |
| 3 | `Wechatsync` 推完草稿后，`展示封面` 为空三图 | 扩展适配器硬编码 `coverType: 3` 且未实际挂载本地 `--cover` | 在 `toutiao_deliver.py` 回读前增加 `_attach_single_cover`，自动切换「单图」并通过 `.byte-drawer` 上传并确认 16:9 封面 |
| 4 | 回读检测误报 `naturalWidth: 0` | 头条编辑器图片懒加载，首屏未滚动前下方图片尚未解码 | `_verify_draft_readback` 滚动遍历全部图片并等待 `complete && naturalWidth > 0`，同时校验 `.article-cover img` |
| 5 | `preview.png` 无头截图报缺少 `chrome-headless-shell` | 默认 Playwright 缓存路径缺少对应版本的 headless shell | 复用 `wcs_bridge._resolve_chromium_executable()` 指向本地已安装的完整 Chromium |
