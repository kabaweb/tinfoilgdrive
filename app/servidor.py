import http.server, socketserver, os, sqlite3, urllib.parse, subprocess, base64, cgi, json
import transmission_rpc

# Configurações de Ambiente
PORT = int(os.getenv('PORT', 8000))
ADMIN_PASS = os.getenv('ADMIN_PASS', '123')
DATA_DIR = '/app/data'
DB_PATH = '/app/data/tinfoil.db'
COVER_DIR = '/app/data/covers'
LOCAL_GAMES_DIR = '/app/data/local_games'

class KabaHandler(http.server.SimpleHTTPRequestHandler):
    def check_auth(self):
        auth = self.headers.get('Authorization')
        if not auth: return False
        try:
            # Verifica credenciais Basic Auth (admin:SENHA)
            return base64.b64decode(auth.split(' ')[1]).decode() == f"admin:{ADMIN_PASS}"
        except: return False

    def get_transmission_status(self):
        try:
            tc = transmission_rpc.Client(host='transmission', port=9091)
            return [{
                'name': t.name,
                'progress': f"{t.progress:.2f}%",
                'status': t.status,
                'id': t.id
            } for t in tc.get_torrents()]
        except: return []

    def do_GET(self):
        # TINFOIL: Raiz serve o índice JSON
        if self.path == '/' or self.path == '/index.tfl':
            self.serve_index_tfl()
            return

        # PAINEL DE CONFIGURAÇÃO
        elif self.path == '/config':
            if not self.check_auth():
                self.send_response(401); self.send_header('WWW-Authenticate', 'Basic'); self.end_headers()
                return
            self.render_dashboard()
            return

        # DOWNLOAD DE JOGOS LOCAIS PARA TINFOIL
        elif self.path.startswith('/local_files/'):
            filename = urllib.parse.unquote(self.path.replace('/local_files/', ''))
            filepath = os.path.join(LOCAL_GAMES_DIR, filename)
            if os.path.exists(filepath):
                self.send_response(200)
                self.send_header('Content-type', 'application/octet-stream')
                self.send_header('Content-Length', os.path.getsize(filepath))
                self.end_headers()
                with open(filepath, 'rb') as f: self.wfile.write(f.read())
            else: self.send_error(404)
            return

        # SINCRONIZAÇÃO MANUAL
        elif self.path == '/sync':
            if self.check_auth(): subprocess.Popen(["python3", "/app/gerar_index.py"])
            self.send_response(303); self.send_header('Location', '/config'); self.end_headers()
            return

        else:
            super().do_GET()

    def do_POST(self):
        if not self.check_auth(): return
        
        ctype, pdict = cgi.parse_header(self.headers.get('content-type'))
        
        # Lógica para Torrent/Magnet (Multipart)
        if ctype == 'multipart/form-data':
            if 'boundary' in pdict: pdict['boundary'] = bytes(pdict['boundary'], "utf-8")
            form = cgi.FieldStorage(fp=self.rfile, headers=self.headers, environ={'REQUEST_METHOD': 'POST'})
            
            if self.path == '/add_torrent':
                magnet = form.getvalue('magnet')
                torrent_file = form['torrent_file'] if 'torrent_file' in form else None
                try:
                    tc = transmission_rpc.Client(host='transmission', port=9091)
                    if magnet: tc.add_torrent(magnet)
                    elif torrent_file is not None and torrent_file.filename:
                        tc.add_torrent(base64.b64encode(torrent_file.file.read()).decode('utf-8'))
                except: pass

        # Lógica para Pastas (URL encoded)
        else:
            content_length = int(self.headers['Content-Length'])
            params = urllib.parse.parse_qs(self.rfile.read(content_length).decode('utf-8'))
            conn = sqlite3.connect(DB_PATH, timeout=30)
            if self.path == '/add_folder':
                fid, nick = params.get('folder_id', [''])[0].strip(), params.get('nickname', [''])[0].strip() or "Pasta"
                if fid: conn.execute('INSERT OR REPLACE INTO folders VALUES (?, ?)', (fid, nick))
            elif self.path == '/delete_folder':
                fid = params.get('folder_id', [''])[0]
                conn.execute('DELETE FROM folders WHERE id = ?', (fid,))
            conn.commit(); conn.close()
        
        subprocess.Popen(["python3", "/app/gerar_index.py"])
        self.send_response(303); self.send_header('Location', '/config'); self.end_headers()

    def serve_index_tfl(self):
        p = os.path.join(DATA_DIR, 'index.tfl')
        content = b'{"files": []}'
        if os.path.exists(p):
            with open(p, 'rb') as f: content = f.read()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(content)

    def render_dashboard(self):
        conn = sqlite3.connect(DB_PATH, timeout=30)
        folders = conn.execute('SELECT id, nickname FROM folders').fetchall()
        jogos = conn.execute('SELECT count(*) FROM games WHERE type="Base"').fetchone()[0]
        total_gb = (conn.execute('SELECT SUM(size) FROM games').fetchone()[0] or 0) / (1024**3)
        recentes = conn.execute('SELECT name, size, folder_id FROM games ORDER BY modifiedTime DESC LIMIT 8').fetchall()
        conn.close()

        downloads = self.get_transmission_status()
        dl_html = "".join([f"""
            <div class='mb-2 p-2 border border-secondary rounded' style='font-size: 0.8rem;'>
                <div class='text-truncate'>{d['name']}</div>
                <div class='progress mt-1' style='height: 5px;'><div class='progress-bar bg-info' style='width: {d['progress']}'></div></div>
                <div class='d-flex justify-content-between mt-1'><small>{d['status']}</small><small>{d['progress']}</small></div>
            </div>""" for d in downloads])

        html = f"""
        <!DOCTYPE html><html><head><meta charset="UTF-8">
        <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
        <style>
            body {{ background: #0b0c10; color: #fff; font-family: sans-serif; }}
            .sidebar {{ background: #1f2833; min-height: 100vh; padding: 20px; border-right: 2px solid #66fcf1; position: fixed; width: 300px; }}
            .main {{ margin-left: 320px; padding: 30px; }}
            .stat-card {{ background: #1a1a1a; border: 1px solid #333; border-radius: 10px; padding: 15px; }}
            .text-cyan {{ color: #66fcf1 !important; }}
            input {{ background: #121212 !important; color: white !important; border-color: #45a29e !important; font-size: 0.85rem !important; }}
            .btn-sm {{ font-weight: bold; }}
        </style></head>
        <body>
            <div class="sidebar">
                <h4 class="text-cyan fw-bold mb-4">KABA SHOP PANEL</h4>
                
                <h6 class="text-cyan mb-2 small fw-bold">NOVO DOWNLOAD</h6>
                <form action="/add_torrent" method="post" enctype="multipart/form-data" class="mb-4">
                    <input type="text" name="magnet" placeholder="Magnet Link" class="form-control form-control-sm mb-2">
                    <input type="file" name="torrent_file" class="form-control form-control-sm mb-2">
                    <button class="btn btn-warning btn-sm w-100" type="submit">BAIXAR</button>
                </form>

                <h6 class="text-cyan mb-2 small fw-bold">PROGRESSO</h6>
                <div class="mb-4">{dl_html or '<small class="text-muted">Sem downloads ativos</small>'}</div>

                <h6 class="text-cyan mb-2 small fw-bold">PASTAS DRIVE</h6>
                <form action="/add_folder" method="post" class="mb-3">
                    <input type="text" name="nickname" placeholder="Nome" class="form-control form-control-sm mb-1">
                    <input type="text" name="folder_id" placeholder="ID da Pasta" class="form-control form-control-sm mb-2">
                    <button class="btn btn-info btn-sm w-100" type="submit">ADICIONAR</button>
                </form>
                <div class="small mb-4">
                    {"".join([f'<div class="d-flex justify-content-between align-items-center mb-1 bg-dark p-1 rounded"><span>{f[1]}</span><form action="/delete_folder" method="post" class="m-0"><input type="hidden" name="folder_id" value="{f[0]}"><button type="submit" class="btn btn-link text-danger p-0 text-decoration-none">&times;</button></form></div>' for f in folders])}
                </div>
                <a href="/sync" class="btn btn-outline-success btn-sm w-100">🔄 FORÇAR SYNC TOTAL</a>
            </div>
            <div class="main">
                <div class="row g-3 mb-4">
                    <div class="col-md-6"><div class="stat-card">Capacidade: <b>{total_gb:.2f} GB</b></div></div>
                    <div class="col-md-6"><div class="stat-card">Jogos Base: <b>{jogos}</b></div></div>
                </div>
                <h5 class="text-cyan fw-bold mb-3">CONTEÚDO RECENTE</h5>
                {"".join([f'<div style="background:#1a1a1a; padding:10px; margin-bottom:5px; border-left:4px solid {"#f1c40f" if r[2]=="LOCAL" else "#66fcf1"}; border-radius:5px; font-size:0.85rem;">{r[0]} <span class="badge bg-dark float-end">{r[1]/(1024**3):.2f} GB</span></div>' for r in recentes])}
            </div>
        </body></html>"""
        self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers()
        self.wfile.write(html.encode('utf-8'))

if __name__ == "__main__":
    os.makedirs(COVER_DIR, exist_ok=True)
    os.makedirs(LOCAL_GAMES_DIR, exist_ok=True)
    with socketserver.TCPServer(("", PORT), KabaHandler) as httpd: httpd.serve_forever()