FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY policy_docs/ ./policy_docs/
COPY sample_cases/ ./sample_cases/
COPY src/ ./src/
COPY eval/ ./eval/
COPY main.py api.py ./

RUN mkdir -p /app/output /app/chroma_db && \
    useradd -m appuser && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]