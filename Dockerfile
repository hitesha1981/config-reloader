FROM python:3.14-alpine

WORKDIR /app

# Copy the single script
COPY config-reloader.py .

# Run as root to send signals to PID 1
USER root

# Ensure script is executable
RUN chmod +x config-reloader.py

ENTRYPOINT ["python3", "/app/config-reloader.py"]