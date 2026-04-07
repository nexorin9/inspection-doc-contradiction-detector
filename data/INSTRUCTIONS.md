# 迎检材料矛盾检测器 - 数据格式说明

本文档说明迎检材料矛盾检测器所需的三份迎检材料的格式要求。

## 目录

- [概述](#概述)
- [数据结构](#数据结构)
- [字段说明](#字段说明)
- [格式示例](#格式示例)

## 概述

本工具检测以下三份迎检材料之间的逻辑矛盾：

1. **科室自查报告** (`self_check.json`) - 科室自行检查发现的问题清单
2. **整改台账** (`reform_ledger.json`) - 针对问题制定的整改措施跟踪记录
3. **会议纪要** (`meeting_minutes.json`) - 科室管理层讨论决策的会议记录

## 数据结构

### 1. 科室自查报告 (self_check.json)

```json
{
  "doc_type": "科室自查报告",
  "department": "科室名称",
  "reporting_period": "报告周期",
  "report_date": "报告日期 (YYYY-MM-DD)",
  "reported_by": "报告人",
  "status": "已提交 | 待提交",
  "findings": [
    {
      "id": "问题编号 (如 F-001)",
      "category": "问题类别",
      "description": "问题描述",
      "severity": "high | medium | low",
      "discovered_date": "发现问题日期 (YYYY-MM-DD)",
      "整改措施": "已采取/计划采取的整改措施",
      "整改状态": "已完成 | 整改中 | 待整改",
      "expected_completion": "预计完成日期 (YYYY-MM-DD)"
    }
  ],
  "summary": {
    "total_findings": 数字,
    "high_severity": 数字,
    "medium_severity": 数字,
    "completed": 数字,
    "in_progress": 数字
  },
  "unresolved_issues": ["未解决问题描述列表"]
}
```

**必填字段**：
- `department`: 科室名称
- `report_date`: 报告日期
- `findings`: 问题列表（数组）
- 每个 `finding` 必填：`id`, `description`, `discovered_date`, `整改状态`

### 2. 整改台账 (reform_ledger.json)

```json
{
  "doc_type": "整改台账",
  "department": "科室名称",
  "ledger_date": "台账编制日期 (YYYY-MM-DD)",
  "managed_by": "管理员/负责人",
  "status": "有效 | 归档",
  "items": [
    {
      "issue_id": "问题编号 (如 F-001)",
      "original_finding": "原始问题描述",
      "整改措施": "整改措施描述",
      "responsible_person": "责任人",
      "responsible_unit": "责任科室",
      "created_date": "创建日期 (YYYY-MM-DD)",
      "deadline": "截止日期 (YYYY-MM-DD)",
      "completion_date": "完成日期 (YYYY-MM-DD，null表示未完成)",
      "status": "已完成 | 整改中 | 超期",
      "verification_method": "验证方式",
      "remarks": "备注说明"
    }
  ],
  "summary": {
    "total_items": 数字,
    "completed": 数字,
    "in_progress": 数字,
    "overdue": 数字
  }
}
```

**必填字段**：
- `department`: 科室名称
- `ledger_date`: 编制日期
- `items`: 整改项列表（数组）
- 每个 `item` 必填：`issue_id`, `整改措施`, `created_date`, `status`

### 3. 会议纪要 (meeting_minutes.json)

```json
{
  "doc_type": "科主任办公会纪要",
  "department": "科室名称",
  "meeting_date": "会议日期 (YYYY-MM-DD)",
  "meeting_location": "会议地点",
  "chairperson": "主持人",
  "attendees": ["参会人列表"],
  "secretary": "记录人",
  "agenda": ["议题列表"],
  "decisions": [
    {
      "item_number": "决议项编号",
      "topic": "议题（包含问题编号如 F-001）",
      "decision": "决议内容",
      "responsible": "责任人",
      "deadline": "截止日期 (YYYY-MM-DD 或 '待定')"
    }
  ],
  "action_items": [
    {
      "action_id": "行动项编号",
      "description": "行动描述",
      "responsible": "责任人",
      "due_date": "截止日期 (YYYY-MM-DD)",
      "status": "进行中 | 已完成 | 待启动"
    }
  ],
  "next_meeting": "下次会议日期 (YYYY-MM-DD)"
}
```

**必填字段**：
- `department`: 科室名称
- `meeting_date`: 会议日期
- `decisions`: 决议列表（数组）
- 每个 `decision` 必填：`topic`, `decision`, `responsible`, `deadline`

## 字段说明

### 日期格式

- 推荐格式：`YYYY-MM-DD`（如 `2024-12-15`）
- 也支持：`YYYY年MM月DD日`、`YYYY/MM/DD`

### 问题编号

- 格式：`F-XXX`（如 `F-001`、`F-002`）
- 用于在不同文档间关联同一问题
- **重要**：同一问题在不同文档中应使用相同的编号

### 矛盾检测规则

本工具检测以下类型的矛盾：

1. **状态矛盾**
   - 自查报告显示"整改中"，但整改台账显示"已完成"

2. **措施矛盾**
   - 整改台账记录某措施已完成，但会议纪要决定"暂停"或"取消"

3. **时间线矛盾**
   - 整改完成时间早于问题发现时间
   - 会议仍在讨论已完成整改事项的完成时间

4. **缺失矛盾**
   - 整改台账或自查报告中提到的问题在另一份文档中缺失

5. **数据不一致**
   - 同一指标在不同文档中数值不同

## 格式示例

请参考本目录下的示例文件：
- `self_check.json` - 科室自查报告示例
- `reform_ledger.json` - 整改台账示例
- `meeting_minutes.json` - 会议纪要示例

## 常见问题

**Q: 某份文档缺少某个字段怎么办？**
A: 必填字段不能缺失，否则会影响检测准确性。可选字段可以为空字符串或 null。

**Q: 问题编号一定要用 F-XXX 格式吗？**
A: 是的，本工具使用正则表达式 `F-\d{3}` 提取问题编号。修改编号格式可能导致关联失败。

**Q: 三份文档的科室名称必须一致吗？**
A: 建议一致，但工具不会因为科室名称不一致而报错。

**Q: 日期可以填未来的日期吗？**
A: 可以，但如果是"已完成"状态，完成日期不应晚于问题发现日期。

## 技术支持

如有问题，请查阅项目 GitHub 仓库或联系开发者。
