"""
Script de injeção de 500 matérias históricas de uma semana de forte oscilação de mercado.
Sprint 4 — Dupla A (Card 8.16 / Tarefa 2 / US-16).

Cenário Histórico Simulado:
"Semana de Choque Climático e Volatilidade Extrema no Agronegócio"
Período: 15 a 21 de Setembro de 2024 (7 dias de forte oscilação)

Grandes Temas Dominantes do Período (75 matérias cada, alta cobertura multiplataforma):
  1. Seca Centro-Oeste e Atraso Soja (Clima/Safra)
  2. Disparada CBOT e Prêmios de Exportação (Mercado/Commodities)
  3. Embargo Sanitário e Carne Bovina (Pecuária/Exportação)
  4. Crédito Emergencial e Plano Safra (Política/Finanças)
  5. Alta Global de Fertilizantes e Insumos (Insumos/Tecnologia)

Matérias Dispersas (125 matérias únicas de portais individuais, eventos locais e notas regionais):
  - Furos únicos, comunicados de prefeituras, dias de campo municipais e notas técnicas pontuais.
"""

from __future__ import annotations

import sys
import random
import logging
import argparse
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional

# Ajustar sys.path para importações do projeto
_RAIZ = Path(__file__).resolve().parents[1]
if str(_RAIZ) not in sys.path:
    sys.path.insert(0, str(_RAIZ))

from coleta.db import DatabaseManager

logger = logging.getLogger("scripts.injetar_historico")

PORTAIS = ["Canal Rural", "Notícias Agrícolas", "Agrolink", "TheAgriBiz", "AgFeed"]

# Temas Dominantes da Semana de Crise (com alta frequência e cobertura multiplataforma)
TEMAS_DOMINANTES = [
    {
        "tema": "Seca Centro-Oeste e Atraso Soja",
        "categoria": "brasil",
        "templates": [
            ("Seca histórica no Centro-Oeste paralisa plantio da soja no Mato Grosso",
             "Falta de umidade no solo faz produtores segurarem semeadeiras na safra 24/25.",
             "A estiagem prolongada que atinge os estados de Mato Grosso, Goiás e Mato Grosso do Sul acendeu o sinal de alerta vermelho no campo. Com a umidade do solo em níveis críticos após meses sem chuvas expressivas, consultorias e cooperativas estão orientando os sojicultores a suspender temporariamente os trabalhos de semeadura. O atraso já é o maior registrado nos últimos oito anos para meados de setembro, trazendo preocupação direta sobre a janela ideal para a safrinha de milho."),
            ("Mato Grosso registra menor ritmo de plantio de soja em quase uma década",
             "Com termômetros acima de 40 graus e solo seco, apenas 0,5% das áreas foram semeadas.",
             "O calor sufocante e a ausência de precipitações volumosas travam o avanço das máquinas nas lavouras do maior estado produtor de grãos do país. De acordo com boletim do Imea, o atraso no plantio ameaça o calendário da safra e pode comprimir o período de desenvolvimento da soja, gerando perdas potenciais de produtividade no ciclo 2024/2025."),
            ("Consultorias cortam projeção de safra brasileira de soja com atraso no Centro-Oeste",
             "Previsão de colheita é revisada para baixo por causa do estresse hídrico no cerrado.",
             "O atraso nas precipitações primaveris forçou analistas de mercado a rebaixarem as estimativas iniciais para a safra nacional de grãos. O deficit hídrico severo impede a germinação uniforme das lavouras pioneiras e já projeta custos adicionais com replantio para os produtores que arriscaram colocar sementes na terra seca."),
            ("Produtores de Goiás e MT aguardam chuvas para ligar tratores e semear",
             "Risco de replantio faz agricultores adiarem operações no campo nesta semana.",
             "Nas regiões de Rio Verde e Sorriso, o cenário é de tratores estacionados nos barracões. Agricultores temem perder o investimento em sementes e defensivos caso o solo não receba pelo menos 50 milímetros de chuva acumulada nos próximos dias, aumentando a incerteza operacional no início do ciclo."),
        ],
    },
    {
        "tema": "Disparada CBOT e Prêmios de Exportação",
        "categoria": "business",
        "templates": [
            ("Soja dispara na Bolsa de Chicago com receio de quebra na safra da América do Sul",
             "Contratos futuros sobem forte e atingem máxima de três meses na CBOT.",
             "O mercado internacional de commodities agrícolas reagiu imediatamente ao estresse climático no Brasil. Na Bolsa de Chicago (CBOT), os contratos futuros da soja saltaram com força, impulsionados pela apreensão dos investidores com o atraso no plantio brasileiro e pela recomposição de estoques por fundos internacionais."),
            ("Prêmios da soja disparam nos portos de Paranaguá e Santos",
             "Exportadores pagam valores elevados para garantir lotes para embarque imediato.",
             "Com a retenção de vendas por parte dos produtores brasileiros e o ritmo acelerado de demanda asiática, os prêmios nos portos nacionais registraram valorizações expressivas. O porto de Paranaguá registrou prêmio acima de 120 centavos de dólar por bushel, impulsionando a cotação em reais no interior do país."),
            ("China acelera compras de soja no Brasil e pressiona cotações para cima",
             "Tradings estatais chinesas fecham novos contratos de importação aproveitando o câmbio.",
             "Mesmo diante de preços mais salgados nos portos, importadores chineses aceleraram as ordens de compra de grãos brasileiros. O movimento visa garantir suprimento antes da entrada da safra norte-americana, oferecendo sustentação aos preços físicos da saca no mercado doméstico."),
            ("Cotação do milho acompanha alta da soja e sobe na B3 e em Chicago",
             "Incerteza sobre a safrinha no Brasil gera rali de alta nas bolsas de grãos.",
             "Os contratos futuros de milho negociados na B3 e em Chicago acompanharam o rali da soja. Operadores precificam que um atraso na soja inevitavelmente encurtará a janela do milho safrinha, reduzindo a oferta de grãos para exportação no segundo trimestre de 2025."),
        ],
    },
    {
        "tema": "Embargo Sanitário e Carne Bovina",
        "categoria": "pecuaria",
        "templates": [
            ("China suspende temporariamente compras de carne bovina do Brasil após alerta sanitário",
             "Ministério da Agricultura confirma aplicação de protocolo bilateral preventivo.",
             "As exportações brasileiras de carne bovina para a China foram suspensas temporariamente nesta semana em cumprimento aos protocolos sanitários bilaterais. A medida cautelar foi adotada após a notificação de uma suspeita de encefalopatia espongiforme bovina em um frigorífico do interior, desencadeando apreensão imediata na cadeia da pecuária de corte."),
            ("Frigoríficos reduzem escalas de abate após interrupção de embarques de carne bovina",
             "Paralisação das compras chinesas faz indústrias suspenderem compras de boi gordo.",
             "A interrupção temporária dos embarques de carne bovina brasileira provocou impacto fulminante nas escalas de abate dos grandes frigoríficos. Unidades industriais reduziram jornadas e operadores relatam compasso de espera no mercado físico do boi gordo, com pressão negativa sobre a arroba."),
            ("Ministério da Agricultura envia laudos a Pequim para acelerar liberação da carne",
             "Autoridades brasileiras reforçam que caso atípico não representa risco sanitário.",
             "Em força-tarefa diplomática e técnica, o Mapa enviou amostras laboratoriais e relatórios conclusivos para as autoridades aduaneiras chinesas demonstrando que o episódio é isolado e de natureza atípica, sem qualquer risco de contaminação ao rebanho nacional ou aos consumidores externos."),
            ("Preço da arroba do boi gordo recua nas principais praças pecuárias com embargo",
             "Pecuaristas seguram animais no pasto diante do recuo nas cotações da carne.",
             "Em São Paulo, Mato Grosso e Minas Gerais, a cotação da arroba do boi gordo sentiu o golpe da suspensão das exportações e recuou sensivelmente. Pecuaristas com animais prontos para abate tentam adiar negociações enquanto aguardam desfecho das tratativas entre Brasília e Pequim."),
        ],
    },
    {
        "tema": "Crédito Emergencial e Plano Safra",
        "categoria": "brasil",
        "templates": [
            ("Governo Federal e CMN aprovam prorrogação emergencial de dívidas rurais",
             "Produtores afetados pela seca severa terão até 180 dias de carência em custeios.",
             "O Conselho Monetário Nacional (CMN) aprovou resolução extraordinária autorizando instituições financeiras a prorrogarem as parcelas de custeio e investimento de produtores rurais afetados por adversidades climáticas extremas. A medida atende a uma demanda urgente das frentes parlamentares e associações do agro."),
            ("Ministério da Agricultura antecipa liberação de R$ 5 bilhões para socorro ao agro",
             "Recursos suplementares do Plano Safra serão destinados a linhas de capital de giro.",
             "Diante da crise hídrica que compromete o plantio de verão, o Mapa anunciou a liberação emergencial de recursos com taxas equalizadas para mitigar prejuízos e financiar o replantio de lavouras em áreas castigadas pela estiagem no Centro-Oeste e Sudeste."),
            ("Bancada ruralista cobra juros menores e seguro agrícola mais amplo após estiagem",
             "Lideranças do setor defendem socorro financeiro mais agressivo para pequenos e médios produtores.",
             "Em audiência no Congresso Nacional, representantes do agronegócio pressionaram o Ministério da Fazenda por taxas subsidiadas e maior aporte orçamentário ao Programa de Subvenção ao Seguro Rural (PSR), destacando que a vulnerabilidade climática está drenando a liquidez dos produtores familiares."),
            ("Bancos públicos abrem linhas especiais de refinanciamento para agricultores",
             "Banco do Brasil e cooperativas de crédito iniciam renegociação de contratos agro.",
             "Agências bancárias nas principais regiões produtoras de grãos já estão operando canais especiais para repactuação de débitos agropecuários, oferecendo diluição de encargos e preservação do fluxo de caixa das propriedades rurais afetadas pelo clima adverso."),
        ],
    },
    {
        "tema": "Alta Global de Fertilizantes e Insumos",
        "categoria": "business",
        "templates": [
            ("Preço da ureia e dos nitrogenados sobe 18% com tensões logísticas no exterior",
             "Encarecimento do gás natural e fretes marítimos pressiona custos da adubação de cobertura.",
             "O valor dos fertilizantes nitrogenados e fosfatados disparou nos principais portos de importação do Brasil ao longo dos últimos dias. A combinação de alta nas cotações globais de gás natural com gargalos nas rotas de navegação elevou o custo de reposição da ureia, espremendo as margens de lucro dos agricultores no meio da safra."),
            ("Custo de produção da safra 24/25 sobe impulsionado por adubos e defensivos",
             "Relação de troca entre grãos e insumos piora para o produtor rural brasileiro.",
             "Levantamento setorial aponta que a relação de troca entre a saca de grãos e a tonelada de fertilizantes atingiu patamares desfavoráveis para o produtor. O aumento no frete rodoviário e nos insumos importados exige cautela redobrada no gerenciamento financeiro das lavouras."),
            ("Indústria de fertilizantes alerta para risco de atrasos na entrega de adubos",
             "Portos de Paranaguá e Santos enfrentam filas de navios com cargas de fertilizantes.",
             "Com o volume concentrado de importações e restrições de armazenagem nos terminais portuários, fornecedores de adubos alertam para potenciais atrasos na logística de entrega até o interior, o que pode coincidir criticamente com o momento de aplicação nas plantações."),
            ("Pequenos produtores buscam bioinsumos como alternativa à disparada dos fertilizantes químicos",
             "Busca por adubação biológica e remineralizadores cresce 35% no Centro-Sul.",
             "Como reação ao encarecimento dos insumos tradicionais, cooperativas relatam forte migração de pequenos produtores para inoculantes, biofertilizantes e pó de rocha para reduzir o custo por hectare sem abrir mão da produtividade do solo."),
        ],
    },
]

# Gerador de notícias dispersas únicas (notas municipais, cursos, eventos locais)
LOCALIDADES = [
    "Sorriso (MT)", "Rio Verde (GO)", "Londrina (PR)", "Passo Fundo (RS)",
    "Uberaba (MG)", "Ribeirão Preto (SP)", "Luís Eduardo Magalhães (BA)",
    "Dourados (MS)", "Chapecó (SC)", "Petrolina (PE)", "Cascavel (PR)",
    "Balsas (MA)", "São Gabriel do Oeste (MS)", "Cristalina (GO)",
]

PAUTAS_LOCAIS = [
    ("Sindicato Rural de {loc} promove curso técnico sobre manutenção de tratores e colheitadeiras",
     "Capacitação voltada a operadores de máquinas agrícolas visa reduzir quebras na safra.",
     "brasil"),
    ("Associação de produtores de {loc} realiza encontro sobre irrigação de precisão",
     "Manejo eficiente de lâmina d'água e sensores de umidade no solo foram debatidos por especialistas.",
     "tecnologia"),
    ("Prefeitura de {loc} abre edital para cascalhamento e manutenção de pontes vicinais",
     "Obras buscam garantir escoamento da produção leiteira e de hortaliças no interior.",
     "brasil"),
    ("Cooperativa local de {loc} inaugura posto de recebimento e pesagem de grãos",
     "Nova estrutura reduz tempo de espera de caminhões nos picos de safra.",
     "business"),
    ("Feira municipal de produtores orgânicos de {loc} celebra marca de 50 feirantes cadastrados",
     "Comercialização direta para o consumidor urbano cresce na região.",
     "agricultura"),
    ("Agtech catarinense testa sensores de estresse térmico em rebanho leiteiro em {loc}",
     "Tecnologia IoT envia notificações para celulares de vaqueiros em dias de calor excessivo.",
     "pecuaria"),
    ("Escola técnica agropecuária de {loc} abre inscrições para curso de zootecnia e pastagens",
     "Formação técnica com aulas práticas busca atender carência de mão de obra qualificada.",
     "pecuaria"),
    ("Revenda de implementos agrícolas em {loc} inaugura centro de distribuição de peças",
     "Estoque regional promete agilizar reposição de componentes para o plantio de verão.",
     "business"),
    ("Seminário regional em {loc} aborda certificação ambiental para exportação de frutas",
     "Produtores locais buscam adequação aos critérios de conformidade da União Europeia.",
     "internacional"),
    ("Incentivo ao plantio de florestas comerciais de eucalipto atrai silvicultores em {loc}",
     "Demanda de indústrias de celulose e biomassa estimula arrendamento de terras degradadas.",
     "sustentabilidade"),
]


def gerar_materia_historica(
    indice: int,
    data_publicacao: datetime,
    is_dominante: bool,
    dados_tema: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Gera um artigo consistente e único para compor a massa histórica."""
    portal = random.choice(PORTAIS)
    slug_portal = portal.lower().replace(" ", "-")

    if is_dominante and dados_tema:
        template = random.choice(dados_tema["templates"])
        titulo_base, lead_base, corpo_base = template
        categoria = dados_tema["categoria"]
        variacoes = [
            f"{titulo_base} — aponta {portal}",
            f"Exclusivo {portal}: {titulo_base}",
            f"{titulo_base} e preocupa setor",
            f"Setor agro em alerta: {titulo_base}",
            f"{titulo_base} nesta semana de forte oscilação",
        ]
        titulo = random.choice(variacoes) if random.random() > 0.4 else titulo_base
        lead = lead_base
        corpo = f"{corpo_base}\n\nDe acordo com informações apuradas pela equipe do {portal}, lideranças do agronegócio continuam monitorando os desdobramentos desta crise ao longo dos próximos dias."
    else:
        # Gera evento local único para evitar formação de cluster grande de ruído
        pauta, lead_pauta, categoria = random.choice(PAUTAS_LOCAIS)
        loc = random.choice(LOCALIDADES)
        titulo = f"{pauta.format(loc=loc)} (#{indice})"
        lead = f"{lead_pauta} Ação coordenada no município de {loc}."
        corpo = f"Iniciativa local noticiada pelo portal {portal} destacando a relevância comunitária e técnica para a região de {loc}."

    url = f"https://www.{slug_portal}.com.br/noticias/{data_publicacao.strftime('%Y%m%d')}/materia-{indice:04d}-{random.randint(10000, 99999)}"

    return {
        "portal_nome": portal,
        "url": url,
        "titulo": titulo,
        "lead": lead,
        "corpo_texto": corpo,
        "publicado_em": data_publicacao.isoformat(),
        "categoria": categoria,
        "idioma": "pt",
        "processado_status": "pendente",
    }


def injetar_500_materias_historicas(
    db: DatabaseManager,
    total: int = 500,
    limpar_anteriores: bool = False,
) -> Dict[str, Any]:
    """
    Injeta exatamente 500 matérias históricas no banco de dados SQLite.
    Garante que ~75% das matérias pertençam aos 5 temas dominantes de crise,
    com alta cobertura entre os 5 portais, e ~25% sejam matérias dispersas locais.
    """
    if os.getenv("TAN_ENV") not in {"development", "test"}:
        raise RuntimeError("A injeção sintética é bloqueada fora de development/test.")
    if os.getenv("TAN_ALLOW_SYNTHETIC_DATA") != "CONFIRM_INJECT_SYNTHETIC_DATA":
        raise RuntimeError("A injeção exige TAN_ALLOW_SYNTHETIC_DATA autorizado.")
    if not db.is_sqlite or db.db_path is None:
        raise ValueError("A injeção sintética é permitida somente em SQLite temporário.")
    try:
        db.db_path.resolve().relative_to(Path(tempfile.gettempdir()).resolve())
    except ValueError as exc:
        raise ValueError("O banco de injeção deve estar dentro do diretório temporário.") from exc
    logger.info("Iniciando injeção de %d matérias históricas no banco %s...", total, db.db_path)

    if limpar_anteriores:
        with db.get_connection() as conn:
            conn.execute("DELETE FROM artigos WHERE url LIKE '%/materia-%';")
            conn.commit()
            logger.info("Matérias históricas anteriores limpas do banco.")

    data_base = datetime(2024, 9, 21, 18, 0, 0, tzinfo=timezone.utc)
    materias_geradas: List[Dict[str, Any]] = []

    qtd_dominantes = int(total * 0.75)  # 375 matérias nos 5 temas de crise (75 cada)
    qtd_dispersas = total - qtd_dominantes  # 125 matérias dispersas locais

    # 1. Gerar matérias dos temas dominantes
    for i in range(qtd_dominantes):
        tema_escolhido = TEMAS_DOMINANTES[i % len(TEMAS_DOMINANTES)]
        offset_horas = random.randint(1, 168)  # Distribuído nos 7 dias
        data_pub = data_base - timedelta(hours=offset_horas)
        mat = gerar_materia_historica(
            indice=i + 1,
            data_publicacao=data_pub,
            is_dominante=True,
            dados_tema=tema_escolhido,
        )
        materias_geradas.append(mat)

    # 2. Gerar matérias dispersas únicas
    for i in range(qtd_dispersas):
        offset_horas = random.randint(1, 168)
        data_pub = data_base - timedelta(hours=offset_horas)
        mat = gerar_materia_historica(
            indice=qtd_dominantes + i + 1,
            data_publicacao=data_pub,
            is_dominante=False,
        )
        materias_geradas.append(mat)

    # Embaralhar matérias para simular fluxo temporal real
    random.shuffle(materias_geradas)

    # Inserir no banco
    inseridas = 0
    ignoradas = 0

    for mat in materias_geradas:
        sucesso = db.inserir_artigo(
            portal_nome=mat["portal_nome"],
            url=mat["url"],
            titulo=mat["titulo"],
            lead=mat["lead"],
            corpo_texto=mat["corpo_texto"],
            publicado_em=mat["publicado_em"],
            categoria=mat["categoria"],
            idioma=mat["idioma"],
            processado_status=mat["processado_status"],
        )
        if sucesso:
            inseridas += 1
        else:
            ignoradas += 1

    stats = db.obter_estatisticas()
    logger.info(
        "Injeção concluída com sucesso! Inseridas: %d | Ignoradas/Conflito: %d | Total no banco: %d",
        inseridas, ignoradas, stats["total_artigos"]
    )

    return {
        "total_solicitado": total,
        "total_inseridas": inseridas,
        "total_ignoradas": ignoradas,
        "total_banco": stats["total_artigos"],
        "distribuicao_portais": stats["artigos_por_portal"],
        "distribuicao_categorias": stats["artigos_por_categoria"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-path", type=Path, required=True)
    parser.add_argument("--total", type=int, default=500)
    parser.add_argument("--confirm-injection", action="store_true")
    parser.add_argument("--clean-previous", action="store_true")
    parser.add_argument("--confirm-clean-previous", action="store_true")
    args = parser.parse_args(argv)
    if not args.confirm_injection:
        print("ERRO: use --confirm-injection para gravar dados sintéticos.")
        return 2
    if os.getenv("TAN_ALLOW_SYNTHETIC_DATA") != "CONFIRM_INJECT_SYNTHETIC_DATA":
        print("ERRO: TAN_ALLOW_SYNTHETIC_DATA não contém a confirmação exigida.")
        return 2
    if args.clean_previous and not args.confirm_clean_previous:
        print("ERRO: --clean-previous exige --confirm-clean-previous.")
        return 2
    try:
        args.db_path.resolve().relative_to(Path(tempfile.gettempdir()).resolve())
        db = DatabaseManager(db_path=args.db_path)
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )
        resultado = injetar_500_materias_historicas(
            db=db,
            total=args.total,
            limpar_anteriores=args.clean_previous,
        )
    except (RuntimeError, ValueError) as exc:
        print(f"ERRO: {exc}")
        return 2

    print("\n" + "=" * 60)
    print("  RESULTADO DA INJEÇÃO HISTÓRICA — DUPLA A")
    print("=" * 60)
    print(f"  Matérias inseridas  : {resultado['total_inseridas']}")
    print(f"  Total no banco      : {resultado['total_banco']}")
    print(f"  Por portal          : {resultado['distribuicao_portais']}")
    print(f"  Por categoria       : {resultado['distribuicao_categorias']}")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
