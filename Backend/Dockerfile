FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app:/app/src

COPY requirements.lock /tmp/requirements.lock
COPY Backend/requirements.txt /tmp/Backend/requirements.txt
RUN pip install --no-cache-dir -r /tmp/Backend/requirements.txt \
    && rm -rf /tmp/requirements.lock /tmp/Backend

# Real AI/ML engine, trained artifacts, shared + backend configs, and API app
COPY src ./src
COPY models ./models
COPY config ./config
COPY Backend/config ./config
COPY Backend/backend ./backend
COPY data ./data
COPY results ./results

RUN mkdir -p /app/data /app/logs

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --retries=6 --start-period=15s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health', timeout=3)"

CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
