# inspection-doc-contradiction-detector
# 迎检材料跨文档矛盾检测器 - Docker 构建文件

FROM python:3.11-slim

# 设置工作目录
WORKDIR /app

# 安装系统依赖（tesseract-ocr 用于图片 OCR）
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-chi-sim \
    tesseract-ocr-chi-tra \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件
COPY requirements.txt pyproject.toml ./

# 安装 Python 依赖
RUN pip install --no-cache-dir -r requirements.txt

# 复制项目源码
COPY src/ ./src/
COPY data/ ./data/
COPY templates/ ./templates/
COPY bin/ ./bin/
COPY package.json tsconfig.json ./

# 复制 Node.js 相关（用于 CLI）
COPY package.json ./
RUN npm install --omit=dev 2>/dev/null || true

# 创建输出目录
RUN mkdir -p output

# 设置环境变量
ENV PYTHONPATH=/app
ENV DATA_DIR=/app/data
ENV OUTPUT_DIR=/app/output

# 暴露 FastAPI 端口
EXPOSE 8000

# 默认命令：启动 FastAPI 服务
CMD ["uvicorn", "src.api:app", "--host", "0.0.0.0", "--port", "8000"]

# 备用命令：Python CLI
# CMD ["python", "-m", "src.engine", "--help"]