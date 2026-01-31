FROM python:3.11-slim

# Instala dependências
RUN apt-get update && apt-get install -y \
    curl \
    dos2unix \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copia e instala requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia aplicação
COPY app/ /app/

# Cria diretórios
RUN mkdir -p /app/data /app/credentials /app/logs

# CORRIGE line endings e dá permissão
RUN dos2unix /app/start.sh && chmod +x /app/start.sh

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/status || exit 1

CMD ["/bin/bash", "/app/start.sh"]
