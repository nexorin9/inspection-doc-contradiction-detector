/**
 * inspection-doc-contradiction-detector - HTML Report Generator
 *
 * 迎检材料跨文档矛盾检测器 HTML 报告生成器
 * 将 Python 引擎输出的 JSON 结果注入 HTML 模板，生成最终报告文件
 */

import * as fs from 'fs';
import * as path from 'path';

export interface Contradiction {
    doc_a: string;
    doc_b: string;
    description: string;
    severity: 'high' | 'medium' | 'low' | 'uncertain';
    confidence: number;
}

export interface Scores {
    overall: number;
    completeness: number;
    consistency: number;
    timeline: number;
}

export interface DocumentInfo {
    name: string;
    status: 'complete' | 'incomplete';
    fieldCount: number;
    totalFields: number;
}

export interface AnalysisResult {
    contradictions: Contradiction[];
    scores: Scores;
    documents: {
        self_check: DocumentInfo;
        reform_ledger: DocumentInfo;
        meeting_minutes: DocumentInfo;
    };
    generated_at: string;
    data_range: string;
}

export interface RadarChartData {
    completeness_x: number;
    completeness_y: number;
    consistency_x: number;
    consistency_y: number;
    timeline_x: number;
    timeline_y: number;
    data_points: string;
}

/**
 * 读取 HTML 模板文件
 */
export function readTemplate(templatePath: string): string {
    if (!fs.existsSync(templatePath)) {
        throw new Error(`模板文件不存在: ${templatePath}`);
    }
    return fs.readFileSync(templatePath, 'utf-8');
}

/**
 * HTML 转义
 */
function escapeHtml(text: string): string {
    if (text === undefined || text === null) return '';
    return String(text)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}

/**
 * 生成雷达图数据点
 * 雷达图是六边形，但只有三个维度，所以数据点在三个轴上
 */
function calculateRadarChartData(scores: Scores): RadarChartData {
    // 雷达图中心点
    const centerX = 200;
    const centerY = 200;

    // 最大半径（到完整性顶点的距离）
    const maxRadius = 170;

    // 三个维度的角度（从顶部开始，顺时针）
    // 完整性: 顶部 (-90度)
    // 一致性: 右下 (30度)
    // 时间线: 左下 (150度)
    const completenessAngle = -90; // 顶部
    const consistencyAngle = 30;  // 右下
    const timelineAngle = 150;     // 左下

    // 将角度转换为弧度
    const toRad = (deg: number) => (deg * Math.PI) / 180;

    // 计算各维度数据点的坐标
    const completenessRadius = (scores.completeness / 100) * maxRadius;
    const consistencyRadius = (scores.consistency / 100) * maxRadius;
    const timelineRadius = (scores.timeline / 100) * maxRadius;

    const completenessX = centerX + completenessRadius * Math.cos(toRad(completenessAngle));
    const completenessY = centerY + completenessRadius * Math.sin(toRad(completenessAngle));

    const consistencyX = centerX + consistencyRadius * Math.cos(toRad(consistencyAngle));
    const consistencyY = centerY + consistencyRadius * Math.sin(toRad(consistencyAngle));

    const timelineX = centerX + timelineRadius * Math.cos(toRad(timelineAngle));
    const timelineY = centerY + timelineRadius * Math.sin(toRad(timelineAngle));

    return {
        completeness_x: Math.round(completenessX),
        completeness_y: Math.round(completenessY),
        consistency_x: Math.round(consistencyX),
        consistency_y: Math.round(consistencyY),
        timeline_x: Math.round(timelineX),
        timeline_y: Math.round(timelineY),
        data_points: `${Math.round(completenessX)},${Math.round(completenessY)} ${Math.round(consistencyX)},${Math.round(consistencyY)} ${Math.round(timelineX)},${Math.round(timelineY)}`
    };
}

/**
 * 生成矛盾列表 HTML 行
 */
function generateContradictionRows(contradictions: Contradiction[]): string {
    if (!contradictions || contradictions.length === 0) {
        return '<tr><td colspan="4" style="text-align: center; color: #666;">未发现矛盾</td></tr>';
    }

    return contradictions
        .map((c) => {
            const severityClass = `severity-${c.severity}`;
            const severityText = {
                high: '高危',
                medium: '中危',
                low: '低危',
                uncertain: '不确定'
            }[c.severity];

            const confidencePercent = (c.confidence * 100).toFixed(0);
            const confidenceWidth = c.confidence * 100;

            // 涉及文档
            const docs = `${c.doc_a} ↔ ${c.doc_b}`;

            return `
            <tr class="contradiction-row ${severityClass}" data-severity="${c.severity}" onclick="toggleDetail(this)">
                <td><span class="severity-badge ${severityClass}">${severityText}</span></td>
                <td>${escapeHtml(docs)}</td>
                <td>${escapeHtml(c.description)}</td>
                <td>
                    <div class="confidence-bar">
                        <div class="confidence-fill" style="width: ${confidenceWidth}%"></div>
                    </div>
                    <span style="font-size: 11px; color: #666;">${confidencePercent}%</span>
                </td>
            </tr>
            <tr class="contradiction-detail-row" style="display: none;">
                <td colspan="4" style="padding: 0;">
                    <div class="contradiction-detail">
                        <strong>涉及文档：</strong>${escapeHtml(c.doc_a)} 与 ${escapeHtml(c.doc_b)}<br>
                        <strong>矛盾描述：</strong>${escapeHtml(c.description)}<br>
                        <strong>严重程度：</strong>${severityText}（置信度 ${confidencePercent}%）<br>
                        <strong>建议：</strong>${getRecommendation(c.severity)}
                    </div>
                </td>
            </tr>`;
        })
        .join('');
}

/**
 * 根据严重程度获取建议
 */
function getRecommendation(severity: string): string {
    switch (severity) {
        case 'high':
            return '必须立即整改，此矛盾会导致材料失实';
        case 'medium':
            return '建议核对原始材料，确认事实后更正';
        case 'low':
            return '可作为参考信息，需关注但非紧急';
        case 'uncertain':
            return '需人工复核确认，建议查阅原始材料';
        default:
            return '请人工核实';
    }
}

/**
 * 获取文档状态样式
 */
function getStatusClass(status: 'complete' | 'incomplete'): string {
    return status === 'complete' ? 'complete' : 'incomplete';
}

/**
 * 获取文档状态文本
 */
function getStatusText(status: 'complete' | 'incomplete'): string {
    return status === 'complete' ? '完整' : '不完整';
}

/**
 * 生成 HTML 报告
 */
export function generateReport(analysisResult: AnalysisResult, templatePath: string, outputPath: string): void {
    // 读取模板
    let template = readTemplate(templatePath);

    // 雷达图数据
    const radarData = calculateRadarChartData(analysisResult.scores);

    // 文档信息
    const docs = analysisResult.documents;

    // 替换基本占位符
    template = template.replace('{{report_title}}', '迎检材料矛盾检测报告');
    template = template.replace('{{generated_at}}', analysisResult.generated_at || new Date().toLocaleString('zh-CN'));
    template = template.replace('{{data_range}}', analysisResult.data_range || '全部文档');

    // 替换文档概览卡片
    template = template.replace('{{self_check_name}}', escapeHtml(docs?.self_check?.name || '科室自查报告'));
    template = template.replace('{{self_check_status}}', getStatusClass(docs?.self_check?.status || 'complete'));
    template = template.replace('{{self_check_status_text}}', getStatusText(docs?.self_check?.status || 'complete'));

    template = template.replace('{{reform_ledger_name}}', escapeHtml(docs?.reform_ledger?.name || '整改台账'));
    template = template.replace('{{reform_ledger_status}}', getStatusClass(docs?.reform_ledger?.status || 'complete'));
    template = template.replace('{{reform_ledger_status_text}}', getStatusText(docs?.reform_ledger?.status || 'complete'));

    template = template.replace('{{meeting_minutes_name}}', escapeHtml(docs?.meeting_minutes?.name || '会议纪要'));
    template = template.replace('{{meeting_minutes_status}}', getStatusClass(docs?.meeting_minutes?.status || 'complete'));
    template = template.replace('{{meeting_minutes_status_text}}', getStatusText(docs?.meeting_minutes?.status || 'complete'));

    // 替换评分
    template = template.replace('{{overall_score}}', analysisResult.scores.overall.toFixed(1));
    template = template.replace('{{completeness_score}}', analysisResult.scores.completeness.toFixed(1));
    template = template.replace('{{consistency_score}}', analysisResult.scores.consistency.toFixed(1));
    template = template.replace('{{timeline_score}}', analysisResult.scores.timeline.toFixed(1));

    // 替换雷达图数据
    template = template.replace('{{radar_data_points}}', radarData.data_points);
    template = template.replace('{{completeness_x}}', String(radarData.completeness_x));
    template = template.replace('{{completeness_y}}', String(radarData.completeness_y));
    template = template.replace('{{consistency_x}}', String(radarData.consistency_x));
    template = template.replace('{{consistency_y}}', String(radarData.consistency_y));
    template = template.replace('{{timeline_x}}', String(radarData.timeline_x));
    template = template.replace('{{timeline_y}}', String(radarData.timeline_y));

    // 替换矛盾列表
    template = template.replace('{{contradiction_count}}', String(analysisResult.contradictions.length));
    template = template.replace('{{contradictions_rows}}', generateContradictionRows(analysisResult.contradictions));

    // 确保输出目录存在
    const outputDir = path.dirname(outputPath);
    if (!fs.existsSync(outputDir)) {
        fs.mkdirSync(outputDir, { recursive: true });
    }

    // 写入 HTML 报告
    fs.writeFileSync(outputPath, template, 'utf-8');
    console.log(`HTML 报告已生成: ${outputPath}`);
}

/**
 * 从 JSON 文件加载分析结果并生成报告
 */
export function generateReportFromJson(jsonPath: string, templatePath: string, outputPath: string): void {
    const jsonContent = fs.readFileSync(jsonPath, 'utf-8');
    const result: AnalysisResult = JSON.parse(jsonContent);
    generateReport(result, templatePath, outputPath);
}
