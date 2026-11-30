FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY sakshi ./sakshi
COPY tools ./tools
ENV SAKSHI_DATA=/data
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "sakshi.app:get_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
