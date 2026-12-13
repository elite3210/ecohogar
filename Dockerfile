FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY static ./static
RUN chmod -R a+rX /app && useradd -r -u 10001 app
ENV TZ=America/Lima PYTHONDONTWRITEBYTECODE=1
USER app
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
