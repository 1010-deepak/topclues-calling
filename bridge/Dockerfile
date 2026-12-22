FROM python:3.12-slim

WORKDIR /app

COPY bridge/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY topclues_knowledge.py ./topclues_knowledge.py
COPY bridge/ ./bridge/

EXPOSE 8080
CMD ["uvicorn", "bridge.server:app", "--host", "0.0.0.0", "--port", "8080"]
