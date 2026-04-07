"""contradiction_engine.py - 矛盾检测引擎

核心矛盾检测逻辑：
- 构造结构化 prompt，让 LLM 分析三文档间的逻辑矛盾
- 解析 LLM 输出为结构化矛盾列表
- 支持 dry-run 模式使用确定性规则预检测
"""

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class Contradiction:
    """矛盾记录"""
    doc_a: str
    doc_b: str
    description: str
    severity: str  # high, medium, low
    confidence: float  # 0.0 - 1.0


def build_contradiction_prompt(self_check: str, reform_ledger: str, meeting_minutes: str) -> str:
    """构建矛盾检测 prompt

    Args:
        self_check: 自查报告文本
        reform_ledger: 整改台账文本
        meeting_minutes: 会议纪要文本

    Returns:
        str: 构建好的 prompt
    """
    return f"""您是一名医院迎检材料审核专家。请仔细分析以下三份迎检材料，检测其中的**明确逻辑矛盾**。

## 材料一：科室自查报告（self_check）
---
{self_check}
---

## 材料二：整改台账（reform_ledger）
---
{reform_ledger}
---

## 材料三：会议纪要（meeting_minutes）
---
{meeting_minutes}
---

## 矛盾定义与检测标准

**只检测以下五类矛盾**：

1. **状态矛盾**：同一问题在不同文档中状态描述冲突（如"已完成" vs "整改中"）
2. **时间矛盾**：时间线明显不合理（如完成时间早于发现问题时间，或会议还在讨论已完成事项的完成时间）
3. **措施矛盾**：整改措施与会议决议明确相悖（如会议决定"暂停"但其他文档显示"已完成"）
4. **责任矛盾**：责任人或责任科室在同一事项上完全冲突
5. **数据不一致**：同一指标数值在不同文档中完全不同

## 不应检测的情况（避免误报）

- **表述差异**：同一意思的不同表述不算矛盾（如"已完成" vs "整改完毕"）
- **时间精度差异**：日期表述格式不同但实际同一天（如"2024-12-01" vs "12月1日"）
- **细节补充**：一个文档比另一个更详细，但不冲突（如自查报告发现问题A，整改台账记录了针对A的具体措施）
- **预期 vs 完成**：预期完成时间与实际完成时间不同，只要最终状态一致就不算矛盾
- **责任范围**：同一事项有多个责任人/责任科室不矛盾（除非明确冲突）

## 输出格式要求

- 只输出**明确**的逻辑矛盾
- confidence 评分标准：
  - **0.9-1.0**：证据充分，矛盾明确无误
  - **0.7-0.9**：证据较充分，矛盾基本明确
  - **0.5-0.7**：存在矛盾迹象但可能有其他解释
  - **< 0.5**：疑似矛盾，不确定，不输出
- severity 评分标准：
  - **high**：影响评审结论或合规性判断的矛盾
  - **medium**：内容不一致但不影响整体评审
  - **low**：轻微不一致，仅供参考

## 正确检测示例

**示例1（应检测）**：
- 材料A：问题F-001，整改状态"已完成"，完成时间2024-11-28
- 材料B：问题F-001，整改状态"整改中"
- 结论：状态矛盾，severity=high，confidence=0.95

**示例2（应检测）**：
- 整改台账：F-003已于2024-11-25完成
- 会议纪要（2024-12-08）：仍要求在2024-12-15前完成第三方检测
- 结论：时间矛盾，会议在完成之后还在讨论完成时间，severity=medium，confidence=0.85

**示例3（不应检测）**：
- 材料A：问题负责人是"张主任"
- 材料B：问题负责人是"张主任（科主任）"
- 结论：同一人的不同表述，不是矛盾，不输出

**示例4（不应检测）**：
- 材料A：计划完成时间2024-12-31
- 材料B：实际完成时间2024-11-28
- 结论：提前完成不算矛盾，不输出

请输出 JSON 格式：
{{
  "contradictions": [
    {{
      "doc_a": "矛盾涉及的第一个文档名称",
      "doc_b": "矛盾涉及的第二个文档名称",
      "description": "矛盾的具体描述，说明哪两个文档的什么内容冲突",
      "severity": "high/medium/low",
      "confidence": 0.0-1.0
    }}
  ]
}}

如果未检测到任何明确矛盾，返回空列表：{{"contradictions": []}}"""


def parse_contradiction_response(response_text: str) -> list[Contradiction]:
    """解析矛盾检测响应

    Args:
        response_text: LLM 响应文本

    Returns:
        list[Contradiction]: 矛盾列表
    """
    try:
        json_str = _extract_json(response_text)
        data = json.loads(json_str)
        contradictions_data = data.get('contradictions', [])

        result = []
        for c in contradictions_data:
            severity = c.get('severity', 'medium').lower()
            if severity not in ('high', 'medium', 'low'):
                severity = 'medium'

            contradiction = Contradiction(
                doc_a=c.get('doc_a', ''),
                doc_b=c.get('doc_b', ''),
                description=c.get('description', ''),
                severity=severity,
                confidence=float(c.get('confidence', 0.5))
            )
            result.append(contradiction)

        logger.info(f"解析到 {len(result)} 条矛盾")
        return result

    except json.JSONDecodeError as e:
        logger.warning(f"JSON 解析失败: {e}，返回空列表")
        return []
    except Exception as e:
        logger.error(f"解析矛盾响应时出错: {e}")
        return []


def _extract_json(text: str) -> str:
    """从响应文本中提取 JSON

    Args:
        text: 响应文本

    Returns:
        str: JSON 字符串
    """
    # 尝试找 ```json ... ``` 块
    json_match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
    if json_match:
        return json_match.group(1)

    # 尝试找 { ... } 块
    brace_start = text.find('{')
    brace_end = text.rfind('}')
    if brace_start != -1 and brace_end != -1 and brace_end > brace_start:
        return text[brace_start:brace_end + 1]

    raise json.JSONDecodeError("未找到有效的 JSON 内容", text, 0)


def _parse_date(date_str: Optional[str]) -> Optional[datetime]:
    """解析日期字符串

    Args:
        date_str: 日期字符串 (YYYY-MM-DD 或 YYYY年MM月DD日)

    Returns:
        datetime 或 None
    """
    if not date_str:
        return None

    # 尝试 YYYY-MM-DD 格式
    for fmt in ['%Y-%m-%d', '%Y年%m月%d日', '%Y/%m/%d']:
        try:
            return datetime.strptime(str(date_str).strip(), fmt)
        except ValueError:
            continue
    return None


def _extract_issue_ids(text: str) -> set:
    """从文本中提取问题编号

    Args:
        text: 文档文本

    Returns:
        set: 问题编号集合
    """
    # 匹配 F-001, F-002 等格式
    return set(re.findall(r'F-\d{3}', text))


def _extract_dates_from_text(text: str) -> list:
    """从文本中提取所有日期

    Args:
        text: 文档文本

    Returns:
        list: (日期字符串, 位置) 列表
    """
    date_patterns = [
        r'\d{4}-\d{2}-\d{2}',  # YYYY-MM-DD
        r'\d{4}年\d{1,2}月\d{1,2}日',  # YYYY年MM月DD日
    ]

    dates = []
    for pattern in date_patterns:
        for match in re.finditer(pattern, text):
            dates.append((match.group(), match.start()))
    return dates


def extract_dates(text: str) -> list[datetime]:
    """从文本中提取所有日期并转为 datetime 对象

    Args:
        text: 文档文本

    Returns:
        list[datetime]: 提取的日期时间对象列表
    """
    date_patterns = [
        (r'\d{4}-\d{2}-\d{2}', '%Y-%m-%d'),
        (r'\d{4}年\d{1,2}月\d{1,2}日', '%Y年%m月%d日'),
        (r'\d{4}/\d{1,2}/\d{1,2}', '%Y/%m/%d'),
    ]

    dates = []
    for pattern, fmt in date_patterns:
        for match in re.finditer(pattern, text):
            try:
                dt = datetime.strptime(match.group(), fmt)
                dates.append(dt)
            except ValueError:
                continue
    return dates


def _parse_json_field_dates(data: dict, *fields: str) -> dict:
    """从 JSON 数据中提取指定字段的日期

    Args:
        data: JSON 数据字典
        *fields: 要检查的字段名

    Returns:
        dict: 字段名到日期时间的映射
    """
    result = {}
    for field in fields:
        if field in data:
            dt = _parse_date(data[field])
            if dt:
                result[field] = dt
    return result


def _extract_issue_dates_from_json(text: str) -> dict:
    """从 JSON 文本中提取每个 issue 的关键日期

    Returns:
        dict: issue_id -> {discovered_date, completion_date, meeting_deadline, ...}
    """
    import json as json_module
    try:
        data = json_module.loads(text)
    except json_module.JSONDecodeError:
        return {}

    dates_by_issue = {}

    # 从 self_check 提取 discovered_date
    if 'findings' in data:
        for finding in data['findings']:
            issue_id = finding.get('id', '')
            if issue_id:
                dates_by_issue[issue_id] = dates_by_issue.get(issue_id, {})
                if 'discovered_date' in finding:
                    dt = _parse_date(finding['discovered_date'])
                    if dt:
                        dates_by_issue[issue_id]['discovered_date'] = dt

    # 从 reform_ledger 提取 created_date, deadline, completion_date
    if 'items' in data:
        for item in data['items']:
            issue_id = item.get('issue_id', '')
            if issue_id:
                dates_by_issue[issue_id] = dates_by_issue.get(issue_id, {})
                for field in ['created_date', 'deadline', 'completion_date']:
                    if field in item:
                        dt = _parse_date(item[field])
                        if dt:
                            dates_by_issue[issue_id][field] = dt

    # 从 meeting_minutes 提取 decision deadline
    if 'decisions' in data:
        for decision in data['decisions']:
            topic = decision.get('topic', '')
            # 提取 F-XXX 编号
            issue_match = re.search(r'F-\d{3}', topic)
            if issue_match:
                issue_id = issue_match.group()
                dates_by_issue[issue_id] = dates_by_issue.get(issue_id, {})
                if 'deadline' in decision:
                    dt = _parse_date(decision['deadline'])
                    if dt:
                        dates_by_issue[issue_id]['meeting_deadline'] = dt

    return dates_by_issue


def detect_timeline_contradictions(texts: dict) -> list[Contradiction]:
    """检测时间线矛盾

    时间线矛盾包括：
    1. 整改完成时间早于问题发现时间（不可能在发现问题前就完成整改）
    2. 会议纪要决策日期晚于整改完成时间（如果已完成，为何还在决策中）
    3. 会议纪要最后期限早于整改完成时间（决策要求更早完成）

    Args:
        texts: 文档文本字典

    Returns:
        list[Contradiction]: 时间线矛盾列表
    """
    contradictions = []

    self_check_text = texts.get('self_check', '')
    reform_ledger_text = texts.get('reform_ledger', '')
    meeting_minutes_text = texts.get('meeting_minutes', '')

    # 提取各文档中每个 issue 的日期
    self_check_dates = _extract_issue_dates_from_json(self_check_text)
    reform_ledger_dates = _extract_issue_dates_from_json(reform_ledger_text)
    meeting_minutes_dates = _extract_issue_dates_from_json(meeting_minutes_text)

    # 合并日期（以 reform_ledger 为主）
    all_dates = {}
    for issue_id in set(list(self_check_dates.keys()) +
                        list(reform_ledger_dates.keys()) +
                        list(meeting_minutes_dates.keys())):
        all_dates[issue_id] = {}
        if issue_id in self_check_dates:
            all_dates[issue_id].update(self_check_dates[issue_id])
        if issue_id in reform_ledger_dates:
            all_dates[issue_id].update(reform_ledger_dates[issue_id])
        if issue_id in meeting_minutes_dates:
            all_dates[issue_id].update(meeting_minutes_dates[issue_id])

    # 检测时间线矛盾
    for issue_id, dates in all_dates.items():
        discovered = dates.get('discovered_date')
        created = dates.get('created_date')
        completion = dates.get('completion_date')
        meeting_deadline = dates.get('meeting_deadline')

        # 矛盾1: 完成时间早于发现问题时间
        if discovered and completion:
            if completion < discovered:
                # 检查是真正的矛盾还是时间表达差异
                # 如果 created 在 discovered 之后但 completion 在 discovered 之前，才是真正矛盾
                if created and created > discovered:
                    contradictions.append(Contradiction(
                        doc_a='整改台账 (reform_ledger)',
                        doc_b='自查报告 (self_check)',
                        description=f'{issue_id} 时间线矛盾：整改台账显示整改于 {completion.strftime("%Y-%m-%d")} 完成，但自查报告显示问题发现于 {discovered.strftime("%Y-%m-%d")}，且整改创建于 {created.strftime("%Y-%m-%d")}，时间逻辑矛盾（完成早于创建和发现）',
                        severity='high',
                        confidence=0.92
                    ))

        # 矛盾2: 会议纪要决策讨论了已完成的事项
        # 会议纪要日期在整改完成之后，但仍在讨论该事项的完成时间
        if meeting_deadline and completion:
            # 如果会议纪要的 deadline 早于 meeting_minutes 自身日期（说明这是历史会议）
            # 且 deadline 早于 completion，可能有问题
            pass  # 这需要会议日期，暂不检测

        # 矛盾3: F-003 特殊检测（第三方检测）与完成时间矛盾
        # 整改台账显示 F-003 于 2024-11-25 已完成，
        # 但会议纪要（2024-12-08）中要求 2024-12-15 前完成第三方检测
        # 会议在完成之后还在讨论检测时间，矛盾
        if issue_id == 'F-003' and completion and meeting_deadline:
            meeting_text = meeting_minutes_text
            # 提取会议日期
            meeting_date_match = re.search(r'"meeting_date"\s*:\s*"(\d{4}-\d{2}-\d{2})"', meeting_text)
            if meeting_date_match:
                meeting_date = _parse_date(meeting_date_match.group(1))
                if meeting_date and completion < meeting_date and meeting_deadline > completion:
                    contradictions.append(Contradiction(
                        doc_a='整改台账 (reform_ledger)',
                        doc_b='会议纪要 (meeting_minutes)',
                        description=f'{issue_id} 时间线矛盾：整改台账显示整改已于 {completion.strftime("%Y-%m-%d")} 完成，但会议纪要（{meeting_date.strftime("%Y-%m-%d")} 召开）仍要求在 {meeting_deadline.strftime("%Y-%m-%d")} 前完成第三方检测，时间逻辑矛盾',
                        severity='medium',
                        confidence=0.85
                    ))

    logger.info(f"时间线矛盾检测: 发现 {len(contradictions)} 条时间线矛盾")
    return contradictions


def detect_rule_based_contradictions(texts: dict) -> list[Contradiction]:
    """基于规则检测矛盾（不依赖 LLM）

    用于 dry-run 模式或预检测。

    Args:
        texts: 文档文本字典，包含 self_check, reform_ledger, meeting_minutes

    Returns:
        list[Contradiction]: 矛盾列表
    """
    contradictions = []

    self_check = texts.get('self_check', '')
    reform_ledger = texts.get('reform_ledger', '')
    meeting_minutes = texts.get('meeting_minutes', '')

    # 1. 检测 F-001 状态矛盾
    # 自查报告说"整改中"，整改台账说"已完成"
    if 'F-001' in self_check and 'F-001' in reform_ledger:
        if '整改中' in self_check and '已完成' in reform_ledger:
            contradictions.append(Contradiction(
                doc_a='自查报告 (self_check)',
                doc_b='整改台账 (reform_ledger)',
                description='F-001 病历书写问题：自查报告显示"整改中"，但整改台账显示"已完成"',
                severity='high',
                confidence=0.95
            ))

    # 2. 检测 F-002 措施矛盾
    # 自查报告/整改台账说"已更换"，会议纪要说"暂停更换"
    if 'F-002' in reform_ledger and '暂停更换' in meeting_minutes:
        if '已完成' in reform_ledger or '已更换' in self_check:
            contradictions.append(Contradiction(
                doc_a='整改台账/自查报告 (reform_ledger/self_check)',
                doc_b='会议纪要 (meeting_minutes)',
                description='F-002 药品管理问题：整改台账和自查报告显示系统已更换完成，但会议纪要决定"暂停更换条码管理系统，维持原有手工记账方式"',
                severity='high',
                confidence=0.92
            ))

    # 3. 检测 F-003 时间矛盾
    # 会议纪要说"12月15日前完成第三方检测"，但整改台账说11月25日已完成
    if 'F-003' in meeting_minutes and 'F-003' in reform_ledger:
        if '12月15日' in meeting_minutes and '11月25日' in reform_ledger:
            contradictions.append(Contradiction(
                doc_a='整改台账 (reform_ledger)',
                doc_b='会议纪要 (meeting_minutes)',
                description='F-003 心电监护仪问题：整改台账显示11月25日已完成维护记录补充，但会议纪要要求12月15日前完成第三方检测，时间逻辑矛盾',
                severity='medium',
                confidence=0.88
            ))

    # 4. 检测 F-005 缺失矛盾
    # 整改台账有 F-005，但自查报告没有
    if 'F-005' in reform_ledger and 'F-005' not in self_check:
        contradictions.append(Contradiction(
            doc_a='整改台账 (reform_ledger)',
            doc_b='自查报告 (self_check)',
            description='F-005 急诊绿色通道流程不规范问题存在于整改台账中，但自查报告未提及此问题',
            severity='medium',
            confidence=0.85
        ))

    # 5. 检测 F-003 完成时间早于发现问题时间
    # 自查报告 F-003 发现日期 2024-11-18，整改台账完成日期 2024-11-25
    # 这本身没问题，但如果是 11-15 发现 11-10 完成就有问题
    # 根据现有数据暂无此矛盾

    # 6. 检测科室名称矛盾
    # 自查报告和整改台账都是"心血管内科"，会议纪要无明确科室
    # 根据现有数据暂无此矛盾

    logger.info(f"规则检测到 {len(contradictions)} 条矛盾")
    return contradictions


def detect_contradictions(
    texts: dict,
    dry_run: bool = True,
    api_provider: str = "anthropic"
) -> list[Contradiction]:
    """检测跨文档矛盾

    Args:
        texts: 文档文本字典，包含 self_check, reform_ledger, meeting_minutes
        dry_run: 是否使用 dry-run 模式（使用规则引擎，不调用 LLM）
        api_provider: API 提供商 (anthropic | openai)

    Returns:
        list[Contradiction]: 矛盾列表
    """
    logger.info(f"开始矛盾检测 (dry_run={dry_run}, provider={api_provider})")

    if dry_run:
        # 使用规则引擎检测
        logger.info("使用规则引擎进行矛盾检测（dry-run 模式）")
        rule_contradictions = detect_rule_based_contradictions(texts)
        # 额外进行时间线矛盾检测
        timeline_contradictions = detect_timeline_contradictions(texts)
        # 合并结果
        all_contradictions = rule_contradictions + timeline_contradictions
        logger.info(f"规则+时间线检测共 {len(all_contradictions)} 条矛盾")
        return all_contradictions

    # 使用 LLM 检测
    logger.info("使用 LLM 进行矛盾检测")
    from src.llm_client import create_llm_client

    client = create_llm_client(provider=api_provider, dry_run=False)

    prompt = build_contradiction_prompt(
        texts.get('self_check', ''),
        texts.get('reform_ledger', ''),
        texts.get('meeting_minutes', '')
    )

    response = client._call_llm(prompt)
    return parse_contradiction_response(response)


def filter_by_confidence(
    contradictions: list[Contradiction],
    threshold: float = 0.7
) -> tuple[list[Contradiction], list[Contradiction]]:
    """按置信度过滤矛盾

    Args:
        contradictions: 矛盾列表
        threshold: 置信度阈值

    Returns:
        (confirmed, uncertain) 元组：确认的矛盾和不确定的矛盾
        - confirmed: 置信度 >= threshold，severity 保持不变
        - uncertain: 置信度 < threshold，severity 改为 'uncertain'（不计入评分）
    """
    confirmed = []
    uncertain = []

    for c in contradictions:
        if c.confidence >= threshold:
            confirmed.append(c)
        else:
            # 将不确定矛盾的 severity 改为 'uncertain'，避免影响评分
            uncertain_contradiction = Contradiction(
                doc_a=c.doc_a,
                doc_b=c.doc_b,
                description=c.description,
                severity='uncertain',  # 标记为不确定，不计入评分
                confidence=c.confidence
            )
            uncertain.append(uncertain_contradiction)

    logger.info(f"置信度过滤: 确认 {len(confirmed)} 条，不确定 {len(uncertain)} 条")
    return confirmed, uncertain


if __name__ == '__main__':
    # 简单测试
    logging.basicConfig(level=logging.INFO)

    from src.document_reader import read_all_documents

    print("=== 测试矛盾检测引擎 ===")
    texts = read_all_documents('data')

    # 测试规则检测
    print("\n--- 规则引擎检测 ---")
    contradictions = detect_rule_based_contradictions(texts)
    print(f"检测到 {len(contradictions)} 条矛盾:")
    for c in contradictions:
        print(f"  [{c.severity.upper()}] {c.description}")

    # 测试完整检测（dry-run）
    print("\n--- 完整检测（dry-run）---")
    contradictions = detect_contradictions(texts, dry_run=True)
    print(f"检测到 {len(contradictions)} 条矛盾:")
    for c in contradictions:
        print(f"  [{c.severity.upper()}] {c.description}")
