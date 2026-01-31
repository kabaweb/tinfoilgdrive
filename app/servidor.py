#!/usr/bin/env python3
"""
Servidor HTTP para Tinfoil
"""

import http.server
import socketserver
import socket
import os
import json
from datetime import datetime

PORT = int(os.getenv('PORT', 8000))
DATA_DIR = '/app/data'

class TinfoilHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DATA_DIR, **kwargs)

    def do_GET(self):
        # Redireciona raiz para index.tfl
        if self.path == '/' or self.path == '':
            self.path = '/index.tfl'

        # Endpoint de status
        if self.path == '/status':
            self.send_status()
            return

        # Serve arquivos normalmente
        return super().do_GET()

    def send_status(self):
        """Endpoint de status"""
        try:
            stats_path = os.path.join(DATA_DIR, 'stats.json')
            if os.path.exists(stats_path):
                with open(stats_path, 'r') as f:
                    stats = json.load(f)
            else:
                stats = {"error": "Stats não disponíveis"}

            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(stats, indent=2).encode())
        except Exception as e:
            self.send_error(500, str(e))

    def end_headers(self):
        if self.path.endswith('.tfl'):
            self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        super().end_headers()

    def log_message(self, format, *args):
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        print(f"[{timestamp}] {self.address_string()} - {args[0]}", flush=True)

def main():
    print("=" * 70)
    print("🌐 SERVIDOR TINFOIL INICIANDO")
    print("=" * 70)
    print(f"📡 Porta: {PORT}")
    print(f"📁 Diretório: {DATA_DIR}")

    # Verifica se index existe
    index_path = os.path.join(DATA_DIR, 'index.tfl')
    if os.path.exists(index_path):
        print(f"✅ Index encontrado: {index_path}")
    else:
        print(f"⚠️  Index não encontrado, será gerado em breve...")

    print("=" * 70)
    print(f"\n📱 Adicione no Tinfoil:")
    print(f"   http://SEU_IP:{PORT}")
    print(f"\n📊 Status da aplicação:")
    print(f"   http://SEU_IP:{PORT}/status")
    print(f"\nPressione Ctrl+C para parar\n")

    with socketserver.TCPServer(("", PORT), TinfoilHandler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n\n✅ Servidor encerrado!")

if __name__ == "__main__":
    main()
