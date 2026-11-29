"""
Módulo de geração de previsões Polymarket para o The Agro News.
Adiciona ao pipeline de análise LLM:
  - Pergunta objetiva SIM/NÃO sobre a notícia (curto prazo, até 7 dias)
  - Probabilidade SIM + NÃO = 100 (garantido)
  - Gatilho de resolução objetivo com prazo definido
Sprint 4 — The Agro News.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from datetime import date, timedelta
from typing import TYPE_CHECKING, Optional

try:
    from dotenv import load_dotenv
    if os.environ.get("TAN_ENV", "").strip().lower() != "test":
        load_dotenv()
except ImportError:
    pass

from pydantic import BaseModel, field_validator, model_validator

if TYPE_CHECKING:
    from google.genai import Client

logger = logging.getLogger("analise.polymarket")

# ---------------------------------------------------------------------------
# Configuração Gemini (lazy singleton do módulo)
# ---------------------------------------------------------------------------
_GEMINI_CONFIGURADO = False
_MODELO_IA: Optional["Client"] = None


def _obter_modelo_ia() -> "Client":
    """Inicializa e retorna o cliente Gemini (lazy singleton)."""
    global _GEMINI_CONFIGURADO, _MODELO_IA
    if not _GEMINI_CONFIGURADO:
        from google import genai

        chave = os.environ.get("GEMINI_API_KEY", "")
        if not chave:
            raise EnvironmentError(
                "GEMINI_API_KEY não definida. Configure o arquivo .env."
            )
        _MODELO_IA = genai.Client(api_key=chave)
        nome_modelo = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        _GEMINI_CONFIGURADO = True
        logger.info("Modelo Gemini (polymarket) inicializado: %s", nome_modelo)
    if _MODELO_IA is None:
        raise RuntimeError("Cliente Gemini não foi inicializado.")
    return _MODELO_IA


# ---------------------------------------------------------------------------
# Schema Pydantic
# ---------------------------------------------------------------------------

class PolymarketPrevisao(BaseModel):
    """Previsão de mercado no estilo Polymarket para uma notícia agro."""

    pergunta: str       # Pergunta SIM/NÃO verificável
    prob_sim: int       # 1-99 (nunca 0 ou 100)
    prob_nao: int       # = 100 - prob_sim (calculado automaticamente)
    gatilho: str        # Ex: "Até o fechamento da bolsa na sexta-feira 29/11"
    prazo_dias: int     # 1-7 dias

    @model_validator(mode="after")
    def garantir_soma_100(self) -> "PolymarketPrevisao":
        self.prob_nao = 100 - self.prob_sim
        return self

    @field_validator("prob_sim")
    @classmethod
    def validar_probabilidade(cls, v: int) -> int:
        if not (1 <= v <= 99):
            raise ValueError("prob_sim deve ser entre 1 e 99")
        return v

    @field_validator("pergunta")
    @classmethod
    def validar_pergunta(cls, v: str) -> str:
        # Deve terminar com '?' e não pode ser aberta/subjetiva
        if not v.strip().endswith("?"):
            v = v.strip() + "?"
        return v

    @field_validator("prazo_dias")
    @classmethod
    def validar_prazo(cls, v: int) -> int:
        if not (1 <= v <= 7):
            raise ValueError("prazo_dias deve ser entre 1 e 7")
        return v


class NoticiaAnaliseSchema(BaseModel):
    """Schema Pydantic geral da notícia com análise de sentimento, tema e Polymarket."""

    id: Optional[int] = None
    portal_nome: str
    titulo: str
    lead: Optional[str] = None
    sentimento: Optional[str] = None
    intensidade_sentimento: Optional[int] = None
    justificativa_sentimento: Optional[str] = None
    macro_tema: Optional[str] = None
    polymarket: Optional[PolymarketPrevisao] = None


# ---------------------------------------------------------------------------
# Utilitários de datas
# ---------------------------------------------------------------------------

def _calcular_datas_relevantes() -> dict[str, str]:
    """Retorna dict com datas úteis formatadas em pt-BR para injeção no prompt."""
    hoje = date.today()

    # Próxima quinta-feira (weekday=3)
    dias_ate_quinta = (3 - hoje.weekday()) % 7 or 7
    proxima_quinta = hoje + timedelta(days=dias_ate_quinta)

    # Próxima sexta-feira (weekday=4)
    dias_ate_sexta = (4 - hoje.weekday()) % 7 or 7
    proxima_sexta = hoje + timedelta(days=dias_ate_sexta)

    fmt = "%d/%m/%Y"
    return {
        "data_hoje": hoje.strftime(fmt),
        "proxima_quinta": proxima_quinta.strftime(fmt),
        "proxima_sexta": proxima_sexta.strftime(fmt),
        "amanha": (hoje + timedelta(days=1)).strftime(fmt),
        "em_3_dias": (hoje + timedelta(days=3)).strftime(fmt),
        "em_7_dias": (hoje + timedelta(days=7)).strftime(fmt),
    }


# ---------------------------------------------------------------------------
# Prompt de geração
# ---------------------------------------------------------------------------

PROMPT_TEMPLATE = """\
Você é um analista de previsões de mercado agrícola. Com base na notícia abaixo, formule UMA pergunta objetiva de previsão de curto prazo (máximo 7 dias).

REGRAS OBRIGATÓRIAS:
1. A pergunta DEVE ser verificável com SIM ou NÃO (nunca subjetiva ou aberta)
2. DEVE ter um gatilho de resolução com DATA ESPECÍFICA ou EVENTO CLARO (ex: "fechamento do mercado na sexta-feira", "divulgação do relatório USDA de quinta")
3. O prazo DEVE ser entre 1 e 7 dias a partir de hoje ({data_hoje})
4. prob_sim + prob_nao DEVE ser exatamente 100
5. prob_sim DEVE estar entre 1 e 99 (nunca 0 ou 100)

EXEMPLOS CORRETOS:
- "A soja em Paranaguá fechará acima de R$ 145/saca até sexta-feira {proxima_sexta}?" → prob_sim: 65, gatilho: "Fechamento do mercado físico em Paranaguá na sexta-feira {proxima_sexta}"
- "O USDA revisará para cima a estimativa de safra de milho do Brasil no relatório de {proxima_quinta}?" → prob_sim: 40, gatilho: "Publicação do relatório mensal do USDA em {proxima_quinta}"

NOTÍCIA:
Título: {titulo}
Lead: {lead}
Texto: {texto_truncado}

Responda APENAS com JSON válido neste formato:
{{"pergunta": "...", "prob_sim": 65, "prob_nao": 35, "gatilho": "...", "prazo_dias": 3}}"""


# ---------------------------------------------------------------------------
# Parser JSON robusto (mesmo padrão do sentimento.py)
# ---------------------------------------------------------------------------

def _parsear_resposta_json(texto: str) -> Optional[dict]:
    """
    Tenta extrair o JSON da resposta da LLM com múltiplas estratégias:
    1. Parse direto do texto limpo
    2. Extração via regex de bloco {...}
    3. Extração de campos individuais por regex (fallback parcial)
    """
    texto_limpo = texto.strip()
    for marcador in ["```json", "```JSON", "```"]:
        texto_limpo = texto_limpo.replace(marcador, "").strip()

    # 1. Tentativa direta
    try:
        return json.loads(texto_limpo)
    except json.JSONDecodeError:
        pass

    # 2. Extração de primeiro bloco {...}
    match_bloco = re.search(r"\{[^{}]+\}", texto_limpo, re.DOTALL)
    if match_bloco:
        try:
            return json.loads(match_bloco.group())
        except json.JSONDecodeError:
            pass

    # 3. Fallback: extração campo a campo via regex
    pergunta_match = re.search(r'"pergunta"\s*:\s*"([^"]{5,})"', texto)
    prob_sim_match = re.search(r'"prob_sim"\s*:\s*(\d{1,3})', texto)
    gatilho_match = re.search(r'"gatilho"\s*:\s*"([^"]{5,})"', texto)
    prazo_match = re.search(r'"prazo_dias"\s*:\s*([1-7])', texto)

    if pergunta_match and prob_sim_match:
        prob_sim = int(prob_sim_match.group(1))
        prob_sim = max(1, min(99, prob_sim))
        return {
            "pergunta": pergunta_match.group(1),
            "prob_sim": prob_sim,
            "prob_nao": 100 - prob_sim,
            "gatilho": gatilho_match.group(1) if gatilho_match else "Resolução em até 7 dias.",
            "prazo_dias": int(prazo_match.group(1)) if prazo_match else 5,
        }

    return None


# ---------------------------------------------------------------------------
# Função principal
# ---------------------------------------------------------------------------

def gerar_previsao_polymarket(
    titulo: str,
    lead: str | None,
    corpo_texto: str,
    modelo_ia=None,  # opcional: reutiliza cliente do sentimento
) -> Optional[PolymarketPrevisao]:
    """
    Gera previsão Polymarket para uma notícia agro.
    Retorna None em caso de falha (nunca lança exceção).
    """
    try:
        modelo = modelo_ia or _obter_modelo_ia()
        datas = _calcular_datas_relevantes()

        texto_truncado = corpo_texto[:1500] if len(corpo_texto) > 1500 else corpo_texto
        lead_safe = (lead or "").strip() or titulo

        prompt = PROMPT_TEMPLATE.format(
            titulo=titulo.strip(),
            lead=lead_safe.strip(),
            texto_truncado=texto_truncado.strip(),
            **datas,
        )

        # Tentativa 1
        for tentativa in range(1, 3):  # máx 2 tentativas
            try:
                resposta = modelo.models.generate_content(
                    model=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"),
                    contents=prompt,
                )
                texto_resposta = resposta.text
                if texto_resposta is None:
                    raise ValueError("Gemini retornou uma resposta sem texto.")

                dados = _parsear_resposta_json(texto_resposta)

                if dados is None:
                    logger.warning(
                        "Tentativa %d: não foi possível parsear JSON Polymarket: %s",
                        tentativa, texto_resposta[:200],
                    )
                    if tentativa < 2:
                        time.sleep(1.0)
                        continue
                    return None

                # Garantir prob_nao correto antes de validar
                prob_sim = int(dados.get("prob_sim", 50))
                prob_sim = max(1, min(99, prob_sim))
                dados["prob_sim"] = prob_sim
                dados["prob_nao"] = 100 - prob_sim

                # Validar pergunta
                pergunta = str(dados.get("pergunta", "")).strip()
                if not pergunta.endswith("?"):
                    logger.warning(
                        "Pergunta Polymarket não termina com '?', corrigindo: %s", pergunta[:80]
                    )
                    pergunta = pergunta + "?"
                    dados["pergunta"] = pergunta

                # Validar prazo
                prazo = int(dados.get("prazo_dias", 5))
                dados["prazo_dias"] = max(1, min(7, prazo))

                try:
                    previsao = PolymarketPrevisao(**dados)
                    logger.debug(
                        "Polymarket gerado: '%s' → SIM=%d%% | NÃO=%d%% | Prazo=%dd",
                        previsao.pergunta[:60],
                        previsao.prob_sim,
                        previsao.prob_nao,
                        previsao.prazo_dias,
                    )
                    return previsao
                except Exception as exc_pydantic:
                    logger.warning(
                        "Tentativa %d: validação Pydantic falhou: %s | dados=%s",
                        tentativa, exc_pydantic, dados,
                    )
                    if tentativa < 2:
                        time.sleep(1.0)
                        continue
                    return None

            except Exception as exc_api:
                logger.error(
                    "Tentativa %d/2: erro ao chamar Gemini para Polymarket: %s",
                    tentativa, exc_api,
                )
                if tentativa < 2:
                    time.sleep(2.0)

    except Exception as exc_fatal:
        logger.error("Erro fatal em gerar_previsao_polymarket: %s", exc_fatal)

    return None


# ---------------------------------------------------------------------------
# Função de lote
# ---------------------------------------------------------------------------

def gerar_previsoes_lote(
    artigos: list[dict],  # dicts com id, titulo, lead, corpo_texto
    modelo_ia=None,
) -> dict[int, PolymarketPrevisao]:
    """
    Processa lista de artigos. Retorna dict {artigo_id: previsao}.

    Args:
        artigos: Lista de dicts com chaves 'id', 'titulo', 'lead', 'corpo_texto'.
        modelo_ia: Cliente Gemini opcional para reutilização.

    Returns:
        Dict {artigo_id (int): PolymarketPrevisao}
    """
    resultados: dict[int, PolymarketPrevisao] = {}
    total = len(artigos)

    if total == 0:
        logger.info("Nenhum artigo para gerar previsões Polymarket.")
        return resultados

    logger.info("Iniciando geração Polymarket para %d artigos...", total)

    for i, artigo in enumerate(artigos, 1):
        artigo_id = artigo["id"]
        titulo = artigo.get("titulo", "")
        lead = artigo.get("lead")
        corpo_texto = artigo.get("corpo_texto") or ""

        logger.info(
            "[Polymarket %d/%d] Gerando previsão para artigo id=%d: %s...",
            i, total, artigo_id, titulo[:60],
        )

        previsao = gerar_previsao_polymarket(
            titulo=titulo,
            lead=lead,
            corpo_texto=corpo_texto,
            modelo_ia=modelo_ia,
        )

        if previsao is not None:
            resultados[artigo_id] = previsao
            logger.info(
                "[Polymarket %d/%d] id=%d → '%s' | SIM=%d%% NÃO=%d%% | Prazo=%dd",
                i, total, artigo_id,
                previsao.pergunta[:60],
                previsao.prob_sim,
                previsao.prob_nao,
                previsao.prazo_dias,
            )
        else:
            logger.warning(
                "[Polymarket %d/%d] id=%d → falha ao gerar previsão, pulando.",
                i, total, artigo_id,
            )

        # Rate limiting: 0.5s entre chamadas
        if i < total:
            time.sleep(0.5)

    logger.info(
        "Geração Polymarket concluída: %d/%d previsões geradas com sucesso.",
        len(resultados), total,
    )
    return resultados
