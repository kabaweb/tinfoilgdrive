import sqlite3, os, json, re, pickle, requests
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from datetime import datetime

DB_PATH = '/app/data/tinfoil.db'
DATA_DIR, COVER_DIR = '/app/data', '/app/data/covers'
TOKEN_PATH = '/app/credentials/token.pickle'

os.makedirs(COVER_DIR, exist_ok=True)

def log(msg):
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)

def init_db():
    # Adicionado timeout para evitar o erro 'database is locked'
    conn = sqlite3.connect(DB_PATH, timeout=30)
    # Ativa o modo WAL para permitir leitura/escrita simultânea
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('CREATE TABLE IF NOT EXISTS folders (id TEXT PRIMARY KEY, nickname TEXT)')
    conn.execute('''CREATE TABLE IF NOT EXISTS games 
                 (id TEXT PRIMARY KEY, filename TEXT, name TEXT, size INTEGER, 
                  titleId TEXT, version INTEGER, folder_id TEXT, modifiedTime TEXT, type TEXT)''')
    conn.commit()
    return conn

def baixar_capa(tid):
    if not tid: return
    base_id = tid[:-3] + "000"
    path = os.path.join(COVER_DIR, f"{base_id}.png")
    if not os.path.exists(path):
        url = f"https://raw.githubusercontent.com/blawar/titledb/master/images/{base_id}.png"
        headers = {'User-Agent': 'Mozilla/5.0'}
        try:
            r = requests.get(url, headers=headers, timeout=10)
            if r.status_code == 200:
                with open(path, 'wb') as f: f.write(r.content)
                log(f"📸 Capa salva: {base_id}")
        except: pass

def extrair_info(name):
    mid = re.search(r'\[([0-9A-Fa-f]{16})\]', name)
    tid = mid.group(1).upper() if mid else None
    mv = re.search(r'\[v(\d+)\]', name, re.I)
    v = int(mv.group(1)) if mv else 0
    nj = name.split('[')[0].strip()
    return {'name': nj or name, 'tid': tid, 'v': v}

def listar_recursivo(service, fid, conn, rid, ids_encontrados):
    res = service.files().list(q=f"'{fid}' in parents and trashed = false", fields="files(id, name, size, mimeType, modifiedTime)").execute()
    for item in res.get('files', []):
        if item['mimeType'] == 'application/vnd.google-apps.folder':
            listar_recursivo(service, item['id'], conn, rid, ids_encontrados)
        elif any(item['name'].lower().endswith(ext) for ext in ['.nsp', '.nsz', '.xci', '.xcz']):
            ids_encontrados.add(item['id'])
            info = extrair_info(item['name'])
            tp = "Update" if info['tid'] and info['tid'].endswith("800") else ("Base" if info['tid'] and info['tid'].endswith("000") else "DLC")
            if info['tid']: baixar_capa(info['tid'])
            
            conn.execute('''INSERT OR REPLACE INTO games VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''', 
                         (item['id'], item['name'], info['name'], int(item.get('size', 0)), 
                          info['tid'], info['v'], rid, item['modifiedTime'], tp))

def sync():
    log("🚀 Sincronização e Limpeza...")
    conn = init_db()
    try:
        folders = conn.execute('SELECT id FROM folders').fetchall()
        if not os.path.exists(TOKEN_PATH): return
        with open(TOKEN_PATH, 'rb') as t: creds = pickle.load(t)
        if creds.expired and creds.refresh_token: creds.refresh(Request())
        service = build('drive', 'v3', credentials=creds)

        ids_no_drive = set()
        for (fid,) in folders: listar_recursivo(service, fid, conn, fid, ids_no_drive)

        jogos_no_banco = conn.execute('SELECT id FROM games').fetchall()
        removidos = 0
        for (db_id,) in jogos_no_banco:
            if db_id not in ids_no_drive:
                conn.execute('DELETE FROM games WHERE id = ?', (db_id,))
                removidos += 1
        
        gdb = conn.execute('SELECT filename, name, size, titleId, version, id FROM games').fetchall()
        idx = {"files": [{"url": f"gdrive:{g[5]}#{g[0]}", "title": g[1], "size": g[2], "id": g[3], "version": g[4]} for g in gdb]}
        with open(os.path.join(DATA_DIR, 'index.tfl'), 'w') as f: json.dump(idx, f, indent=2)
        conn.commit()
        log(f"🏁 Concluído. {len(gdb)} arquivos ativos.")
    finally:
        conn.close()

if __name__ == "__main__":
    sync()