import sqlite3, os, json, re, pickle, requests, sys, socket, urllib.parse
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from datetime import datetime

# --- CONFIG ---
DB_PATH = '/app/data/tinfoil.db'
DATA_DIR = '/app/data'
COVER_DIR = '/app/data/covers'
TOKEN_PATH = '/app/credentials/token.pickle'
LOCAL_GAMES_DIR = '/app/data/local_games'

os.makedirs(COVER_DIR, exist_ok=True)
os.makedirs(LOCAL_GAMES_DIR, exist_ok=True)

def log(msg): print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)

def obter_ip_rede():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]; s.close(); return ip
    except: return "127.0.0.1"

def init_db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('CREATE TABLE IF NOT EXISTS folders (id TEXT PRIMARY KEY, nickname TEXT)')
    conn.execute('''CREATE TABLE IF NOT EXISTS games (id TEXT PRIMARY KEY, filename TEXT, name TEXT, size INTEGER, titleId TEXT, version INTEGER, folder_id TEXT, modifiedTime TEXT, type TEXT)''')
    conn.commit()
    return conn

def extrair_info(name):
    mid = re.search(r'\[([0-9A-Fa-f]{16})\]', name)
    tid = mid.group(1).upper() if mid else None
    mv = re.search(r'\[v(\d+)\]', name, re.I)
    v = int(mv.group(1)) if mv else 0
    nj = name.split('[')[0].strip()
    return {'name': nj or name, 'tid': tid, 'v': v}

# --- SCAN GOOGLE DRIVE ---
def listar_recursivo_drive(service, fid, conn, rid, ids_encontrados):
    page_token = None
    while True:
        try:
            res = service.files().list(q=f"'{fid}' in parents and trashed = false", fields="nextPageToken, files(id, name, size, mimeType, modifiedTime)", pageToken=page_token).execute()
            for item in res.get('files', []):
                if item['mimeType'] == 'application/vnd.google-apps.folder':
                    listar_recursivo_drive(service, item['id'], conn, rid, ids_encontrados)
                elif any(item['name'].lower().endswith(ext) for ext in ['.nsp', '.nsz', '.xci', '.xcz']):
                    ids_encontrados.add(item['id'])
                    info = extrair_info(item['name'])
                    tp = "Update" if info['tid'] and info['tid'].endswith("800") else ("Base" if info['tid'] and info['tid'].endswith("000") else "DLC")
                    conn.execute('INSERT OR REPLACE INTO games VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)', (item['id'], item['name'], info['name'], int(item.get('size', 0)), info['tid'], info['v'], rid, item['modifiedTime'], tp))
            page_token = res.get('nextPageToken', None)
            if page_token is None: break
        except: break

# --- SCAN LOCAL COM SUBPASTAS ---
def listar_local(conn, ids_encontrados):
    log("📂 Escaneando locais (com subpastas)...")
    for root, _, files in os.walk(LOCAL_GAMES_DIR):
        for f in files:
            if any(f.lower().endswith(ext) for ext in ['.nsp', '.nsz', '.xci', '.xcz']):
                # Gera ID e caminho relativo para suportar subpastas
                full_path = os.path.join(root, f)
                rel_path = os.path.relpath(full_path, LOCAL_GAMES_DIR)
                file_id = f"local_{rel_path}"
                ids_encontrados.add(file_id)
                
                info = extrair_info(f)
                try: size = os.path.getsize(full_path)
                except: size = 0
                tp = "Update" if info['tid'] and info['tid'].endswith("800") else ("Base" if info['tid'] and info['tid'].endswith("000") else "DLC")
                
                # Salva o caminho relativo no banco
                conn.execute('INSERT OR REPLACE INTO games VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)', 
                             (file_id, rel_path, info['name'], size, info['tid'], info['v'], 'LOCAL', datetime.now().isoformat(), tp))

def sync():
    log("🚀 Sincronização Híbrida...")
    conn = init_db()
    ids_encontrados = set()
    
    # 1. Drive
    if os.path.exists(TOKEN_PATH):
        try:
            with open(TOKEN_PATH, 'rb') as t: creds = pickle.load(t)
            if creds.expired and creds.refresh_token: creds.refresh(Request())
            service = build('drive', 'v3', credentials=creds)
            for (fid,) in conn.execute('SELECT id FROM folders').fetchall():
                listar_recursivo_drive(service, fid, conn, fid, ids_encontrados)
        except Exception as e: log(f"Drive: {e}")

    # 2. Local
    listar_local(conn, ids_encontrados)

    # 3. Limpeza
    jogos = conn.execute('SELECT id FROM games').fetchall()
    removidos = 0
    for (db_id,) in jogos:
        if db_id not in ids_encontrados:
            conn.execute('DELETE FROM games WHERE id = ?', (db_id,))
            removidos += 1
    if removidos: log(f"🧹 Limpeza: {removidos} jogos antigos removidos.")

    # 4. JSON
    server_ip = os.getenv('HOST_IP') or obter_ip_rede()
    server_port = os.getenv('PORT', '8890')
    gdb = conn.execute('SELECT filename, name, size, titleId, version, id, folder_id FROM games').fetchall()
    files_list = []
    
    for g in gdb:
        # Quote na URL resolve o erro "Invalid URL"
        path_safe = urllib.parse.quote(g[0]) 
        if g[6] == 'LOCAL':
            url = f"http://{server_ip}:{server_port}/local_files/{path_safe}"
        else:
            url = f"gdrive:{g[5]}#{urllib.parse.quote(g[1])}"
        files_list.append({"url": url, "title": g[1], "size": g[2], "id": g[3], "version": g[4]})

    with open(os.path.join(DATA_DIR, 'index.tfl'), 'w') as f: json.dump({"files": files_list}, f, indent=2)
    conn.commit(); conn.close()
    log(f"🏁 Concluído. {len(files_list)} jogos. IP: {server_ip}")

if __name__ == "__main__":
    # Função dummy para o pos_download.sh (agora o scan normal resolve)
    pass 
    sync()