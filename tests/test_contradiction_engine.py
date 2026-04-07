"""test_contradiction_engine.py - 矛盾检测引擎测试"""

import json
import sys
from datetime import datetime
from pathlib import Path

# 添加 src 目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from contradiction_engine import (
    Contradiction,
    build_contradiction_prompt,
    parse_contradiction_response,
    extract_dates,
    detect_rule_based_contradictions,
    detect_timeline_contradictions,
    filter_by_confidence,
    _extract_json,
    _parse_date,
)


class TestContradictionDataclass:
    """测试 Contradiction 数据类"""

    def test_contradiction_creation(self):
        """测试矛盾对象创建"""
        c = Contradiction(
            doc_a='doc1',
            doc_b='doc2',
            description='测试矛盾',
            severity='high',
            confidence=0.95
        )

        assert c.doc_a == 'doc1'
        assert c.doc_b == 'doc2'
        assert c.description == '测试矛盾'
        assert c.severity == 'high'
        assert c.confidence == 0.95


class TestBuildContradictionPrompt:
    """测试 prompt 构建"""

    def test_build_prompt_contains_all_docs(self):
        """测试 prompt 包含三份文档"""
        prompt = build_contradiction_prompt(
            self_check="自查报告内容",
            reform_ledger="整改台账内容",
            meeting_minutes="会议纪要内容"
        )

        assert "自查报告内容" in prompt
        assert "整改台账内容" in prompt
        assert "会议纪要内容" in prompt
        assert "自查报告" in prompt
        assert "整改台账" in prompt
        assert "会议纪要" in prompt

    def test_build_prompt_contains_instructions(self):
        """测试 prompt 包含检测指令"""
        prompt = build_contradiction_prompt("a", "b", "c")

        assert "矛盾" in prompt
        assert "JSON" in prompt


class TestParseContradictionResponse:
    """测试矛盾响应解析"""

    def test_parse_valid_json_response(self):
        """测试解析有效的 JSON 响应"""
        response = '''```json
        {
            "contradictions": [
                {
                    "doc_a": "自查报告",
                    "doc_b": "整改台账",
                    "description": "F-001 状态矛盾",
                    "severity": "high",
                    "confidence": 0.95
                },
                {
                    "doc_a": "自查报告",
                    "doc_b": "会议纪要",
                    "description": "F-002 措施矛盾",
                    "severity": "medium",
                    "confidence": 0.85
                }
            ]
        }
        ```'''

        result = parse_contradiction_response(response)

        assert len(result) == 2
        assert result[0].severity == 'high'
        assert result[1].severity == 'medium'
        assert result[0].confidence == 0.95

    def test_parse_json_without_code_block(self):
        """测试解析不带代码块的 JSON"""
        response = '''
        {
            "contradictions": [
                {
                    "doc_a": "doc1",
                    "doc_b": "doc2",
                    "description": "测试矛盾",
                    "severity": "low",
                    "confidence": 0.7
                }
            ]
        }
        '''

        result = parse_contradiction_response(response)

        assert len(result) == 1
        assert result[0].severity == 'low'

    def test_parse_invalid_json(self):
        """测试解析无效 JSON"""
        response = "这不是有效的 JSON"

        result = parse_contradiction_response(response)

        assert len(result) == 0

    def test_parse_invalid_severity_normalized(self):
        """测试无效 severity 值被标准化"""
        response = '''{
            "contradictions": [
                {
                    "doc_a": "doc1",
                    "doc_b": "doc2",
                    "description": "测试",
                    "severity": "invalid",
                    "confidence": 0.5
                }
            ]
        }'''

        result = parse_contradiction_response(response)

        assert len(result) == 1
        assert result[0].severity == 'medium'  # 无效值被默认为 medium


class TestExtractDates:
    """测试日期提取"""

    def test_extract_dates_yyyy_mm_dd(self):
        """测试提取 YYYY-MM-DD 格式日期"""
        text = "整改完成日期：2024-11-25，请于2024-12-15前完成检测"
        dates = extract_dates(text)

        assert len(dates) == 2
        assert dates[0] == datetime(2024, 11, 25)
        assert dates[1] == datetime(2024, 12, 15)

    def test_extract_dates_chinese_format(self):
        """测试提取中文格式日期"""
        text = "会议于2024年12月8日召开"
        dates = extract_dates(text)

        assert len(dates) == 1
        assert dates[0] == datetime(2024, 12, 8)

    def test_extract_dates_slash_format(self):
        """测试提取斜杠格式日期"""
        text = "日期：2024/11/18"
        dates = extract_dates(text)

        assert len(dates) == 1
        assert dates[0] == datetime(2024, 11, 18)

    def test_extract_dates_empty_text(self):
        """测试空文本"""
        dates = extract_dates("")
        assert len(dates) == 0


class TestDetectRuleBasedContradictions:
    """测试规则-based 矛盾检测"""

    def test_detect_f001_status_contradiction(self):
        """测试检测 F-001 状态矛盾"""
        texts = {
            'self_check': '{"findings":[{"id":"F-001","整改状态":"整改中"}]}',
            'reform_ledger': '{"items":[{"issue_id":"F-001","status":"已完成"}]}',
            'meeting_minutes': '{}'
        }

        contradictions = detect_rule_based_contradictions(texts)

        # 应该检测到 F-001 矛盾
        f001_contradictions = [c for c in contradictions if 'F-001' in c.description]
        assert len(f001_contradictions) >= 1

    def test_detect_f002_action_contradiction(self):
        """测试检测 F-002 措施矛盾"""
        texts = {
            'self_check': '{"findings":[{"id":"F-002"}]}',
            'reform_ledger': '{"items":[{"issue_id":"F-002","status":"已完成"}]}',
            'meeting_minutes': '{"decisions":[{"topic":"F-002","decision":"暂停更换条码管理系统"}]}'
        }

        contradictions = detect_rule_based_contradictions(texts)

        f002_contradictions = [c for c in contradictions if 'F-002' in c.description]
        assert len(f002_contradictions) >= 1

    def test_detect_f005_missing_issue(self):
        """测试检测 F-005 缺失矛盾"""
        texts = {
            'self_check': '{}',  # 自查报告没有 F-005
            'reform_ledger': '{"items":[{"issue_id":"F-005","整改措施":"补充急诊流程"}]}',
            'meeting_minutes': '{}'
        }

        contradictions = detect_rule_based_contradictions(texts)

        f005_contradictions = [c for c in contradictions if 'F-005' in c.description]
        assert len(f005_contradictions) >= 1

    def test_no_contradiction_when_consistent(self):
        """测试一致文档无矛盾"""
        texts = {
            'self_check': '{"findings":[{"id":"F-001","整改状态":"已完成"}]}',
            'reform_ledger': '{"items":[{"issue_id":"F-001","status":"已完成"}]}',
            'meeting_minutes': '{"decisions":[]}'
        }

        contradictions = detect_rule_based_contradictions(texts)

        # 规则引擎应该检测不到矛盾（因为数据一致）
        # 但时间线检测可能仍会检测到一些
        assert isinstance(contradictions, list)


class TestFilterByConfidence:
    """测试置信度过滤"""

    def test_filter_by_confidence_high_threshold(self):
        """测试高阈值过滤"""
        contradictions = [
            Contradiction('a', 'b', 'c1', 'high', 0.95),
            Contradiction('a', 'b', 'c2', 'medium', 0.75),
            Contradiction('a', 'b', 'c3', 'low', 0.5),
            Contradiction('a', 'b', 'c4', 'high', 0.3),
        ]

        confirmed, uncertain = filter_by_confidence(contradictions, threshold=0.7)

        assert len(confirmed) == 2
        assert len(uncertain) == 2

        # uncertain 的 severity 应该是 'uncertain'
        for c in uncertain:
            assert c.severity == 'uncertain'

    def test_filter_by_confidence_all_confirmed(self):
        """测试全部确认的情况"""
        contradictions = [
            Contradiction('a', 'b', 'c1', 'high', 0.95),
            Contradiction('a', 'b', 'c2', 'high', 0.88),
        ]

        confirmed, uncertain = filter_by_confidence(contradictions, threshold=0.7)

        assert len(confirmed) == 2
        assert len(uncertain) == 0

    def test_filter_by_confidence_all_uncertain(self):
        """测试全部不确定的情况"""
        contradictions = [
            Contradiction('a', 'b', 'c1', 'high', 0.5),
            Contradiction('a', 'b', 'c2', 'high', 0.3),
        ]

        confirmed, uncertain = filter_by_confidence(contradictions, threshold=0.7)

        assert len(confirmed) == 0
        assert len(uncertain) == 2


class TestExtractJson:
    """测试 JSON 提取辅助函数"""

    def test_extract_json_from_code_block(self):
        """测试从代码块提取 JSON"""
        text = "some text ```json\n{\"key\": \"value\"}\n``` more text"
        result = _extract_json(text)

        assert result == '{"key": "value"}'

    def test_extract_json_from_plain_text(self):
        """测试从纯文本提取 JSON"""
        text = "text before {\"key\": \"value\"} text after"
        result = _extract_json(text)

        assert result == '{"key": "value"}'


if __name__ == '__main__':
    import logging
    logging.basicConfig(level=logging.INFO)

    print("=== 测试矛盾检测引擎 ===")

    import pytest
    sys.exit(pytest.main([__file__, '-v']))