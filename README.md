# Dharma Skills（佛法课程备课、带修与伴读套件）

> 当前版本：**V1.2.4**（`v1.2.4`）

一套用于佛法法本伴读、课程备课、观修引导、PPT 配图、功课排版与录音稿校对的 Agent Skills，适用于 **Antigravity / Codex / Claude Code / Cursor** 等支持 Agent Skills 标准的工具；其中的纯文本类 Skill 也可直接复制为 **Gemini Gems** 供手机端使用。

---

## 包含的 Skill

| Skill 名称 | 版本 | 用途 | 手机端 Gemini Gem 适配 |
|---|---|---|---|
| `dharma-companion` | `v0.5` | **佛法伴读**：法本目录识别与智能切段、1/10 鸟瞰、精简细读、三遍递进共读、原文对照白话、开放风格转述、去 AI 味、梳理导图与上座实修导图（支持导出 `.xmind`） | ⚠️ 粘贴文字段落可用（PDF 自动切段与 `.xmind` 导出需电脑） |
| `dharma-class` | `v1.0` | 主题型佛法课程备课（定范围、挖触动点、PPT 文字、讲法备注、Keynote 导入） | ⚠️ 备课与文稿可用（Keynote 脚本需电脑） |
| `dharma-class-verse` | `v1.0` | 论典颂词逐字逐句讲解备课（科判梳理、颂词精讲、避免照本宣科） | ✅ 完美适配 |
| `dharma-class-meditation` | `v1.0` | 观修思维导图文字、整体讲解稿与逐步带修引导文撰写 | ✅ 完美适配 |
| `dharma-class-image-prompts` | `v1.0` | 佛法课程 PPT 画面设计与 AI 绘图提示词生成 | ✅ 完美适配 |
| `dharma-class-homework` | `v1.0.1` | 课前功课 / 课后作业固定版式排版并渲染为一页 A4 PDF（含通用思考题型与《大圆满前行》目标导向阅读型） | ❌ 依赖本地脚本渲染 PDF |
| `dharma-bilingual-pdf` | `v0.1.1` | **藏汉上下对照排版**：将藏汉对照开示/讲记排成 A4 竖排可打印 PDF（思源宋体 CN 15pt + 珠穆朗玛体 13.6pt、同页页底译注、孤行/寡行/孤字成行与页底留白毫米数自动体检） | ❌ 依赖本地 Chrome 与脚本渲染 PDF |
| `dharma-transcript-proofread` | `v1.2.1` | 佛法课程录音直转逐字稿与 ASR 校对（含口水词清理标准与通用大德/术语/仪轨参考词库） | ✅ 完美适配 |

---

## 一键安装全部 Skill（首次安装与后续更新通用）

### 方式一：Antigravity 一键整包安装 / 更新（推荐）
在终端运行以下一行命令（若已装过会自动拉取最新 Skill，并顺手装好读 PDF 所需的 `pypdf`）：

```bash
( [ -d ~/.gemini/config/plugins/dharma-skills/.git ] && git -C ~/.gemini/config/plugins/dharma-skills pull || git clone https://github.com/shuxiaoyang-mind/dharma-skills.git ~/.gemini/config/plugins/dharma-skills ) && python3 -m pip install -q pypdf
```

开启新对话即可自动生效，可在 Antigravity 设置的 Customizations 页面一键开关。

### 方式二：Codex 一键全量安装 / 更新
在终端运行以下一行命令（拉取全部公开 Skill 并链接到 `~/.codex/skills/`，同时装好 `pypdf`）：

```bash
( [ -d ~/.codex/repos/dharma-skills/.git ] && git -C ~/.codex/repos/dharma-skills pull || git clone https://github.com/shuxiaoyang-mind/dharma-skills.git ~/.codex/repos/dharma-skills ) && mkdir -p ~/.codex/skills && for s in ~/.codex/repos/dharma-skills/skills/*; do ln -sfn "$s" ~/.codex/skills/"$(basename "$s")"; done && python3 -m pip install -q pypdf
```

> 若电脑已装 Node.js，也可用跨工具命令：`npx skills add shuxiaoyang-mind/dharma-skills -g -y`（后续更新运行 `npx skills update`）。

### 方式三：零命令行（直接下载 ZIP）
1. 在 GitHub 页面点击 **Code → Download ZIP** 并解压。
2. 将 `skills/` 下的任意技能文件夹复制到 `~/.gemini/config/skills/`（或项目 `.agents/skills/`）即可。

### 方式四：给手机端 Gemini 用户（做成 Gem）
1. 电脑打开 [gemini.google.com](https://gemini.google.com) → **Gems** → 新建 Gem。
2. 复制对应 `skills/<技能名>/SKILL.md` 正文粘贴到 **指令（Instructions）**。
3. 若该技能下有 `references/*.md`（如 `dharma-class` 或 `dharma-transcript-proofread`），将参考文件上传到 **知识库（Knowledge）**。
4. 点击 **分享（Share）** → 设为「知道链接的任何人可查看」，将链接发到微信即可在手机端直接对话使用。

---

## 个人扩展词库（可选）
`dharma-transcript-proofread` 默认读取仓库内通用佛法词库；如需补充本道场/班级的讲师、道友人名或专有仪轨，可在本机新建 `~/.gemini/config/dharma-glossary-personal.md`，校对时会自动一并参考。

---

## 推荐配套安装（第三方开源）

- **[BuddhismAI/buddhist-agent-skills](https://github.com/BuddhismAI/buddhist-agent-skills)**（MIT 协议）：面向宁玛派中观、唯识、如来藏、加行等佛学义理与原典语料检索的开源 Skill（`skills/buddhism`），与本套件的备课/讲课工作流高度互补。
  - Antigravity / 通用一键安装：`npx skills add BuddhismAI/buddhist-agent-skills --skill buddhism -g -y`
  - 或克隆后将 `skills/buddhism` 链接/复制到 `~/.gemini/config/skills/buddhism`（Codex 为 `~/.agents/skills/buddhism`）。
