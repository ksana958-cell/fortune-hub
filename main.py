FROM python:3.11-slim
WORKDIR /usr/src/app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=3000
COPY main.py ./main.py
COPY public/ ./public/
EXPOSE 3000
CMD ["python", "-u", "/usr/src/app/main.py"]
