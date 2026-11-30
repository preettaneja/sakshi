FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 SAKSHI_DATA=/data PORT=8000 SAKSHI_AUDIT_CACHE_SECONDS=20
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY sakshi ./sakshi
COPY tools ./tools
RUN useradd --system --uid 10001 sakshi && mkdir -p /data && chown sakshi /data
USER sakshi
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','8000'), timeout=4)"
CMD ["sh", "-c", "exec uvicorn sakshi.app:get_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]
