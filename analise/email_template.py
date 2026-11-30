"""
Template HTML responsivo para a newsletter The Agro News (Sprint 4 - Dupla C).
Baseado no design minimalista da The News (thenewscc.com.br).

Requisitos e Critérios de Aceite (ACEITE 1):
  - Renderização idêntica e sem quebras visuais no Gmail (Web, Android, iOS) e Apple Mail.
  - Ausência total de scripts JavaScript (<script>) ou folhas CSS externas (<link>).
  - 100% de estilos CSS aplicados inline em elementos HTML / atributos de tabela.
  - Componente Termômetro: barra horizontal de progresso em HTML/CSS inline dividida
    em três cores (Verde = Positivo, Vermelho = Negativo, Cinza = Neutro) com marcação percentual.
  - Componente Mercado Preditivo (Polymarket): card visual com a pergunta preditiva e
    dois botões estilizados lado a lado exibindo SIM % e NÃO %, seguidos da data/gatilho de resolução.
"""

from typing import Dict, Any, List, Optional
import html


# Cores oficiais da identidade The News Agro / Termômetro / Polymarket
COLOR_BG_PAGE = "#f1f5f9"
COLOR_BG_CARD = "#ffffff"
COLOR_TEXT_MAIN = "#0f172a"
COLOR_TEXT_MUTED = "#64748b"
COLOR_BORDER = "#e2e8f0"
COLOR_BRAND_YELLOW = "#facc15"
COLOR_BRAND_DARK = "#1e293b"

COLOR_TERM_GREEN = "#16a34a"   # Positivo
COLOR_TERM_RED = "#dc2626"     # Negativo
COLOR_TERM_GRAY = "#94a3b8"    # Neutro

COLOR_POLY_SIM_BG = "#ecfdf5"
COLOR_POLY_SIM_BORDER = "#10b981"
COLOR_POLY_SIM_TEXT = "#065f46"

COLOR_POLY_NAO_BG = "#fef2f2"
COLOR_POLY_NAO_BORDER = "#f87171"
COLOR_POLY_NAO_TEXT = "#991b1b"


def renderizar_termometro_html(
    sentimento: str,
    intensidade: int,
    justificativa: Optional[str] = None,
    pct_positivo: Optional[int] = None,
    pct_negativo: Optional[int] = None,
    pct_neutro: Optional[int] = None,
) -> str:
    """
    Renderiza a barra horizontal de progresso em HTML/CSS inline dividida em 3 cores:
      - Verde = Positivo
      - Vermelho = Negativo
      - Cinza = Neutro
    com marcação percentual e indicador de sentimento mercadológico.
    """
    sentimento_norm = (sentimento or "NEUTRO").upper().strip()
    intensidade_val = max(0, min(100, int(intensidade or 50)))

    # Se as fatias não forem informadas explicitamente, calcula fatias proporcionais ao sentimento
    if pct_positivo is None or pct_negativo is None or pct_neutro is None:
        if sentimento_norm == "POSITIVO":
            p_pos = intensidade_val
            p_neg = max(5, int((100 - intensidade_val) * 0.3))
            p_neu = max(5, 100 - p_pos - p_neg)
        elif sentimento_norm == "NEGATIVO":
            p_neg = intensidade_val
            p_pos = max(5, int((100 - intensidade_val) * 0.3))
            p_neu = max(5, 100 - p_neg - p_pos)
        else:  # NEUTRO
            p_neu = intensidade_val
            rest = max(10, 100 - p_neu)
            p_pos = rest // 2
            p_neg = rest - p_pos
    else:
        p_pos = max(1, pct_positivo)
        p_neg = max(1, pct_negativo)
        p_neu = max(1, pct_neutro)

    # Normalizar soma para 100%
    total = p_pos + p_neg + p_neu
    p_pos = round((p_pos / total) * 100)
    p_neg = round((p_neg / total) * 100)
    p_neu = 100 - p_pos - p_neg

    sinal_badge = {
        "POSITIVO": ("#16a34a", "#dcfce7", "POSITIVO"),
        "NEGATIVO": ("#dc2626", "#fee2e2", "NEGATIVO"),
        "NEUTRO": ("#475569", "#f1f5f9", "NEUTRO"),
    }.get(sentimento_norm, ("#475569", "#f1f5f9", "NEUTRO"))

    just_escaped = html.escape(justificativa or "Impacto mercadológico avaliado por inteligência analítica agro.")

    return f"""
    <!-- COMPONENTE: TERMÔMETRO SETORIAL (HTML/CSS INLINE 3 CORES) -->
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top: 14px; margin-bottom: 14px; background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px;">
      <tr>
        <td>
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
            <tr>
              <td align="left" style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px; color: #475569;">
                TERMÔMETRO SETORIAL
              </td>
              <td align="right" style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 11px; font-weight: 700;">
                <span style="display: inline-block; padding: 2px 8px; border-radius: 12px; background-color: {sinal_badge[1]}; color: {sinal_badge[0]};">
                  {sinal_badge[2]} ({intensidade_val}%)
                </span>
              </td>
            </tr>
          </table>

          <!-- Barra Progressiva Tricolor -->
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top: 8px; margin-bottom: 6px; height: 10px; border-radius: 5px; overflow: hidden; background-color: #e2e8f0;">
            <tr>
              <td width="{p_pos}%" style="background-color: {COLOR_TERM_GREEN}; height: 10px; font-size: 0; line-height: 0;" title="Positivo: {p_pos}%">&nbsp;</td>
              <td width="{p_neu}%" style="background-color: {COLOR_TERM_GRAY}; height: 10px; font-size: 0; line-height: 0;" title="Neutro: {p_neu}%">&nbsp;</td>
              <td width="{p_neg}%" style="background-color: {COLOR_TERM_RED}; height: 10px; font-size: 0; line-height: 0;" title="Negativo: {p_neg}%">&nbsp;</td>
            </tr>
          </table>

          <!-- Legenda Percentual -->
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 10px; color: #64748b;">
            <tr>
              <td align="left" style="color: {COLOR_TERM_GREEN}; font-weight: 600;">&#9679; Positivo {p_pos}%</td>
              <td align="center" style="color: {COLOR_TERM_GRAY}; font-weight: 600;">&#9679; Neutro {p_neu}%</td>
              <td align="right" style="color: {COLOR_TERM_RED}; font-weight: 600;">&#9679; Negativo {p_neg}%</td>
            </tr>
          </table>

          <!-- Justificativa Curta -->
          <p style="margin: 8px 0 0 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 12px; line-height: 1.4; color: #334155; font-style: italic;">
            &ldquo;{just_escaped}&rdquo;
          </p>
        </td>
      </tr>
    </table>
    <!-- FIM COMPONENTE TERMÔMETRO -->
    """


def renderizar_polymarket_html(
    pergunta: str,
    prob_sim: int,
    prob_nao: Optional[int] = None,
    gatilho_resolucao: Optional[str] = None,
    data_limite: Optional[str] = None,
) -> str:
    """
    Renderiza o componente visual de Mercado Preditivo (estilo Polymarket):
      - Card com a pergunta preditiva objetiva
      - Dois botões estilizados lado a lado exibindo SIM % e NÃO %
      - Data / gatilho objetivo de resolução
    """
    prob_sim_val = max(1, min(99, int(prob_sim)))
    prob_nao_val = 100 - prob_sim_val if prob_nao is None else max(1, min(99, int(prob_nao)))

    # Garantir soma exata de 100%
    if prob_sim_val + prob_nao_val != 100:
        prob_nao_val = 100 - prob_sim_val

    pergunta_escaped = html.escape(pergunta.strip())
    gatilho_escaped = html.escape(
        (gatilho_resolucao or "Fechamento de mercado / relatório oficial em até 7 dias").strip()
    )
    data_str = f" &bull; Prazo: {html.escape(data_limite.strip())}" if data_limite else ""

    return f"""
    <!-- COMPONENTE: MERCADO PREDITIVO (POLYMARKET STYLE) -->
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top: 14px; margin-bottom: 18px; background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px;">
      <tr>
        <td>
          <!-- Badge Header -->
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
            <tr>
              <td align="left" style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 10px; font-weight: 800; letter-spacing: 0.8px; color: #4338ca; text-transform: uppercase;">
                &#9654; MERCADO PREDITIVO &bull; ODDS AGRO
              </td>
            </tr>
          </table>

          <!-- Pergunta Preditiva -->
          <p style="margin: 8px 0 12px 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 14px; font-weight: 700; line-height: 1.4; color: #0f172a;">
            {pergunta_escaped}
          </p>

          <!-- Dois Botões Lado a Lado (SIM % / NÃO %) -->
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
            <tr>
              <!-- Botão SIM -->
              <td width="48%" align="center" style="background-color: {COLOR_POLY_SIM_BG}; border: 1.5px solid {COLOR_POLY_SIM_BORDER}; border-radius: 6px; padding: 10px 8px;">
                <span style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 11px; font-weight: 600; color: {COLOR_POLY_SIM_TEXT}; text-transform: uppercase; display: block;">
                  SIM
                </span>
                <span style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 18px; font-weight: 800; color: {COLOR_POLY_SIM_TEXT}; display: block; margin-top: 2px;">
                  {prob_sim_val}%
                </span>
              </td>

              <!-- Espaço separador -->
              <td width="4%">&nbsp;</td>

              <!-- Botão NÃO -->
              <td width="48%" align="center" style="background-color: {COLOR_POLY_NAO_BG}; border: 1.5px solid {COLOR_POLY_NAO_BORDER}; border-radius: 6px; padding: 10px 8px;">
                <span style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 11px; font-weight: 600; color: {COLOR_POLY_NAO_TEXT}; text-transform: uppercase; display: block;">
                  NÃO
                </span>
                <span style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 18px; font-weight: 800; color: {COLOR_POLY_NAO_TEXT}; display: block; margin-top: 2px;">
                  {prob_nao_val}%
                </span>
              </td>
            </tr>
          </table>

          <!-- Gatilho de Resolução -->
          <p style="margin: 10px 0 0 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 11px; color: #64748b; line-height: 1.3;">
            <strong style="color: #475569;">Gatilho:</strong> {gatilho_escaped}{data_str}
          </p>
        </td>
      </tr>
    </table>
    <!-- FIM COMPONENTE POLYMARKET -->
    """


def renderizar_topico_materia_html(item: Dict[str, Any], indice: int) -> str:
    """
    Renderiza um tópico editorial individual no padrão The News:
      - Título com trocadilho
      - Resumão (1 frase em itálico)
      - "O que aconteceu"
      - "O que isso muda pra você"
      - "E agora?" (se aplicável)
      - Fechamento (se houver)
      - Termômetro Setorial (inline)
      - Mercado Preditivo Polymarket (inline)
    """
    titulo = html.escape(item.get("titulo", "Notícia sem título").strip())
    resumao = html.escape(item.get("resumao", "").strip())
    o_que_aconteceu = html.escape(item.get("o_que_aconteceu", "").strip())
    o_que_muda = html.escape(item.get("o_que_muda_pra_voce", "").strip())
    e_agora = item.get("e_agora")
    fechamento = item.get("fechamento")
    categoria = html.escape(item.get("categoria", "Agronegócio").upper())

    # Dados de sentimento
    sentimento = item.get("sentimento", "NEUTRO")
    intensidade = item.get("intensidade_sentimento", 50)
    justificativa = item.get("justificativa_sentimento")

    # Dados Polymarket
    polymarket = item.get("polymarket") or {}
    pergunta_poly = polymarket.get("pergunta") or f"O cenário de {titulo.lower()[:40]} se sustentará até a próxima semana?"
    prob_sim = polymarket.get("prob_sim", 50)
    prob_nao = polymarket.get("prob_nao", 50)
    gatilho_poly = polymarket.get("gatilho_resolucao", "Relatório oficial setorial / cotação de fechamento em até 7 dias")
    data_limite = polymarket.get("data_limite")

    termometro_html = renderizar_termometro_html(
        sentimento=sentimento,
        intensidade=intensidade,
        justificativa=justificativa,
    )

    polymarket_html = ""
    if polymarket.get("enabled") is not False:
        polymarket_html = renderizar_polymarket_html(
            pergunta=pergunta_poly,
            prob_sim=prob_sim,
            prob_nao=prob_nao,
            gatilho_resolucao=gatilho_poly,
            data_limite=data_limite,
        )

    e_agora_html = ""
    if e_agora and str(e_agora).strip():
        e_agora_html = f"""
        <p style="margin: 14px 0 4px 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 13px; font-weight: 700; color: #0f172a; text-transform: uppercase; letter-spacing: 0.3px;">
          E agora?
        </p>
        <p style="margin: 0 0 12px 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 15px; line-height: 1.6; color: #334155;">
          {html.escape(str(e_agora).strip())}
        </p>
        """

    fechamento_html = ""
    if fechamento and str(fechamento).strip():
        fechamento_html = f"""
        <p style="margin: 14px 0 8px 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 14px; line-height: 1.5; color: #475569; font-style: italic; border-left: 3px solid #facc15; padding-left: 10px;">
          &ldquo;{html.escape(str(fechamento).strip())}&rdquo;
        </p>
        """

    return f"""
    <!-- MATÉRIA #{indice} -->
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom: 28px; background-color: #ffffff; border-radius: 8px; border: 1px solid #e2e8f0; padding: 20px;">
      <tr>
        <td>
          <!-- Categoria Tag -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin-bottom: 8px;">
            <tr>
              <td style="background-color: #fef08a; color: #854d0e; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 10px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.5px; padding: 3px 8px; border-radius: 4px;">
                {categoria}
              </td>
            </tr>
          </table>

          <!-- Título com trocadilho / manchete -->
          <h2 style="margin: 0 0 8px 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 20px; font-weight: 800; line-height: 1.3; color: #0f172a;">
            {titulo}
          </h2>

          <!-- Resumão (itálico) -->
          {f'<p style="margin: 0 0 16px 0; font-family: -apple-system, BlinkMacSystemFont, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif; font-size: 15px; font-style: italic; line-height: 1.5; color: #475569;">_{resumao}_</p>' if resumao else ''}

          <!-- O que aconteceu -->
          <p style="margin: 14px 0 4px 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 13px; font-weight: 700; color: #0f172a; text-transform: uppercase; letter-spacing: 0.3px;">
            O que aconteceu
          </p>
          <p style="margin: 0 0 14px 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 15px; line-height: 1.6; color: #334155;">
            {o_que_aconteceu}
          </p>

          <!-- O que isso muda pra você -->
          <p style="margin: 14px 0 4px 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 13px; font-weight: 700; color: #0f172a; text-transform: uppercase; letter-spacing: 0.3px;">
            O que isso muda pra você
          </p>
          <p style="margin: 0 0 14px 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 15px; line-height: 1.6; color: #334155;">
            {o_que_muda}
          </p>

          <!-- E agora? (condicional) -->
          {e_agora_html}

          <!-- Fechamento -->
          {fechamento_html}

          <!-- Componente 1: Termômetro Setorial -->
          {termometro_html}

          <!-- Componente 2: Mercado Preditivo (Polymarket) -->
          {polymarket_html}
        </td>
      </tr>
    </table>
    <!-- FIM MATÉRIA #{indice} -->
    """


def renderizar_newsletter_completa_html(edicao_data: Dict[str, Any]) -> str:
    """
    Renderiza a edição completa da newsletter The Agro News em HTML responsivo:
      - Cabeçalho minimalista The News
      - Bloco de abertura / introdução
      - Os 5 tópicos principais com Termômetro e Polymarket
      - Rodapé com nota editorial e copyright
      - Total ausência de JS e CSS externo
    """
    data_edicao = html.escape(str(edicao_data.get("data_edicao", "Hoje")))
    titulo_edicao = html.escape(str(edicao_data.get("titulo", "The Agro News — Edição Diária")))
    resumo_geral = html.escape(str(edicao_data.get("resumo", "As 5 principais notícias que movimentam seu bolso no agronegócio.")))
    topicos: List[Dict[str, Any]] = edicao_data.get("topicos", [])

    topicos_html = "\n".join(
        renderizar_topico_materia_html(item, idx + 1)
        for idx, item in enumerate(topicos[:5])
    )

    return f"""<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">
<html xmlns="http://www.w3.org/1999/xhtml" lang="pt-BR">
<head>
  <meta http-equiv="Content-Type" content="text/html; charset=UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="x-apple-disable-message-reformatting" />
  <title>{titulo_edicao}</title>
</head>
<body style="margin: 0; padding: 0; background-color: {COLOR_BG_PAGE}; -webkit-text-size-adjust: 100%; -ms-text-size-adjust: 100%;">
  <!-- CONTAINER PRINCIPAL CENTRALIZADO -->
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color: {COLOR_BG_PAGE}; width: 100%; margin: 0; padding: 24px 0;">
    <tr>
      <td align="center">
        <!-- TABELA DE CORPO (MAX-WIDTH: 600PX) -->
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; width: 100%; margin: 0 auto; background-color: {COLOR_BG_CARD}; border-radius: 10px; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05); border: 1px solid {COLOR_BORDER};">
          
          <!-- CABEÇALHO THE NEWS AGRO -->
          <tr>
            <td style="background-color: {COLOR_BRAND_DARK}; padding: 24px 20px 20px 20px; text-align: center;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td align="center">
                    <span style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 11px; font-weight: 700; letter-spacing: 1.5px; color: {COLOR_BRAND_YELLOW}; text-transform: uppercase; display: block; margin-bottom: 4px;">
                      THE NEWS AGRO &bull; EDIÇÃO MATINAL
                    </span>
                    <h1 style="margin: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 26px; font-weight: 900; color: #ffffff; letter-spacing: -0.5px;">
                      THE AGRO NEWS
                    </h1>
                    <span style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 12px; color: #94a3b8; display: block; margin-top: 6px;">
                      {data_edicao} &bull; Direto ao ponto, com café na mesa
                    </span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- FAIXA AMARELA DE SEPARAÇÃO -->
          <tr>
            <td style="background-color: {COLOR_BRAND_YELLOW}; height: 4px; font-size: 0; line-height: 0;">&nbsp;</td>
          </tr>

          <!-- CONTEÚDO EDITORIAL -->
          <tr>
            <td style="padding: 24px 20px 10px 20px;">
              <!-- Introdução / Bom dia -->
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom: 20px; background-color: #f8fafc; border-left: 4px solid {COLOR_BRAND_DARK}; border-radius: 4px; padding: 12px 14px;">
                <tr>
                  <td>
                    <p style="margin: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 14px; line-height: 1.5; color: #334155;">
                      <strong>Bom dia, produtor(a)!</strong> {resumo_geral}
                    </p>
                  </td>
                </tr>
              </table>

              <!-- LISTAGEM DOS TOP 5 TÓPICOS -->
              {topicos_html}

            </td>
          </tr>

          <!-- RODAPÉ DA NEWSLETTER -->
          <tr>
            <td style="background-color: #f8fafc; border-top: 1px solid #e2e8f0; padding: 24px 20px; text-align: center;">
              <p style="margin: 0 0 6px 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 12px; font-weight: 700; color: #334155;">
                THE AGRO NEWS — Inteligência de Mercado e NLP
              </p>
              <p style="margin: 0 0 12px 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 11px; line-height: 1.5; color: #64748b;">
                Curadoria automatizada por inteligência artificial com revisão humana diária.<br />
                Monitorando TheAgriBiz, AgFeed, Agrolink, Canal Rural e Notícias Agrícolas.
              </p>
              <p style="margin: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-size: 10px; color: #94a3b8;">
                &copy; 2026 The Agro News. Todos os direitos reservados.
              </p>
            </td>
          </tr>

        </table>
        <!-- FIM TABELA CORPO -->
      </td>
    </tr>
  </table>
</body>
</html>
"""
