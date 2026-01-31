#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gerador de Index - ORDEM CORRETA DA REGEX
"""

import json
import os
import re
import sys
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
import pickle
from datetime import datetime

SCOPES = ['https://www.googleapis.com/auth/drive.readonly']
PASTA_IDS_STR = os.getenv('GDRIVE_FOLDER_IDS', '1sMSro1b2KSKgUwmrzmHlOtqblKxeUEVG')
PASTA_IDS = [pid.strip() for pid in PASTA_IDS_STR.split(',') if pid.strip()]

DATA_DIR = '/app/data'
CRED_DIR = '/app/credentials'

def log(mensagem):
    """Log com timestamp"""
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print(f"[{timestamp}] {mensagem}", flush=True)

def extrair_info_arquivo(nome_arquivo):
    """Extrai informações - ORDEM CORRIGIDA"""
    try:
        # IMPORTANTE: Extrair ID e versão do nome ORIGINAL primeiro!
        # Não processar o nome antes!

        # 1. Extrai TitleId (16 dígitos hex entre colchetes)
        title_id = None
        match_id = re.search(r'|$([0-9A-Fa-f]{16})$|', nome_arquivo)
        if match_id:
            title_id = match_id.group(1).upper()

        # 2. Extrai Versão [v123456]
        versao = 0
        match_ver = re.search(r'|$v(\d+)$|', nome_arquivo, re.IGNORECASE)
        if match_ver:
            versao = int(match_ver.group(1))

        # 3. AGORA sim extrai o nome limpo (remove extensão primeiro)
        nome_sem_ext = os.path.splitext(nome_arquivo)[0]

        # Remove tudo após o primeiro [
        if '[' in nome_sem_ext:
            nome_jogo = nome_sem_ext.split('[')[0].strip()
        else:
            nome_jogo = nome_sem_ext.strip()

        # Se não conseguiu nome, usa o arquivo todo
        if not nome_jogo:
            nome_jogo = nome_arquivo

        return {
            'nome': nome_jogo,
            'titleId': title_id,
            'version': versao
        }

    except Exception as e:
        log(f"⚠️  Erro ao processar {nome_arquivo}: {e}")
        return {
            'nome': nome_arquivo,
            'titleId': None,
            'version': 0
        }

def autenticar_google_drive():
    """Usa token existente"""
    token_path = os.path.join(CRED_DIR, 'token.pickle')

    if not os.path.exists(token_path):
        raise FileNotFoundError("token.pickle não encontrado!")

    with open(token_path, 'rb') as token:
        creds = pickle.load(token)

    if creds.expired and creds.refresh_token:
        log("🔄 Renovando token...")
        creds.refresh(Request())
        with open(token_path, 'wb') as token:
            pickle.dump(creds, token)

    return build('drive', 'v3', credentials=creds)

def listar_pastas(service, pasta_id):
    """Lista subpastas"""
    query = f"'{pasta_id}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false"
    results = service.files().list(
        q=query, 
        pageSize=1000, 
        fields="files(id, name)",
        orderBy="name"
    ).execute()
    return results.get('files', [])

def listar_arquivos_pasta(service, pasta_id):
    """Lista arquivos de jogo"""
    arquivos = []
    page_token = None

    while True:
        query = f"'{pasta_id}' in parents and trashed=false"
        results = service.files().list(
            q=query,
            pageSize=1000,
            fields="nextPageToken, files(id, name, size)",
            pageToken=page_token
        ).execute()

        items = results.get('files', [])

        for item in items:
            nome = item['name']

            # Só processa arquivos de jogo
            if any(nome.lower().endswith(ext) for ext in ['.nsp', '.nsz', '.xci', '.xcz']):
                info = extrair_info_arquivo(nome)

                arquivos.append({
                    'id': item['id'],
                    'filename': nome,
                    'name': info['nome'],
                    'size': int(item.get('size', 0)),
                    'titleId': info['titleId'],
                    'version': info['version']
                })

        page_token = results.get('nextPageToken')
        if not page_token:
            break

    return arquivos

def escanear_recursivamente(service, pasta_id, nivel=0):
    """Escaneia pasta e subpastas"""
    indent = "  " * nivel
    arquivos = []

    # Arquivos da pasta atual
    arquivos_pasta = listar_arquivos_pasta(service, pasta_id)

    if arquivos_pasta:
        log(f"{indent}📁 {len(arquivos_pasta)} arquivo(s) encontrado(s)")

        # Mostra cada arquivo
        for arq in arquivos_pasta:
            if arq['titleId']:
                log(f"{indent}  ✅ {arq['name']} | ID: {arq['titleId']} | v{arq['version']}")
            else:
                log(f"{indent}  ⚠️  {arq['name']} | Sem titleId")

        arquivos.extend(arquivos_pasta)

    # Subpastas
    subpastas = listar_pastas(service, pasta_id)

    for subpasta in subpastas:
        log(f"{indent}📂 Entrando em: {subpasta['name']}")
        arquivos_sub = escanear_recursivamente(service, subpasta['id'], nivel + 1)
        arquivos.extend(arquivos_sub)

    return arquivos

def escanear_todas_pastas(service, pasta_ids):
    """Escaneia múltiplas pastas raiz"""
    todos_arquivos = []

    log(f"📂 Escaneando {len(pasta_ids)} pasta(s) raiz...")

    for i, pasta_id in enumerate(pasta_ids, 1):
        log(f"\n{'='*70}")
        log(f"📁 Pasta {i}/{len(pasta_ids)}: {pasta_id}")
        log(f"{'='*70}")

        try:
            arquivos = escanear_recursivamente(service, pasta_id)
            todos_arquivos.extend(arquivos)

            com_id = sum(1 for a in arquivos if a['titleId'])
            sem_id = len(arquivos) - com_id

            log(f"\n✅ Pasta {i} concluída:")
            log(f"   • Total: {len(arquivos)} arquivo(s)")
            log(f"   • Com titleId: {com_id}")
            log(f"   • Sem titleId: {sem_id}")

        except Exception as e:
            log(f"❌ Erro ao escanear pasta {pasta_id}: {e}")
            import traceback
            traceback.print_exc()

    return todos_arquivos

def gerar_index(arquivos):
    """Gera index.tfl"""
    files_list = []

    for arq in arquivos:
        file_entry = {
            "url": f"gdrive:{arq['id']}#{arq['filename']}",
            "title": arq['name'],  # Nome limpo
            "size": arq['size']
        }

        # Adiciona ID e versão se existir
        if arq['titleId']:
            file_entry["id"] = arq['titleId']
            file_entry["version"] = arq['version']

        files_list.append(file_entry)

    # Index para Tinfoil
    index = {
        "files": files_list,
        "success": f"✓ {len(arquivos)} jogos disponíveis"
    }

    # Salva index.tfl
    index_path = os.path.join(DATA_DIR, 'index.tfl')
    with open(index_path, 'w', encoding='utf-8') as f:
        json.dump(index, f, indent=2, ensure_ascii=False)

    # Estatísticas detalhadas
    stats = {
        "total": len(arquivos),
        "com_titleid": sum(1 for a in arquivos if a['titleId']),
        "sem_titleid": sum(1 for a in arquivos if not a['titleId']),
        "pastas_escaneadas": len(PASTA_IDS),
        "ultima_atualizacao": datetime.now().isoformat(),
        "jogos": [
            {
                "nome": arq['name'],
                "arquivo": arq['filename'],
                "titleId": arq['titleId'] if arq['titleId'] else "N/A",
                "version": arq['version'],
                "tamanho_gb": round(arq['size'] / (1024**3), 2)
            }
            for arq in sorted(arquivos, key=lambda x: x['name'])
        ]
    }

    stats_path = os.path.join(DATA_DIR, 'stats.json')
    with open(stats_path, 'w', encoding='utf-8') as f:
        json.dump(stats, f, indent=2, ensure_ascii=False)

    return index, stats

def main():
    log("=" * 70)
    log("🎮 GERADOR DE INDEX TINFOIL - MÚLTIPLAS PASTAS")
    log("=" * 70)

    try:
        log(f"\n📋 Configuração:")
        log(f"   • {len(PASTA_IDS)} pasta(s) configurada(s)")
        for i, pid in enumerate(PASTA_IDS, 1):
            log(f"     {i}. {pid}")

        log("\n🔐 Autenticando no Google Drive...")
        service = autenticar_google_drive()
        log("✅ Autenticado com sucesso!")

        log("\n🔍 Iniciando escaneamento recursivo...")
        arquivos = escanear_todas_pastas(service, PASTA_IDS)

        if not arquivos:
            log("\n⚠️  Nenhum arquivo de jogo encontrado!")
            return False

        log(f"\n✅ Escaneamento concluído: {len(arquivos)} arquivo(s) no total!")

        log("\n📝 Gerando index.tfl...")
        index, stats = gerar_index(arquivos)

        log("\n" + "=" * 70)
        log("✅ INDEX GERADO COM SUCESSO!")
        log("=" * 70)
        log(f"📊 Estatísticas:")
        log(f"   • Total de arquivos: {stats['total']}")
        log(f"   • Com titleId: {stats['com_titleid']}")
        log(f"   • Sem titleId: {stats['sem_titleid']}")
        log(f"   • Pastas escaneadas: {stats['pastas_escaneadas']}")
        log(f"   • Última atualização: {stats['ultima_atualizacao']}")
        log("=" * 70)

        return True

    except Exception as e:
        log(f"\n❌ ERRO: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    sucesso = main()
    sys.exit(0 if sucesso else 1)
