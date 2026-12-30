FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    nodejs \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.lock requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY config/ ./config/
COPY models/ ./models/
COPY src/ ./src/
COPY scripts/ ./scripts/
COPY mock/ ./mock/
COPY data/ ./data/

EXPOSE 8199

CMD ["node", "mock/mock_server.js"]
