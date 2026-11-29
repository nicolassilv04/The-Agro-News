"""
Módulo de análise de sentimento agro com LLM Few-Shot (Gemini).
Implementa:
  - Taxonomia de impacto mercadológico do agronegócio (regras de negócio hard-coded)
  - Prompt Few-Shot com 3 exemplos representativos por viés
  - Integração com Gemini API (modelo configurável via GEMINI_MODEL)
  - Parser JSON robusto com múltiplos fallbacks (regex + extração parcial)
  - Retorno padronizado: classificacao (POSITIVO/NEGATIVO/NEUTRO) + intensidade (0–100) + justificativa (1 frase)
Sprint 3 — The Agro News.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass
from typing import Optional

from google import genai
from dotenv import load_dotenv

if os.environ.get("TAN_ENV", "").strip().lower() != "test":
    load_dotenv()

logger = logging.getLogger("analise.sentimento")

# ---------------------------------------------------------------------------
# Configuração Gemini
# ---------------------------------------------------------------------------
_GEMINI_CONFIGURADO = False
_MODELO_IA: Optional[genai.Client] = None


def _obter_modelo_ia() -> genai.Client:
    """Inicializa e retorna o cliente Gemini (lazy singleton)."""
    global _GEMINI_CONFIGURADO, _MODELO_IA
    if not _GEMINI_CONFIGURADO:
        chave = os.environ.get("GEMINI_API_KEY", "")
        if not chave:
            raise EnvironmentError(
                "GEMINI_API_KEY não definida. Configure o arquivo .env."
            )
        nome_modelo = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        _MODELO_IA = genai.Client(api_key=chave)
        _GEMINI_CONFIGURADO = True
        logger.info("Modelo Gemini inicializado: %s", nome_modelo)
    if _MODELO_IA is None:
        raise RuntimeError("Cliente Gemini não foi inicializado.")
    return _MODELO_IA


# ---------------------------------------------------------------------------
# Taxonomia de sentimento do agronegócio
# ---------------------------------------------------------------------------
TAXONOMIA_AGRO = """
TAXONOMIA DE IMPACTO MERCADOLÓGICO DO AGRONEGÓCIO:

NEGATIVO (impacto adverso ao produtor rural, comprador ou mercado):
  - Alta de insumos: fertilizantes (ureia, MAP, MOP), defensivos agrícolas, combustível (diesel)
  - Embargo comercial, sanção de exportação, fechamento de mercado importador
  - Seca, estiagem prolongada, geada em período crítico de desenvolvimento da cultura
  - Queda de preço de commodities (soja, milho, boi gordo, café, algodão)
  - Doenças em rebanhos (aftosa, gripe aviária) ou pragas (gafanhotos, lagarta-do-cartucho)
  - Dólar em queda (reduz receita de exportadores)

POSITIVO (impacto favorável ao produtor rural, comprador ou mercado):
  - Chuva em período de seca ou regularização hídrica nas regiões produtoras
  - Alta de commodities (soja, milho, boi gordo, café, algodão) em Chicago ou mercado interno
  - Abertura de novo mercado importador, novo comprador externo, habilitação de frigoríficos
  - Dólar em alta (favorece exportadores de commodities)
  - Safra recorde, estimativa de colheita acima do esperado
  - Redução de custo de insumos

NEUTRO (sem impacto direto e imediato nas cotações ou no custo de produção):
  - Notícias técnicas sobre pesquisa agropecuária sem impacto no curto prazo
  - Regulatórias/normativas sem efeito imediato no mercado
  - Eventos, feiras e congressos do setor
  - Perfis de produtores e casos de sucesso
"""

# ---------------------------------------------------------------------------
# Prompt Few-Shot
# ---------------------------------------------------------------------------
PROMPT_TEMPLATE = """Você é um analista sênior de mercado de agronegócio brasileiro. Sua tarefa é classificar o impacto mercadológico de notícias agrícolas seguindo rigorosamente a taxonomia fornecida.

{taxonomia}

EXEMPLOS DE CLASSIFICAÇÃO (use como referência):

---
Notícia: "Preço do fertilizante ureia sobe 15% no Mato Grosso impulsionado pela alta do gás natural"
{{"classificacao": "NEGATIVO", "intensidade": 72, "justificativa": "Alta de insumo essencial eleva diretamente o custo variável de produção do produtor de grãos."}}

---
Notícia: "China anuncia compra recorde de 5 milhões de toneladas de soja brasileira para o segundo semestre"
{{"classificacao": "POSITIVO", "intensidade": 88, "justificativa": "Demanda externa aquecida pressiona prêmios para cima nos portos de Santos e Paranaguá, favorecendo o exportador."}}

---
Notícia: "Seca severa no Paraná preocupa produtores de trigo com plantio atrasado"
{{"classificacao": "NEGATIVO", "intensidade": 65, "justificativa": "Déficit hídrico em fase crítica de desenvolvimento compromete a produtividade esperada da lavoura de trigo."}}

---
Notícia: "Chuvas regularizam umidade do solo no Cerrado e aliviam risco de frustração na safra de soja"
{{"classificacao": "POSITIVO", "intensidade": 70, "justificativa": "Regularização hídrica reduz risco de quebra de produção e estabiliza expectativas de oferta futura."}}

---
Notícia: "Brasil suspende exportações de carne bovina para China após caso de doença"
{{"classificacao": "NEGATIVO", "intensidade": 92, "justificativa": "Embargo ao maior comprador de carne bovina do mundo pressiona fortemente as cotações do boi gordo."}}

---
Notícia: "Embrapa lança nova cultivar de soja com resistência à ferrugem asiática"
{{"classificacao": "NEUTRO", "intensidade": 35, "justificativa": "Inovação tecnológica de médio prazo sem impacto imediato nas cotações ou no custo de produção atual."}}

---
Notícia: "Algodão atinge maior cotação dos últimos dois anos na Bolsa de Nova York"
{{"classificacao": "POSITIVO", "intensidade": 80, "justificativa": "Alta histórica da pluma em Nova York melhora a rentabilidade do produtor algodoeiro brasileiro."}}

---

NOTÍCIA A CLASSIFICAR:
Título: {titulo}
Texto: {texto}

INSTRUÇÃO: Retorne SOMENTE o JSON válido no formato abaixo, sem markdown, sem comentários, sem texto adicional:
{{"classificacao": "POSITIVO|NEGATIVO|NEUTRO", "intensidade": <inteiro 0-100>, "justificativa": "<uma frase explicando o impacto mercadológico>"}}
"""

# ---------------------------------------------------------------------------
# Dataclass de resultado
# ---------------------------------------------------------------------------

@dataclass
class SentimentoResultado:
    """Resultado padronizado da análise de sentimento agro."""
    classificacao: str   # "POSITIVO", "NEGATIVO" ou "NEUTRO"
    intensidade: int     # 0 a 100
    justificativa: str   # Uma frase

    def to_dict(self) -> dict:
        return {
            "classificacao": self.classificacao,
            "intensidade": self.intensidade,
            "justificativa": self.justificativa,
        }

    @classmethod
    def neutro_padrao(cls, motivo: str = "Classificação indisponível.") -> "SentimentoResultado":
        """Retorna resultado neutro de fallback em caso de erro na LLM."""
        return cls(classificacao="NEUTRO", intensidade=0, justificativa=motivo)


# ---------------------------------------------------------------------------
# Parser JSON robusto
# ---------------------------------------------------------------------------

def _parsear_resposta_json(texto: str) -> Optional[dict]:
    """
    Tenta extrair o JSON da resposta da LLM com múltiplas estratégias:
    1. Parse direto do texto limpo
    2. Extração via regex de bloco {...}
    3. Extração de campos individuais por regex (fallback parcial)
    """
    # 1. Limpeza básica de markdown
    texto_limpo = texto.strip()
    for marcador in ["```json", "```JSON", "```"]:
        texto_limpo = texto_limpo.replace(marcador, "").strip()

    # 2. Tentativa direta
    try:
        return json.loads(texto_limpo)
    except json.JSONDecodeError:
        pass

    # 3. Extração de primeiro bloco {...}
    match_bloco = re.search(r"\{[^{}]+\}", texto_limpo, re.DOTALL)
    if match_bloco:
        try:
            return json.loads(match_bloco.group())
        except json.JSONDecodeError:
            pass

    # 4. Fallback: extração campo a campo via regex
    classificacao_match = re.search(
        r'"classificacao"\s*:\s*"(POSITIVO|NEGATIVO|NEUTRO)"', texto, re.IGNORECASE
    )
    intensidade_match = re.search(
        r'"intensidade"\s*:\s*(\d{1,3})', texto
    )
    justificativa_match = re.search(
        r'"justificativa"\s*:\s*"([^"]{5,})"', texto
    )

    if classificacao_match:
        return {
            "classificacao": classificacao_match.group(1).upper(),
            "intensidade": int(intensidade_match.group(1)) if intensidade_match else 50,
            "justificativa": justificativa_match.group(1) if justificativa_match else "Classificação extraída parcialmente.",
        }

    return None


# ---------------------------------------------------------------------------
# Função principal
# ---------------------------------------------------------------------------

def classificar_sentimento(
    titulo: str,
    texto: str,
    max_retentativas: int = 3,
    delay_entre_tentativas: float = 2.0,
) -> SentimentoResultado:
    """
    Classifica o sentimento mercadológico de uma notícia agro usando Gemini.

    Args:
        titulo: Título da notícia.
        texto: Corpo/lead da notícia (pode ser truncado internamente).
        max_retentativas: Número máximo de tentativas em caso de erro da API.
        delay_entre_tentativas: Segundos entre retentativas.

    Returns:
        SentimentoResultado com classificacao, intensidade e justificativa.
        Em caso de falha total, retorna resultado NEUTRO com justificativa do erro.
    """
    # Truncar texto para evitar exceder limites de contexto
    texto_truncado = texto[:2000] if len(texto) > 2000 else texto

    prompt = PROMPT_TEMPLATE.format(
        taxonomia=TAXONOMIA_AGRO,
        titulo=titulo.strip(),
        texto=texto_truncado.strip(),
    )

    for tentativa in range(1, max_retentativas + 1):
        try:
            modelo = _obter_modelo_ia()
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
                    "Tentativa %d: não foi possível parsear JSON da resposta: %s",
                    tentativa, texto_resposta[:200],
                )
                if tentativa < max_retentativas:
                    time.sleep(delay_entre_tentativas)
                    continue
                return SentimentoResultado.neutro_padrao("Resposta da IA não pôde ser parseada.")

            # Validar e normalizar campos
            classificacao = str(dados.get("classificacao", "NEUTRO")).upper()
            if classificacao not in {"POSITIVO", "NEGATIVO", "NEUTRO"}:
                classificacao = "NEUTRO"

            intensidade = int(dados.get("intensidade", 50))
            intensidade = max(0, min(100, intensidade))

            justificativa = str(dados.get("justificativa", "")).strip()
            if not justificativa:
                justificativa = "Impacto classificado sem justificativa detalhada."

            return SentimentoResultado(
                classificacao=classificacao,
                intensidade=intensidade,
                justificativa=justificativa,
            )

        except Exception as exc:
            logger.error(
                "Tentativa %d/%d: erro ao chamar Gemini para sentimento: %s",
                tentativa, max_retentativas, exc,
            )
            if tentativa < max_retentativas:
                time.sleep(delay_entre_tentativas)

    return SentimentoResultado.neutro_padrao(f"Falha após {max_retentativas} tentativas na API Gemini.")


def classificar_sentimentos_lote(
    artigos: list,
    delay_entre_chamadas: float = 0.5,
) -> dict:
    """
    Classifica sentimento para uma lista de artigos (dicts com 'id', 'titulo', 'lead', 'corpo_texto').

    Args:
        artigos: Lista de dicts com chaves 'id', 'titulo', 'lead', 'corpo_texto'.
        delay_entre_chamadas: Pausa entre requisições à API para respeitar rate limits.

    Returns:
        Dict {artigo_id: SentimentoResultado}
    """
    resultados = {}
    total = len(artigos)

    for i, artigo in enumerate(artigos, 1):
        artigo_id = artigo["id"]
        titulo = artigo.get("titulo", "")
        lead = artigo.get("lead") or ""
        corpo = artigo.get("corpo_texto") or ""
        texto_completo = f"{lead}\n\n{corpo}".strip() if lead else corpo

        logger.info(
            "[Sentimento %d/%d] Classificando artigo id=%d: %s...",
            i, total, artigo_id, titulo[:60],
        )

        resultado = classificar_sentimento(titulo=titulo, texto=texto_completo)
        resultados[artigo_id] = resultado

        logger.info(
            "[Sentimento %d/%d] id=%d → %s (%d%%) | %s",
            i, total, artigo_id,
            resultado.classificacao, resultado.intensidade, resultado.justificativa[:80],
        )

        # Pausa para respeitar rate limits da API
        if i < total:
            time.sleep(delay_entre_chamadas)

    return resultados
