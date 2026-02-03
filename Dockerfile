FROM python:3.11-slim
RUN apt-get update && apt-get install -y curl dos2unix && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ /app/
RUN find /app -type f -name "*.sh" -exec dos2unix {} + && chmod +x /app/*.sh
RUN mkdir -p /app/data /app/credentials /app/logs
RUN chmod +x /app/start.sh
EXPOSE 8000
CMD ["/bin/bash", "/app/start.sh"]