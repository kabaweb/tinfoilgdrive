#!/bin/bash
# Remove caracteres ocultos do Windows se o dos2unix falhar no Docker
sed -i 's/\r$//' /app/start.sh

set -e

echo "=========================================="
echo "🐳 TINFOIL INDEX - INICIALIZANDO"
echo "=========================================="

# Variáveis
UPDATE_INTERVAL=${UPDATE_INTERVAL:-60}
DATA_DIR="/app/data"
LOG_DIR="/app/logs"

# Cria diretórios necessários
mkdir -p "$DATA_DIR" "$LOG_DIR"

# Garante que o arquivo de índice existe (mesmo que vazio) para evitar 404 no servidor
if [ ! -f "$DATA_DIR/index.tfl" ]; then
    echo '{"files": [], "success": "Inicializando..."}' > "$DATA_DIR/index.tfl"
fi

# Função para gerar index usando o SQLite
gerar_index() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 🔄 Sincronizando com SQLite e Google Drive..."
    python3 /app/gerar_index.py 2>&1 | tee -a "$LOG_DIR/index.log"
}

# Inicia servidor em background primeiro para a interface estar disponível
echo "🌐 Iniciando servidor HTTP (Porta ${PORT:-8000})..."
python3 /app/servidor.py 2>&1 | tee -a "$LOG_DIR/server.log" &
SERVER_PID=$!

# Gera index inicial
gerar_index

echo "✅ Sistema pronto!"
echo "🔄 Atualização automática a cada $UPDATE_INTERVAL minutos"

# Loop de atualização
while true; do
    sleep $((UPDATE_INTERVAL * 60))
    gerar_index
done