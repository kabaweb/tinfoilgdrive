FROM python:3.11-slim
# Adicionado transmission-cli para comandos remotos
RUN apt-get update && apt-get install -y curl dos2unix transmission-cli && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ /app/
# Garante que o script de pós-download tenha permissões
RUN find /app -type f -name "*.sh" -exec dos2unix {} + && chmod +x /app/*.sh
RUN mkdir -p /app/data /app/credentials /app/logs /app/data/local_games
EXPOSE 8000
CMD ["/bin/bash", "/app/start.sh"]