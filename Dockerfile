FROM python:3.14-alpine

RUN apk add --no-cache util-linux
WORKDIR /app

COPY config-reloader.py .

USER root

RUN chmod +x config-reloader.py

ENTRYPOINT ["python3", "/app/config-reloader.py"]