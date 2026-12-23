# 给 AI 的精准接手提示词（PROMPTS_FOR_AI）

<!-- DIRECT_DOWNLOAD_START -->
## 📦 官方免 Git 直链下载（国内朋友可直接下载压缩包，带防篡改 SHA-256 校验）

- **Release 发布页**：https://github.com/diaomaonoble/ai-devmap-engine/releases/tag/v1.0.0
- **压缩包直链（20 KB）**：https://github.com/diaomaonoble/ai-devmap-engine/releases/download/v1.0.0/AI-DevMap-Engine-v1.0.0.zip
- **校验文件直链**：https://github.com/diaomaonoble/ai-devmap-engine/releases/download/v1.0.0/CHECKSUMS.sha256
- **整包 SHA-256**：`3CB76F3A7E352E9ABE7FA1C69A4A59E9AC1CB1E28923B3962D45C3B83C94BA45`

> **免折腾提示**：不需要会用 `git`！直接点上方压缩包直链下载（若网络访问 GitHub 较慢，可开代理或用常用下载器拉取），**落盘后先核对 SHA-256 严格等于 `3CB76F3A7E352E9ABE7FA1C69A4A59E9AC1CB1E28923B3962D45C3B83C94BA45`** 再解压；然后把整个解压目录交给你的本机 AI（Claude Code / Antigravity / Cursor / Codex / Hermes / Trae）并复制下方提示词即可全自动跑通！
<!-- DIRECT_DOWNLOAD_END -->


> 适用对象：Claude Code、Antigravity、Hermes、Cursor、Codex 等 AI 编程助手。

---

## 场景一：克隆并跑通开源书店示例，理解 AI 开发地图用法

```text
请帮我部署开源项目 AI DevMap Engine（AI 开发地图引擎）：
- 仓库地址：https://github.com/diaomaonoble/ai-devmap-engine

请依次执行：
1. 克隆仓库并跑通离线单测：`python -m unittest discover -s tests -v`。
2. 针对内置的虚构示例 `examples/open_bookstore`，依次运行 `validate`、`context --entity book`、`impact entity.book.status_code`，用白话给我展示它是如何防止 AI 瞎猜字段名和漏看下游影响的。
```

---

## 场景二：让我本地的项目/老数据库生成一张专属 AI 开发地图（严禁碰线上写库）

```text
请参照 `ai-devmap-engine` 的 `examples/open_bookstore/model/*.json` 结构，帮我把本地导出的离线元数据文件 `<填你的 schema.sql / openapi.json / 元数据快照路径>` 编译成一份离线 AI 开发地图：
1. 只读离线结构文件，绝不连接生产数据库、绝不写入业务行数据。
2. 对所有尚未拿到业务专家确认含义的字段，老老实实标为 `metadata_only` 或 `unknown`，绝不凭字段名脑补业务定义。
3. 生成后运行 `python devmap.py --root <新地图目录> validate` 直到 `valid: true`。
4. 后续我让你改代码或做迁移前，先跑 `devmap.py context` 和 `devmap.py impact` 核对字段和影响面，再动手写代码。
```

---

## 场景三：收到新的字段字典 CSV/JSON 后，安全生成候选校准包

```text
业务同事刚发来一份字段定义字典 `<填 CSV/JSON 路径>`，请用 `ai-devmap-engine` 跑一次非破坏性校准演练：
1. 运行 `python devmap.py --root <当前地图目录> calibrate --dictionary "<字典路径>" --out <全新候选目录>`（绝不覆盖当前地图目录）。
2. 读取新生成的 `calibration/report.json`，重点给我汇报：`candidate_changes`（变更条数）、`conflicts`（技术类型冲突项）、`unmatched`（精确 ID 未匹配项）以及 `impact`（受影响的规则与操作）。
3. 等我人工复核无误后，再决定是否启用该候选版本。
```

---

> ⭐ **跑通后觉得好用？** 欢迎顺手给仓库 [diaomaonoble/ai-devmap-engine](https://github.com/diaomaonoble/ai-devmap-engine) 点个右上角 **Star** 收藏防走丢，后续发新版也能第一时间找到！
