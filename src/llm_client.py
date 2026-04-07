"""llm_client.py - LLM API 客户端

支持 Anthropic Claude 和 OpenAI GPT-4，统一接口便于切换。
"""

import json
import logging
import os
from dataclasses import dataclass, asdict
from typing import Optional

from dotenv import load_dotenv

logger = logging.getLogger(__name__)


class LLMAPIError(Exception):
    """LLM API 调用错误"""
    pass


class APIKeyNotFoundError(Exception):
    """API Key 未找到"""
    pass


@dataclass
class ContradictionResult:
    """矛盾检测结果"""
    doc_a: str
    doc_b: str
    description: str
    severity: str  # high, medium, low
    confidence: float  # 0.0 - 1.0


@dataclass
class MaterialRating:
    """材料评分结果"""
    completeness: float  # 0-100
    consistency: float  # 0-100
    timeline: float  # 0-100
    overall: float  # 0-100
    details: dict


class LLMClient:
    """LLM API 客户端

    支持 Anthropic Claude 和 OpenAI GPT-4，统一接口便于切换。
    """

    def __init__(self, api_key: Optional[str] = None, provider: str = "anthropic"):
        """初始化 LLM 客户端

        Args:
            api_key: API 密钥（如果为 None，从环境变量读取）
            provider: API 提供商 (anthropic | openai)
        """
        self.provider = provider.lower()
        if api_key:
            self.api_key = api_key
        elif self.provider == "anthropic":
            self.api_key = os.environ.get("ANTHROPIC_API_KEY")
        elif self.provider == "openai":
            self.api_key = os.environ.get("OPENAI_API_KEY")
        else:
            raise ValueError(f"不支持的 API 提供商: {provider}")

        if not self.api_key:
            raise APIKeyNotFoundError(
                f"未找到 API Key：{provider} 模式需要 API Key\n"
                f"提示：您可以使用 --dry-run 模式运行（无需 API Key）\n"
                f"或设置环境变量 ANTHROPIC_API_KEY（Anthropic Claude）或 OPENAI_API_KEY（OpenAI GPT-4）\n"
                f"参考 .env.example 文件"
            )

        self._client = None

    @classmethod
    def from_env(cls, provider: str = "anthropic") -> "LLMClient":
        """从环境变量创建 LLM 客户端

        Args:
            provider: API 提供商 (anthropic | openai)

        Returns:
            LLMClient 实例
        """
        # 确保 dotenv 已加载
        load_dotenv()
        return cls(provider=provider)

    def _get_client(self):
        """获取底层 API 客户端（延迟初始化）"""
        if self._client is None:
            if self.provider == "anthropic":
                try:
                    from anthropic import Anthropic
                    self._client = Anthropic(api_key=self.api_key)
                except ImportError:
                    raise LLMAPIError("请安装 anthropic SDK: pip install anthropic")
            elif self.provider == "openai":
                try:
                    from openai import OpenAI
                    self._client = OpenAI(api_key=self.api_key)
                except ImportError:
                    raise LLMAPIError("请安装 openai SDK: pip install openai")
        return self._client

    def detect_contradictions(
        self,
        self_check: str,
        reform_ledger: str,
        meeting_minutes: str
    ) -> list[dict]:
        """检测跨文档矛盾

        Args:
            self_check: 自查报告文本
            reform_ledger: 整改台账文本
            meeting_minutes: 会议纪要文本

        Returns:
            list[dict]: 矛盾列表，每项包含 doc_a, doc_b, description, severity, confidence
        """
        prompt = self._build_contradiction_prompt(
            self_check, reform_ledger, meeting_minutes
        )

        response = self._call_llm(prompt)
        return self._parse_contradiction_response(response)

    def rate_material(self, texts: dict) -> dict:
        """评估材料质量

        Args:
            texts: 文档文本字典，包含 self_check, reform_ledger, meeting_minutes

        Returns:
            dict: 评分结果，包含 completeness, consistency, timeline, overall
        """
        prompt = self._build_rating_prompt(texts)
        response = self._call_llm(prompt)
        return self._parse_rating_response(response)

    def _build_contradiction_prompt(
        self,
        self_check: str,
        reform_ledger: str,
        meeting_minutes: str
    ) -> str:
        """构建矛盾检测 prompt"""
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

    def _build_rating_prompt(self, texts: dict) -> str:
        """构建材料评分 prompt"""
        return f"""请评估以下迎检材料的完整性和一致性。

## 材料一：科室自查报告（self_check）
---
{texts.get('self_check', '')}
---

## 材料二：整改台账（reform_ledger）
---
{texts.get('reform_ledger', '')}
---

## 材料三：会议纪要（meeting_minutes）
---
{texts.get('meeting_minutes', '')}
---

请从以下三个维度评分（0-100分）：
1. **完整性 (completeness)**：文档字段是否完整，必填项是否缺失
2. **一致性 (consistency)**：文档间的数据、表述是否一致
3. **时间线 (timeline)**：时间顺序是否合理，逻辑是否通顺

请以 JSON 格式输出评分结果：
{{
  "completeness": 0-100,
  "consistency": 0-100,
  "timeline": 0-100,
  "overall": 0-100,
  "details": {{
    "completeness_issues": ["完整性问题列表"],
    "consistency_issues": ["一致性问题列表"],
    "timeline_issues": ["时间线问题列表"]
  }}
}}"""

    def _call_llm(self, prompt: str) -> str:
        """调用 LLM API

        Args:
            prompt: 输入提示词

        Returns:
            str: LLM 响应文本
        """
        client = self._get_client()

        if self.provider == "anthropic":
            try:
                response = client.messages.create(
                    model="claude-sonnet-4-20250514",
                    max_tokens=4096,
                    messages=[
                        {
                            "role": "user",
                            "content": prompt
                        }
                    ]
                )
                return response.content[0].text
            except Exception as e:
                raise LLMAPIError(f"Anthropic API 调用失败: {e}")

        elif self.provider == "openai":
            try:
                response = client.chat.completions.create(
                    model="gpt-4o",
                    messages=[
                        {
                            "role": "user",
                            "content": prompt
                        }
                    ],
                    max_tokens=4096
                )
                return response.choices[0].message.content
            except Exception as e:
                raise LLMAPIError(f"OpenAI API 调用失败: {e}")

        else:
            raise LLMAPIError(f"不支持的 API 提供商: {self.provider}")

    def _parse_contradiction_response(self, response_text: str) -> list[dict]:
        """解析矛盾检测响应

        Args:
            response_text: LLM 响应文本

        Returns:
            list[dict]: 矛盾列表
        """
        try:
            # 尝试提取 JSON
            json_str = self._extract_json(response_text)
            data = json.loads(json_str)
            contradictions = data.get('contradictions', [])

            # 验证和规范化
            result = []
            for c in contradictions:
                result.append({
                    'doc_a': c.get('doc_a', ''),
                    'doc_b': c.get('doc_b', ''),
                    'description': c.get('description', ''),
                    'severity': c.get('severity', 'medium').lower(),
                    'confidence': float(c.get('confidence', 0.5))
                })

            logger.info(f"检测到 {len(result)} 处矛盾")
            return result

        except json.JSONDecodeError as e:
            logger.warning(f"JSON 解析失败: {e}，返回空列表")
            return []
        except Exception as e:
            logger.error(f"解析矛盾响应时出错: {e}")
            return []

    def _parse_rating_response(self, response_text: str) -> dict:
        """解析材料评分响应

        Args:
            response_text: LLM 响应文本

        Returns:
            dict: 评分结果
        """
        try:
            json_str = self._extract_json(response_text)
            data = json.loads(json_str)

            return {
                'completeness': float(data.get('completeness', 0)),
                'consistency': float(data.get('consistency', 0)),
                'timeline': float(data.get('timeline', 0)),
                'overall': float(data.get('overall', 0)),
                'details': data.get('details', {})
            }

        except json.JSONDecodeError as e:
            logger.warning(f"JSON 解析失败: {e}，返回默认评分")
            return {
                'completeness': 50.0,
                'consistency': 50.0,
                'timeline': 50.0,
                'overall': 50.0,
                'details': {'error': str(e)}
            }
        except Exception as e:
            logger.error(f"解析评分响应时出错: {e}")
            return {
                'completeness': 50.0,
                'consistency': 50.0,
                'timeline': 50.0,
                'overall': 50.0,
                'details': {'error': str(e)}
            }

    def _extract_json(self, text: str) -> str:
        """从响应文本中提取 JSON

        Args:
            text: 响应文本

        Returns:
            str: JSON 字符串
        """
        # 尝试找 ```json ... ``` 块
        import re
        json_match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if json_match:
            return json_match.group(1)

        # 尝试找 { ... } 块
        brace_start = text.find('{')
        brace_end = text.rfind('}')
        if brace_start != -1 and brace_end != -1 and brace_end > brace_start:
            return text[brace_start:brace_end + 1]

        raise json.JSONDecodeError("未找到有效的 JSON 内容", text, 0)


# Mock 客户端用于 dry-run 模式
class MockLLMClient(LLMClient):
    """Mock LLM 客户端（用于 dry-run 模式）"""

    def __init__(self):
        """初始化 Mock 客户端"""
        self.provider = "mock"
        self.api_key = "mock-key"

    @classmethod
    def from_env(cls, provider: str = "anthropic") -> "MockLLMClient":
        return cls()

    def detect_contradictions(
        self,
        self_check: str,
        reform_ledger: str,
        meeting_minutes: str
    ) -> list[dict]:
        """返回模拟矛盾数据"""
        logger.info("使用 Mock LLM 客户端（dry-run 模式）")
        return [
            {
                'doc_a': '整改台账 (reform_ledger)',
                'doc_b': '自查报告 (self_check)',
                'description': '整改台账显示"医疗质量管理制度不健全"问题已于2026-03-01整改完成，但自查报告中无此问题关闭记录',
                'severity': 'high',
                'confidence': 0.95
            },
            {
                'doc_a': '会议纪要 (meeting_minutes)',
                'doc_b': '整改台账 (reform_ledger)',
                'description': '会议纪要决定2026-03-15前完成培训，但整改台账显示同一培训已于2026-03-10完成，时间逻辑矛盾',
                'severity': 'medium',
                'confidence': 0.88
            },
            {
                'doc_a': '自查报告 (self_check)',
                'doc_b': '会议纪要 (meeting_minutes)',
                'description': '自查报告中科室名称为"呼吸内科"，但会议纪要中参会部门为"心内科"，责任科室不一致',
                'severity': 'low',
                'confidence': 0.75
            }
        ]

    def rate_material(self, texts: dict) -> dict:
        """返回模拟评分数据"""
        logger.info("使用 Mock LLM 客户端评分（dry-run 模式）")
        return {
            'completeness': 72.0,
            'consistency': 65.0,
            'timeline': 78.0,
            'overall': 71.7,
            'details': {
                'completeness_issues': [
                    '自查报告中缺少问题整改期限',
                    '整改台账中缺少责任人签字'
                ],
                'consistency_issues': [
                    '同一问题在不同文档中状态描述不一致'
                ],
                'timeline_issues': []
            }
        }

    def _call_llm(self, prompt: str) -> str:
        """Mock 调用"""
        return "{}"


def create_llm_client(provider: str = "anthropic", dry_run: bool = False) -> LLMClient:
    """工厂函数：创建 LLM 客户端

    Args:
        provider: API 提供商 (anthropic | openai)
        dry_run: 是否使用 mock 客户端

    Returns:
        LLMClient 实例
    """
    if dry_run:
        return MockLLMClient()

    load_dotenv()
    return LLMClient.from_env(provider=provider)


if __name__ == '__main__':
    # 简单测试
    logging.basicConfig(level=logging.INFO)

    # 测试 Mock 客户端
    print("=== 测试 Mock LLM 客户端 ===")
    mock_client = MockLLMClient()
    contradictions = mock_client.detect_contradictions(
        "自查报告内容", "整改台账内容", "会议纪要内容"
    )
    print(f"检测到 {len(contradictions)} 处矛盾:")
    for c in contradictions:
        print(f"  - [{c['severity']}] {c['description']}")

    ratings = mock_client.rate_material({
        'self_check': '自查报告',
        'reform_ledger': '整改台账',
        'meeting_minutes': '会议纪要'
    })
    print(f"\n材料评分: {ratings['overall']} 分")