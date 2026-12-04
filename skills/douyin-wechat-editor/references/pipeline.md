# 可运行工具与任务清单

所有路径以当前Skill目录为起点，不依赖原作者电脑目录。下例SCRIPT_DIR为本技能scripts绝对路径，其余路径/字体按实际环境代入；含空格时按所用shell引用路径，先用 --help 查看本次安装版本的参数。Python须3.10+和Pillow；check-layout另需Node20+/Playwright/Chromium。可设置FFMPEG、FFPROBE、NODE、NODE_PATH、BROWSER_EXE、ARTICLE_FONT；不设置无关全局变量。依赖诊断不证明抖音控制、ImageGen或内容审核通过。

## 命令

```sh
python SCRIPT_DIR/source_tools.py doctor
python SCRIPT_DIR/article_pipeline.py init --project-root JOB_ROOT --slug YYYYMMDD-account-topic --account dream --scheduled-slot 09
# 新数码/娱乐默认GIF；篮球选择动图时显式传策略
python SCRIPT_DIR/article_pipeline.py init --project-root JOB_ROOT --slug YYYYMMDD-digital-topic --account digital
python SCRIPT_DIR/article_pipeline.py init --project-root JOB_ROOT --slug YYYYMMDD-basketball-topic --account basketball --visual-policy basketball-gif-and-collage-2026-11-15
python SCRIPT_DIR/source_tools.py bind JOB_ROOT/YYYYMMDD-account-topic/article-job.json --video source/video.mp4
python SCRIPT_DIR/source_tools.py frame JOB_ROOT/YYYYMMDD-account-topic/article-job.json --at 00:04.6 --output assets/frames/frame-0046.png
python SCRIPT_DIR/build_evidence_collage.py --job JOB_ROOT/YYYYMMDD-account-topic/article-job.json --spec JOB_ROOT/YYYYMMDD-account-topic/analysis/collage-1.json --font FONT_PATH
python SCRIPT_DIR/article_pipeline.py count JOB_ROOT/YYYYMMDD-account-topic/article-job.json
python SCRIPT_DIR/article_pipeline.py render JOB_ROOT/YYYYMMDD-account-topic/article-job.json
python SCRIPT_DIR/article_pipeline.py check-layout JOB_ROOT/YYYYMMDD-account-topic/article-job.json
python SCRIPT_DIR/article_pipeline.py validate JOB_ROOT/YYYYMMDD-account-topic/article-job.json
python SCRIPT_DIR/article_pipeline.py status JOB_ROOT/YYYYMMDD-account-topic/article-job.json
```

init拒绝覆盖旧目录，slug仅字母数字/连字符/下划线。先将已获准使用的视频置入source/，填写source.creator/claim/rights_status，再bind/frame。bind读取真实时长与哈希；换视频必须新任务，不能改哈希沿用旧证据。所有本地资源用任务内相对路径，禁止引用父目录或另一任务。每次init是独立任务示例，不要为一篇文章执行三次。source.video_id与page_url登记真实平台身份；只有本地文件而无网页身份时如实记录，不伪造URL来满足GIF校验。

frame原比例无叠字，生成.frame.json侧车；拼图工具不覆盖旧输出，用版本名。抽帧与拼图是确定性处理，不使用ImageGen改变证据。正式封面必须通过ImageGen另做。

## article-job.json

init生成schema_version=8和空审稿字段，publish_decision默认hold。新版策略由明确policy字段路由，不以schema号迁移旧稿：

```json
{
  "word_count_policy": "wechat-visible-text-400-500-2026-10-13",
  "visual_policy": "source-gif-and-collage-2026-11-16",
  "delivery_policy": "article-and-two-covers-2026-10-12",
  "editorial_policy": "substantive-value-and-voice-2026-10-12",
  "preview": null,
  "layout_report": "analysis/mobile-layout-check.json"
}
```

上例适用于新数码、娱乐及原计划09点的梦幻稿。定时任务用 `--scheduled-slot 09`、`14` 或 `21` 传入原计划时段，也接受 `09:00` 等写法。清单的 `scheduled_slot` 保存两位小时。续做沿用原轮归属。

| visual_policy | 账号与用途 |
| --- | --- |
| source-gif-and-collage-2026-11-16 | digital、entertainment及原计划09点的dream默认。一段原片GIF加一张静态拼图，basketball也可用 |
| basketball-gif-and-collage-2026-11-15 | 仅basketball，保留兼容 |
| two-annotated-collages-2026-10-11 | 两张静态拼图。dream的14/21点、未归属时段的梦幻稿及未选GIF的basketball默认，兼容既有静态稿 |

手动制作当天梦幻动图稿先核对09点在制和完成记录，明确归属时传原时段。需要动图的稿件先换区间或候选，仍缺时在所属轮记录缺项。`visual_plan.collage_frame_policy`为compact-2-4-2026-10-12；新init另带 `visual_plan.title_art_policy=imagegen-title-art-2026-10-22`，要求每张静态拼图实际使用已生成的ImageGen标题图；qa.require_mobile_preview=false、require_mobile_layout_check=true。新策略的旧preview命令会自动走无截图check-layout，不创建PNG。历史没有新policy仍按原门槛；不批量迁移、删除或覆盖在制任务。

| 字段 | 内容 |
| --- | --- |
| account/slug/identity | 唯一账号、任务名、绑定视频SHA256；identity由bind写入 |
| source | path/sha256/duration_seconds、creator、claim、page_url、published_at、event_date、checked_at、rights_status |
| research | mode=autonomous或supplied；自主模式在 `tabs[]` 按实际用途记 `id/purpose/url`。同一标签可复用同一ID。另记 `mute_checked`、至少3个实际候选、`freshness_checked_at` 和 `selected_reason` |
| workflow | 记录 stage、next_action 和 timings，供原任务续做。新任务的 `tab_cleanup[]` 按标签记 `id/ownership/result/reason`，根据实际复查填写关闭、保留或未确认 |
| title/graphic_title/title_strategy | 两条最终疑问标题；候选、评分、证据、判断等按editorial.md |
| originality/digital_decision | 事实、增量、比较、机制、读者决策和账号附加门槛 |
| blocks | 结构化正文和图片，见下例 |
| sources/evidence_items | 外部来源和逐条证据，见research.md |
| cover | 双封面、人物来源与例外、原生中文及实际审看，见visuals.md |
| visual_plan/collage_manifests/gif_manifests | 当前配图策略、两个解释任务及实际显示的manifest；GIF策略只登记一动一静 |
| output/layout_report/evidence.ledger_output | 本地HTML、无截图375px检查JSON和内部台账路径；preview=null |
| source_dedup/editorial_records | 全历史视频/事件查重及实质价值/语气审稿路径 |
| build | render/check-layout写入当前输入指纹及文件哈希，不手写或伪造 |
| qa.review | 真正完成目视、语义和事实检查后填写，见下文 |

正文块type可选lead/paragraph/heading/question/notice/figure，文字仅text，不嵌任意HTML：

```json
{"type":"paragraph","text":"有依据的正文。"}
```

```json
{"type":"figure","visual":"video-evidence-collage","src":"assets/collages/chain-1.jpg","frame_count":2,"collage_manifest":"assets/collages/chain-1.collage.json","caption":"本组简短说明，也计正文字数"}
```

```json
{"type":"paragraph","text":"两处配图之间解释相关主张，不能连续贴成长墙。"}
```

静态策略再放另一个不同主张的video-evidence-collage；GIF策略在两处figure中使用且仅使用一个下述source-video-gif。两者顺序依正文决定，均不使用第三图。旧任务的detail-video-frame/annotated-video-frame保留source_frame/source_timestamp/transform_note，external-evidence保留source_id，不能借改标签逃避新验收。

拼图spec含title/claim/output/frames。frames为2–4条有效、不重复原帧；至少一条有实际public_text，其他可不加说明。label是内部证据标签，不默认公开。示例仅为字段结构，内容必须替换成真实材料：

```json
{
  "title": "本组具体亮点", "claim": "本组证明的独立问题",
  "output": "assets/collages/chain-1.jpg",
  "imagegen_title_art": {
    "path": "assets/art/title-1.png", "exact_text": "本组具体亮点",
    "prompt": "这张字图实际使用的ImageGen提示词", "mode": "built-in"
  },
  "frames": [
    {"path":"assets/frames/frame-0046.png", "timestamp":"00:04.6", "label":"内部节点",
     "public_text":"短说明指出画面中的实际差别", "basis":"frame", "evidence_ref":"证据台账对应项"},
    {"path":"assets/frames/frame-0062.png", "timestamp":"00:06.2", "label":"另一个有效节点"}
  ]
}
```

可选每帧focus为`{"rect":[10,20,80,100],"shape":"circle","zoom":true}`，坐标按真实原图像素，不照抄示例。circle/box边线不能遮挡关键内容；局部放大不另计帧。生成器记录实际public_annotations与edits；manifest加入collage_manifests，figure数量/引用与实际成品一致。超4096px/3MiB须删冗余或改合理导出，不能把原帧硬缩到不可读。

`imagegen_title_art.path`是已由内置ImageGen生成、位于本任务中的静态字图；exact_text须等于spec.title。工具只等比放入画外标题带，不生成或补写标题。manifest记录title_rendering、字图哈希、提示词声明、位置和输出区域，字图进入输入指纹；真实生成来源及中文字正确仍须人工核验。无title_art_policy标记的历史任务可继续使用旧式local-font标题；新任务带标记时缺字图会被拒绝，不能静默通过或据此声称完成ImageGen艺术字。

## GIF命令、清单与审看

篮球、数码、娱乐及09点梦幻共用同一个编码器。先完成本篇来源登记和 bind，再传入实际标识与区间。

```sh
python SCRIPT_DIR/basketball_gif.py create --root JOB_DIR --video source/video.mp4 --video-id ACTUAL_VIDEO_ID --source-url ACTUAL_PAGE_URL --start START_SECONDS --end END_SECONDS --output assets/action.gif --manifest assets/action.gif.json
python SCRIPT_DIR/basketball_gif.py validate --root JOB_DIR --manifest assets/action.gif.json
```

默认12fps、宽640、循环0（无限）、无声音。通常2—6秒，超过6秒至10秒加 `--duration-reason` 说明完整动作需要；保持源片原速。超预算可尝试 `--colors 128 --dither bayer --bayer-scale 3`、合理缩小宽度或调整减色参数；按每篇实际结果重新查看，不以压糊画面强凑≤3MiB。已有输出/清单不覆盖，修改时用新版本名并更新引用。

```json
{"type":"figure","visual":"source-video-gif","src":"assets/action.gif","gif_manifest":"assets/action.gif.json","claim":"这个连续过程实际展示的变化","caption":"准确短说明，计入完整正文"}
```

`gif_manifests`登记该清单；`collage_manifests`只登记另一张静态拼图。`visual_plan.gif_selection_reason`解释本片为何需要连续画面；GIF claim与静态manifest.claim应不同。GIF帧数不能冒充静态拼图的2—4个证据节点。

编码器清单schema_version=1、kind=source-video-gif，含source（path/sha256/video_id/page_url及实际流信息）、clip、encoding、output/output_sha256、actual（尺寸/字节/帧数/时长/循环等）、decode和generation。脚本实际检查源身份/区间、逐帧解码、不同像素帧和文件哈希，不自动填写目视通过。

原片上下文、完整动作、375px显示、连续播放和无声理解实查后，`visual_plan.gif_review`才填写continuous_action_checked、source_context_checked、mobile_375_checked、playback_checked、silent_understandable_checked及当前output_sha256，并在visual-review.md写具体观察。替换GIF后旧哈希审稿失效。HTML嵌入的完整GIF字节须与清单一致，不能静默转成首帧图片；本地播放与微信插入/播放验收分开。

count无HTML时直接估算job，不要求先生成媒体；有HTML则重计并核对job文本。render写analysis/word-count.json，超字保留草稿/报告并失败。完整正文含图注/来源等400–500，含H1≤500，固定检查不以qa调大绕过；微信计数未实测不得填成已核验。

## 标题记录

title_strategy由init列全空字段。每候选包含text/model/score/topic_score/breakdown/evidence_basis/topic_tension_checked/closed_question_rejected。两套最终值必须命中各自候选，至少4不同model。recent_title_overlap_checked、question_pattern_overlap_checked、question_mark_checked、answer_in_lead、flatness_checked、thumbnail_punch_checked、topic_tension_checked、closed_question_rejected只在真实审核后填true；evidence_basis等使用具体依据而非“已检查”。

标题审计中的词库仅启发式，不知道事实真假。出现“少于两种钩子”等提示，需改题或在qa.review.title_audit_notes写实际语义复核；不能为了过词库往标题乱加数字。最终20字符与双问句/评分门槛不会被这段说明放宽。

## QA记录和过期检测

render要求来源及编辑门槛满足，生成待QA的HTML和台账。预先实际写content-value-review.md、voice-review.md、visual-review.md并记录路径。check-layout只加载本地/内嵌资源，用隔离375px浏览器检查坏图/横向溢出，写当前HTML SHA256/时间/尺寸JSON，不截图、不打开用户页面、不读登录配置。DOM检查不证明文字可读或内容真实；仍实际查看原帧、拼图、GIF连续播放与双封面。HTML可用于复制，但未实际插入微信时不能保证无结构提示或粘贴成功。

目视后创建analysis/editorial-review.md，写核验了哪些原帧、数字、两标题、中文封面字、中央方裁、375px拼图可读性、去AI腔删改和未决问题；然后填：

```json
{
  "checked_at":"实际检查时间与时区",
  "input_fingerprint":"复制当前build.input_fingerprint",
  "notes_path":"analysis/editorial-review.md",
  "mobile_375_checked":true,
  "cover_text_checked":true,
  "source_subjects_checked":true,
  "human_voice_checked":true,
  "facts_checked":true,
  "title_audit_notes":"若有启发式提示，记录语义复核理由"
}
```

这些true是审核记录而非自动证明，不能预填。mobile_375_checked表示真实按375px尺度看过图片/必要局部视口，不是check-layout自动打勾。改正文/标题/图/封面/审稿底稿后旧指纹作废，render清空review，重新check-layout与实际审稿。源视频变更、图被替换、源帧不匹配、拼图重复、当前策略缺GIF、缺增量/双封面均不能交付。validate检查当前HTML及layout哈希，输出deliver/delivery-manifest.json主要列HTML+双封面三项（历史仍四项）；GIF作为正文资源保留assets，可另给取用链接，不是新增文章或自动发表。

最终validate可证明本地结构一致，不能证明来源真实、版权授权、平台通过或推荐效果。未通过保留底稿和错误，不能回报PASS。
