FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=3000
COPY main.py storage.py stability.py steam_monitor.py steam_library.py index.html app.js foundation.js app.css catalog.py steam_queue.py library43.js library43.css anime_watch.py anime431.js poster_watch.py destiny.py destiny_meta.py destiny.js destiny.css advancement.py rpg_content.py advancement.js advancement.css studio.py studio.css studio_model.js studio_ui.js ./
RUN test -s /app/index.html && test -s /app/app.js && test -s /app/foundation.js && test -s /app/app.css && test -s /app/library43.js && test -s /app/library43.css && test -s /app/anime431.js && python -m py_compile /app/main.py /app/storage.py /app/stability.py /app/steam_monitor.py /app/steam_library.py /app/catalog.py /app/steam_queue.py /app/anime_watch.py /app/poster_watch.py /app/destiny.py /app/destiny_meta.py /app/advancement.py /app/rpg_content.py /app/studio.py
EXPOSE 3000
CMD ["python", "-u", "/app/main.py"]
