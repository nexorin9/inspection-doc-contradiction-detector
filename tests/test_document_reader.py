"""test_document_reader.py - 文档读取模块测试"""

import json
import os
import sys
import tempfile
from pathlib import Path

# 添加 src 目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from document_reader import (
    read_json_doc,
    read_pdf_doc,
    read_image_doc,
    read_document,
    read_all_documents,
    DocumentReadError,
)


class TestReadJsonDoc:
    """测试 JSON 文档读取"""

    def test_read_valid_json(self, tmp_path):
        """测试读取有效 JSON 文件"""
        data = {"name": "测试", "value": 123}
        file_path = tmp_path / "test.json"
        file_path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')

        result = read_json_doc(str(file_path))

        assert result["name"] == "测试"
        assert result["value"] == 123

    def test_read_json_with_nested_structure(self, tmp_path):
        """测试读取嵌套结构的 JSON"""
        data = {
            "items": [
                {"id": "F-001", "description": "问题1"},
                {"id": "F-002", "description": "问题2"},
            ]
        }
        file_path = tmp_path / "nested.json"
        file_path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')

        result = read_json_doc(str(file_path))

        assert len(result["items"]) == 2
        assert result["items"][0]["id"] == "F-001"

    def test_read_json_file_not_found(self):
        """测试读取不存在的文件"""
        try:
            read_json_doc("/nonexistent/path/file.json")
            assert False, "Should raise DocumentReadError"
        except DocumentReadError as e:
            assert "文件不存在" in str(e)

    def test_read_invalid_json(self, tmp_path):
        """测试读取无效 JSON"""
        file_path = tmp_path / "invalid.json"
        file_path.write_text("{ invalid json }", encoding='utf-8')

        try:
            read_json_doc(str(file_path))
            assert False, "Should raise DocumentReadError"
        except DocumentReadError as e:
            assert "JSON 解析错误" in str(e)


class TestReadPdfDoc:
    """测试 PDF 文档读取"""

    def test_read_pdf_without_pypdf(self):
        """测试 pypdf 未安装时的 mock 行为"""
        # 尝试读取（可能会 mock）
        result = read_pdf_doc("/fake/path.pdf")
        assert isinstance(result, str)


class TestReadDocument:
    """测试统一文档读取入口"""

    def test_read_document_json(self, tmp_path):
        """测试读取 JSON 文件"""
        data = {"test": "value"}
        file_path = tmp_path / "test.json"
        file_path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')

        result = read_document(str(file_path))
        parsed = json.loads(result)

        assert parsed["test"] == "value"

    def test_read_document_unsupported_format(self, tmp_path):
        """测试不支持的文件格式"""
        file_path = tmp_path / "test.exe"
        file_path.write_text("fake content", encoding='utf-8')

        try:
            read_document(str(file_path))
            assert False, "Should raise DocumentReadError"
        except DocumentReadError as e:
            assert "不支持的文件格式" in str(e)


class TestReadAllDocuments:
    """测试读取所有文档"""

    def test_read_all_documents_success(self):
        """测试成功读取三份文档"""
        # 使用项目自带的 data 目录
        data_dir = Path(__file__).parent.parent / 'data'

        result = read_all_documents(str(data_dir))

        assert isinstance(result, dict)
        assert 'self_check' in result
        assert 'reform_ledger' in result
        assert 'meeting_minutes' in result

        # 验证内容是字符串
        assert isinstance(result['self_check'], str)
        assert isinstance(result['reform_ledger'], str)
        assert isinstance(result['meeting_minutes'], str)

        # 验证内容非空
        assert len(result['self_check']) > 0
        assert len(result['reform_ledger']) > 0
        assert len(result['meeting_minutes']) > 0

    def test_read_all_documents_missing_file(self):
        """测试缺少文件时抛出异常"""
        with tempfile.TemporaryDirectory() as tmp_dir:
            # 只创建一个文件
            tmp_path = Path(tmp_dir)
            (tmp_path / "self_check.json").write_text(
                json.dumps({"test": "data"}, ensure_ascii=False),
                encoding='utf-8'
            )

            try:
                read_all_documents(tmp_dir)
                assert False, "Should raise DocumentReadError"
            except DocumentReadError as e:
                assert "缺少必需文件" in str(e) or "只能读取到" in str(e)

    def test_read_all_documents_nonexistent_dir(self):
        """测试目录不存在时抛出异常"""
        try:
            read_all_documents("/nonexistent/directory")
            assert False, "Should raise DocumentReadError"
        except DocumentReadError:
            pass  # 预期行为


if __name__ == '__main__':
    import logging
    logging.basicConfig(level=logging.INFO)

    print("=== 测试文档读取模块 ===")

    # 运行所有测试
    import pytest
    sys.exit(pytest.main([__file__, '-v']))