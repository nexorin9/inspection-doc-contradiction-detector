"""document_reader.py - 文档读取模块

支持：
- JSON 文本文件读取
- PDF 文件读取（pypdf）
- 图片 OCR 读取（pytesseract）
"""

import json
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class DocumentReadError(Exception):
    """文档读取错误"""
    pass


def read_json_doc(path: str) -> dict:
    """读取 JSON 文档

    Args:
        path: JSON 文件路径

    Returns:
        dict: 解析后的 JSON 数据

    Raises:
        DocumentReadError: 读取或解析失败
    """
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        logger.debug(f"Successfully read JSON from {path}")
        return data
    except json.JSONDecodeError as e:
        raise DocumentReadError(f"JSON 解析错误 {path}: {e}")
    except FileNotFoundError:
        raise DocumentReadError(f"文件不存在: {path}")
    except Exception as e:
        raise DocumentReadError(f"读取 JSON 文件失败 {path}: {e}")


def read_pdf_doc(path: str) -> str:
    """读取 PDF 文档

    Args:
        path: PDF 文件路径

    Returns:
        str: 提取的文本内容

    Raises:
        DocumentReadError: 读取或提取失败
    """
    try:
        from pypdf import PdfReader
    except ImportError:
        logger.warning("pypdf not installed, falling back to mock PDF reading")
        return _mock_pdf_read(path)

    try:
        reader = PdfReader(path)
        text_parts = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                text_parts.append(text)
        result = "\n".join(text_parts)
        logger.debug(f"Successfully read PDF from {path}, extracted {len(result)} chars")
        return result
    except FileNotFoundError:
        raise DocumentReadError(f"文件不存在: {path}")
    except Exception as e:
        raise DocumentReadError(f"读取 PDF 文件失败 {path}: {e}")


def _mock_pdf_read(path: str) -> str:
    """Mock PDF 读取（pypdf 未安装时使用）"""
    return f"[Mock PDF Content from {path}]"


def read_image_doc(path: str) -> str:
    """读取图片文档（OCR）

    Args:
        path: 图片文件路径

    Returns:
        str: OCR 识别的文本内容

    Raises:
        DocumentReadError: 读取或 OCR 失败
    """
    try:
        import pytesseract
        from PIL import Image
    except ImportError:
        logger.warning("pytesseract or PIL not installed, falling back to mock OCR")
        return _mock_ocr_read(path)

    try:
        image = Image.open(path)
        text = pytesseract.image_to_string(image, lang='chi_sim+eng')
        logger.debug(f"Successfully OCR'd image from {path}, extracted {len(text)} chars")
        return text
    except FileNotFoundError:
        raise DocumentReadError(f"文件不存在: {path}")
    except Exception as e:
        raise DocumentReadError(f"OCR 读取图片失败 {path}: {e}")


def _mock_ocr_read(path: str) -> str:
    """Mock OCR 读取（pytesseract 未安装时使用）"""
    return f"[Mock OCR Content from {path}]"


def read_document(path: str) -> str:
    """统一文档读取入口

    根据文件扩展名自动选择读取方式：
    - .json -> JSON 文本
    - .pdf -> PDF 文本提取
    - .png/.jpg/.jpeg/.tiff -> OCR

    Args:
        path: 文档路径

    Returns:
        str: 文档文本内容

    Raises:
        DocumentReadError: 不支持的格式或读取失败
    """
    p = Path(path)
    suffix = p.suffix.lower()

    if suffix == '.json':
        data = read_json_doc(path)
        # 将 dict 转为格式化字符串
        return json.dumps(data, ensure_ascii=False, indent=2)
    elif suffix == '.pdf':
        return read_pdf_doc(path)
    elif suffix in ['.png', '.jpg', '.jpeg', '.tiff', '.tif', '.bmp']:
        return read_image_doc(path)
    else:
        raise DocumentReadError(f"不支持的文件格式: {suffix} (path: {path})")


def read_all_documents(data_dir: str) -> dict[str, str]:
    """读取 data 目录下三份迎检材料

    Args:
        data_dir: 数据目录路径

    Returns:
        dict[str, str]: 文件名到文本内容的映射
            - 'self_check': 自查报告
            - 'reform_ledger': 整改台账
            - 'meeting_minutes': 会议纪要

    Raises:
        DocumentReadError: 必需文件缺失或读取失败
    """
    data_path = Path(data_dir)

    # 定义必需的文件映射
    doc_mapping = {
        'self_check': data_path / 'self_check.json',
        'reform_ledger': data_path / 'reform_ledger.json',
        'meeting_minutes': data_path / 'meeting_minutes.json',
    }

    result = {}
    missing_files = []

    for key, file_path in doc_mapping.items():
        if not file_path.exists():
            missing_files.append(str(file_path))
            logger.warning(f"Required file not found: {file_path}")
            continue
        try:
            content = read_document(str(file_path))
            result[key] = content
            logger.info(f"Loaded document: {key} ({len(content)} chars)")
        except DocumentReadError as e:
            logger.error(f"Failed to read {key}: {e}")
            raise

    if missing_files:
        raise DocumentReadError(f"缺少必需文件: {', '.join(missing_files)}")

    if len(result) != 3:
        raise DocumentReadError(f"只能读取到 {len(result)}/3 份文档")

    logger.info(f"Successfully loaded all 3 documents from {data_dir}")
    return result


if __name__ == '__main__':
    # 简单测试
    logging.basicConfig(level=logging.INFO)
    try:
        docs = read_all_documents('data')
        for name, content in docs.items():
            print(f"\n=== {name} ({len(content)} chars) ===")
            print(content[:500] + "..." if len(content) > 500 else content)
    except DocumentReadError as e:
        print(f"Error: {e}")