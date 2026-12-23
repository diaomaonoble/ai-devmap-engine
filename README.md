# AI DevMap Engine (AI 开发地图引擎)

<!-- DIRECT_DOWNLOAD_START -->
## 📦 官方免 Git 直链下载（国内朋友可直接下载压缩包，带防篡改 SHA-256 校验）

- **Release 发布页**：https://github.com/diaomaonoble/ai-devmap-engine/releases/tag/v1.0.0
- **压缩包直链（20 KB）**：https://github.com/diaomaonoble/ai-devmap-engine/releases/download/v1.0.0/AI-DevMap-Engine-v1.0.0.zip
- **校验文件直链**：https://github.com/diaomaonoble/ai-devmap-engine/releases/download/v1.0.0/CHECKSUMS.sha256
- **整包 SHA-256**：`3CB76F3A7E352E9ABE7FA1C69A4A59E9AC1CB1E28923B3962D45C3B83C94BA45`

> **免折腾提示**：不需要会用 `git`！直接点上方压缩包直链下载（若网络访问 GitHub 较慢，可开代理或用常用下载器拉取），**落盘后先核对 SHA-256 严格等于 `3CB76F3A7E352E9ABE7FA1C69A4A59E9AC1CB1E28923B3962D45C3B83C94BA45`** 再解压；然后把整个解压目录交给你的本机 AI（Claude Code / Antigravity / Cursor / Codex / Hermes / Trae）并复制下方提示词即可全自动跑通！
<!-- DIRECT_DOWNLOAD_END -->


> **Stop letting AI coding agents hallucinate database columns and break legacy migrations.**  
> **Compile any messy enterprise schema, table mapping, business rule, and field-confidence contract into an offline, queryable "Developer Map" (`devmap.py`) — complete with dependency impact analysis and versioned dictionary calibration!**
>
> **专治 AI 改老系统/做数据迁移时瞎猜字段名！把任意复杂数据库结构、物理表映射、业务规则和字段语义置信度（`unknown` / `metadata_only` / `evidence_backed` / `dictionary_confirmed`）编译成离线可查的 AI 开发地图，自带影响面分析、字典冲突检测与安全候选包生成！**

```text
Legacy Metadata + Table Mappings + Rules + Evidence
                       │
                       ▼
           AI DevMap Contract Bundle (model/*.json)
                       │
       ┌───────────────┼───────────────┬──────────────────┐
       ▼               ▼               ▼                  ▼
   validate         context          impact           calibrate
(Hash/ref/schema (Entity fields,  (Which ops/rules   (Apply new CSV/JSON
 integrity gate)  rules & tables)  break if field X   dictionary safely to
                                   changes?)          a candidate copy!)
```

## Key Features
- **Explicit Epistemic Honesty per Field**: Every field tracks its semantic state (`unknown`, `metadata_only`, `ambiguous`, `evidence_backed`, `dictionary_confirmed`) so AI agents never confuse an unverified column guess with confirmed business truth.
- **Exact-ID Impact Analysis (`impact`)**: Before modifying a field, see every operation, business rule, and physical target table affected — plus conservative entity-level review warnings.
- **Safe Non-Destructive Dictionary Calibration (`calibrate`)**: When domain experts deliver an updated CSV/JSON field dictionary, `calibrate` checks for technical type/API-property conflicts, rejects fuzzy label matching, writes an isolated candidate bundle + `calibration/report.json`, and **never mutates your active bundle or production DB**.
- **Zero-Dependency Pure Python Stdlib**: Ships with a 100% fictional **OpenBookstore** demo (`examples/open_bookstore/`) ready to test immediately.

## Quick Start

```bash
git clone https://github.com/diaomaonoble/ai-devmap-engine.git
cd ai-devmap-engine

# Run offline unit tests (validates demo, checks impact graph, runs calibration drill)
python -m unittest discover -s tests -v

# Explore the fictional OpenBookstore demo map
python devmap.py --root examples/open_bookstore validate
python devmap.py --root examples/open_bookstore context --entity book
python devmap.py --root examples/open_bookstore impact entity.book.status_code
python devmap.py --root examples/open_bookstore search status
```

> **想让 AI 把你自己公司的老数据库编译成一张 AI 开发地图？** 复制 [PROMPTS_FOR_AI.md](./PROMPTS_FOR_AI.md) 里的提示词即可！

## ⭐ 支持与交流

如果这个工具帮你省下了时间，欢迎顺手点一下右上角的 **⭐ Star** 收藏防走丢，也让更多有需要的朋友看到！  
遇到问题或有改进想法，欢迎直接提 [Issue](https://github.com/diaomaonoble/ai-devmap-engine/issues) 或 PR。

## License
MIT
