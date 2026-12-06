FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY shared/ ./shared/
COPY database/ ./database/
COPY services/__init__.py ./services/__init__.py
COPY services/order_service/ ./services/order_service/

ENV PYTHONPATH=/app
EXPOSE 8003

CMD ["uvicorn", "services.order_service.main:app", "--host", "0.0.0.0", "--port", "8003"]
