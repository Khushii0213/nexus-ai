FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NEXUS_DATA=/app/data
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 tesseract-ocr-eng tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY backend/requirements*.txt /tmp/
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.11.0 && pip install --no-cache-dir -r /tmp/requirements-ai.txt
RUN useradd --create-home --uid 10001 nexus && mkdir /app/data && chown nexus:nexus /app/data
COPY backend backend
COPY model-lab model-lab
USER nexus
EXPOSE 8000
CMD ["python","-m","uvicorn","backend.app.main:app","--host","0.0.0.0","--port","8000","--workers","1","--no-access-log"]
