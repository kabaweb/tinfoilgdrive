import http.server, socketserver, os, sqlite3, urllib.parse, subprocess, base64, cgi, json
import transmission_rpc

# --- CONFIGURAÇÕES ---
PORT = int(os.getenv('PORT', 8000))
ADMIN_PASS = os.getenv('ADMIN_PASS', '123')

# Caminhos exatos (alinhados com docker-compose)
DATA_DIR = '/app/data'
DB_PATH = '/app/data/tinfoil.db'
COVER_DIR = '/app/data/covers'
LOCAL_GAMES_DIR = '/app/data/local_games'

# Garante que pastas existem
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(COVER_DIR, exist_ok=True)
os.makedirs(LOCAL_GAMES_DIR, exist_ok=True)

class KabaHandler(http.server.SimpleHTTPRequestHandler):
    def check_auth(self):
        auth = self.headers.get('Authorization')
        if not auth: return False
        try: return base64.b64decode(auth.split(' ')[1]).decode() == f"admin:{ADMIN_PASS}"
        except: return False

    def get_transmission_status(self):
        try:
            tc = transmission_rpc.Client(host='transmission', port=9091)
            return [{'name': t.name, 'progress': f"{t.progress:.2f}%", 'status': t.status} for t in tc.get_torrents()]
        except: return []

    def do_GET(self):
        # 1. ROTA TINFOIL (Raiz)
        if self.path == '/' or self.path == '/index.tfl':
            self.serve_index_tfl()
            return

        # 2. ROTA PAINEL
        elif self.path == '/config':
            if not self.check_auth():
                self.send_response(401); self.send_header('WWW-Authenticate', 'Basic'); self.end_headers()
                return
            self.render_dashboard()
            return

        # 3. ROTA DOWNLOAD (Suporte a espaços e subpastas)
        elif self.path.startswith('/local_files/'):
            try:
                # Decodifica URL (ex: 'Pasta%2FJogo.nsp' vira 'Pasta/Jogo.nsp')
                raw_name = self.path.replace('/local_files/', '')
                filename = urllib.parse.unquote(raw_name)
                filepath = os.path.join(LOCAL_GAMES_DIR, filename)
                
                print(f"DEBUG: Download solicitado: {filepath}", flush=True)

                if os.path.exists(filepath) and os.path.isfile(filepath):
                    size = os.path.getsize(filepath)
                    self.send_response(200)
                    self.send_header('Content-type', 'application/octet-stream')
                    self.send_header('Content-Length', size)
                    self.send_header('Access-Control-Allow-Origin', '*') # Vital para o Tinfoil
                    self.end_headers()
                    
                    # Envio otimizado em chunks
                    with open(filepath, 'rb') as f:
                        while True:
                            chunk = f.read(131072) # 128KB
                            if not chunk: break
                            self.wfile.write(chunk)
                else:
                    print(f"ERRO 404: Não encontrado -> {filepath}", flush=True)
                    self.send_error(404, "Arquivo nao encontrado")
            except Exception as e:
                print(f"ERRO 500: {e}", flush=True)
                self.send_error(500, str(e))
            return

        # 4. ROTA SYNC
        elif self.path == '/sync':
            if self.check_auth(): subprocess.Popen(["python3", "/app/gerar_index.py"])
            self.send_response(303); self.send_header('Location', '/config'); self.end_headers()
            return
        else:
            super().do_GET()

    def do_POST(self):
        if not self.check_auth(): return
        ctype, pdict = cgi.parse_header(self.headers.get('content-type'))
        
        # Upload de Torrent
        if ctype == 'multipart/form-data':
            if 'boundary' in pdict: pdict['boundary'] = bytes(pdict['boundary'], "utf-8")
            form = cgi.FieldStorage(fp=self.rfile, headers=self.headers, environ={'REQUEST_METHOD': 'POST'})
            if self.path == '/add_torrent':
                try:
                    tc = transmission_rpc.Client(host='transmission', port=9091)
                    magnet = form.getvalue('magnet')
                    torrent = form['torrent_file'] if 'torrent_file' in form else None
                    if magnet: tc.add_torrent(magnet)
                    elif torrent and torrent.filename: 
                        tc.add_torrent(base64.b64encode(torrent.file.read()).decode('utf-8'))
                except Exception as e: print(f"Erro Torrent: {e}")

        # Comandos de Pasta
        else:
            content_length = int(self.headers['Content-Length'])
            params = urllib.parse.parse_qs(self.rfile.read(content_length).decode('utf-8'))
            conn = sqlite3.connect(DB_PATH, timeout=30)
            if self.path == '/add_folder':
                fid = params.get('folder_id', [''])[0].strip()
                nick = params.get('nickname', [''])[0].strip() or "Pasta"
                conn.execute('INSERT OR REPLACE INTO folders VALUES (?, ?)', (fid, nick))
            elif self.path == '/delete_folder':
                fid = params.get('folder_id', [''])[0]
                conn.execute('DELETE FROM folders WHERE id = ?', (fid,))
            conn.commit(); conn.close()
        
        subprocess.Popen(["python3", "/app/gerar_index.py"])
        self.send_response(303); self.send_header('Location', '/config'); self.end_headers()

    def serve_index_tfl(self):
        p = os.path.join(DATA_DIR, 'index.tfl')
        if os.path.exists(p):
            with open(p, 'rb') as f: 
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(f.read())
        else: self.send_error(404)

    def render_dashboard(self):
        conn = sqlite3.connect(DB_PATH, timeout=30)
        folders = conn.execute('SELECT id, nickname FROM folders').fetchall()
        try:
            jogos = conn.execute('SELECT count(*) FROM games WHERE type="Base"').fetchone()[0]
            total_gb = (conn.execute('SELECT SUM(size) FROM games').fetchone()[0] or 0) / (1024**3)
            recentes = conn.execute('SELECT name, size, folder_id FROM games ORDER BY modifiedTime DESC LIMIT 10').fetchall()
        except: jogos, total_gb, recentes = 0, 0, []
        conn.close()

        # HTML seguro com aspas triplas
        downloads = self.get_transmission_status()
        dl_html = "".join([f"<div class='p-2 mb-1 border rounded bg-dark small d-flex justify-content-between'><span>{d['name']}</span><span>{d['progress']}</span></div>" for d in downloads])
        
        rec_html = "".join([f"<div class='p-2 mb-1 border rounded bg-dark small'>{r[0]} ({r[1]/(1024**3):.2f} GB) <span class='badge bg-secondary'>{r[2]}</span></div>" for r in recentes])
        
        folder_html = "".join([f"<div class='d-flex justify-content-between mb-1 bg-dark p-1 rounded'><span>{f[1]}</span><form action='/delete_folder' method='post' class='m-0'><input type='hidden' name='folder_id' value='{f[0]}'><button class='btn btn-link text-danger p-0 text-decoration-none'>x</button></form></div>" for f in folders])

        html = f"""
        <!DOCTYPE html><html><head><meta charset='utf-8'><title>Kaba Index</title>
        <link href='https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css' rel='stylesheet'>
        <style>body{{background:#0b0c10;color:#c5c6c7}}.sidebar{{background:#1f2833;min-height:100vh;padding:20px;border-right:2px solid #66fcf1;position:fixed;width:300px}}.main{{margin-left:320px;padding:30px}}input{{background:#0b0c10!important;color:#fff!important;border-color:#45a29e!important}}</style>
        </head><body>
        <div class='sidebar'>
            <h4 class='text-info fw-bold mb-4'>KABA INDEX</h4>
            <form action='/add_torrent' method='post' enctype='multipart/form-data' class='mb-4'>
                <input type='text' name='magnet' placeholder='Magnet' class='form-control form-control-sm mb-2'>
                <input type='file' name='torrent_file' class='form-control form-control-sm mb-2'>
                <button class='btn btn-warning btn-sm w-100'>Download</button>
            </form>
            <div class='mb-4'><h6 class='small'>Downloads</h6>{dl_html or '<small>Vazio</small>'}</div>
            <div class='mb-4'><h6 class='small'>Drive Folders</h6><form action='/add_folder' method='post' class='mb-2'><input type='text' name='nickname' placeholder='Nome' class='form-control form-control-sm mb-1'><input type='text' name='folder_id' placeholder='ID' class='form-control form-control-sm'><button class='btn btn-info btn-sm w-100 mt-1'>Add</button></form>{folder_html}</div>
            <a href='/sync' class='btn btn-outline-success btn-sm w-100'>Forçar Sync</a>
        </div>
        <div class='main'>
            <div class='row g-3 mb-4'>
                <div class='col-6'><div class='p-3 border rounded bg-dark'><h3>{total_gb:.2f} GB</h3><small>Total Indexado</small></div></div>
                <div class='col-6'><div class='p-3 border rounded bg-dark'><h3>{jogos}</h3><small>Jogos Base</small></div></div>
            </div>
            <h5>Últimas Adições</h5>
            {rec_html}
        </div></body></html>"""
        
        self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers()
        self.wfile.write(html.encode('utf-8'))

if __name__ == "__main__":
    with socketserver.TCPServer(("", PORT), KabaHandler) as httpd: httpd.serve_forever()