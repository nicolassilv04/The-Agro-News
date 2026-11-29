"""
Serviço de envio transacional de e-mails para The Agro News.
Suporta integração com Resend API e SendGrid API, além de modo simulação (Dry-Run).
Sprint 4 — Dupla C (Cards 8.14, 8.16 / US-14, US-16).
"""

from __future__ import annotations

import os
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional

import requests
from dotenv import load_dotenv

from analise.email_template import renderizar_newsletter_completa_html

logger = logging.getLogger("analise.email_service")

# Diretório para exportação de prévias locais
BASE_DIR = Path(__file__).resolve().parents[1]
LOGS_DIR = BASE_DIR / "logs"


class EmailService:
    """
    Cliente de envio de e-mails para newsletter com suporte a:
      - Resend (https://api.resend.com/emails)
      - SendGrid (https://api.sendgrid.com/v3/mail/send)
      - Simulação local transparente (Dry-run com persistência de preview HTML)
    """

    def __init__(
        self,
        provider: Optional[str] = None,
        from_email: Optional[str] = None,
        resend_api_key: Optional[str] = None,
        sendgrid_api_key: Optional[str] = None,
    ):
        environment = os.getenv("TAN_ENV", "").strip().lower()
        if environment != "test":
            load_dotenv(BASE_DIR / ".env", override=False)
            environment = os.getenv("TAN_ENV", "").strip().lower()
        if environment not in {"development", "test", "production"}:
            raise RuntimeError("Defina TAN_ENV explicitamente para o serviço de e-mail.")
        self.environment = environment

        requested_provider = (provider or os.getenv("EMAIL_PROVIDER", "")).lower().strip()
        if environment == "test":
            if provider and requested_provider not in {"simulado", "simulated"}:
                raise RuntimeError("Testes só podem usar o provedor de e-mail simulado.")
            self.provider = "simulado"
            self.resend_api_key = None
            self.sendgrid_api_key = None
            self.from_email = from_email or "The Agro News <newsletter@theagronews.com.br>"
            return

        self.resend_api_key = resend_api_key or os.getenv("RESEND_API_KEY")
        self.sendgrid_api_key = sendgrid_api_key or os.getenv("SENDGRID_API_KEY")
        if requested_provider in {"simulado", "simulated"}:
            self.provider = "simulado"
        elif requested_provider:
            self.provider = requested_provider
        elif environment == "production":
            raise RuntimeError(
                "Production exige EMAIL_PROVIDER configurado explicitamente."
            )
        elif self.resend_api_key:
            self.provider = "resend"
        elif self.sendgrid_api_key:
            self.provider = "sendgrid"
        else:
            self.provider = "simulado"

        if self.provider not in {"simulado", "resend", "sendgrid"}:
            raise ValueError("EMAIL_PROVIDER deve ser simulado, resend ou sendgrid.")
        if self.provider == "resend" and not self.resend_api_key:
            raise RuntimeError("RESEND_API_KEY é obrigatória para o provedor Resend.")
        if self.provider == "sendgrid" and not self.sendgrid_api_key:
            raise RuntimeError("SENDGRID_API_KEY é obrigatória para o provedor SendGrid.")

        self.from_email = from_email or os.getenv(
            "NEWSLETTER_FROM_EMAIL", "The Agro News <newsletter@theagronews.com.br>"
        )

    def enviar_email(
        self,
        assunto: str,
        html_content: str,
        destinatarios: List[str],
        texto_plano: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Dispara o e-mail via API do provedor configurado ou modo simulado.

        Args:
            assunto: Linha de assunto do e-mail
            html_content: Conteúdo HTML renderizado
            destinatarios: Lista de e-mails dos destinatários
            texto_plano: Versão texto alternativa (opcional)

        Returns:
            Dict com status, provedor, id_mensagem e detalhes.
        """
        if not destinatarios:
            raise ValueError("A lista de destinatários não pode ser vazia.")

        logger.info(
            "Iniciando disparo via [%s] para %d destinatário(s): %s",
            self.provider.upper(),
            len(destinatarios),
            ", ".join(destinatarios),
        )

        if self.provider == "simulado":
            return self._enviar_simulado(assunto, html_content, destinatarios, texto_plano)
        if self.environment == "test":
            raise RuntimeError("O ambiente de teste não pode enviar e-mails externos.")
        if self.environment == "production":
            if os.getenv("TAN_ALLOW_PRODUCTION_EMAILS") != "CONFIRM_PRODUCTION_EMAILS":
                raise RuntimeError(
                    "Envio em production exige TAN_ALLOW_PRODUCTION_EMAILS."
                )
        elif os.getenv("TAN_ALLOW_EMAIL_TEST") != "CONFIRM_EMAIL_TEST":
            raise RuntimeError(
                "Envio fora de production exige TAN_ALLOW_EMAIL_TEST."
            )

        if self.provider == "resend":
            return self._enviar_via_resend(assunto, html_content, destinatarios, texto_plano)
        if self.provider == "sendgrid":
            return self._enviar_via_sendgrid(assunto, html_content, destinatarios, texto_plano)
        raise RuntimeError("Provedor de e-mail sem configuração válida.")

    def _enviar_via_resend(
        self,
        assunto: str,
        html_content: str,
        destinatarios: List[str],
        texto_plano: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Disparo via API oficial da Resend."""
        url = "https://api.resend.com/emails"
        headers = {
            "Authorization": f"Bearer {self.resend_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "from": self.from_email,
            "to": destinatarios,
            "subject": assunto,
            "html": html_content,
        }
        if texto_plano:
            payload["text"] = texto_plano

        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=15)
            if resp.status_code in (200, 201):
                data = resp.json()
                logger.info("E-mail disparado com sucesso via Resend! ID: %s", data.get("id"))
                return {
                    "sucesso": True,
                    "provedor": "resend",
                    "id": data.get("id"),
                    "status_code": resp.status_code,
                    "destinatarios": destinatarios,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            else:
                logger.error("Falha no disparo Resend (%d): %s", resp.status_code, resp.text)
                return {
                    "sucesso": False,
                    "provedor": "resend",
                    "erro": resp.text,
                    "status_code": resp.status_code,
                    "destinatarios": destinatarios,
                }
        except Exception as exc:
            logger.exception("Exceção ao enviar e-mail via Resend: %s", exc)
            return {
                "sucesso": False,
                "provedor": "resend",
                "erro": str(exc),
                "destinatarios": destinatarios,
            }

    def _enviar_via_sendgrid(
        self,
        assunto: str,
        html_content: str,
        destinatarios: List[str],
        texto_plano: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Disparo via API v3 oficial do SendGrid."""
        url = "https://api.sendgrid.com/v3/mail/send"
        headers = {
            "Authorization": f"Bearer {self.sendgrid_api_key}",
            "Content-Type": "application/json",
        }
        personalizations = [{"to": [{"email": d}] for d in destinatarios}]
        content = [{"type": "text/html", "value": html_content}]
        if texto_plano:
            content.insert(0, {"type": "text/plain", "value": texto_plano})

        payload = {
            "personalizations": personalizations,
            "from": {"email": self.from_email.split("<")[-1].replace(">", "").strip() if "<" in self.from_email else self.from_email},
            "subject": assunto,
            "content": content,
        }

        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=15)
            if resp.status_code in (200, 202):
                msg_id = resp.headers.get("X-Message-Id", "sendgrid-ok")
                logger.info("E-mail aceito para envio via SendGrid! X-Message-Id: %s", msg_id)
                return {
                    "sucesso": True,
                    "provedor": "sendgrid",
                    "id": msg_id,
                    "status_code": resp.status_code,
                    "destinatarios": destinatarios,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            else:
                logger.error("Falha no disparo SendGrid (%d): %s", resp.status_code, resp.text)
                return {
                    "sucesso": False,
                    "provedor": "sendgrid",
                    "erro": resp.text,
                    "status_code": resp.status_code,
                    "destinatarios": destinatarios,
                }
        except Exception as exc:
            logger.exception("Exceção ao enviar e-mail via SendGrid: %s", exc)
            return {
                "sucesso": False,
                "provedor": "sendgrid",
                "erro": str(exc),
                "destinatarios": destinatarios,
            }

    def _enviar_simulado(
        self,
        assunto: str,
        html_content: str,
        destinatarios: List[str],
        texto_plano: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Modo de simulação (Dry-run) resiliente para desenvolvimento e testes.
        Salva a edição renderizada em `logs/newsletter_preview.html`.
        """
        preview_file = LOGS_DIR / "newsletter_preview.html"
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        preview_file.write_text(html_content, encoding="utf-8")

        mock_id = f"sim-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        logger.info(
            "[SIMULAÇÃO] Disparo registrado com sucesso! Arquivo HTML de auditoria salvo em: %s",
            preview_file,
        )

        return {
            "sucesso": True,
            "provedor": "simulado (dry-run)",
            "id": mock_id,
            "preview_path": str(preview_file),
            "destinatarios": destinatarios,
            "assunto": assunto,
            "tamanho_html_bytes": len(html_content.encode("utf-8")),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def disparar_edicao(
        self,
        edicao_data: Dict[str, Any],
        destinatarios: List[str],
        assunto: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Renderiza o HTML da edição completa e efetua o disparo para os destinatários informados.
        """
        html_renderizado = renderizar_newsletter_completa_html(edicao_data)
        data_str = edicao_data.get("data_edicao", datetime.now().strftime("%d/%m/%Y"))
        assunto_final = assunto or f"The Agro News — Edição de {data_str} ☕"

        return self.enviar_email(
            assunto=assunto_final,
            html_content=html_renderizado,
            destinatarios=destinatarios,
        )


def enviar_edicao_teste(
    edicao_data: Dict[str, Any],
    membros_equipe: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Função utilitária para o disparo de teste exigido na Tarefa 2 (Sprint 4).
    Envia a edição para todos os membros da equipe (Duplas A, B e C).
    """
    destinatarios_padrao = [
        "dupla.a.coleta@theagronews.com.br",
        "dupla.b.nlp@theagronews.com.br",
        "dupla.c.persona@theagronews.com.br",
        "curador.chefe@theagronews.com.br",
    ]
    destinatarios = membros_equipe or destinatarios_padrao

    service = EmailService()
    resultado = service.disparar_edicao(
        edicao_data=edicao_data,
        destinatarios=destinatarios,
        assunto=f"[TESTE SQUAD 3] The Agro News — Edição Especial de Validação",
    )
    return resultado
