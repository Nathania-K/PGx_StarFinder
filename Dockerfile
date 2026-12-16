# Image for docker container to run PGC StarFinder Django application
# Developed using code from Codex AI

From python:3.12-slim

# Prevent Python from creating .pyc files and ensure output appears immediately
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Copy dependencies seperately so Docker can cache this layer
COPY requirements.txt ./

RUN python -m pip install --no-cache-dir -r requirements.txt

# Copy project files not excluded by .dockerignore
COPY . .

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]


