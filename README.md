# musicx-skills

个人的全局 agent skill，格式遵循 [agentskills.io](https://agentskills.io)。每个 skill 是 `skills/<name>/` 下的一个目录。

| skill | 用途 |
|---|---|
| `mx-writing` | 写或改中英文的技术类文章：项目设计报告与 PRD、进度汇报与调研报告、知识文档、技术分享，以及发到公众号、博客、X、Hacker News、Reddit 的技术文章。来源与取舍见 `skills/mx-writing/references/sources.md` |
| `builderpulse-humanize-zh` | 写中文技术/产品日报与资讯文章（如「今天做什么 · BuilderPulse 日报」）和发布前自查：先定主线、少模板、数字带语境，不编造数字、链接和引文；也用来改写机器腔草稿 |
| `llm-collection-reliability` | 用 LLM、浏览器或连接器读网页/帖子/接口做资讯采集或摘要前用：统一成功失败判定、缺口标注，禁止编造字段 |
| `equity-research-framework` | 研究单家上市公司（尤其半导体与科技股）并给出买入、观察或退出判断：叙事阶段、因果传导链、合作分级、财务重述、三层估值与五情景、pre-mortem。来源见 `skills/equity-research-framework/references/sources.md` |
| `mx-refactor` | 重构或优化之前，核实评审报告里的发现：合并去重，逐条运行或读源码取证，判成属实、不属实、证据不足或意见，产出每条附复现和验收方法的清单，修复另起 |
| `mx-concept` | 把不熟的概念讲清楚，并带着外部出处写进 work_sheet 格式的 Obsidian 知识库：查库去重、白话讲解和候选做法、存档原文、写来源页和概念页、跑与引擎一致的机械检查；自带会话开始时注入已收录概念名的脚本 |

## 安装

把 skill 目录链接到 agent 的全局 skill 目录，改这里的文件立即生效：

    ln -s ~/Code/projects/musicx-skills/skills/mx-writing ~/.claude/skills/mx-writing
    ln -s ~/Code/projects/musicx-skills/skills/mx-writing ~/.agents/skills/mx-writing

第一条给 Claude Code，第二条给读 `~/.agents/skills/` 的其他 agent。卸载时删掉这两个链接。

`mx-writing` 最初是 `work_sheet` 项目里的共用规范 `writing`，那一份多一节与引擎配合的说明，两份各自维护。
