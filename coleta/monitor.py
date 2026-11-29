"""
Monitor de saúde dos portais de notícias do The Agro News.
Verifica se cada portal registrou ao menos 1 matéria nova nas últimas 24h.
Dispara alertas via webhook (Telegram e/ou Discord) em caso de portal inativo.
Sprint 4 — The Agro News.
"""

import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Optional

import requests

from coleta.config import (
    PORTAIS_CONFIG,
    require_production_pipeline_authorization,
    require_production_read_url,
)
from coleta.db import DatabaseManager

logger = logging.getLogger("coleta.monitor")

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
JANELA_VERIFICACAO_HORAS = 24
WEBHOOK_TELEGRAM_URL = os.environ.get("TELEGRAM_WEBHOOK_URL", "")
WEBHOOK_DISCORD_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")
BOT_TOKEN_TELEGRAM = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT_ID_TELEGRAM = os.environ.get("TELEGRAM_CHAT_ID", "")

# Fuso horário de Brasília (UTC-3)
_TZ_BRASILIA = timezone(timedelta(hours=-3))


# ---------------------------------------------------------------------------
# Dataclass de resultado
# ---------------------------------------------------------------------------
@dataclass
class StatusPortal:
    portal_nome: str
    artigos_24h: int
    ultimo_artigo_em: Optional[str]  # ISO timestamp do último artigo coletado
    esta_ativo: bool                  # True se artigos_24h > 0
    alerta_enviado: bool = False


# ---------------------------------------------------------------------------
# Verificação de portais
# ---------------------------------------------------------------------------

def verificar_portais(db: Optional[DatabaseManager] = None) -> list[StatusPortal]:
    """
    Consulta o banco para cada portal em PORTAIS_CONFIG e verifica
    se houve ao menos 1 artigo nas últimas JANELA_VERIFICACAO_HORAS horas.

    Returns lista de StatusPortal para todos os portais monitorados.
    """
    if db is None:
        db = DatabaseManager()

    resultados: list[StatusPortal] = []

    for portal_nome in PORTAIS_CONFIG:
        count, ultimo = db.obter_artigos_por_portal_ultimas_24h(portal_nome)
        status = StatusPortal(
            portal_nome=portal_nome,
            artigos_24h=count,
            ultimo_artigo_em=ultimo,
            esta_ativo=count > 0,
        )
        resultados.append(status)
        logger.debug(
            "Portal '%s': %d artigos nas últimas %dh | último: %s",
            portal_nome,
            count,
            JANELA_VERIFICACAO_HORAS,
            ultimo or "sem histórico",
        )

    return resultados


# ---------------------------------------------------------------------------
# Formatação de alerta
# ---------------------------------------------------------------------------

def _formatar_ultimo_artigo(iso_str: Optional[str]) -> str:
    """Converte ISO timestamp para 'DD/MM/YYYY HH:MM' (Brasília) ou texto padrão."""
    if not iso_str:
        return "sem histórico registrado"
    try:
        # Aceita strings com ou sem offset UTC
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        dt_bsb = dt.astimezone(_TZ_BRASILIA)
        return dt_bsb.strftime("%d/%m/%Y %H:%M")
    except (ValueError, AttributeError):
        return iso_str


def formatar_mensagem_alerta(portais_inativos: list[StatusPortal]) -> str:
    """
    Formata mensagem de alerta com:
    - 🚨 emoji de alerta
    - Data e hora atual (Brasil/Brasília, formato DD/MM/YYYY HH:MM)
    - Nome de cada portal inativo
    - Último artigo conhecido (se houver)
    - Quantidade de horas sem atividade

    Exemplo:
    🚨 ALERTA TAN — Portais Inativos
    📅 25/11/2026 21:30 (Brasília)

    Os seguintes portais não registraram matérias nas últimas 24h:

    • Canal Rural — último artigo: 24/11/2026 15:30
    • Globo Rural — sem histórico registrado

    Total: 2 portal(is) inativo(s)
    """
    agora_bsb = datetime.now(_TZ_BRASILIA).strftime("%d/%m/%Y %H:%M")
    linhas = [
        "🚨 ALERTA TAN — Portais Inativos",
        f"📅 {agora_bsb} (Brasília)",
        "",
        f"Os seguintes portais não registraram matérias nas últimas {JANELA_VERIFICACAO_HORAS}h:",
        "",
    ]

    for portal in portais_inativos:
        ultimo = _formatar_ultimo_artigo(portal.ultimo_artigo_em)
        linhas.append(f"• {portal.portal_nome} — último artigo: {ultimo}")

    linhas.append("")
    linhas.append(f"Total: {len(portais_inativos)} portal(is) inativo(s)")
    return "\n".join(linhas)


# ---------------------------------------------------------------------------
# Envio de alertas
# ---------------------------------------------------------------------------

def enviar_alerta_telegram(mensagem: str) -> bool:
    """
    Envia mensagem via Telegram Bot API.
    URL: https://api.telegram.org/bot{BOT_TOKEN}/sendMessage
    Payload: {"chat_id": CHAT_ID, "text": mensagem, "parse_mode": "HTML"}
    Retorna True se enviado com sucesso (status 200).
    Nunca levanta exceção.
    """
    if not BOT_TOKEN_TELEGRAM or not CHAT_ID_TELEGRAM:
        logger.debug("Telegram não configurado (BOT_TOKEN ou CHAT_ID ausentes).")
        return False

    url = f"https://api.telegram.org/bot{BOT_TOKEN_TELEGRAM}/sendMessage"
    payload = {
        "chat_id": CHAT_ID_TELEGRAM,
        "text": mensagem,
        "parse_mode": "HTML",
    }
    try:
        resp = requests.post(url, json=payload, timeout=10)
        if resp.status_code == 200:
            logger.info("Alerta Telegram enviado com sucesso.")
            return True
        logger.warning(
            "Falha ao enviar alerta Telegram: status %d — %s",
            resp.status_code,
            resp.text[:200],
        )
        return False
    except Exception as exc:
        logger.error("Exceção ao enviar alerta Telegram: %s", exc)
        return False


def enviar_alerta_discord(mensagem: str) -> bool:
    """
    Envia mensagem via Discord Webhook.
    Payload: {"content": mensagem, "username": "TAN Monitor"}
    Retorna True se enviado com sucesso.
    Nunca levanta exceção.
    """
    if not WEBHOOK_DISCORD_URL:
        logger.debug("Discord não configurado (DISCORD_WEBHOOK_URL ausente).")
        return False

    payload = {
        "content": mensagem,
        "username": "TAN Monitor",
    }
    try:
        resp = requests.post(WEBHOOK_DISCORD_URL, json=payload, timeout=10)
        # Discord retorna 204 No Content em sucesso
        if resp.status_code in (200, 204):
            logger.info("Alerta Discord enviado com sucesso.")
            return True
        logger.warning(
            "Falha ao enviar alerta Discord: status %d — %s",
            resp.status_code,
            resp.text[:200],
        )
        return False
    except Exception as exc:
        logger.error("Exceção ao enviar alerta Discord: %s", exc)
        return False


def disparar_alertas(portais_inativos: list[StatusPortal]) -> dict:
    """
    Orquestra envio de alertas para os canais configurados.
    - Telegram: se BOT_TOKEN_TELEGRAM e CHAT_ID_TELEGRAM configurados
    - Discord: se WEBHOOK_DISCORD_URL configurado
    - Log de warning sempre (mesmo sem webhook configurado)

    Retorna: {"telegram": bool, "discord": bool, "mensagem": str}
    """
    mensagem = formatar_mensagem_alerta(portais_inativos)

    nomes = [p.portal_nome for p in portais_inativos]
    logger.warning(
        "🚨 %d portal(is) inativo(s) nas últimas %dh: %s",
        len(portais_inativos),
        JANELA_VERIFICACAO_HORAS,
        ", ".join(nomes),
    )

    ok_telegram = enviar_alerta_telegram(mensagem)
    ok_discord = enviar_alerta_discord(mensagem)

    return {
        "telegram": ok_telegram,
        "discord": ok_discord,
        "mensagem": mensagem,
    }


# ---------------------------------------------------------------------------
# Função principal de verificação
# ---------------------------------------------------------------------------

def executar_verificacao_completa(db: Optional[DatabaseManager] = None) -> dict:
    """
    Executa verificação completa e dispara alertas se necessário.
    Registra resultado na tabela monitor_execucoes.

    Returns:
    {
        "data_verificacao": "2026-11-25T21:30:00",
        "total_portais": 50,
        "portais_ativos": 48,
        "portais_inativos": 2,
        "alertas_enviados": {"telegram": True, "discord": False},
        "detalhes": [StatusPortal, ...]
    }
    """
    require_production_pipeline_authorization()
    if db is None:
        db = DatabaseManager()

    agora = datetime.now(timezone.utc)
    logger.info("Iniciando verificação de saúde dos portais em %s", agora.isoformat())

    statuses = verificar_portais(db=db)
    inativos = [s for s in statuses if not s.esta_ativo]
    ativos = [s for s in statuses if s.esta_ativo]

    alertas = {"telegram": False, "discord": False, "mensagem": ""}
    if inativos:
        alertas = disparar_alertas(inativos)
        for portal in inativos:
            portal.alerta_enviado = True
    else:
        logger.info("Todos os %d portais estão ativos. Nenhum alerta necessário.", len(statuses))

    # Persiste no banco
    db.registrar_verificacao_monitor(
        verificado_em=agora.isoformat(),
        total_portais=len(statuses),
        portais_inativos=len(inativos),
        nomes_inativos=[p.portal_nome for p in inativos],
        alerta_telegram=alertas["telegram"],
        alerta_discord=alertas["discord"],
    )

    resultado = {
        "data_verificacao": agora.isoformat(),
        "total_portais": len(statuses),
        "portais_ativos": len(ativos),
        "portais_inativos": len(inativos),
        "alertas_enviados": {
            "telegram": alertas["telegram"],
            "discord": alertas["discord"],
        },
        "detalhes": statuses,
    }

    logger.info(
        "Verificação concluída: %d/%d portais ativos | alertas → Telegram=%s Discord=%s",
        len(ativos),
        len(statuses),
        alertas["telegram"],
        alertas["discord"],
    )
    return resultado


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    """Entry point CLI: python -m coleta.monitor"""
    import argparse
    import sys
    from pathlib import Path

    # Garante que o diretório raiz esteja no sys.path
    _raiz = Path(__file__).resolve().parents[1]
    if str(_raiz) not in sys.path:
        sys.path.insert(0, str(_raiz))

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    parser = argparse.ArgumentParser(
        description="Monitor de saúde dos portais — The Agro News"
    )
    parser.add_argument(
        "--verificar",
        action="store_true",
        help="Executa verificação agora e dispara alertas se necessário.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Exibe o status atual de todos os portais sem disparar alertas.",
    )
    parser.add_argument("--confirm-write", action="store_true")
    parser.add_argument("--confirm-production-write", action="store_true")
    parser.add_argument("--confirm-production-read", action="store_true")
    args = parser.parse_args()

    if not args.verificar and not args.status:
        parser.print_help()
        sys.exit(0)
    if args.verificar and args.status:
        parser.error("--verificar e --status não podem ser usados juntos.")

    environment = os.environ.get("TAN_ENV", "").strip().lower()
    if args.status and environment == "production":
        if not args.confirm_production_read:
            parser.error("production exige --confirm-production-read.")
        try:
            require_production_read_url()
        except (RuntimeError, ValueError) as exc:
            parser.error(str(exc))
    elif args.verificar:
        if not args.confirm_write:
            parser.error("--verificar exige --confirm-write.")
        if environment == "production":
            if not args.confirm_production_write:
                parser.error("production exige --confirm-production-write.")
            try:
                require_production_pipeline_authorization()
            except RuntimeError as exc:
                parser.error(str(exc))

    db = DatabaseManager()

    if args.status:
        statuses = verificar_portais(db=db)
        total = len(statuses)
        ativos = sum(1 for s in statuses if s.esta_ativo)
        inativos = total - ativos

        print(f"\n=== STATUS DOS PORTAIS TAN ({datetime.now(_TZ_BRASILIA).strftime('%d/%m/%Y %H:%M')} Brasília) ===")
        print(f"Total: {total} | Ativos: {ativos} | Inativos: {inativos}\n")

        print("PORTAIS ATIVOS:")
        for s in sorted(statuses, key=lambda x: x.portal_nome):
            if s.esta_ativo:
                print(f"  ✅ {s.portal_nome} — {s.artigos_24h} artigo(s) nas últimas 24h")

        if inativos:
            print("\nPORTAIS INATIVOS:")
            for s in sorted(statuses, key=lambda x: x.portal_nome):
                if not s.esta_ativo:
                    ultimo = _formatar_ultimo_artigo(s.ultimo_artigo_em)
                    print(f"  🔴 {s.portal_nome} — último artigo: {ultimo}")
        return

    if args.verificar:
        resultado = executar_verificacao_completa(db=db)
        print(f"\n=== VERIFICAÇÃO CONCLUÍDA ===")
        print(f"Data/Hora:        {resultado['data_verificacao']}")
        print(f"Total portais:    {resultado['total_portais']}")
        print(f"Portais ativos:   {resultado['portais_ativos']}")
        print(f"Portais inativos: {resultado['portais_inativos']}")
        print(f"Alertas → Telegram: {resultado['alertas_enviados']['telegram']} | Discord: {resultado['alertas_enviados']['discord']}")

        if resultado["portais_inativos"] > 0:
            print("\nPortais inativos:")
            for s in resultado["detalhes"]:
                if not s.esta_ativo:
                    ultimo = _formatar_ultimo_artigo(s.ultimo_artigo_em)
                    print(f"  🔴 {s.portal_nome} — último artigo: {ultimo}")


if __name__ == "__main__":
    main()
