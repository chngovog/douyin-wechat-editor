# 验证记录

## 2026-12-04 · 1.3.0

- 在 Windows 上启用 ffmpeg 与无头浏览器后，完整 Python 套件 76 项通过，0 项跳过。独立运行 Node 浏览器测试，11 项通过。Skill Creator 的 UTF-8 格式检查通过。
- 本版用例覆盖梦幻 09、14、21 点初始化、旧任务兼容、时段与配图冲突，以及复用同一研究标签后的验收。测试使用临时任务目录和合成素材。

## 2026-11-17：1.2.0

- Skill Creator `quick_validate.py`（UTF-8模式）与 `git diff --check` 通过；本地Markdown链接、提交文件类型和私人路径/凭据特征检查通过。
- Windows、Python 3.12.10、Pillow 12.2.0、PyYAML 6.0.3、Node 24.16.0、Playwright 1.62.1、ffmpeg 8.1.2环境，设置ARTICLE_FONT、BROWSER_EXE、RUN_BROWSER_TEST=1、RUN_FFMPEG_TEST=1后，完整Python测试 **72项全部通过、0跳过**。运行时包装另实际执行11项Node测试。
- GIF测试真实运行ffmpeg：连续区间、原速、减色/抖动、全部帧解码、真实动画、来源ID/URL/哈希、越界/截断/篡改、任务路径限制与覆盖保护。文章集成覆盖三个适用账号、数码/娱乐默认、旧篮球兼容、梦幻拒绝、两处不同解释任务、HTML完整GIF字节、目视哈希和构建指纹。
- 静图测试使用临时合成字图，验证提供字图的实际排入、manifest/哈希、路径限制与新init艺术字门槛；不把测试字图声明为真实ImageGen输出。无标记旧任务保留本地字体兼容。
- 实际执行无头375px布局检查及运行时恢复测试，保留无手机PNG、坏图/溢出失败和有界资源等待。浏览器依赖仅按环境配置或已安装运行时发现，不包含作者的私人依赖路径。
- 独立临时目录使用检查按文档跑通初始化、bind/frame及GIF create/validate，产出2秒、24个不同帧的合成动画，来源身份与哈希匹配。检查结束清理临时目录，不污染文章历史。
- 本次未执行抖音实网选题、ASR服务、付费ImageGen生成、微信后台粘贴/播放或发表。测试通过不代表真实内容质量、平台计数、转载授权、微信播放、推荐或流量已验证。

复现命令：安装README依赖，配置上述字体和无头浏览器环境变量，运行 `python -X utf8 -m unittest discover -s tests -v`。默认未开启外部依赖开关时会跳过相关用例，应分别报告实际PASS与SKIP；Node运行时也可单独执行 `node --test tests/test_preview_runtime.js`。

## 2026-10-12：1.1.0

- Skill Creator quick_validate通过；git diff --check通过。
- Windows/Python 3.12、中文字体、ffmpeg和真实独立Chromium环境，39项unittest全部通过，0跳过。
- 新16项覆盖：新init、完整可见正文计数（标点/字母/数字/图注/来源/H1）、400/500边界、未做图片即可count、超字保留草稿报告并失败、三项交付、缺查重/审稿记录、缺图内说明、跨组重复原帧、第三图拒绝、4096px预算、过期HTML/排版记录、关闭QA开关不能跳检查。
- 真正运行2/3/4帧中文拼图、圈选与局部放大；查看合成两帧成品，修正局部区域未放大的问题，再重新跑测试。测试素材不是真实视频证据，目视不代表真实文章内容通过。
- 真正运行375px无截图检查及preview兼容入口，确认无手机PNG；坏图、横向溢出都会返回失败JSON。旧23项继续覆盖来源绑定、封面限制、输入指纹、旧预览与完整验收。
- 未执行抖音实网选题、ASR、ImageGen生图或微信后台粘贴/发表；未证明平台字数算法、可粘贴性、低创作审核或推荐效果。
- 本次仅更新分享仓库，不修改作者正在运行的文章、历史文件、模型或自动任务。

完整复现：安装README依赖，设置ARTICLE_FONT、BROWSER_EXE（或使用Playwright自带浏览器）、RUN_BROWSER_TEST=1、RUN_FFMPEG_TEST=1，然后运行 `python -m unittest discover -s tests -v`。默认没有环境开关时会SKIP外部依赖用例，请以实际PASS/SKIP为准。所有夹具在临时目录生成；TEST_ARTIFACT_DIR可选择另存合成图片供目视，禁止把它们当正式文章。

## 历史版本1.0.0

2026-09-16，本地Windows环境完成：

- Skill Creator的quick_validate通过，技能名称/frontmatter/占位检查正常。
- 23项unittest全部通过，包含真实ffmpeg合成视频的bind与抽帧、Pillow中文单列拼图、真实Chromium无头375px预览、合成任务完整本地验证。
- 反向覆盖：hold禁止独立渲染、缺事实/短梦幻缺第三项增量、缺数码决策、路径越界、来源/账号变化、帧来源/时间不符、重复帧、网格拼图、梦幻新增主体、脚本封面文字、标题超20字、未审核、改文/换图使旧构建失效，以及缺4标签和静音记录。
- 目视检查合成375px预览和单列拼图；它们仅验证排版，不是可发布文章。

未在本次打包中重新执行抖音登录/实网搜题、ASR服务、收费ImageGen生成或公众号编辑器插入/发表。Skill保留这些环节的真实工具调用与审核要求；脚本的通过不能证明事实、版权、平台原创判定或推荐效果。

默认unittest的浏览器/ffmpeg/中文拼图用例会根据环境跳过；完整运行需设置ARTICLE_FONT、RUN_BROWSER_TEST=1、RUN_FFMPEG_TEST=1，并配置对应依赖路径。最终测试输出必须区分PASS和SKIP。
