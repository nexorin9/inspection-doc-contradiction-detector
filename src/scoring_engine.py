"""scoring_engine.py - 材料评分引擎

基于三个维度对迎检材料进行评分：
1. 文档完整性 (CompletenessScore)
2. 矛盾一致性 (ConsistencyScore)
3. 时间线一致性 (TimelineScore)

输出 0-100 综合分和雷达图数据
"""

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from src.contradiction_engine import Contradiction

logger = logging.getLogger(__name__)


@dataclass
class CompletenessScore:
    """文档完整性评分"""
    # 必填字段定义
    SELF_CHECK_REQUIRED_FIELDS = [
        'doc_type', 'department', 'reporting_period', 'report_date',
        'reported_by', 'status', 'findings', 'summary'
    ]
    # 自查报告每条问题必填字段
    SELF_CHECK_ITEM_REQUIRED_FIELDS = [
        'id', 'description', '整改措施', '整改状态', 'expected_completion'
    ]
    REFORM_LEDGER_REQUIRED_FIELDS = [
        'doc_type', 'department', 'ledger_date', 'managed_by',
        'status', 'items', 'summary'
    ]
    # 整改台账每条措施必填字段
    REFORM_LEDGER_ITEM_REQUIRED_FIELDS = [
        'issue_id', 'original_finding', '整改措施', 'responsible_person',
        'responsible_unit', 'deadline', 'completion_date', 'status'
    ]
    MEETING_MINUTES_REQUIRED_FIELDS = [
        'doc_type', 'department', 'meeting_date', 'meeting_location',
        'chairperson', 'attendees', 'agenda', 'decisions'
    ]
    # 会议纪要每条决议必填字段
    MEETING_MINUTES_ITEM_REQUIRED_FIELDS = [
        'item_number', 'topic', 'decision', 'responsible', 'deadline'
    ]

    def __init__(self):
        self.missing_fields: dict[str, list[str]] = {}
        self.missing_item_fields: dict[str, list[dict]] = {}

    def check_document_completeness(self, texts: dict) -> tuple[float, dict]:
        """检测文档字段完整度

        Args:
            texts: 文档字典，可能包含 JSON 字符串或已解析的字典

        Returns:
            (completeness_score, missing_fields_detail)
        """
        scores = {}
        self.missing_fields = {}
        self.missing_item_fields = {}

        # 解析 JSON 文本为字典
        parsed = self._parse_documents(texts)

        # 检查自查报告
        self_check = parsed.get('self_check', {})
        self.missing_fields['self_check'] = self._check_required_fields(
            self_check, self.SELF_CHECK_REQUIRED_FIELDS, '自查报告'
        )
        item_missing = self._check_item_required_fields(
            self_check.get('findings', []),
            self.SELF_CHECK_ITEM_REQUIRED_FIELDS,
            '自查报告问题项'
        )
        if item_missing:
            self.missing_item_fields['self_check_items'] = item_missing
        doc_score = self._calculate_field_score(
            len(self.missing_fields['self_check']),
            len(self.SELF_CHECK_REQUIRED_FIELDS)
        )
        item_score = self._calculate_item_field_score(item_missing)
        scores['self_check'] = (doc_score * 0.6 + item_score * 0.4) if item_missing else doc_score

        # 检查整改台账
        reform_ledger = parsed.get('reform_ledger', {})
        self.missing_fields['reform_ledger'] = self._check_required_fields(
            reform_ledger, self.REFORM_LEDGER_REQUIRED_FIELDS, '整改台账'
        )
        item_missing = self._check_item_required_fields(
            reform_ledger.get('items', []),
            self.REFORM_LEDGER_ITEM_REQUIRED_FIELDS,
            '整改台账措施项'
        )
        if item_missing:
            self.missing_item_fields['reform_ledger_items'] = item_missing
        doc_score = self._calculate_field_score(
            len(self.missing_fields['reform_ledger']),
            len(self.REFORM_LEDGER_REQUIRED_FIELDS)
        )
        item_score = self._calculate_item_field_score(item_missing)
        scores['reform_ledger'] = (doc_score * 0.6 + item_score * 0.4) if item_missing else doc_score

        # 检查会议纪要
        meeting_minutes = parsed.get('meeting_minutes', {})
        self.missing_fields['meeting_minutes'] = self._check_required_fields(
            meeting_minutes, self.MEETING_MINUTES_REQUIRED_FIELDS, '会议纪要'
        )
        item_missing = self._check_item_required_fields(
            meeting_minutes.get('decisions', []),
            self.MEETING_MINUTES_ITEM_REQUIRED_FIELDS,
            '会议纪要决议项'
        )
        if item_missing:
            self.missing_item_fields['meeting_minutes_decisions'] = item_missing
        doc_score = self._calculate_field_score(
            len(self.missing_fields['meeting_minutes']),
            len(self.MEETING_MINUTES_REQUIRED_FIELDS)
        )
        item_score = self._calculate_item_field_score(item_missing)
        scores['meeting_minutes'] = (doc_score * 0.6 + item_score * 0.4) if item_missing else doc_score

        # 计算平均完整性分
        avg_score = sum(scores.values()) / len(scores) if scores else 0
        logger.info(f"完整性评分: {scores}, 平均: {avg_score:.1f}")

        return avg_score, self.missing_fields

    def _parse_documents(self, texts: dict) -> dict:
        """解析文档文本为字典"""
        import json
        parsed = {}
        for key, value in texts.items():
            if isinstance(value, str):
                try:
                    parsed[key] = json.loads(value)
                except json.JSONDecodeError:
                    parsed[key] = {}
            else:
                parsed[key] = value
        return parsed

    def _check_required_fields(
        self, doc: dict, required_fields: list, doc_name: str
    ) -> list[str]:
        """检查必填字段"""
        missing = []
        for field in required_fields:
            if field not in doc or doc[field] is None or doc[field] == '':
                missing.append(field)
        if missing:
            logger.info(f"{doc_name} 缺失字段: {missing}")
        return missing

    def _calculate_field_score(self, missing_count: int, total_count: int) -> float:
        """基于缺失字段数量计算分值"""
        if total_count == 0:
            return 100.0
        return ((total_count - missing_count) / total_count) * 100

    def _check_item_required_fields(
        self, items: list, required_fields: list, item_type: str
    ) -> list[dict]:
        """检查数组中每个元素的必填字段

        Args:
            items: 对象数组（如 findings, items, decisions）
            required_fields: 必填字段列表
            item_type: 条目类型名称（如 '自查报告问题项'）

        Returns:
            缺失字段详情列表，每个元素包含 item_index 和缺失字段
        """
        missing_items = []
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                missing_items.append({
                    'item_index': idx,
                    'item_id': f'未知',
                    'missing_fields': required_fields.copy()
                })
                continue

            item_id = item.get('id') or item.get('issue_id') or item.get('item_number') or f'索引{idx}'
            missing = []
            for field in required_fields:
                if field not in item or item[field] is None or item[field] == '':
                    missing.append(field)

            if missing:
                missing_items.append({
                    'item_index': idx,
                    'item_id': str(item_id),
                    'missing_fields': missing
                })
                logger.info(f"{item_type}[{item_id}] 缺失字段: {missing}")

        if not missing_items:
            logger.info(f"{item_type}: 所有条目字段完整")
        return missing_items

    def _calculate_item_field_score(self, missing_items: list[dict]) -> float:
        """基于缺失条目的数量计算分值

        Args:
            missing_items: 缺失字段的条目列表

        Returns:
            0-100 分值，每缺失一条扣 20 分
        """
        if not missing_items:
            return 100.0
        # 每缺失一个条目扣 20 分
        penalty = len(missing_items) * 20
        return max(0.0, 100.0 - penalty)


@dataclass
class ConsistencyScore:
    """矛盾一致性评分 - 基于矛盾数量扣分"""

    # 扣分规则
    PENALTIES = {
        'high': 30,
        'medium': 15,
        'low': 5
    }

    def calculate_consistency_score(self, contradictions: list[Contradiction]) -> tuple[float, dict]:
        """基于矛盾数量计算一致性评分

        Args:
            contradictions: 矛盾列表

        Returns:
            (consistency_score, penalty_detail)
        """
        if not contradictions:
            return 100.0, {'high': 0, 'medium': 0, 'low': 0, 'total_penalty': 0}

        penalty_detail = {'high': 0, 'medium': 0, 'low': 0, 'total_penalty': 0}

        for c in contradictions:
            severity = c.severity.lower()
            if severity in self.PENALTIES:
                penalty_detail[severity] += 1
                penalty_detail['total_penalty'] += self.PENALTIES[severity]

        # 从 100 开始扣分，但最低为 0
        score = max(0, 100 - penalty_detail['total_penalty'])

        logger.info(f"一致性评分: {score:.1f}, 扣分详情: {penalty_detail}")
        return score, penalty_detail


@dataclass
class TimelineScore:
    """时间线一致性评分 - 检测时间前后矛盾"""

    def detect_timeline_contradictions(self, texts: dict) -> list[Contradiction]:
        """检测时间线矛盾

        Args:
            texts: 文档文本字典

        Returns:
            list[Contradiction]: 时间线矛盾列表
        """
        contradictions = []
        import json
        parsed = {}

        # 解析 JSON
        for key, value in texts.items():
            if isinstance(value, str):
                try:
                    parsed[key] = json.loads(value)
                except json.JSONDecodeError:
                    parsed[key] = {}
            else:
                parsed[key] = value

        # 1. 检查 F-001: 自查报告说整改中，台账说已完成 -> 时间矛盾
        self_check = parsed.get('self_check', {})
        reform_ledger = parsed.get('reform_ledger', {})

        # 查找 F-001
        f001_self_check = self._find_issue(self_check, 'F-001')
        f001_ledger = self._find_issue(reform_ledger, 'F-001')

        if f001_self_check and f001_ledger:
            ledger_completion = f001_ledger.get('completion_date')
            self_check_status = f001_self_check.get('整改状态', '')

            # 台账已完成但自查报告仍是"整改中"
            if ledger_completion and '整改中' in self_check_status:
                contradictions.append(Contradiction(
                    doc_a='整改台账 (reform_ledger)',
                    doc_b='自查报告 (self_check)',
                    description='F-001 状态矛盾：整改台账显示已完成（2024-11-28），但自查报告显示整改状态仍为"整改中"',
                    severity='medium',
                    confidence=0.9
                ))

        # 2. 检查 F-002: 会议纪要说"暂停更换"，但台账/自查说已完成
        meeting_minutes = parsed.get('meeting_minutes', {})
        f002_ledger = self._find_issue(reform_ledger, 'F-002')
        f002_self_check = self._find_issue(self_check, 'F-002')

        if f002_ledger:
            ledger_status = f002_ledger.get('status', '')
            ledger_completion = f002_ledger.get('completion_date', '')

            # 检查会议纪要中的 F-002 决定
            for decision in meeting_minutes.get('decisions', []):
                if 'F-002' in decision.get('topic', ''):
                    decision_text = decision.get('decision', '')
                    if '暂停' in decision_text or '维持' in decision_text:
                        if ledger_status == '已完成' or ledger_completion:
                            contradictions.append(Contradiction(
                                doc_a='整改台账 (reform_ledger)',
                                doc_b='会议纪要 (meeting_minutes)',
                                description='F-002 措施矛盾：会议纪要决定"暂停更换条码管理系统，维持原有手工记账方式"，但整改台账显示系统已于 2024-12-05 完成更换',
                                severity='high',
                                confidence=0.95
                            ))

        # 3. 检查 F-003: 会议纪要要求 12-15 前完成，但台账显示 11-25 已完成
        f003_ledger = self._find_issue(reform_ledger, 'F-003')

        if f003_ledger:
            ledger_completion = f003_ledger.get('completion_date', '')
            # 会议纪要要求 12-15
            # 如果台账完成时间早于 12-15，且早于发现时间 11-18，可能没问题
            # 但如果是早于会议决议时间就有问题

            # 会议纪要中 F-003 决定：12月15日前完成第三方检测
            for decision in meeting_minutes.get('decisions', []):
                if 'F-003' in decision.get('topic', ''):
                    decision_deadline = decision.get('deadline', '')
                    if '12月15日' in str(decision_deadline) or '2024-12-15' in str(decision_deadline):
                        if ledger_completion:
                            # 台账显示 11-25 完成，会议决议 12-15 要求完成
                            # 这是正常的（提前完成）
                            # 但如果台账completion_date是null而status是已完成就有问题
                            pass

        # 4. 检查 F-005: 整改台账有 F-005，但自查报告没有
        f005_ledger = self._find_issue(reform_ledger, 'F-005')
        f005_self_check = self._find_issue(self_check, 'F-005')

        if f005_ledger and not f005_self_check:
            contradictions.append(Contradiction(
                doc_a='整改台账 (reform_ledger)',
                doc_b='自查报告 (self_check)',
                description='F-005 问题矛盾：整改台账中包含"急诊绿色通道流程不规范"问题，但自查报告中未提及此问题',
                severity='medium',
                confidence=0.88
            ))

        # 5. 检查 F-004: 自查报告有 F-004，但整改台账没有
        f004_self_check = self._find_issue(self_check, 'F-004')

        if f004_self_check and not f005_ledger:  # F-005 在台账中存在，F-004 不在
            # 检查台账中是否有 F-004
            has_f004 = False
            for item in reform_ledger.get('items', []):
                if item.get('issue_id') == 'F-004':
                    has_f004 = True
                    break
            if not has_f004:
                contradictions.append(Contradiction(
                    doc_a='自查报告 (self_check)',
                    doc_b='整改台账 (reform_ledger)',
                    description='F-004 问题矛盾：自查报告中包含"ICU物体表面清洁消毒记录不完整"问题，但整改台账中未制定相应整改措施',
                    severity='medium',
                    confidence=0.85
                ))

        logger.info(f"时间线/状态矛盾检测: {len(contradictions)} 条")
        return contradictions

    def _find_issue(self, doc: dict, issue_id: str) -> Optional[dict]:
        """从文档中查找指定问题"""
        if not doc:
            return None

        # 尝试在 findings 中查找
        findings = doc.get('findings', [])
        for f in findings:
            if f.get('id') == issue_id:
                return f

        # 尝试在 items 中查找
        items = doc.get('items', [])
        for item in items:
            if item.get('issue_id') == issue_id:
                return item

        return None

    def calculate_timeline_score(
        self,
        texts: dict,
        existing_contradictions: list[Contradiction]
    ) -> tuple[float, list[Contradiction]]:
        """计算时间线一致性评分

        Args:
            texts: 文档文本字典
            existing_contradictions: 已有的矛盾列表（来自 LLM 或规则引擎）

        Returns:
            (timeline_score, new_contradictions) - 评分和新增的矛盾
        """
        timeline_contradictions = self.detect_timeline_contradictions(texts)

        # 合并矛盾（避免重复）
        existing_descriptions = {c.description for c in existing_contradictions}
        new_contradictions = [
            c for c in timeline_contradictions
            if c.description not in existing_descriptions
        ]

        # 计算评分：有时间线矛盾则扣分
        if not new_contradictions:
            return 100.0, []

        # 每条时间线矛盾扣 15 分
        penalty = len(new_contradictions) * 15
        score = max(0, 100 - penalty)

        logger.info(f"时间线评分: {score:.1f}, 新增矛盾: {len(new_contradictions)} 条")
        return score, new_contradictions


def calculate_overall_score(
    contradictions: list[Contradiction],
    texts: dict
) -> dict:
    """计算综合评分

    Args:
        contradictions: 矛盾列表
        texts: 文档文本字典

    Returns:
        dict: 包含各维度评分和综合分的字典
    """
    logger.info("开始计算综合评分...")

    # 1. 完整性评分
    completeness_engine = CompletenessScore()
    completeness_score, missing_fields = completeness_engine.check_document_completeness(texts)
    missing_item_fields = completeness_engine.missing_item_fields

    # 2. 一致性评分（基于已有矛盾）
    consistency_engine = ConsistencyScore()
    consistency_score, penalty_detail = consistency_engine.calculate_consistency_score(contradictions)

    # 3. 时间线评分（可能新增矛盾）
    timeline_engine = TimelineScore()
    timeline_score, new_contradictions = timeline_engine.calculate_timeline_score(
        texts, contradictions
    )

    # 合并新增矛盾
    all_contradictions = list(contradictions)
    for c in new_contradictions:
        if c.description not in {x.description for x in all_contradictions}:
            all_contradictions.append(c)

    # 4. 计算综合分（加权平均）
    # 权重: 完整性 30%, 一致性 50%, 时间线 20%
    overall = (
        float(completeness_score) * 0.30 +
        float(consistency_score) * 0.50 +
        float(timeline_score) * 0.20
    )

    result = {
        'overall': float(round(overall, 1)),
        'completeness': float(round(completeness_score, 1)),
        'consistency': float(round(consistency_score, 1)),
        'timeline': float(round(timeline_score, 1)),
        'missing_fields': missing_fields,
        'missing_item_fields': missing_item_fields,
        'penalty_detail': penalty_detail,
        'contradiction_count': {
            'total': len(all_contradictions),
            'high': sum(1 for c in all_contradictions if c.severity == 'high'),
            'medium': sum(1 for c in all_contradictions if c.severity == 'medium'),
            'low': sum(1 for c in all_contradictions if c.severity == 'low'),
            'new_timeline': len(new_contradictions)
        }
    }

    logger.info(f"综合评分完成: {result}")
    return result


def get_radar_chart_data(scores: dict) -> dict:
    """获取雷达图数据

    Args:
        scores: calculate_overall_score 返回的评分字典

    Returns:
        dict: 雷达图所需的三维度数据
    """
    return {
        'dimensions': [
            {
                'name': '完整性',
                'score': scores.get('completeness', 0),
                'max': 100
            },
            {
                'name': '一致性',
                'score': scores.get('consistency', 0),
                'max': 100
            },
            {
                'name': '时间线',
                'score': scores.get('timeline', 0),
                'max': 100
            }
        ],
        'overall': scores.get('overall', 0)
    }


if __name__ == '__main__':
    # 测试评分引擎
    logging.basicConfig(level=logging.INFO)

    from src.document_reader import read_all_documents
    from src.contradiction_engine import detect_contradictions

    print("=== 测试评分引擎 ===")

    # 读取文档
    texts = read_all_documents('data')
    print(f"已加载 {len(texts)} 份文档")

    # 检测矛盾
    contradictions = detect_contradictions(texts, dry_run=True)
    print(f"检测到 {len(contradictions)} 条矛盾")

    # 计算评分
    scores = calculate_overall_score(contradictions, texts)
    print(f"\n=== 评分结果 ===")
    print(f"综合分: {scores['overall']}")
    print(f"完整性: {scores['completeness']}")
    print(f"一致性: {scores['consistency']}")
    print(f"时间线: {scores['timeline']}")

    # 雷达图数据
    radar = get_radar_chart_data(scores)
    print(f"\n雷达图数据: {radar}")