FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=3000
COPY main.py storage.py steam_monitor.py steam_library.py index.html app.js foundation.js app.css ./
RUN test -s /app/index.html && test -s /app/app.js && test -s /app/foundation.js && test -s /app/app.css && python -m py_compile /app/main.py /app/storage.py /app/steam_monitor.py /app/steam_library.py
EXPOSE 3000
CMD ["python", "-u", "/app/main.py"]
