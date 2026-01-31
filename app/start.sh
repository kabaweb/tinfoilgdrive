#!/bin/bash
set -e

echo "=========================================="
echo "🐳 TINFOIL INDEX - INICIALIZANDO"
echo "=========================================="

# Variáveis
UPDATE_INTERVAL=${UPDATE_INTERVAL:-60}
DATA_DIR="/app/data"
LOG_DIR="/app/logs"

# Cria diretórios
mkdir -p "$DATA_DIR" "$LOG_DIR"

echo "📋 Configuração:"
echo "   • Intervalo de atualização: $UPDATE_INTERVAL minutos"
echo "   • Pasta de dados: $DATA_DIR"
echo "   • Pasta de logs: $LOG_DIR"
echo ""

# Função para gerar index
gerar_index() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 🔄 Gerando index..."
    python3 /app/gerar_index.py 2>&1 | tee -a "$LOG_DIR/index.log"

    if [ ${PIPESTATUS[0]} -eq 0 ]; then
        echo "[$(date '+%Y-%m-%d %H:%M:%S')] ✅ Index gerado com sucesso!"
    else
        echo "[$(date '+%Y-%m-%d %H:%M:%S')] ❌ Erro ao gerar index!"
    fi
}

# Gera index inicial
echo "📝 Gerando index inicial..."
gerar_index

# Inicia servidor em background
echo ""
echo "🌐 Iniciando servidor HTTP..."
python3 /app/servidor.py 2>&1 | tee -a "$LOG_DIR/server.log" &
SERVER_PID=$!

echo "✅ Servidor iniciado (PID: $SERVER_PID)"
echo "🔄 Atualização automática a cada $UPDATE_INTERVAL minutos"
echo "=========================================="
echo ""

# Loop de atualização
while true; do
    sleep $((UPDATE_INTERVAL * 60))
    echo ""
    echo "=========================================="
    gerar_index
    echo "=========================================="
done
