FROM python:3.11-slim

WORKDIR /app

# build context is the repo root (see docker-compose.yml)
COPY observer/requirements.txt ./observer/requirements.txt
RUN pip install --no-cache-dir -r observer/requirements.txt

COPY observer/ ./observer/

CMD ["uvicorn", "observer.main:app", "--host", "0.0.0.0", "--port", "8002"]
