"""api.py - FastAPI 扩展接口

提供 HTTP API 接口，便于集成到医院内部系统。
"""

import argparse
import logging
import sys
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

# 加载 .env 文件
load_dotenv()

# 确保项目根目录在 sys.path 中
_script_dir = Path(__file__).resolve().parent
_project_root = _script_dir.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from src.engine import (
    analyze,
    DocumentReadError,
    LLMAPIError,
    ParseError,
    APIKeyNotFoundError,
    AnalysisResult,
)
from src.document_reader import DocumentReadError as DocReadError

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    logger.info("Starting Inspection Contradiction Detector API...")
    yield
    logger.info("Shutting down API...")


app = FastAPI(
    title="迎检材料矛盾检测器 API",
    description="对等级评审/飞检材料（科室自查报告、整改台账、会议纪要）进行跨文档矛盾检测",
    version="0.1.0",
    lifespan=lifespan,
)


class AnalyzeRequest(BaseModel):
    """分析请求体 - JSON body"""
    self_check: str
    reform_ledger: str
    meeting_minutes: str
    dry_run: bool = True
    api_provider: str = "anthropic"


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str
    service: str
    version: str


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """健康检查接口"""
    return {
        "status": "healthy",
        "service": "inspection-doc-contradiction-detector",
        "version": "0.1.0"
    }


@app.post("/analyze")
async def analyze_documents(request: AnalyzeRequest):
    """分析三份迎检材料，检测跨文档矛盾

    Args:
        request: JSON 格式请求体，包含三份文档文本

    Returns:
        JSON 格式的分析结果
    """
    logger.info(f"Received analyze request (dry_run={request.dry_run}, provider={request.api_provider})")

    self_check = request.self_check
    reform_ledger = request.reform_ledger
    meeting_minutes = request.meeting_minutes
    dry_run = request.dry_run
    api_provider = request.api_provider

    try:
        # 创建临时目录存放文档
        import tempfile
        import json as json_module

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)

            # 写入临时文件
            docs = {
                'self_check': self_check,
                'reform_ledger': reform_ledger,
                'meeting_minutes': meeting_minutes
            }

            file_mapping = {
                'self_check': tmp_path / 'self_check.json',
                'reform_ledger': tmp_path / 'reform_ledger.json',
                'meeting_minutes': tmp_path / 'meeting_minutes.json',
            }

            for key, content in docs.items():
                try:
                    # 尝试解析为 JSON，若失败则作为纯文本保存
                    json_module.loads(content)
                    with open(file_mapping[key], 'w', encoding='utf-8') as f:
                        f.write(content)
                except json_module.JSONDecodeError:
                    # 非 JSON 内容，包装为简单 JSON 对象
                    with open(file_mapping[key], 'w', encoding='utf-8') as f:
                        json_module.dump({"content": content}, f, ensure_ascii=False, indent=2)

            # 执行分析
            result = analyze(
                data_dir=str(tmp_path),
                output=None,
                dry_run=dry_run,
                api_provider=api_provider
            )

            return {
                "success": True,
                "contradictions": [asdict(c) for c in result.contradictions],
                "scores": result.scores,
                "report_text": result.report_text,
                "total_contradictions": len(result.contradictions),
            }

    except DocumentReadError as e:
        logger.error(f"文档读取错误: {e}")
        raise HTTPException(status_code=400, detail=f"文档读取错误: {str(e)}")
    except (LLMAPIError, APIKeyNotFoundError) as e:
        logger.error(f"API 错误: {e}")
        raise HTTPException(status_code=500, detail=f"API 调用错误: {str(e)}")
    except ParseError as e:
        logger.error(f"解析错误: {e}")
        raise HTTPException(status_code=500, detail=f"解析错误: {str(e)}")
    except Exception as e:
        logger.error(f"未知错误: {e}")
        raise HTTPException(status_code=500, detail=f"服务器内部错误: {str(e)}")


@app.get("/")
async def root():
    """API 根路径"""
    return {
        "service": "inspection-doc-contradiction-detector",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/health"
    }


def run_server(port: int = 8000, host: str = "0.0.0.0"):
    """启动 API 服务器

    Args:
        port: 端口号
        host: 主机地址
    """
    import uvicorn
    logger.info(f"Starting server on {host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")


def main():
    """API 服务入口"""
    parser = argparse.ArgumentParser(
        description="迎检材料矛盾检测器 - API 服务",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        '--port', '-p',
        type=int,
        default=8000,
        help='服务端口（默认: 8000）'
    )
    parser.add_argument(
        '--host',
        type=str,
        default='0.0.0.0',
        help='服务地址（默认: 0.0.0.0）'
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='开启详细日志'
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    run_server(port=args.port, host=args.host)


if __name__ == '__main__':
    main()
