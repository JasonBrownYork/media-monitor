FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5050

# System deps for trafilatura (lxml) and certificates
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libxml2-dev libxslt1.1 libxslt1-dev libffi-dev \
    ca-certificates && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
EXPOSE 5050
CMD ["python","app.py"]
