FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-ces tesseract-ocr-eng ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY neon ./neon
COPY site ./site
COPY state ./state
RUN useradd --uid 10001 --create-home neon && mkdir -p .cache site/uploads && chown -R neon:neon /app
USER neon
ENV PORT=8080 NEON_AUTO_IMPORT=1 NEON_SYNC_SECONDS=21600 NEON_COOKIE_SECURE=1
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/catalog.json', timeout=4)"
CMD ["python","-m","neon.server"]
