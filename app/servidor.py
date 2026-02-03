import http.server, socketserver, os, sqlite3, urllib.parse, subprocess, pickle, base64

PORT = int(os.getenv('PORT', 8000))
ADMIN_PASS = os.getenv('ADMIN_PASS', '123')
DATA_DIR, DB_PATH = '/app/data', '/app/data/tinfoil.db'
COVER_DIR = '/app/data/covers'

class KabaHandler(http.server.SimpleHTTPRequestHandler):
    def check_auth(self):
        auth = self.headers.get('Authorization')
        if not auth: return False
        try:
            return base64.b64decode(auth.split(' ')[1]).decode() == f"admin:{ADMIN_PASS}"
        except: return False

    def do_GET(self):
        # Tinfoil OK: Raiz serve o JSON puro
        if self.path in ['/', '/index.tfl']:
            self.serve_index_tfl()
        elif self.path == '/config':
            if not self.check_auth():
                self.send_response(401); self.send_header('WWW-Authenticate', 'Basic'); self.end_headers()
                return
            self.render_dashboard()
        elif self.path == '/sync':
            if self.check_auth(): subprocess.Popen(["python3", "/app/gerar_index.py"])
            self.send_response(303); self.send_header('Location', '/config'); self.end_headers()
        elif self.path.startswith('/covers/'):
            filename = self.path.split('/')[-1]
            filepath = os.path.join(COVER_DIR, filename)
            if os.path.exists(filepath):
                self.send_response(200); self.send_header('Content-type', 'image/png'); self.end_headers()
                with open(filepath, 'rb') as f: self.wfile.write(f.read())
            else: self.send_error(404)
        else:
            super().do_GET()

    def do_POST(self):
        if not self.check_auth(): return
        content_length = int(self.headers['Content-Length'])
        params = urllib.parse.parse_qs(self.rfile.read(content_length).decode('utf-8'))
        conn = sqlite3.connect(DB_PATH, timeout=30)
        if self.path == '/add_folder':
            fid, nick = params.get('folder_id', [''])[0].strip(), params.get('nickname', [''])[0].strip() or "Pasta"
            if fid: conn.execute('INSERT OR REPLACE INTO folders VALUES (?, ?)', (fid, nick))
        elif self.path == '/delete_folder':
            fid = params.get('folder_id', [''])[0]
            conn.execute('DELETE FROM folders WHERE id = ?', (fid,))
            conn.execute('DELETE FROM games WHERE folder_id = ?', (fid,))
        conn.commit(); conn.close()
        subprocess.Popen(["python3", "/app/gerar_index.py"])
        self.send_response(303); self.send_header('Location', '/config'); self.end_headers()

    def render_dashboard(self):
        conn = sqlite3.connect(DB_PATH, timeout=30)
        folders = conn.execute('SELECT id, nickname FROM folders').fetchall()
        jogos = conn.execute('SELECT count(*) FROM games WHERE type="Base"').fetchone()[0]
        total_gb = (conn.execute('SELECT SUM(size) FROM games').fetchone()[0] or 0) / (1024**3)
        recentes = conn.execute('SELECT name, size FROM games ORDER BY modifiedTime DESC LIMIT 5').fetchall()
        conn.close()

        html = f"""
        <!DOCTYPE html><html><head><meta charset="UTF-8">
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
        <style>
            body {{ background: #0b0c10; color: #fff; font-family: sans-serif; }}
            .sidebar {{ background: #1f2833; min-height: 100vh; padding: 25px; border-right: 2px solid #66fcf1; position: fixed; width: 280px; }}
            .main {{ margin-left: 300px; padding: 40px; }}
            .stat-card {{ background: #1a1a1a; border: 1px solid #333; border-radius: 12px; padding: 20px; }}
            .text-cyan {{ color: #66fcf1 !important; }}
            input {{ background: #121212 !important; color: white !important; border-color: #45a29e !important; }}
        </style></head>
        <body>
            <div class="sidebar">
                <h3 class="text-cyan fw-bold mb-4">KABA SHOP</h3>
                <div class="stat-card mb-4 border-info">
                    <small class="text-info">CAPACIDADE</small><br><span class="fs-4 fw-bold">{total_gb:.2f} GB</span>
                </div>
                <a href="/sync" class="btn btn-success w-100 fw-bold mb-4">🔄 SINCRONIZAR</a>
                <form action="/add_folder" method="post" class="mb-4">
                    <input type="text" name="nickname" placeholder="Nome" class="form-control mb-2">
                    <input type="text" name="folder_id" placeholder="ID da Pasta" class="form-control mb-2">
                    <button class="btn btn-info btn-sm w-100 fw-bold" type="submit">ADICIONAR</button>
                </form>
                <div class="small">
                    {"".join([f'<div class="d-flex justify-content-between mb-2"><span><b>{f[1]}</b><br><small class="text-muted">{f[0][:10]}...</small></span><form action="/delete_folder" method="post" class="m-0"><input type="hidden" name="folder_id" value="{f[0]}"><button type="submit" class="btn btn-link text-danger p-0">&times;</button></form></div>' for f in folders])}
                </div>
            </div>
            <div class="main">
                <div class="row g-3 mb-5">
                    <div class="col-md-4"><div class="stat-card text-center"><h2 class="text-cyan">{jogos}</h2><small>JOGOS BASE</small></div></div>
                </div>
                <h5 class="text-cyan fw-bold mb-4">RECENTES NO DRIVE</h5>
                {"".join([f'<div style="background:#222; margin-bottom:10px; padding:12px; border-left:4px solid #66fcf1; border-radius:8px;" class="d-flex justify-content-between"><span>{r[0]}</span><span class="badge bg-dark">{r[1]/(1024**3):.2f} GB</span></div>' for r in recentes])}
            </div>
        </body></html>"""
        self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers()
        self.wfile.write(html.encode('utf-8'))

    def serve_index_tfl(self):
        p = os.path.join(DATA_DIR, 'index.tfl')
        if os.path.exists(p):
            with open(p, 'rb') as f: data = f.read()
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Access-Control-Allow-Origin', '*'); self.end_headers()
            self.wfile.write(data)
        else: self.send_error(404)

if __name__ == "__main__":
    os.makedirs(COVER_DIR, exist_ok=True)
    with socketserver.TCPServer(("", PORT), KabaHandler) as httpd: httpd.serve_forever()