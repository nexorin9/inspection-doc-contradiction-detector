"""inspection-doc-contradiction-detector - 核心引擎入口

迎检材料跨文档矛盾检测器核心引擎。
支持：
- 文档读取（JSON/PDF/OCR）
- LLM 矛盾检测
- 材料评分
- CLI 和 API 两种运行模式
"""

import argparse
import json
import logging
import os
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()

# 确保项目根目录在 sys.path 中，使直接运行 python src/engine.py 也能正确导入
_script_dir = Path(__file__).resolve().parent
_project_root = _script_dir.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))


@dataclass
class Contradiction:
    """矛盾记录"""
    doc_a: str
    doc_b: str
    description: str
    severity: str  # high, medium, low
    confidence: float  # 0.0 - 1.0


@dataclass
class AnalysisResult:
    """分析结果"""
    contradictions: list[Contradiction]
    scores: dict
    report_text: str


class DocumentReadError(Exception):
    """文档读取错误"""
    pass


class LLMAPIError(Exception):
    """LLM API 调用错误"""
    pass


class ParseError(Exception):
    """解析错误"""
    pass


class APIKeyNotFoundError(Exception):
    """API Key 未找到错误"""
    pass


def setup_logging(verbose: bool = False):
    """配置日志"""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler('engine.log', encoding='utf-8')
        ]
    )


def analyze(data_dir: str, output: Optional[str] = None, dry_run: bool = True,
            api_provider: str = "anthropic") -> AnalysisResult:
    """执行矛盾检测分析

    Args:
        data_dir: 数据目录路径
        output: 输出文件路径（JSON）
        dry_run: 是否使用 mock 模式
        api_provider: API 提供商 (anthropic | openai)

    Returns:
        AnalysisResult: 分析结果
    """
    from src.document_reader import read_all_documents
    from src.contradiction_engine import detect_contradictions, filter_by_confidence
    from src.scoring_engine import calculate_overall_score
    from src.llm_client import APIKeyNotFoundError as LLMAPIKeyNotFoundError

    logger = logging.getLogger(__name__)
    logger.info(f"Starting analysis (dry_run={dry_run}, provider={api_provider})")

    # 1. 读取文档
    logger.info(f"Reading documents from {data_dir}")
    try:
        texts = read_all_documents(data_dir)
    except Exception as e:
        raise DocumentReadError(f"Failed to read documents: {e}")

    # 2. 矛盾检测
    logger.info("Detecting contradictions...")
    try:
        all_contradictions = detect_contradictions(
            texts,
            dry_run=dry_run,
            api_provider=api_provider
        )
    except LLMAPIKeyNotFoundError as e:
        raise APIKeyNotFoundError(str(e))
    except Exception as e:
        raise LLMAPIError(f"Failed to detect contradictions: {e}")

    # 3. 按置信度过滤矛盾
    logger.info("Filtering contradictions by confidence...")
    confirmed_contradictions, uncertain_contradictions = filter_by_confidence(all_contradictions, threshold=0.7)
    logger.info(f"Confirmed: {len(confirmed_contradictions)}, Uncertain: {len(uncertain_contradictions)}")

    # 4. 计算评分（仅使用确认的矛盾）
    logger.info("Calculating scores...")
    try:
        scores = calculate_overall_score(confirmed_contradictions, texts)
    except Exception as e:
        raise ParseError(f"Failed to calculate scores: {e}")

    # 5. 合并所有矛盾（确认的 + 不确定的）用于报告
    # 不确定的矛盾在 HTML 报告中以 'uncertain' 级别显示，但不计入评分
    all_contradictions_for_report = confirmed_contradictions + uncertain_contradictions

    # 6. 生成报告文本
    report_text = generate_report_text(confirmed_contradictions, uncertain_contradictions, scores)

    result = AnalysisResult(
        contradictions=all_contradictions_for_report,
        scores=scores,
        report_text=report_text
    )

    # 7. 输出到文件
    if output:
        output_path = Path(output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump({
                'contradictions': [asdict(c) for c in all_contradictions_for_report],
                'confirmed_count': len(confirmed_contradictions),
                'uncertain_count': len(uncertain_contradictions),
                'scores': scores,
                'report_text': report_text
            }, f, ensure_ascii=False, indent=2)
        logger.info(f"Results written to {output}")

    return result


def generate_report_text(
    confirmed: list[Contradiction],
    uncertain: list[Contradiction],
    scores: dict
) -> str:
    """生成可读报告文本

    Args:
        confirmed: 确认的矛盾列表（置信度 >= 0.7）
        uncertain: 不确定的矛盾列表（置信度 < 0.7）
        scores: 评分结果字典
    """
    lines = []

    # 确认的矛盾统计
    confirmed_count = len(confirmed)
    uncertain_count = len(uncertain)

    lines.append(f"共检测到 {confirmed_count} 处确认矛盾")
    if uncertain_count > 0:
        lines.append(f"（另有 {uncertain_count} 处不确定矛盾需人工复核）")
    lines.append("")

    # 按严重程度统计确认的矛盾
    severity_counts = {'high': 0, 'medium': 0, 'low': 0}
    for c in confirmed:
        if c.severity in severity_counts:
            severity_counts[c.severity] += 1

    lines.append(f"- 高危矛盾（high）: {severity_counts['high']} 处")
    lines.append(f"- 中危矛盾（medium）: {severity_counts['medium']} 处")
    lines.append(f"- 低危矛盾（low）: {severity_counts['low']} 处")
    lines.append("")
    lines.append(f"综合评分: {scores.get('overall', 0)} 分（基于 {confirmed_count} 处确认矛盾）")

    if uncertain_count > 0:
        lines.append("")
        lines.append(f"注：{uncertain_count} 处不确定矛盾（置信度<70%）仅作参考，需人工复核确认")

    return "\n".join(lines)


def main():
    """CLI 入口"""
    parser = argparse.ArgumentParser(
        description="迎检材料跨文档矛盾检测器",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        '--data-dir', '-d',
        required=True,
        help='数据目录路径（包含 self_check.json, reform_ledger.json, meeting_minutes.json）'
    )
    parser.add_argument(
        '--output', '-o',
        default='data/result.json',
        help='输出 JSON 文件路径（默认: data/result.json）'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        default=True,
        help='使用 mock 模式，不调用真实 API'
    )
    parser.add_argument(
        '--no-dry-run',
        action='store_false',
        dest='dry_run',
        help='使用真实 API（需配置 ANTHROPIC_API_KEY）'
    )
    parser.add_argument(
        '--api-provider',
        choices=['anthropic', 'openai'],
        default='anthropic',
        help='API 提供商（默认: anthropic）'
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='开启详细日志'
    )

    args = parser.parse_args()

    setup_logging(args.verbose)
    logger = logging.getLogger(__name__)

    try:
        result = analyze(
            data_dir=args.data_dir,
            output=args.output,
            dry_run=args.dry_run,
            api_provider=args.api_provider
        )
        print(result.report_text)
        logger.info("Analysis completed successfully")
    except DocumentReadError as e:
        logger.error(f"文档读取错误: {e}")
        sys.exit(1)
    except LLMAPIError as e:
        logger.error(f"LLM API 错误: {e}")
        sys.exit(1)
    except ParseError as e:
        logger.error(f"解析错误: {e}")
        sys.exit(1)
    except APIKeyNotFoundError as e:
        logger.error(f"\n{'='*50}")
        logger.error(f"API Key 未配置")
        logger.error(f"{'='*50}")
        logger.error(str(e))
        logger.error(f"\n提示：使用 --dry-run 模式可以无需 API Key 运行")
        logger.error(f"示例：python -m src.engine --data-dir data/ --dry-run")
        logger.error(f"{'='*50}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"未知错误: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
