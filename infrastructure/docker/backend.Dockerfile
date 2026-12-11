FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements-deployment.txt ./
RUN pip install --no-cache-dir -r requirements-deployment.txt && useradd --no-create-home --uid 10001 lifevault
COPY backend/app ./app
COPY infrastructure/scripts/init-bucket.py /opt/lifevault/init-bucket.py
USER 10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-server-header"]
