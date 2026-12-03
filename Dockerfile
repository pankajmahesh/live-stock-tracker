# Backend image for the Live Portfolio Tracker (FastAPI + scheduler).
# Build from the project root: docker build -t portfolio-backend .
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY assets/ ./assets/
COPY references/ ./references/

# backend.py lives in assets/ and imports its sibling modules by bare name
WORKDIR /app/assets
ENV PYTHONPATH=/app/assets:/app/references

EXPOSE 8000

# Single worker: the scheduler starts inside this process, so more workers would run it several times.
CMD ["uvicorn", "backend:app", "--host", "0.0.0.0", "--port", "8000"]
