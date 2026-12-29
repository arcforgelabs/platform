FROM docker.io/library/python:3.14-slim@sha256:8548aabd3961a19911cca28aabb3791b9301a018a99af27e5105b49db1b15b12
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: --no-deps -r requirements.txt && pip check
COPY approval/ approval/
USER 65532:65532
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["gunicorn","--no-control-socket","--bind=0.0.0.0:8080","--workers=1","--threads=4","--timeout=35","approval.app:build()"]
