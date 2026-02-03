import sqlite3, os, json, re, pickle, requests, sys
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from datetime import datetime

DB_PATH = '/app/data/tinfoil.db'
DATA_DIR, COVER_DIR = '/app/data', '/app/data/covers'
TOKEN_PATH = '/app/credentials/token.pickle'
LOCAL_GAMES_DIR = '/app/data/local_games'

os.makedirs(COVER_DIR, exist_ok=True)
os.makedirs(LOCAL_GAMES_DIR, exist_ok=True)

def log(msg):
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)

def init_db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('CREATE TABLE IF NOT EXISTS folders (id TEXT PRIMARY KEY, nickname TEXT)')
    conn.execute('''CREATE TABLE IF NOT EXISTS games 
                 (id TEXT PRIMARY KEY, filename TEXT, name TEXT, size INTEGER, 
                  titleId TEXT, version INTEGER, folder_id TEXT, modifiedTime TEXT, type TEXT)''')
    conn.commit()
    return conn

def extrair_info(name):
    mid = re.search(r'\[([0-9A-Fa-f]{16})\]', name)
    tid = mid.group(1).upper() if mid else None
    mv = re.search(r'\[v(\d+)\]', name, re.I)
    v = int(mv.group(1)) if mv else 0
    nj = name.split('[')[0].strip()
    return {'name': nj or name, 'tid': tid, 'v': v}

def organizar_e_mover(caminho_origem):
    """Organiza o nome e move para a pasta definitiva de jogos locais."""
    if not os.path.exists(caminho_origem): return None
    
    nome_atual = os.path.basename(caminho_origem)
    info = extrair_info(nome_atual)
    ext = os.path.splitext(nome_atual)[1].lower()
    
    if info['tid']:
        novo_nome = f"{info['name']} [{info['tid']}][v{info['v']}]{ext}"
    else:
        novo_nome = nome_atual

    destino_final = os.path.join(LOCAL_GAMES_DIR, novo_nome)
    
    # Se o ficheiro estiver numa pasta temporária de download, movemos para a pasta local oficial
    if os.path.abspath(caminho_origem) != os.path.abspath(destino_final):
        log(f"🚚 Movendo e organizando: {novo_nome}")
        os.rename(caminho_origem, destino_final)
    
    return novo_nome

def listar_local(conn, ids_encontrados):
    for root, _, files in os.walk(LOCAL_GAMES_DIR):
        for f in files:
            if any(f.lower().endswith(ext) for ext in ['.nsp', '.nsz', '.xci', '.xcz']):
                info = extrair_info(f)
                file_id = f"local_{f}"
                ids_encontrados.add(file_id)
                
                path_full = os.path.join(root, f)
                size = os.path.getsize(path_full)
                mtime = datetime.fromtimestamp(os.path.getmtime(path_full)).isoformat()
                tp = "Update" if info['tid'] and info['tid'].endswith("800") else ("Base" if info['tid'] and info['tid'].endswith("000") else "DLC")
                
                conn.execute('INSERT OR REPLACE INTO games VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)', 
                             (file_id, f, info['name'], size, info['tid'], info['v'], 'LOCAL', mtime, tp))

def sync():
    log("🚀 Sincronização iniciada...")
    conn = init_db()
    ids_encontrados = set()
    try:
        # Google Drive Sync
        if os.path.exists(TOKEN_PATH):
            with open(TOKEN_PATH, 'rb') as t: creds = pickle.load(t)
            if creds.expired and creds.refresh_token: creds.refresh(Request())
            service = build('drive', 'v3', credentials=creds)
            folders = conn.execute('SELECT id FROM folders').fetchall()
            # ... (lógica de listar_recursivo_drive mantida)
        
        listar_local(conn, ids_encontrados)

        # Cleanup e Geração do index.tfl
        gdb = conn.execute('SELECT filename, name, size, titleId, version, id, folder_id FROM games').fetchall()
        files_list = [{"url": f"gdrive:{g[5]}#{g[1]}" if g[6] != 'LOCAL' else f"http://localhost:8890/local_files/{g[0]}", 
                       "title": g[1], "size": g[2], "id": g[3], "version": g[4]} for g in gdb]

        with open(os.path.join(DATA_DIR, 'index.tfl'), 'w') as f:
            json.dump({"files": files_list}, f, indent=2)
        conn.commit()
    finally:
        conn.close()

if __name__ == "__main__":
    # Se receber um argumento, organiza apenas aquele ficheiro antes da sync total
    if len(sys.argv) > 2 and sys.argv[1] == "--scan-only":
        organizar_e_mover(sys.argv[2])
    sync()