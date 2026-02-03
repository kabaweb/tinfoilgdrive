#!/bin/bash
# Variáveis do Transmission: TR_TORRENT_DIR, TR_TORRENT_NAME, TR_TORRENT_ID

LOG_FILE="/app/logs/transmission_done.log"
echo "[$(date)] Finalizado: $TR_TORRENT_NAME" >> "$LOG_FILE"

# 1. Chama o Python para organizar o arquivo e atualizar o banco de dados
# O argumento --scan-only processa o arquivo recém-baixado
python3 /app/gerar_index.py --scan-only "$TR_TORRENT_DIR/$TR_TORRENT_NAME" >> "$LOG_FILE" 2>&1

# 2. Remove o torrent da lista do Transmission para manter o painel limpo
# Nota: --remove exclui o torrent da lista mas MANTÉM os dados no disco
transmission-remote transmission:9091 -t "$TR_TORRENT_ID" --remove >> "$LOG_FILE" 2>&1

echo "[$(date)] Organização concluída para $TR_TORRENT_NAME" >> "$LOG_FILE"