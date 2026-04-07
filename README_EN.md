# Cross-Document Contradiction Detector for Hospital Inspection Materials

## Project Overview

**inspection-doc-contradiction-detector** is a辅助工具 designed for hospital grade evaluation and inspection readiness. The system performs cross-document contradiction detection across three materials — department self-check reports, rectification ledgers, and meeting minutes — automatically identifying logical conflicts between documents, outputting a contradiction list and material scoring report to help the medical affairs department verify material consistency before submission.

## Core Features

- **OCR + Text Reading**: Supports PDF, image (OCR), and structured JSON document reading
- **LLM Contradiction Detection**: Uses large language models to analyze logical contradictions between three documents
- **Material Scoring Engine**: Scores from three dimensions — completeness, consistency, and timeline
- **HTML Report Generation**: Visualized contradiction list and radar chart with filtering and printing support

## Tech Stack

- **Python**: Document reading + LLM contradiction detection engine + scoring engine
- **TypeScript/Node.js**: CLI entry point + HTML report generator
- **Supported APIs**: Anthropic Claude / OpenAI GPT-4

## Directory Structure

```
inspection-doc-contradiction-detector/
├── src/                    # Python source code
├── data/                   # Sample data (self-check reports, rectification ledgers, meeting minutes)
├── templates/              # HTML report templates
├── output/                 # Output report directory
├── tests/                  # pytest test cases
├── bin/                    # CLI entry scripts
├── buymeacoffee.png        # Donation image
└── README.md
```

## Quick Start

### 1. Install Dependencies

**Python dependencies:**
```bash
pip install -r requirements.txt
```

**Node.js dependencies:**
```bash
npm install
```

### 2. Configure API Key

Create a `.env` file (see `.env.example`):
```bash
ANTHROPIC_API_KEY=sk-your-api-key
```

> Without an API Key, you can use `--dry-run` mode for process verification.

### 3. Prepare Data

Place three JSON documents in the `data/` directory:
- `self_check.json` — Department self-check report
- `reform_ledger.json` — Rectification ledger
- `meeting_minutes.json` — Meeting minutes

### 4. Run Analysis

**Python standalone:**
```bash
python src/engine.py --data-dir data/ --output data/result.json --dry-run
```

**Node.js CLI:**
```bash
npm run analyze -- --data-dir data/ --output output/report.html
```

### 5. View Report

The report is output to `output/report.html`, containing:
- Contradiction list (highlighted by severity)
- Material scoring radar chart
- Document overview cards

## Output Description

| Field | Description |
|------|------|
| contradictions | List of contradictions, including Document A, Document B, description, severity, confidence |
| scores | Completeness, consistency, timeline three-dimensional scores and overall score |
| report_text | Human-readable contradiction description text |

## Use Cases

- Self-check before submitting materials for grade evaluation
- Cross-verification of rectification ledgers for inspection readiness
- Consistency review of multi-department cosigned materials by medical affairs, quality control office, and hospital administration
