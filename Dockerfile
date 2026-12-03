FROM python:3.11-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir -e ".[api,mcp]"

ENV PORT=8000
ENV RELAYGATE_PROJECT_PATH=/app/cloud-workspace
EXPOSE 8000

CMD ["sh", "-c", "uvicorn relaygate.api.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
