# Changelog

## V1.2.1 (`v1.2.1`) - 2026-12-03
- 升级 `dharma-bilingual-pdf` 至 `v0.1.1`：优化默认纵向节奏参数（汉文行高 `1.80`、藏文行高 `2.06`、上下页边距 `19.0mm`），新增 `--sep-margin` 与自动测量每页底留白毫米数（非末页 `> 13.0mm` 告警）功能，固化“锁死横向、微调纵向”消除 `widows: 2` 页底留白的工作流。

## V1.2 (`v1.2.0`) - 2026-12-03
- 新增 `dharma-bilingual-pdf` v0.1.0（藏汉上下对照 PDF 排版：思源宋体 CN 15pt + 珠穆朗玛体 13.6pt 古典书册版式、Chrome Headless 渲染、同页页底译注叠合、孤行/寡行/孤字成行自动体检脚本）

## V1.1 (`v1.1.0`) - 2026-11-29
- 新增 `dharma-companion` v0.5.0（佛法伴读：法本目录识别与智能切段、四种读法、开放风格转述、去 AI 味规范、梳理导图与上座实修导图及 `.xmind` 一键导出）
- 补充 Antigravity 与 Codex 的一键全量安装/更新命令

## V1.0 (`v1.0.0`) - 2026-11-29
- 初始公开发布版本，统一所有包含 Skill 为 `1.0.0`：
  - `dharma-class` v1.0.0
  - `dharma-class-verse` v1.0.0
  - `dharma-class-meditation` v1.0.0
  - `dharma-class-image-prompts` v1.0.0
  - `dharma-class-homework` v1.0.0
  - `dharma-transcript-proofread` v1.0.0（完成通用词库与个人词库分离脱敏）
