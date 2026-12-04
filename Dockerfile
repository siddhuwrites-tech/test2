FROM python:3.10-slim-bookworm

WORKDIR /app
COPY server.py ./
COPY static/ ./static/

ENV PORT=8080
EXPOSE 8080
CMD ["python3", "server.py"]
