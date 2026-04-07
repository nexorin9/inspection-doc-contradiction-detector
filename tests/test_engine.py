"""test_engine.py - 核心引擎集成测试

测试 analyze() 函数和 Engine 类的完整流程
"""

import json
import os
import sys
from pathlib import Path

# 添加 src 目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from engine import (
    analyze,
    AnalysisResult,
    Contradiction,
    DocumentReadError,
    LLMAPIError,
    ParseError,
    setup_logging
)


class MockContradiction:
    """用于测试的 Mock 矛盾"""
    def __init__(self, doc_a, doc_b, description, severity, confidence):
        self.doc_a = doc_a
        self.doc_b = doc_b
        self.description = description
        self.severity = severity
        self.confidence = confidence

    def asdict(self):
        return {
            'doc_a': self.doc_a,
            'doc_b': self.doc_b,
            'description': self.description,
            'severity': self.severity,
            'confidence': self.confidence
        }


def test_analysis_result_dataclass():
    """测试 AnalysisResult 数据类"""
    contradictions = [
        Contradiction(
            doc_a='doc1',
            doc_b='doc2',
            description='test contradiction',
            severity='high',
            confidence=0.95
        )
    ]
    scores = {'overall': 85.0, 'completeness': 90.0}

    result = AnalysisResult(
        contradictions=contradictions,
        scores=scores,
        report_text='Test report'
    )

    assert len(result.contradictions) == 1
    assert result.scores['overall'] == 85.0
    assert result.report_text == 'Test report'


def test_analyze_with_dry_run():
    """测试 analyze 函数 dry-run 模式"""
    # 使用项目自带的 data 目录
    data_dir = Path(__file__).parent.parent / 'data'

    # 确保 data 目录存在且包含所需文件
    assert (data_dir / 'self_check.json').exists(), "self_check.json not found"
    assert (data_dir / 'reform_ledger.json').exists(), "reform_ledger.json not found"
    assert (data_dir / 'meeting_minutes.json').exists(), "meeting_minutes.json not found"

    # 执行分析（dry-run 模式）
    result = analyze(
        data_dir=str(data_dir),
        output=None,  # 不输出到文件
        dry_run=True,
        api_provider='anthropic'
    )

    # 验证返回类型
    assert isinstance(result, AnalysisResult)
    assert isinstance(result.contradictions, list)
    assert isinstance(result.scores, dict)
    assert isinstance(result.report_text, str)

    # 验证矛盾检测结果
    assert len(result.contradictions) > 0, "Should detect at least one contradiction in dry-run"

    # 验证评分结果
    assert 'overall' in result.scores
    assert 'completeness' in result.scores
    assert 'consistency' in result.scores
    assert 'timeline' in result.scores

    # 验证评分范围
    assert 0 <= result.scores['overall'] <= 100
    assert 0 <= result.scores['completeness'] <= 100
    assert 0 <= result.scores['consistency'] <= 100
    assert 0 <= result.scores['timeline'] <= 100

    # 验证报告文本
    assert len(result.report_text) > 0
    assert '矛盾' in result.report_text or 'contradiction' in result.report_text.lower()


def test_analyze_with_output():
    """测试 analyze 函数输出到文件"""
    import tempfile

    data_dir = Path(__file__).parent.parent / 'data'

    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        output_path = f.name

    try:
        # 执行分析并输出到文件
        result = analyze(
            data_dir=str(data_dir),
            output=output_path,
            dry_run=True,
            api_provider='anthropic'
        )

        # 验证文件已创建
        assert Path(output_path).exists()

        # 验证文件内容
        with open(output_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        assert 'contradictions' in data
        assert 'scores' in data
        assert 'report_text' in data
        assert len(data['contradictions']) == len(result.contradictions)
        assert data['scores']['overall'] == result.scores['overall']

    finally:
        # 清理临时文件
        if os.path.exists(output_path):
            os.remove(output_path)


def test_analyze_invalid_data_dir():
    """测试 analyze 函数处理无效数据目录"""
    try:
        analyze(
            data_dir='/nonexistent/path',
            output=None,
            dry_run=True
        )
        assert False, "Should raise DocumentReadError"
    except DocumentReadError:
        pass  # 预期行为


def test_setup_logging():
    """测试日志配置"""
    # 不应抛出异常
    setup_logging(verbose=False)
    setup_logging(verbose=True)


def test_contradiction_severity_levels():
    """测试矛盾严重程度"""
    data_dir = Path(__file__).parent.parent / 'data'

    result = analyze(
        data_dir=str(data_dir),
        output=None,
        dry_run=True
    )

    # 验证严重程度分类
    severities = {'high', 'medium', 'low'}
    found_severities = {c.severity for c in result.contradictions}

    # 所有找到的严重程度都应该是有效的
    assert found_severities.issubset(severities), f"Invalid severity found: {found_severities - severities}"

    # 验证置信度范围
    for c in result.contradictions:
        assert 0.0 <= c.confidence <= 1.0, f"Invalid confidence: {c.confidence}"


def test_scores_calculation():
    """测试评分计算逻辑"""
    data_dir = Path(__file__).parent.parent / 'data'

    result = analyze(
        data_dir=str(data_dir),
        output=None,
        dry_run=True
    )

    scores = result.scores

    # 验证分数类型
    assert isinstance(scores['overall'], float)
    assert isinstance(scores['completeness'], float)
    assert isinstance(scores['consistency'], float)
    assert isinstance(scores['timeline'], float)

    # 验证分数范围
    for key in ['overall', 'completeness', 'consistency', 'timeline']:
        assert 0 <= scores[key] <= 100, f"Score {key} out of range: {scores[key]}"


if __name__ == '__main__':
    import logging
    logging.basicConfig(level=logging.INFO)

    print("=== 运行引擎集成测试 ===")

    print("\n1. 测试 AnalysisResult 数据类...")
    test_analysis_result_dataclass()
    print("   PASSED")

    print("\n2. 测试 analyze 函数 (dry-run 模式)...")
    test_analyze_with_dry_run()
    print("   PASSED")

    print("\n3. 测试 analyze 函数 (输出到文件)...")
    test_analyze_with_output()
    print("   PASSED")

    print("\n4. 测试无效数据目录处理...")
    test_analyze_invalid_data_dir()
    print("   PASSED")

    print("\n5. 测试日志配置...")
    test_setup_logging()
    print("   PASSED")

    print("\n6. 测试矛盾严重程度...")
    test_contradiction_severity_levels()
    print("   PASSED")

    print("\n7. 测试评分计算...")
    test_scores_calculation()
    print("   PASSED")

    print("\n=== 所有测试通过 ===")
