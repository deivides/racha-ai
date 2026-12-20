FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

COPY . .

EXPOSE 8000

# SQLite no volume /app/data (ver docker-compose.yml); gunicorn 1 worker x 4 threads
# (SQLite + multi-worker trava escrita concorrente — A-tecnico.md §5.7).
CMD ["sh", "-c", "python manage.py migrate --noinput && gunicorn config.wsgi:application --workers 1 --threads 4 --bind 0.0.0.0:8000"]
