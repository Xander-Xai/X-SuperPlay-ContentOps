# 图文七平台：离线验收入口

在隔离的 ContentOps 仓库执行：

    python tests/run_graphic_acceptance.py --out /path/to/new-output

输出要求全新的目录。打开 `index.html`，逐项打开原始 HTML、Markdown 或文本，以及 `matrix.json` 的摘要。脚本复用测试夹具写出合成输入，不联网、不登录、不提交草稿或发布。新目录仅用于离线审阅。

| 平台 | 本次实际完成 | 本人/原生下一步（未做） |
| --- | --- | --- |
| X | `x_post.py --package` 的短帖人工包；独立英文夹具 | 在原生编辑器确认长度、媒体、ALT；不把它当作 X Articles 或同母稿长文 |
| 知乎 | 六站共用母稿输出 Markdown | 用本人选定的实际问题确认原生回答/文章格式，核标题、图片、公式及引用 |
| 公众号 | 从同一母稿投影 HTML | 预览文章和封面、检查链接与手机排版；不能把脚本成稿当真人创作或发布资格 |
| CSDN | 六站共用母稿输出 Markdown | 实际编辑器核代码、分类与图片 |
| 掘金 | 六站共用母稿输出 Markdown | 实际编辑器确认文章分类、代码与图片 |
| 头条 | 从同一母稿投影 HTML；与公众号夹具正文相同 | 验证头条原生设计，而不是假定两站 HTML 可以互换 |
| 微博 | 从同一母稿投影普通文本 | 看展开样式、链接/数学符号及图位，不冒充微博长文章 |

这些只说明真实本地适配代码可跑、输出能打开，不证明专业原创内容质量或平台交接。Markdown 预览是文本审阅而非原生编辑器；示例正文故意短，不用来证明代码、公式、图片或分类字段在七站均展示正确。参考 [X Articles 官方说明](https://help.x.com/en/using-x/articles)、[知乎创作指南](https://event.zhihu.com/tech-creator-guide/)、[ZhihuSync](https://github.com/zhihu/ZhihuSync)、[Wechatsync](https://github.com/wechatsync/Wechatsync)，不把上游工具 README 当真实账号证据。
