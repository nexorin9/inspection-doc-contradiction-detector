# 迎检材料跨文档矛盾检测器

## 项目简介

**inspection-doc-contradiction-detector** 是一款面向医院等级评审、飞行检查准备的辅助工具。系统对科室自查报告、整改台账、会议纪要三份材料进行跨文档矛盾检测，自动发现文稿之间的逻辑冲突，输出矛盾清单和材料评分报告，帮助医务科在提交前自查材料一致性。

## 核心功能

- **OCR + 文本读取**：支持 PDF、图片（OCR）以及结构化 JSON 文档读取
- **LLM 矛盾检测**：利用大语言模型分析三份文档间的逻辑矛盾
- **材料评分引擎**：从完整性、一致性、时间线三个维度评分
- **HTML 报告生成**：可视化矛盾清单与雷达图，支持筛选与打印

## 技术栈

- **Python**：文档读取 + LLM 矛盾检测引擎 + 评分引擎
- **TypeScript/Node.js**：CLI 入口 + HTML 报告生成器
- **支持 API**：Anthropic Claude / OpenAI GPT-4

## 目录结构

```
inspection-doc-contradiction-detector/
├── src/                    # Python 源码
├── data/                   # 样例数据（自查报告、整改台账、会议纪要）
├── templates/              # HTML 报告模板
├── output/                 # 输出报告目录
├── tests/                  # pytest 测试用例
├── bin/                    # CLI 入口脚本
├── buymeacoffee.png        # 打赏图片
└── README.md
```

## 快速开始

### 1. 安装依赖

**Python 依赖：**
```bash
pip install -r requirements.txt
```

**Node.js 依赖：**
```bash
npm install
```

### 2. 配置 API Key

创建 `.env` 文件（参考 `.env.example`）：
```bash
ANTHROPIC_API_KEY=sk-你的API密钥
```

> 如无 API Key，可使用 `--dry-run` 模式进行流程验证。

### 3. 准备数据

在 `data/` 目录下放置三份 JSON 文档：
- `self_check.json` — 科室自查报告
- `reform_ledger.json` — 整改台账
- `meeting_minutes.json` — 会议纪要

### 4. 运行分析

**Python 独立运行：**
```bash
python src/engine.py --data-dir data/ --output data/result.json --dry-run
```

**Node.js CLI 运行：**
```bash
npm run analyze -- --data-dir data/ --output output/report.html
```

### 5. 查看报告

报告输出至 `output/report.html`，包含：
- 矛盾清单（按 severity 高亮）
- 材料评分雷达图
- 文档概览卡片

## 输出说明

| 字段 | 说明 |
|------|------|
| contradictions | 矛盾列表，含文档A、文档B、描述、严重程度、置信度 |
| scores | 完整性、一致性、时间线三维评分及综合分 |
| report_text | 供人工阅读的矛盾说明文本 |

## 使用场景

- 等级评审材料提交前的自查
- 飞行检查整改台账的交叉核对
- 医务科、质控办、院办对多部门会签材料的一致性审核

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
