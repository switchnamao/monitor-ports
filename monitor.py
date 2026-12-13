#!/usr/bin/env python3
"""Monitor de ports do Switch Na Mão.

Lê ports.yml, consulta as releases no GitHub e avisa no Telegram quando:
  - sai versão nova de um port (inclusive releases contínuas, como ci-dev-build);
  - um port novo entra na lista;
  - um port ganha o selo "Testado pelo Caio".

Variáveis de ambiente:
  TELEGRAM_BOT_TOKEN  token do bot (segredo do GitHub)
  TELEGRAM_CHAT_ID    id do grupo (segredo do GitHub)
  TELEGRAM_TOPIC_ID   tópico do grupo onde postar (padrão: 40167, Central de Ports)
  GITHUB_TOKEN        token automático do GitHub Actions (aumenta o limite da API)
  DRY_RUN=1           só mostra as mensagens no log, não envia
"""

import html
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
import yaml

BASE = Path(__file__).resolve().parent
PORTS_FILE = BASE / "ports.yml"
STATE_FILE = BASE / "state.json"

API = "https://api.github.com"
ASSINATURA = "\n\n🎮 <b>Switch Na Mão</b> · monitor de ports"

# Aviso que vai em TODAS as mensagens de port. Para mudar o texto, edite aqui.
# Para desligar, deixe AVISO = ""
AVISO = (
    "⚠️ Para jogar, é necessário ter o dump/ROM do seu próprio jogo.\n"
    "⭐ Membros do canal têm acesso aos tutoriais completos e ainda ajudam o Switch Na Mão: "
    '<a href="https://www.youtube.com/@switchnamao/membership">seja membro</a>'
)
MAX_MENSAGENS_POR_RODADA = 15  # evita flood no grupo
PAUSA_ENTRE_MENSAGENS = 3.5     # segundos (limite do Telegram em grupos ~20/min)

DRY_RUN = os.environ.get("DRY_RUN") == "1"
# Tópico "Central de Ports" do grupo (link t.me/switchnamao/40167/...).
TOPICO = os.environ.get("TELEGRAM_TOPIC_ID") or "40167"
SESSION = requests.Session()
SESSION.headers["Accept"] = "application/vnd.github+json"
if os.environ.get("GITHUB_TOKEN"):
    SESSION.headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"


# ---------------------------------------------------------------- utilidades

def sim(valor) -> bool:
    """Aceita sim/nao, s/n, true/false, yes/no."""
    if isinstance(valor, bool):
        return valor
    return str(valor or "").strip().lower() in {"sim", "s", "true", "yes", "y", "1", "x"}


def texto(valor) -> str:
    return "" if valor is None else str(valor).strip()


def esc(valor) -> str:
    return html.escape(texto(valor), quote=False)


def data_br(iso: str) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%d/%m/%Y")
    except ValueError:
        return iso


def chave(port: dict) -> str:
    return (texto(port.get("repo")) or texto(port.get("nome"))).lower()


# ---------------------------------------------------------------- GitHub

def gh(caminho: str):
    r = SESSION.get(f"{API}{caminho}", timeout=30)
    if r.status_code == 404:
        return None
    if r.status_code == 403 and r.headers.get("X-RateLimit-Remaining") == "0":
        raise RuntimeError("Limite da API do GitHub atingido; tenta de novo na próxima rodada.")
    r.raise_for_status()
    return r.json()


def consultar(repo: str) -> dict | None:
    """Devolve {tag, nome, data, url, tipo} da versão mais recente do repositório."""
    rel = gh(f"/repos/{repo}/releases/latest")
    if rel is None:
        # Sem release "latest" (pode ter só pre-release): pega a mais recente da lista.
        lista = gh(f"/repos/{repo}/releases?per_page=1") or []
        rel = lista[0] if lista else None
    if rel:
        # Em releases contínuas a tag não muda, mas os arquivos são trocados.
        datas = [rel.get("published_at") or ""] + [a.get("updated_at") or "" for a in rel.get("assets", [])]
        return {
            "tag": rel.get("tag_name") or "",
            "nome": rel.get("name") or rel.get("tag_name") or "",
            "data": max(datas),
            "url": rel.get("html_url") or f"https://github.com/{repo}/releases",
            "tipo": "release",
        }
    info = gh(f"/repos/{repo}")
    if info is None:
        return None
    return {
        "tag": "",
        "nome": "",
        "data": info.get("pushed_at") or "",
        "url": info.get("html_url") or f"https://github.com/{repo}",
        "tipo": "atividade",
    }


# ---------------------------------------------------------------- mensagens

def bloco_selo(port: dict) -> str:
    if not sim(port.get("testado")):
        return ""
    partes = []
    if texto(port.get("console")):
        partes.append(esc(port["console"]))
    if texto(port.get("firmware")):
        partes.append(f"FW {esc(port['firmware'])}")
    linha = "✅ <b>Testado pelo Caio</b>" + (f" ({' · '.join(partes)})" if partes else "")
    if texto(port.get("nota")):
        linha += f"\n💬 {esc(port['nota'])}"
    return linha


def rodape(port: dict, versao: dict | None) -> str:
    linhas = []
    if texto(port.get("video")):
        linhas.append(f'🎬 <a href="{esc(port["video"])}">Vídeo no canal</a>')
    link = texto(port.get("link")) or (versao or {}).get("url") or ""
    if link:
        linhas.append(f'🔗 <a href="{esc(link)}">Página do port</a>')
    return "\n".join(linhas)


def cabecalho(titulo: str, port: dict) -> str:
    plat = f" <i>({esc(port['plataforma'])})</i>" if texto(port.get("plataforma")) else ""
    return f"{titulo} <b>{esc(port.get('nome'))}</b>{plat}"


def linha_versao(versao: dict | None) -> str:
    if not versao:
        return ""
    if versao["tipo"] == "atividade":
        return f"🛠 Última atividade no repositório: {data_br(versao['data'])}"
    nome = versao["nome"] or versao["tag"]
    return f"📦 Versão: <code>{esc(nome)}</code> · {data_br(versao['data'])}"


def montar(titulo: str, port: dict, versao: dict | None, extra: str = "") -> str:
    partes = [cabecalho(titulo, port)]
    for p in (extra, linha_versao(versao), bloco_selo(port), rodape(port, versao)):
        if p:
            partes.append(p)
    if AVISO:
        partes.append("\n" + AVISO)
    return ("\n".join(partes) + ASSINATURA, texto(port.get("capa")))


# ---------------------------------------------------------------- Telegram

def postar(token: str, metodo: str, dados: dict, arquivo: Path | None = None):
    """Chama a API do Telegram, tentando de novo se a conexão cair."""
    for _ in range(4):
        try:
            if arquivo:
                with open(arquivo, "rb") as f:
                    r = requests.post(f"https://api.telegram.org/bot{token}/{metodo}",
                                      data=dados, files={"photo": f}, timeout=60)
            else:
                r = requests.post(f"https://api.telegram.org/bot{token}/{metodo}",
                                  json=dados, timeout=30)
        except requests.RequestException as erro:
            print(f"[aviso] conexão com o Telegram falhou ({erro}); tentando de novo", file=sys.stderr)
            time.sleep(10)
            continue
        if r.status_code == 429:  # Telegram pediu para esperar
            time.sleep(r.json().get("parameters", {}).get("retry_after", 30) + 1)
            continue
        return r
    return None


def enviar(mensagens: list) -> int:
    """Envia as mensagens e devolve quantas falharam."""
    falhas = 0
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not DRY_RUN and (not token or not chat):
        sys.exit("Faltam os segredos TELEGRAM_BOT_TOKEN e/ou TELEGRAM_CHAT_ID.")

    if len(mensagens) > MAX_MENSAGENS_POR_RODADA:
        resto = len(mensagens) - (MAX_MENSAGENS_POR_RODADA - 1)
        mensagens = mensagens[: MAX_MENSAGENS_POR_RODADA - 1] + [
            (f"➕ E mais {resto} atualizações de ports nesta rodada." + ASSINATURA, "")
        ]

    for i, item in enumerate(mensagens):
        msg, capa = item if isinstance(item, tuple) else (item, "")
        if DRY_RUN:
            print("----- MENSAGEM -----" + (f" [capa: {capa}]" if capa else "") + "\n" + msg + "\n")
            continue
        if i:
            time.sleep(PAUSA_ENTRE_MENSAGENS)
        base = {"chat_id": chat, "parse_mode": "HTML"}
        if TOPICO:
            base["message_thread_id"] = int(TOPICO)

        r = None
        if capa and len(msg) <= 1024:  # legenda de foto tem limite de 1024 caracteres
            local = BASE / capa
            if capa.startswith("http"):
                r = postar(token, "sendPhoto", {**base, "photo": capa, "caption": msg})
            elif local.is_file():
                r = postar(token, "sendPhoto", {**base, "caption": msg}, arquivo=local)
            else:
                print(f"[aviso] capa não encontrada: {capa}", file=sys.stderr)
            if r is not None and not r.ok:
                print(f"[aviso] não deu para mandar a capa ({r.text}); mandando só o texto", file=sys.stderr)
                r = None
        if r is None:
            r = postar(token, "sendMessage", {**base, "text": msg, "disable_web_page_preview": True})

        if r is None or not r.ok:
            falhas += 1
            print(f"Erro ao enviar para o Telegram: {r.status_code if r else 'sem conexão'} "
                  f"{r.text if r else ''}", file=sys.stderr)
    return falhas


# ---------------------------------------------------------------- principal

def main() -> None:
    dados = yaml.safe_load(PORTS_FILE.read_text(encoding="utf-8")) or {}
    ports = [p for p in (dados.get("ports") or []) if isinstance(p, dict) and texto(p.get("nome"))]

    primeira_vez = not STATE_FILE.exists()
    estado = {} if primeira_vez else json.loads(STATE_FILE.read_text(encoding="utf-8"))
    vistos = estado.setdefault("ports", {})
    mensagens: list[str] = []

    for port in ports:
        if not sim(port.get("ativo", "sim")):
            continue
        k = chave(port)
        antes = vistos.get(k)
        repo = texto(port.get("repo"))

        versao = None
        if repo:
            try:
                versao = consultar(repo)
            except Exception as erro:  # um repo com problema não derruba os outros
                print(f"[aviso] {repo}: {erro}", file=sys.stderr)
                if antes:
                    continue
            if versao is None and repo:
                print(f"[aviso] repositório não encontrado: {repo}", file=sys.stderr)

        assinatura = f"{versao['tag']}|{versao['data']}" if versao else ""
        testado = sim(port.get("testado"))

        if antes is None:
            if not primeira_vez:
                mensagens.append(montar("🆕 Novo port no monitor:", port, versao))
        else:
            if assinatura and antes.get("assinatura") and assinatura != antes.get("assinatura"):
                titulo = "⬆️ Versão nova:" if versao["tipo"] == "release" else "🛠 Atualização no repositório:"
                mensagens.append(montar(titulo, port, versao))
            elif testado and not antes.get("testado"):
                mensagens.append(montar("🏅 Acabei de testar:", port, versao))

        vistos[k] = {
            "nome": texto(port.get("nome")),
            "assinatura": assinatura or (antes or {}).get("assinatura", ""),
            "testado": testado,
        }

    if primeira_vez:
        print(f"Primeira execução: {len(vistos)} ports registrados.")
        falhas = enviar([f"🤖 <b>Monitor de ports ligado!</b>\nAcompanhando {len(vistos)} ports. "
                         "Versões novas e ports testados por mim vão aparecer aqui." + ASSINATURA])
    falhas = 0 if not primeira_vez else falhas
    if not primeira_vez:
        if mensagens:
            falhas = enviar(mensagens)
            print(f"{len(mensagens)} mensagem(ns) processada(s), {falhas} com erro.")
        else:
            print("Nenhuma novidade.")

    STATE_FILE.write_text(json.dumps(estado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if falhas:
        sys.exit(1)  # o GitHub avisa por e-mail que a execução falhou


if __name__ == "__main__":
    main()
