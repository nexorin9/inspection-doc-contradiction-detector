#!/usr/bin/env node
/**
 * inspection-doc-contradiction-detector - CLI Entry Point
 *
 * 迎检材料跨文档矛盾检测器命令行入口
 * 调用 Python 引擎进行矛盾检测，并生成 HTML 报告
 */

import { spawn } from 'child_process';
import { parseArgs } from 'util';
import * as path from 'path';
import * as fs from 'fs';

// 导入 dotenv 配置
try {
    if (fs.existsSync('.env')) {
        const dotenv = await import('dotenv');
        dotenv.config();
    }
} catch (e) {
    // dotenv optional
}

interface CliOptions {
    dataDir: string;
    output: string;
    dryRun: boolean;
    apiProvider: string;
    verbose: boolean;
    help: boolean;
}

const DEFAULT_DATA_DIR = path.join(process.cwd(), 'data');
const DEFAULT_OUTPUT = path.join(process.cwd(), 'output', 'report.html');

function showHelp(): void {
    console.log(`
迎检材料跨文档矛盾检测器
=============================

用于检测等级评审/飞检准备材料（科室自查报告、整改台账、会议纪要）
中的跨文档逻辑矛盾，并生成材料评分报告。

用法:
  npx tsx bin/cli.ts [选项]

选项:
  --data-dir, -d <路径>    数据目录路径（必须包含以下三份 JSON 文件）
                           - self_check.json        科室自查报告
                           - reform_ledger.json     整改台账
                           - meeting_minutes.json   会议纪要
                           [默认: ./data]

  --output, -o <路径>      输出 HTML 报告路径
                           [默认: ./output/report.html]

  --dry-run               使用 mock 模式，不调用真实 API
                           默认开启，适合测试和演示

  --no-dry-run            使用真实 API 进行分析
                           需要在 .env 文件中配置 ANTHROPIC_API_KEY

  --api-provider <名称>    API 提供商: anthropic | openai
                           [默认: anthropic]

  --verbose, -v            开启详细日志输出
                           显示 Python 引擎的完整执行日志

  --help, -h               显示本帮助信息

环境配置:
  在 .env 文件中配置 API 密钥（使用 --no-dry-run 时必需）:
    ANTHROPIC_API_KEY=sk-...  # Anthropic Claude API 密钥
    OPENAI_API_KEY=sk-...     # OpenAI API 密钥（备用）

  如未配置密钥，工具仍可在 dry-run 模式下运行。

示例:
  # 1. 使用 mock 模式分析 data/ 目录下的文档（无需 API 密钥）
  npx tsx bin/cli.ts --data-dir data/

  # 2. 使用真实 API 分析（需配置 .env 中的 API 密钥）
  npx tsx bin/cli.ts --data-dir data/ --no-dry-run --output output/report.html

  # 3. 详细输出模式，便于调试
  npx tsx bin/cli.ts --data-dir data/ --verbose

  # 4. 指定数据目录和输出位置
  npx tsx bin/cli.ts -d ./my-data -o ./my-report.html

输出说明:
  - JSON 结果文件: <output路径>.json（与 HTML 同目录）
  - HTML 报告: 可直接在浏览器中打开查看

矛盾严重程度说明:
  - 高危 (HIGH):   直接导致材料失实，必须在提交前整改
  - 中危 (MEDIUM): 存在逻辑不一致，建议核对确认
  - 低危 (LOW):    轻微不一致，可作为参考信息
  - 不确定:        置信度低于 70%，需人工复核

更多信息请参阅: data/INSTRUCTIONS.md
`);
}

async function runPythonEngine(args: {
    dataDir: string;
    output: string;
    dryRun: boolean;
    apiProvider: string;
    verbose: boolean;
}): Promise<{ success: boolean; error?: string }> {
    return new Promise((resolve) => {
        const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';

        const pythonArgs = [
            '-m', 'src.engine',
            '--data-dir', args.dataDir,
            '--output', args.output.replace('.html', '.json'),
        ];

        if (args.dryRun) {
            pythonArgs.push('--dry-run');
        } else {
            pythonArgs.push('--no-dry-run');
        }

        pythonArgs.push('--api-provider', args.apiProvider);

        if (args.verbose) {
            pythonArgs.push('--verbose');
        }

        console.log('调用 Python 引擎...');
        console.log(`命令: ${pythonCmd} ${pythonArgs.join(' ')}`);

        const proc = spawn(pythonCmd, pythonArgs, {
            cwd: process.cwd(),
            stdio: ['pipe', 'pipe', 'pipe'],
            shell: false
        });

        let stdout = '';
        let stderr = '';

        proc.stdout?.on('data', (data) => {
            const text = data.toString();
            stdout += text;
            if (args.verbose) {
                process.stdout.write(text);
            }
        });

        proc.stderr?.on('data', (data) => {
            const text = data.toString();
            stderr += text;
            process.stderr.write(text);
        });

        proc.on('close', (code) => {
            if (code === 0) {
                resolve({ success: true });
            } else {
                resolve({
                    success: false,
                    error: `Python 引擎退出码: ${code}\n${stderr}`
                });
            }
        });

        proc.on('error', (err) => {
            resolve({
                success: false,
                error: `启动 Python 引擎失败: ${err.message}`
            });
        });
    });
}

async function generateHtmlReport(jsonPath: string, htmlPath: string): Promise<void> {
    console.log('生成 HTML 报告...');

    // 读取 JSON 结果
    const jsonContent = fs.readFileSync(jsonPath, 'utf-8');
    const result = JSON.parse(jsonContent);

    // 读取 HTML 模板
    const templatePath = path.join(process.cwd(), 'templates', 'report.html');
    let template = fs.readFileSync(templatePath, 'utf-8');

    // 注入数据
    template = template.replace('{{contradictions_count}}', String(result.contradictions?.length || 0));
    template = template.replace('{{overall_score}}', String(result.scores?.overall?.toFixed(1) || 0));
    template = template.replace('{{completeness_score}}', String(result.scores?.completeness?.toFixed(1) || 0));
    template = template.replace('{{consistency_score}}', String(result.scores?.consistency?.toFixed(1) || 0));
    template = template.replace('{{timeline_score}}', String(result.scores?.timeline?.toFixed(1) || 0));

    // 注入矛盾列表
    const contradictionsHtml = (result.contradictions || [])
        .map((c: { doc_a: string; doc_b: string; description: string; severity: string; confidence: number }) => {
            const severityClass = `severity-${c.severity}`;
            const severityText = {
                high: '高危',
                medium: '中危',
                low: '低危',
                uncertain: '不确定'
            }[c.severity] || c.severity;

            const confidencePercent = (c.confidence * 100).toFixed(0);
            const confidenceWidth = c.confidence * 100;

            // 涉及文档
            const docs = `${escapeHtml(c.doc_a)} ↔ ${escapeHtml(c.doc_b)}`;

            return `
            <tr class="contradiction-row ${severityClass}" data-severity="${c.severity}" onclick="toggleDetail(this)">
                <td><span class="severity-badge ${severityClass}">${severityText}</span></td>
                <td>${docs}</td>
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

    template = template.replace('{{contradictions_rows}}', contradictionsHtml || '<tr><td colspan="4" style="text-align: center; color: #666;">未发现矛盾</td></tr>');

    // 确保输出目录存在
    const outputDir = path.dirname(htmlPath);
    if (!fs.existsSync(outputDir)) {
        fs.mkdirSync(outputDir, { recursive: true });
    }

    // 写入 HTML 报告
    fs.writeFileSync(htmlPath, template, 'utf-8');
    console.log(`HTML 报告已生成: ${htmlPath}`);
}

function escapeHtml(text: string): string {
    return text
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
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

async function main() {
    const args = process.argv.slice(2);

    // 解析命令行参数
    const { values } = parseArgs({
        args,
        options: {
            'data-dir': { type: 'string', short: 'd' },
            'output': { type: 'string', short: 'o' },
            'dry-run': { type: 'boolean', default: true },
            'no-dry-run': { type: 'boolean' },
            'api-provider': { type: 'string' },
            'verbose': { type: 'boolean', short: 'v' },
            'help': { type: 'boolean', short: 'h' },
        },
        allowPositionals: false
    });

    const options: CliOptions = {
        dataDir: values['data-dir'] || DEFAULT_DATA_DIR,
        output: values['output'] || DEFAULT_OUTPUT,
        dryRun: !values['no-dry-run'],
        apiProvider: values['api-provider'] || 'anthropic',
        verbose: values['verbose'] || false,
        help: values['help'] || false
    };

    if (options.help) {
        showHelp();
        process.exit(0);
    }

    // 验证数据目录
    if (!fs.existsSync(options.dataDir)) {
        console.error(`错误: 数据目录不存在: ${options.dataDir}`);
        console.error('请使用 --data-dir 指定包含以下文件的数据目录:');
        console.error('  - self_check.json');
        console.error('  - reform_ledger.json');
        console.error('  - meeting_minutes.json');
        process.exit(1);
    }

    // 检查必需文件
    const requiredFiles = ['self_check.json', 'reform_ledger.json', 'meeting_minutes.json'];
    for (const file of requiredFiles) {
        const filePath = path.join(options.dataDir, file);
        if (!fs.existsSync(filePath)) {
            console.error(`错误: 必需文件不存在: ${filePath}`);
            process.exit(1);
        }
    }

    console.log('迎检材料跨文档矛盾检测器');
    console.log('='.repeat(40));
    console.log(`数据目录: ${options.dataDir}`);
    console.log(`输出报告: ${options.output}`);
    console.log(`运行模式: ${options.dryRun ? 'dry-run (mock)' : '真实 API'}`);
    console.log('');

    try {
        // 1. 运行 Python 引擎
        const pythonResult = await runPythonEngine({
            dataDir: options.dataDir,
            output: options.output,
            dryRun: options.dryRun,
            apiProvider: options.apiProvider,
            verbose: options.verbose
        });

        if (!pythonResult.success) {
            console.error('错误: Python 引擎执行失败');
            console.error(pythonResult.error);
            process.exit(1);
        }

        // 2. 生成 HTML 报告
        const jsonOutput = options.output.replace('.html', '.json');
        if (fs.existsSync(jsonOutput)) {
            await generateHtmlReport(jsonOutput, options.output);
        }

        console.log('');
        console.log('分析完成!');
        console.log(`结果文件: ${jsonOutput}`);
        console.log(`HTML 报告: ${options.output}`);

    } catch (error) {
        console.error('错误: 执行过程中发生异常');
        console.error(error);
        process.exit(1);
    }
}

main().catch((err) => {
    console.error('Fatal error:', err);
    process.exit(1);
});
