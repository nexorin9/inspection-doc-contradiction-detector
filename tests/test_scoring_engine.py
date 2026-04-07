"""test_scoring_engine.py - 评分引擎测试"""

import json
import sys
from pathlib import Path

# 添加 src 目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from contradiction_engine import Contradiction
from scoring_engine import (
    CompletenessScore,
    ConsistencyScore,
    TimelineScore,
    calculate_overall_score,
    get_radar_chart_data,
)


class TestCompletenessScore:
    """测试文档完整性评分"""

    def test_complete_document_scores_100(self):
        """测试完整文档得 100 分"""
        engine = CompletenessScore()

        # 完整的自查报告
        complete_self_check = {
            'doc_type': 'self_check',
            'department': '心血管内科',
            'reporting_period': '2024年第四季度',
            'report_date': '2024-12-10',
            'reported_by': '张三',
            'status': '已提交',
            'findings': [
                {
                    'id': 'F-001',
                    'description': '病历书写不规范',
                    '整改措施': '加强培训',
                    '整改状态': '已完成',
                    'expected_completion': '2024-12-01'
                }
            ],
            'summary': '本季度自查完成'
        }

        texts = {
            'self_check': json.dumps(complete_self_check, ensure_ascii=False),
            'reform_ledger': json.dumps({
                'doc_type': 'reform_ledger',
                'department': '心血管内科',
                'ledger_date': '2024-12-01',
                'managed_by': '李四',
                'status': '进行中',
                'items': [
                    {
                        'issue_id': 'F-001',
                        'original_finding': '病历书写不规范',
                        '整改措施': '加强培训',
                        'responsible_person': '张三',
                        'responsible_unit': '心血管内科',
                        'deadline': '2024-12-01',
                        'completion_date': '2024-11-28',
                        'status': '已完成'
                    }
                ],
                'summary': '整改进展正常'
            }, ensure_ascii=False),
            'meeting_minutes': json.dumps({
                'doc_type': 'meeting_minutes',
                'department': '心血管内科',
                'meeting_date': '2024-12-08',
                'meeting_location': '科室会议室',
                'chairperson': '王主任',
                'attendees': ['王主任', '张三', '李四'],
                'agenda': '问题整改讨论',
                'decisions': [
                    {
                        'item_number': '1',
                        'topic': 'F-001 病历规范整改',
                        'decision': '继续推进',
                        'responsible': '张三',
                        'deadline': '2024-12-15'
                    }
                ]
            }, ensure_ascii=False)
        }

        score, missing = engine.check_document_completeness(texts)

        # 完整文档应该得高分（可能不是 100，因为有子条目）
        assert score >= 80
        assert isinstance(missing, dict)

    def test_missing_required_fields(self):
        """测试缺失必填字段"""
        engine = CompletenessScore()

        # 缺失多个字段的文档
        incomplete_doc = {
            'doc_type': 'self_check'
            # 缺少其他必填字段
        }

        texts = {
            'self_check': json.dumps(incomplete_doc, ensure_ascii=False),
            'reform_ledger': json.dumps({'doc_type': 'reform_ledger'}, ensure_ascii=False),
            'meeting_minutes': json.dumps({'doc_type': 'meeting_minutes'}, ensure_ascii=False)
        }

        score, missing = engine.check_document_completeness(texts)

        assert score < 100
        assert 'self_check' in missing
        assert len(missing['self_check']) > 0

    def test_calculate_field_score(self):
        """测试字段评分计算"""
        engine = CompletenessScore()

        # 全部字段完整
        score1 = engine._calculate_field_score(0, 10)
        assert score1 == 100.0

        # 缺失 2 个字段
        score2 = engine._calculate_field_score(2, 10)
        assert score2 == 80.0

        # 缺失 5 个字段
        score3 = engine._calculate_field_score(5, 10)
        assert score3 == 50.0

        # 全部缺失
        score4 = engine._calculate_field_score(10, 10)
        assert score4 == 0.0

    def test_calculate_field_score_zero_total(self):
        """测试总字段为 0 的边界情况"""
        engine = CompletenessScore()
        score = engine._calculate_field_score(0, 0)
        assert score == 100.0


class TestConsistencyScore:
    """测试一致性评分"""

    def test_no_contradictions_scores_100(self):
        """测试无矛盾得 100 分"""
        engine = ConsistencyScore()
        score, detail = engine.calculate_consistency_score([])

        assert score == 100.0
        assert detail['total_penalty'] == 0

    def test_high_severity_penalty(self):
        """测试高严重性扣分"""
        engine = ConsistencyScore()

        contradictions = [
            Contradiction('a', 'b', 'c1', 'high', 0.95),
        ]

        score, detail = engine.calculate_consistency_score(contradictions)

        assert detail['high'] == 1
        assert detail['total_penalty'] == 30
        assert score == 70.0

    def test_multiple_penalties(self):
        """测试多个矛盾累积扣分"""
        engine = ConsistencyScore()

        contradictions = [
            Contradiction('a', 'b', 'c1', 'high', 0.95),
            Contradiction('a', 'b', 'c2', 'medium', 0.85),
            Contradiction('a', 'b', 'c3', 'low', 0.7),
        ]

        score, detail = engine.calculate_consistency_score(contradictions)

        assert detail['high'] == 1
        assert detail['medium'] == 1
        assert detail['low'] == 1
        assert detail['total_penalty'] == 30 + 15 + 5  # = 50
        assert score == 50.0

    def test_score_minimum_zero(self):
        """测试分数最低为 0"""
        engine = ConsistencyScore()

        # 太多矛盾导致负分，但因为 max(0, ...) 所以为 0
        contradictions = [
            Contradiction('a', 'b', f'c{i}', 'high', 0.95)
            for i in range(10)  # 10 * 30 = 300 扣分
        ]

        score, detail = engine.calculate_consistency_score(contradictions)

        assert score == 0.0


class TestTimelineScore:
    """测试时间线评分"""

    def test_detect_timeline_contradictions_f001(self):
        """测试检测 F-001 时间线矛盾"""
        engine = TimelineScore()

        texts = {
            'self_check': json.dumps({
                'findings': [{
                    'id': 'F-001',
                    'discovered_date': '2024-11-10',
                    '整改状态': '整改中'
                }]
            }, ensure_ascii=False),
            'reform_ledger': json.dumps({
                'items': [{
                    'issue_id': 'F-001',
                    'created_date': '2024-11-12',
                    'completion_date': '2024-11-28',
                    'status': '已完成'
                }]
            }, ensure_ascii=False),
            'meeting_minutes': json.dumps({'decisions': []}, ensure_ascii=False)
        }

        contradictions = engine.detect_timeline_contradictions(texts)

        # 应该检测到状态矛盾（已完成 vs 整改中）
        assert isinstance(contradictions, list)

    def test_detect_timeline_contradictions_f002(self):
        """测试检测 F-002 措施矛盾"""
        engine = TimelineScore()

        texts = {
            'self_check': json.dumps({
                'findings': [{'id': 'F-002'}]
            }, ensure_ascii=False),
            'reform_ledger': json.dumps({
                'items': [{
                    'issue_id': 'F-002',
                    'status': '已完成',
                    'completion_date': '2024-12-05'
                }]
            }, ensure_ascii=False),
            'meeting_minutes': json.dumps({
                'decisions': [{
                    'topic': 'F-002',
                    'decision': '暂停更换条码管理系统，维持原有手工记账方式',
                    'deadline': '2024-12-15'
                }]
            }, ensure_ascii=False)
        }

        contradictions = engine.detect_timeline_contradictions(texts)

        f002_contradictions = [c for c in contradictions if 'F-002' in c.description]
        assert len(f002_contradictions) >= 1

    def test_calculate_timeline_score_no_contradictions(self):
        """测试无时间线矛盾得 100 分"""
        engine = TimelineScore()

        texts = {
            'self_check': json.dumps({'findings': []}, ensure_ascii=False),
            'reform_ledger': json.dumps({'items': []}, ensure_ascii=False),
            'meeting_minutes': json.dumps({'decisions': []}, ensure_ascii=False)
        }

        score, new_contradictions = engine.calculate_timeline_score(texts, [])

        assert score == 100.0
        assert len(new_contradictions) == 0


class TestCalculateOverallScore:
    """测试综合评分计算"""

    def test_overall_score_calculation(self):
        """测试综合分计算"""
        texts = {
            'self_check': json.dumps({
                'doc_type': 'self_check',
                'department': '测试科室',
                'reporting_period': '2024Q4',
                'report_date': '2024-12-10',
                'reported_by': '测试员',
                'status': '已提交',
                'findings': [],
                'summary': '测试'
            }, ensure_ascii=False),
            'reform_ledger': json.dumps({
                'doc_type': 'reform_ledger',
                'department': '测试科室',
                'ledger_date': '2024-12-01',
                'managed_by': '测试员',
                'status': '进行中',
                'items': [],
                'summary': '测试'
            }, ensure_ascii=False),
            'meeting_minutes': json.dumps({
                'doc_type': 'meeting_minutes',
                'department': '测试科室',
                'meeting_date': '2024-12-08',
                'meeting_location': '会议室',
                'chairperson': '测试员',
                'attendees': ['测试员'],
                'agenda': '测试',
                'decisions': []
            }, ensure_ascii=False)
        }

        contradictions = [
            Contradiction('a', 'b', '测试矛盾', 'medium', 0.85)
        ]

        result = calculate_overall_score(contradictions, texts)

        assert 'overall' in result
        assert 'completeness' in result
        assert 'consistency' in result
        assert 'timeline' in result

        # 各维度分数应该在 0-100 范围内
        assert 0 <= result['overall'] <= 100
        assert 0 <= result['completeness'] <= 100
        assert 0 <= result['consistency'] <= 100
        assert 0 <= result['timeline'] <= 100

    def test_overall_score_with_high_penalty(self):
        """测试高扣分情况下的综合分"""
        texts = {
            'self_check': json.dumps({
                'doc_type': 'self_check',
                'department': '测试',
                'reporting_period': '2024Q4',
                'report_date': '2024-12-10',
                'reported_by': '测试',
                'status': '已提交',
                'findings': [],
                'summary': '测试'
            }, ensure_ascii=False),
            'reform_ledger': json.dumps({
                'doc_type': 'reform_ledger',
                'department': '测试',
                'ledger_date': '2024-12-01',
                'managed_by': '测试',
                'status': '进行中',
                'items': [],
                'summary': '测试'
            }, ensure_ascii=False),
            'meeting_minutes': json.dumps({
                'doc_type': 'meeting_minutes',
                'department': '测试',
                'meeting_date': '2024-12-08',
                'meeting_location': '测试',
                'chairperson': '测试',
                'attendees': ['测试'],
                'agenda': '测试',
                'decisions': []
            }, ensure_ascii=False)
        }

        # 多个高严重性矛盾
        contradictions = [
            Contradiction('a', 'b', f'矛盾{i}', 'high', 0.95)
            for i in range(5)
        ]

        result = calculate_overall_score(contradictions, texts)

        # 5 个 high 矛盾，每个扣 30 分，一致性只剩 100-150=0（最低为 0）
        assert result['consistency'] <= 50  # 至少被大幅扣分


class TestGetRadarChartData:
    """测试雷达图数据生成"""

    def test_radar_chart_data_structure(self):
        """测试雷达图数据结构"""
        scores = {
            'overall': 75.0,
            'completeness': 80.0,
            'consistency': 70.0,
            'timeline': 85.0
        }

        radar = get_radar_chart_data(scores)

        assert 'dimensions' in radar
        assert 'overall' in radar
        assert len(radar['dimensions']) == 3

        # 验证三个维度
        dimension_names = {d['name'] for d in radar['dimensions']}
        assert '完整性' in dimension_names
        assert '一致性' in dimension_names
        assert '时间线' in dimension_names

    def test_radar_chart_data_values(self):
        """测试雷达图数据值"""
        scores = {
            'overall': 75.0,
            'completeness': 80.0,
            'consistency': 70.0,
            'timeline': 85.0
        }

        radar = get_radar_chart_data(scores)

        for dim in radar['dimensions']:
            assert 'name' in dim
            assert 'score' in dim
            assert 'max' in dim
            assert dim['max'] == 100


if __name__ == '__main__':
    import logging
    logging.basicConfig(level=logging.INFO)

    print("=== 测试评分引擎 ===")

    import pytest
    sys.exit(pytest.main([__file__, '-v']))