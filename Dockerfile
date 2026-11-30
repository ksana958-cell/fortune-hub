FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=3000
COPY main.py index.html ./
RUN test -s /app/index.html && python -m py_compile /app/main.py
EXPOSE 3000
CMD ["python", "-u", "/app/main.py"]
