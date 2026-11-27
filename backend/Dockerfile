FROM python:3.11-slim

WORKDIR /app

# Install prod deps only
COPY requirements.prod.txt ./requirements.prod.txt
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.prod.txt

COPY app ./app

# SQLite data directory (overridden via DATABASE_URL env in cloud)
RUN mkdir -p /data

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
