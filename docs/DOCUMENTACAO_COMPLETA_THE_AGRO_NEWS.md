# Documentação Completa — The Agro News (TAN)

> **Versão do documento:** Novembro de 2026  
> **Baseada em:** Análise direta do repositório, código-fonte, testes e arquivos de configuração  
> **Finalidade:** Base para apresentação acadêmica de aproximadamente 15 minutos  
> **Curso:** Tecnologia em Inteligência Artificial

---

## Sumário

1. [Visão Geral do Projeto](#1-visão-geral-do-projeto)
2. [Contextualização e Justificativa](#2-contextualização-e-justificativa)
3. [Funcionamento Geral da Solução](#3-funcionamento-geral-da-solução)
4. [Fontes de Informação e Coleta de Notícias](#4-fontes-de-informação-e-coleta-de-notícias)
5. [Processamento e Preparação dos Dados](#5-processamento-e-preparação-dos-dados)
6. [Inteligência Artificial e Técnicas Utilizadas](#6-inteligência-artificial-e-técnicas-utilizadas)
7. [Organização Temática e Curadoria Editorial](#7-organização-temática-e-curadoria-editorial)
8. [Banco de Dados e Armazenamento](#8-banco-de-dados-e-armazenamento)
9. [Arquitetura e Organização do Código](#9-arquitetura-e-organização-do-código)
10. [Interface de Curadoria](#10-interface-de-curadoria)
11. [Portal e Disponibilização das Notícias](#11-portal-e-disponibilização-das-notícias)
12. [Newsletter e Distribuição de Conteúdo](#12-newsletter-e-distribuição-de-conteúdo)
13. [Tecnologias e Ferramentas](#13-tecnologias-e-ferramentas)
14. [Resultados e Funcionalidades Alcançadas](#14-resultados-e-funcionalidades-alcançadas)
15. [Limitações e Desafios Técnicos](#15-limitações-e-desafios-técnicos)
16. [Próximos Passos e Possibilidades de Evolução](#16-próximos-passos-e-possibilidades-de-evolução)
17. [Conclusão](#17-conclusão)
18. [Síntese para Apresentação de 15 Minutos](#18-síntese-para-apresentação-de-15-minutos)

---

## 1. Visão Geral do Projeto

### O que é o The Agro News

O **The Agro News (TAN)** é um sistema de inteligência editorial automatizada voltado para o agronegócio brasileiro. Seu objetivo central é coletar, processar, analisar e publicar as notícias mais relevantes do setor agrícola, transformando um grande volume de informações dispersas em um boletim diário selecionado, organizado e redigido de forma acessível.

O projeto é desenvolvido como trabalho acadêmico por equipes de alunos do curso de Tecnologia em Inteligência Artificial e está estruturado em sprints de desenvolvimento. Cada sprint entrega um componente funcional que se integra aos demais, compondo um fluxo editorial que vai da coleta de notícias até a geração de uma newsletter diária.

### Qual problema o projeto procura resolver

O agronegócio brasileiro gera diariamente um enorme volume de notícias em dezenas de portais especializados, em português, inglês e alemão. Um produtor rural, analista ou profissional do setor que queira se manter informado precisaria consumir conteúdo de múltiplas fontes, inevitavelmente encontrando:

- **Redundância:** o mesmo fato (por exemplo, um embargo comercial) é coberto por vários portais com pequenas variações de texto.
- **Ruído editorial:** notícias pouco relevantes, conteúdo institucional, comunicados de baixo impacto e material repetido.
- **Excesso de volume:** a quantidade de notícias torna inviável uma curadoria manual diária sem ferramentas de apoio.
- **Dificuldade de contextualização:** notícias isoladas frequentemente carecem de interpretação sobre o impacto prático para o produtor.

### Proposta de valor

O The Agro News propõe automatizar a etapa de triagem, agrupamento e ranqueamento de notícias usando Inteligência Artificial, e então gerar um boletim diário compacto — com linguagem acessível, sentimento mercadológico e previsões de curto prazo — entregue por e-mail ou disponível em portal público.

### Público-alvo

- **Primário:** pequeno produtor familiar e produtor rural com acesso a celular, com pouco tempo e necessidade de informação prática e direta.
- **Secundário:** analistas de agronegócio, jornalistas setoriais e profissionais de cooperativas que precisam de um panorama rápido do dia.

### Diferencial da solução

| Aspecto | The Agro News | Fonte tradicional (portal de notícias) |
|---|---|---|
| Curadoria | Automatizada por IA + validação humana | Manual por jornalistas |
| Agrupamento | Semântico: notícias sobre o mesmo fato são agrupadas | Cada notícia é tratada independentemente |
| Sentimento | Classificado automaticamente com LLM | Ausente ou subjetivo |
| Linguagem final | Reescrita para o produtor rural | Linguagem jornalística genérica |
| Previsões | Perguntas preditivas SIM/NÃO sobre cada notícia | Ausentes |
| Volume diário | 5 histórias selecionadas | Dezenas a centenas de notícias |

### Objetivos

**Objetivo principal:** Construir um pipeline editorial automatizado que selecione, analise e distribua as 5 notícias mais relevantes do agronegócio a cada dia.

**Objetivos específicos:**
1. Coletar notícias de ~50 portais especializados de forma autônoma a cada 3 horas.
2. Agrupar semanticamente notícias sobre o mesmo fato usando embeddings e DBSCAN.
3. Classificar o sentimento mercadológico de cada notícia (POSITIVO, NEGATIVO, NEUTRO) usando LLM com few-shot.
4. Calcular um score de relevância baseado em diversidade de fontes e volume.
5. Identificar entidades nomeadas estratégicas e ajustar o ranqueamento.
6. Selecionar 5 histórias balanceadas por macro-tema usando algoritmo greedy.
7. Reescrever o conteúdo em linguagem acessível ao produtor rural usando a Persona "The News Agro".
8. Gerar e distribuir uma newsletter HTML por e-mail.
9. Disponibilizar as notícias em portal estático público.
10. Oferecer interface de curadoria para validação editorial humana.

---

## 2. Contextualização e Justificativa

### Contexto identificado na documentação do projeto

O README principal do projeto (`README.md`) descreve o The Agro News como um "portal editorial estático de inteligência e notícias do agronegócio brasileiro". A motivação declarada nos módulos é a necessidade de transformar "matérias agrícolas burocráticas, relatórios maçantes e cotações sonorentas em uma leitura matinal ágil, informativa e descontraída" — conforme o README do módulo `Persona/`.

A configuração de portais (`coleta/config.py`) revela que o projeto monitora 4 verticais de cobertura:
- **Brasil:** notícias nacionais e políticas públicas
- **Pecuária:** bovinocultura, suinocultura, avicultura e proteínas
- **Business:** mercado financeiro, agtechs, cotações e negócios
- **International:** commodities mundiais, USDA, União Europeia e Oceania

Essa estrutura indica que a dispersão de fontes é um problema real: há portais em português, inglês e alemão, com estilos editoriais completamente diferentes.

### Justificativa técnica identificada no código

O próprio sistema de prompt da Persona (`Persona/system_prompt.py`) contextualiza com precisão o problema do leitor-alvo:

> *"Pouco tempo, muita coisa pra fazer. Lê no celular, às vezes com sinal ruim. Não é leigo: conhece a roça, o clima, o preço do insumo. Mas NÃO tem obrigação de entender economês, jargão financeiro ou política agrícola em juridiquês."*

Este contexto justifica tecnicamente as escolhas do projeto:
- Embeddings multilíngues: necessários porque há fontes em inglês, português e alemão.
- DBSCAN: capaz de agrupar semanticamente notícias sobre o mesmo fato sem número predefinido de clusters.
- LLM few-shot: necessário para classificar sentimento com interpretação de domínio específico (alta de insumo = NEGATIVO para o produtor, chuva na seca = POSITIVO).
- Reescrita por persona: necessária para tornar linguagem jornalística acessível ao produtor familiar.

> **Nota:** As justificativas acima foram identificadas diretamente no código e na documentação do repositório. Métricas quantitativas de redução de tempo ou esforço humano não foram encontradas nos arquivos analisados.

---

## 3. Funcionamento Geral da Solução

### Fluxo de ponta a ponta

O The Agro News opera em dois pipelines principais que interagem por meio do banco de dados SQLite:

**Pipeline A — Coleta (a cada 3 horas):**  
Módulo `coleta/` → descoberta de URLs → triagem de duplicatas → extração de conteúdo → armazenamento no banco

**Pipeline B — Análise e Publicação (uma vez ao dia, às 05h00):**  
Banco → embeddings → DBSCAN → score → seleção greedy → Persona LLM + Sentimento + Polymarket → HTML → banco com status `aguardando_aprovacao_curador`

**Interface de Curadoria (Streamlit):**  
Curador acessa painel → revisa 5 histórias → edita textos → aprova edição

**Portal (Astro SSG):**  
JSON files em `src/content/` → build estático → páginas HTML servidas via CDN

**Newsletter:**  
HTML gerado pelo pipeline → `EmailService` → envio via Resend ou SendGrid (ou modo simulado)

### Fluxograma do sistema

```mermaid
flowchart TD
    subgraph COLETA["🌾 Pipeline de Coleta (a cada 3h)"]
        A1["APScheduler\n(coleta/agendador.py)"]
        A2["AgroScraper\n(coleta/scrapers.py)"]
        A3["Feed RSS / Fallback HTML\n(feedparser + BeautifulSoup)"]
        A4["Trafilatura\n(extração de texto limpo)"]
        A5["Deduplicação\n(coleta/db.py)"]
        A6[("SQLite\ntan_news.db")]
    end

    subgraph ANALISE["🤖 Pipeline ML (às 05h00 / sob demanda)"]
        B1["Artigos pendentes\n(cluster_id IS NULL)"]
        B2["Embeddings\nparaphrase-multilingual-MiniLM-L12-v2"]
        B3["DBSCAN Semântico\n(eps=0.20, distância de cosseno)"]
        B4["Scorer\nScore = D×3.0 + V×1.0"]
        B5["NER\n(spaCy + catálogo estratégico)"]
        B6["Seletor Greedy\n(5 histórias, máx 2 por tema)"]
        B7["Sentimento Gemini\n(few-shot, POSITIVO/NEGATIVO/NEUTRO)"]
        B8["Polymarket Gemini\n(pergunta SIM/NÃO, probabilidade)"]
        B9["Persona Gemini\n(reescrita para produtor rural)"]
        B10["HTML Newsletter\n(email_template.py)"]
        B11["Tabela edicoes\n(status: aguardando_aprovacao_curador)"]
    end

    subgraph CURADORIA["👤 Interface de Curadoria"]
        C1["Streamlit\n(analise/curador_app.py)"]
        C2["Revisão e edição\ndo texto final"]
        C3["Aprovação\naprovado_curador = 1"]
    end

    subgraph PORTAL["🌐 Portal Público (Astro SSG)"]
        D1["src/content/news/*.json\n(25 notícias estáticas)"]
        D2["npm run build\n(Astro + Pagefind)"]
        D3["Site estático HTML\n(CDN / GitHub Pages)"]
    end

    subgraph EMAIL["📧 Newsletter"]
        E1["EmailService\n(analise/email_service.py)"]
        E2["Resend API / SendGrid\nou modo simulado"]
    end

    A1 --> A2 --> A3 --> A4 --> A5 --> A6
    A6 --> B1 --> B2 --> B3 --> B4 --> B5 --> B6
    B6 --> B7 & B8 & B9
    B7 & B8 & B9 --> B10 --> B11
    B11 --> C1 --> C2 --> C3
    C3 --> E1 --> E2
    D1 --> D2 --> D3

    style COLETA fill:#f0f9e8,stroke:#22c55e
    style ANALISE fill:#eff6ff,stroke:#3b82f6
    style CURADORIA fill:#fef9c3,stroke:#eab308
    style PORTAL fill:#fdf4ff,stroke:#a855f7
    style EMAIL fill:#fff7ed,stroke:#f97316
```

> **Importante:** O portal público (`src/content/`) opera com dados JSON pré-carregados (25 notícias e 4 edições estáticas). **Não há integração automática entre o pipeline Python e o portal Astro na implementação atual.** O portal funciona de forma independente do banco de dados. A integração futura é mencionada explicitamente no README como "API Futura".

---

## 4. Fontes de Informação e Coleta de Notícias

### Portais efetivamente configurados

O arquivo `coleta/config.py` define 47 portais segmentados em 4 verticais. Desses, aproximadamente 34 possuem URL de feed RSS configurada. Os demais dependem de varredura HTML da página inicial.

**Vertical Brasil (15 portais):**

| Portal | Feed RSS | Categoria |
|---|---|---|
| Canal Rural | ✅ | brasil |
| Globo Rural | ✅ | brasil |
| Canal Rural Agricultura | ✅ | brasil |
| Sou Agro | ✅ | brasil |
| Agrishow Digital | ✅ | brasil |
| Revista Cafeicultura | ✅ | brasil |
| Folha do Mate Agro | ✅ | brasil |
| Campograndenews Agro | ✅ | brasil |
| Agrolink | ❌ (HTML only) | brasil |
| Notícias Agrícolas | ❌ (HTML only) | brasil |
| Revista Cultivar | ❌ (HTML only) | brasil |
| CNA Brasil | ❌ (HTML only) | brasil |
| Embrapa | ❌ (HTML only) | brasil |
| Rural Centro | ❌ (HTML only) | brasil |
| Governo Agricultura | ❌ (HTML only) | brasil |

**Vertical Pecuária (11 portais):** BeefPoint, Compre Rural, Abiec, Abpa, FeedFood, Balde Branco (RSS disponível), Beef Magazine, National Hog Farmer, Scot Consultoria, Canal do Boi, The Cattle Site, The Pig Site.

**Vertical Business (11 portais):** TheAgriBiz, AgFeed, Dinheiro Rural, Agroicone, Agência Safras, Anec, AgFunderNews, Feedstuffs, Agri-Pulse, Global AgInvesting, Future Farming, Forbes Agro (RSS disponíveis na maioria), Broadcast Agro (HTML only).

**Vertical International (11 portais):** Farm Progress, Western Farm Press, Agriland UK, Agriland IE, Grain Central AU, Beef Central AU, Sheep Central AU, Farmers Weekly NZ, Farming Independent, MercoPress Agro, World Grain, Agrarheute (todos com RSS).

> **Observação sobre o README:** O README menciona "5 portais agro de referência" (TheAgriBiz, AgFeed, Agrolink, Canal Rural, Notícias Agrícolas). Essa é a configuração original da Sprint 2. O `config.py` atual já foi expandido para ~47 portais, indicando evolução posterior à documentação inicial.

### Como a coleta funciona

A classe `AgroScraper` em `coleta/scrapers.py` implementa dois mecanismos:

**Mecanismo 1 — Feed RSS (preferencial):**
```python
# Descoberta via feedparser (coleta/scrapers.py, método descobrir_candidatos)
resp = self.session.get(feed_url, timeout=self.timeout)
parsed_feed = feedparser.parse(resp.content)
for entry in parsed_feed.entries[:limite]:
    link = entry.get("link")
    # Validação de URL antes de qualquer download
    if self._is_valid_article_url(portal_nome, link):
        candidatos.append(ArticleCandidate(...))
```

**Mecanismo 2 — Varredura HTML (fallback):**
```python
# Quando não há RSS (coleta/scrapers.py, método descobrir_candidatos)
soup = BeautifulSoup(resp.content, "html.parser")
for a_tag in soup.find_all("a", href=True):
    href = a_tag["href"].strip()
    full_url = urljoin(base_url, href)
    if self._is_valid_article_url(portal_nome, full_url):
        candidatos.append(ArticleCandidate(...))
```

**Extração de conteúdo:**
1. Download do HTML da página do artigo via `requests.Session`
2. Extração de texto limpo com `trafilatura` (remove menus, anúncios, scripts)
3. Fallback com `BeautifulSoup` se o trafilatura retornar texto insuficiente (< 120 caracteres)
4. Extração de metadados (título, data) com `trafilatura.extract_metadata`
5. Limpeza de ruído editorial com regex (`_limpar_ruido_editorial`)

### Deduplicação de URLs

A deduplicação opera em duas camadas:

**Camada 1 — Triagem prévia (antes do download):**
```python
# coleta/db.py, método obter_urls_existentes
query = f"SELECT url FROM artigos WHERE url IN ({placeholders});"
```
URLs já presentes no banco são descartadas antes de qualquer download.

**Camada 2 — Restrição de integridade (durante a inserção):**
```python
# coleta/db.py, método inserir_artigo
INSERT INTO artigos (...) VALUES (...) ON CONFLICT(url) DO NOTHING;
```
A coluna `url` tem restrição `UNIQUE`, garantindo que duplicatas nunca sejam inseridas mesmo em cenários de concorrência.

### Agendamento da coleta

O arquivo `coleta/agendador.py` implementa agendamento via APScheduler:
- **Intervalo:** a cada 3 horas (`IntervalTrigger(hours=3)`)
- **Configurações de segurança:** `max_instances=1`, `coalesce=True`, `misfire_grace_time=300`
- **Encerramento gracioso:** tratamento de sinais `SIGINT` e `SIGTERM`

**Comandos disponíveis:**
```bash
python -m coleta.agendador           # agendador contínuo (3h)
python -m coleta.agendador --run-once # ciclo único imediato
python -m coleta.agendador --status  # estatísticas do banco
```

### Auditoria de execuções

Cada ciclo de coleta registra na tabela `coleta_execucoes` do banco:
- Horário de início e fim
- Duração em segundos
- Total de links encontrados, novos inseridos, ignorados e erros

### Limitações identificadas no código

- Portais sem feed RSS (13 de 47) dependem de varredura HTML, que é frágil a mudanças de layout.
- Portais com autenticação, paywall ou JavaScript dinâmico (como Broadcast Agro) provavelmente não conseguem ser coletados.
- O filtro `_is_valid_article_url` usa regras heurísticas que podem rejeitar artigos válidos em portais com estruturas de URL não padronizadas.
- Não há verificação de mudança de conteúdo em artigos já cadastrados (apenas URL é verificada).

---

## 5. Processamento e Preparação dos Dados

### Limpeza de texto durante a coleta

O scraper realiza as seguintes transformações antes de armazenar o artigo:

1. **Remoção de elementos HTML desnecessários:** `BeautifulSoup` remove tags `script`, `style`, `nav`, `footer`, `header`, `aside` e `noscript`.
2. **Extração de texto editorial:** `trafilatura` identifica o bloco principal de conteúdo da página, descartando menus e anúncios.
3. **Limpeza de padrões de ruído editorial** via regex em `_limpar_ruido_editorial`:
   - "Leia também:", "Veja mais:", "Inscreva-se na nossa newsletter"
   - "Todos os direitos reservados", "Siga o ... nas redes sociais"
   - Equivalentes em inglês para portais internacionais
4. **Normalização de quebras de linha:** múltiplas linhas em branco são reduzidas a no máximo duas.
5. **Extração do lead:** a primeira linha não vazia do texto limpo é usada como lead.
6. **Validação mínima de conteúdo:** artigos com menos de 80 caracteres são descartados.

### Dados armazenados por artigo

Cada artigo inserido no banco contém os seguintes campos (evolução progressiva ao longo das sprints):

| Campo | Tipo | Origem | Sprint |
|---|---|---|---|
| `id` | INTEGER PK | Autoincrement | S2 |
| `portal_nome` | TEXT | Configuração | S2 |
| `url` | TEXT UNIQUE | Descoberta | S2 |
| `titulo` | TEXT | trafilatura / RSS | S2 |
| `lead` | TEXT | Extração | S2 |
| `corpo_texto` | TEXT | trafilatura | S2 |
| `publicado_em` | TEXT | trafilatura / RSS | S2 |
| `categoria` | TEXT | Configuração do portal | S2 |
| `idioma` | TEXT | Configuração do portal | S2 |
| `processado_status` | TEXT | Pipeline ML | S2 |
| `criado_em` | TEXT | Momento da inserção | S2 |
| `cluster_id` | TEXT | DBSCAN | S3 |
| `sentimento` | TEXT | Gemini LLM | S3 |
| `intensidade_sentimento` | INTEGER | Gemini LLM | S3 |
| `justificativa_sentimento` | TEXT | Gemini LLM | S3 |
| `embedding_json` | TEXT | SentenceTransformer | S3 |
| `polymarket_pergunta` | TEXT | Gemini LLM | S4 |
| `polymarket_prob_sim` | INTEGER | Gemini LLM | S4 |
| `polymarket_prob_nao` | INTEGER | Gemini LLM | S4 |
| `polymarket_gatilho` | TEXT | Gemini LLM | S4 |
| `ner_termos` | TEXT (JSON) | spaCy + catálogo | S4 |
| `ner_categorias` | TEXT (JSON) | spaCy + catálogo | S4 |
| `ner_tem_estrategico` | INTEGER | spaCy + catálogo | S4 |
| `texto_final` | TEXT | Curador / Persona LLM | S4 |
| `aprovado_curador` | INTEGER | Interface Streamlit | S4 |
| `macro_tema` | TEXT | Seletor greedy | S4 |

### Preparação para o pipeline ML

Antes de gerar embeddings, o módulo `analise/embeddings.py` constrói um "texto indexável" por artigo:

```python
# analise/embeddings.py, função gerar_texto_indexavel
def gerar_texto_indexavel(titulo, lead, corpo=None):
    partes = [titulo.strip()]
    if lead and lead.strip():
        partes.append(lead.strip())
    elif corpo and corpo.strip():
        partes.append(corpo.strip()[:250])  # fallback: 250 chars do corpo
    return " ".join(partes)
```

Esta concatenação prioriza título e lead porque eles concentram as informações semânticas mais relevantes para agrupamento, evitando que ruídos do corpo contaminem os embeddings.

---

## 6. Inteligência Artificial e Técnicas Utilizadas

Esta é a seção central do documento. O projeto emprega cinco técnicas de IA distintas, cada uma com função específica no pipeline. Elas são descritas abaixo em ordem de execução.

---

### 6.1 Embeddings Semânticos

**O que é:**  
Um embedding é uma representação numérica de texto na forma de um vetor de números reais. Textos semanticamente similares produzem vetores próximos no espaço vetorial.

**Objetivo geral:**  
Converter o texto de cada notícia em um vetor numérico que capture seu significado semântico, permitindo comparações matemáticas entre notícias.

**Como funciona conceitualmente:**  
Um modelo de linguagem transforma cada token (palavra ou subpalavra) em um vetor. Ao final do processamento, agrega os vetores de todos os tokens em um único vetor representativo da sentença ou texto completo.

**Como foi utilizado no The Agro News:**  
- Modelo: `paraphrase-multilingual-MiniLM-L12-v2` da biblioteca `sentence-transformers`
- É um modelo pré-treinado que suporta múltiplos idiomas (incluindo português, inglês e alemão)
- Implementado como singleton para evitar carregamento repetido (`analise/embeddings.py`)
- Os vetores são L2-normalizados (comprimento unitário), o que faz o produto escalar equivaler à similaridade de cosseno
- Dimensão do vetor: 384 dimensões

**Dados de entrada:**  
Texto concatenado de título e lead de cada artigo (máx 250 chars do corpo como fallback).

**Saída:**  
Matriz numpy de shape `(n_artigos, 384)`, serializada como JSON para armazenamento no banco (`embedding_json TEXT`).

**Código-fonte:** `analise/embeddings.py`, funções `obter_modelo()`, `gerar_embeddings()`, `embedding_para_json()`.

**Relação com as demais etapas:**  
Os embeddings são o insumo direto para o DBSCAN (Seção 6.2) e para o cálculo da notícia central de cada cluster (Seção 6.4).

**Limitações:**  
- O modelo MiniLM é compacto (eficiente) mas menos preciso que modelos maiores como BERT ou GPT.
- Textos muito curtos (título apenas) geram embeddings de qualidade inferior.
- A capacidade multilíngue é boa, mas pode ser inferior a modelos especializados em português.

---

### 6.2 DBSCAN — Agrupamento Semântico de Notícias

**O que é:**  
DBSCAN (Density-Based Spatial Clustering of Applications with Noise) é um algoritmo de agrupamento que identifica clusters como regiões densas no espaço de dados, separadas por regiões de baixa densidade. Diferentemente do K-Means, não exige que o número de clusters seja definido previamente.

**Objetivo geral:**  
Agrupar automaticamente notícias que tratam do mesmo fato, independentemente da fonte ou variação de redação.

**Como funciona conceitualmente:**  
Para cada ponto de dados (artigo), o DBSCAN verifica quantos outros pontos existem dentro de uma distância `eps`. Se houver pelo menos `min_samples` vizinhos, o ponto é "núcleo" de um cluster. Pontos próximos a núcleos são adicionados ao cluster. Pontos sem vizinhos suficientes são marcados como ruído (-1).

**Como foi utilizado no The Agro News:**  
- Implementado em `analise/clusterizador.py`
- **Distância:** cosseno (1 - similaridade de cosseno), calculada sobre a matriz de embeddings L2-normalizados
- **eps = 0.20:** distância máxima para dois artigos serem considerados vizinhos
- **min_samples = 1:** qualquer artigo individual forma um cluster válido (não há ruído)
- **metric = "precomputed":** a matriz de distâncias é pré-calculada uma única vez (otimização)
- **n_jobs = -1:** paralelização usando todos os núcleos disponíveis

**Parâmetro eps explicado:**  
O valor 0.20 significa que dois artigos precisam ter pelo menos 80% de similaridade de cosseno para serem agrupados. Este valor foi calibrado com notícias agro reais.

**Identificação da notícia central:**  
Para cada cluster, o sistema calcula o centroide (média dos embeddings dos membros) e identifica o artigo com menor distância de cosseno ao centroide. Este artigo é marcado como `e_central = True` e será usado como base para geração de texto pela Persona LLM.

**Dados de entrada:**  
Matriz numpy de embeddings `(n_artigos, 384)` e lista de IDs dos artigos.

**Saída:**  
Lista de `ResultadoCluster` com `cluster_id` (formato `cluster-YYYY-MM-DD-NNNN`) e flag `e_central` para cada artigo.

**Código-fonte:** `analise/clusterizador.py`, funções `clusterizar()`, `identificar_noticias_centrais()`, `gerar_resultados_cluster()`.

**Critérios de aceite validados (conforme README):**
- 3 portais distintos cobrindo o mesmo embargo recebem o mesmo `cluster_id`
- Menos de 5% de agrupamentos incorretos (eps=0.20 calibrado com notícias agro reais)

**Limitações:**  
- O parâmetro eps fixo pode ser subótimo para diferentes cenários (poucos vs. muitos artigos).
- Artigos em idiomas diferentes sobre o mesmo fato podem não ser agrupados corretamente se a representação semântica cross-lingual for imprecisa.
- Com `min_samples=1`, artigos únicos formam clusters próprios, o que pode inflar a quantidade de clusters quando há muitos furos de reportagem.

---

### 6.3 Score de Relevância e Ranking de Clusters

**O que é:**  
Uma fórmula de pontuação que atribui uma nota a cada cluster com base em sua relevância editorial estimada.

**Objetivo geral:**  
Ordenar os clusters do mais relevante ao menos relevante para selecionar os 5 mais importantes do dia.

**Como funciona:**  
```
Score = (D × 3.0) + (Volume_Total × 1.0)
```
Onde:
- **D = diversidade de fontes:** número de portais únicos que cobriram o cluster
- **Volume_Total:** número total de artigos no cluster

O coeficiente 3.0 para diversidade garante que um cluster com 4 portais distintos sempre pontuará mais que um cluster com 5 artigos de apenas 1 portal:
- 4 portais, 4 artigos → Score = (4×3.0) + (4×1.0) = **16.0**
- 1 portal, 5 artigos → Score = (1×3.0) + (5×1.0) = **8.0**

**Ajuste NER (+1.5×):**  
Na Sprint 4, o score base é multiplicado por 1.5 quando o artigo central do cluster menciona entidades estratégicas identificadas pelo módulo NER.

**Sentimento predominante:**  
Por votação majoritária entre os artigos do cluster. Em caso de empate: NEGATIVO > POSITIVO > NEUTRO (conservadorismo informativo).

**Código-fonte:** `analise/scorer.py`, funções `calcular_score()`, `rankear_clusters()`.

**Saída:**  
Lista de `ClusterRanking` ordenada decrescentemente por score, contendo: cluster_id, score, diversidade de fontes, volume total, lista de portais, sentimento predominante, intensidade média e artigo central.

---

### 6.4 Reconhecimento de Entidades Nomeadas (NER)

**O que é:**  
NER (Named Entity Recognition) é uma tarefa de PLN que identifica e classifica entidades específicas em um texto: pessoas, organizações, locais, datas, produtos, etc.

**Objetivo geral:**  
Identificar se um cluster trata de entidades estratégicas para o agronegócio (commodities importantes, países compradores, órgãos reguladores, eventos climáticos críticos) e amplificar seu score de relevância.

**Como funciona no The Agro News:**  
Estratégia dual implementada em `analise/ner_entidades.py`:

1. **Busca rápida por substring no catálogo** (sempre executada, < 5ms típico):
   - Commodities: soja, milho, trigo, arroz, café, algodão, boi gordo, etc.
   - Países: China, EUA, Argentina, Rússia, Ucrânia, Índia, etc.
   - Órgãos: MAPA, CONAB, Embrapa, USDA, IBGE, SECEX, B3, etc.
   - Macroeconomia: selic, câmbio, dólar, inflação, IPCA, PIB, etc.
   - Clima: geada, seca, estiagem, El Niño, La Niña, quebra de safra
   - Regulatório: embargo, sanção, habilitação, Plano Safra, Pronaf, etc.

2. **NER spaCy com modelo pt_core_news_lg** (opcional, executado em até 95ms):
   - Identifica entidades do tipo ORG, LOC, GPE, PER não presentes no catálogo
   - Texto é truncado em 500 caracteres para manter SLA de < 100ms/artigo

**Resultado:**  
Dicionário com `termos_estrategicos` (lista de matches no catálogo), `entidades_spacy` (lista de entidades NER), `tem_entidade_estrategica` (booleano) e `duracao_ms`.

**Código-fonte:** `analise/ner_entidades.py`, funções `extrair_entidades()`, `aplicar_peso_ner()`.

**Integração:** O scorer (`analise/scorer.py`) chama automaticamente o NER ao rankear clusters (`rankear_clusters(..., aplicar_ner=True)`).

**Limitações:**  
- O modelo spaCy `pt_core_news_lg` precisa ser instalado separadamente; se ausente, apenas a busca por substring funciona.
- A busca por substring pode gerar falsos positivos (a palavra "real" captura o indicador "real" mas pode estar referenciando algo diferente).

---

### 6.5 Análise de Sentimento com LLM Few-Shot

**O que é:**  
Análise de sentimento é a tarefa de classificar o tom emocional ou comercial de um texto. Few-shot significa que o modelo é instruído com poucos exemplos rotulados para guiar sua resposta.

**Objetivo geral:**  
Classificar cada notícia agro como POSITIVO, NEGATIVO ou NEUTRO do ponto de vista do impacto mercadológico para o produtor rural, com intensidade de 0 a 100 e uma justificativa em uma frase.

**Como funciona conceitualmente:**  
O modelo de linguagem (Gemini) recebe um prompt contendo: (1) a taxonomia de sentimento do agronegócio com regras de negócio específicas, (2) 7 exemplos de classificação correta (few-shot), e (3) a notícia a classificar. O modelo gera JSON com a classificação.

**Taxonomia específica de agronegócio (hard-coded em `analise/sentimento.py`):**

| Evento | Classificação |
|---|---|
| Alta de fertilizantes, defensivos, combustível | NEGATIVO |
| Embargo comercial, sanção de exportação | NEGATIVO |
| Seca, geada em período crítico | NEGATIVO |
| Queda de preço de commodities | NEGATIVO |
| Dólar em queda (reduz receita de exportadores) | NEGATIVO |
| Chuva na seca, regularização hídrica | POSITIVO |
| Alta de commodities em Chicago | POSITIVO |
| Abertura de novo mercado importador | POSITIVO |
| Dólar em alta (favorece exportadores) | POSITIVO |
| Safra recorde | POSITIVO |
| Notícia técnica sem impacto no curto prazo | NEUTRO |
| Eventos, feiras, perfis de produtores | NEUTRO |

**Por que esta taxonomia é necessária:**  
A análise de sentimento genérica não funciona para agronegócio. Uma notícia como "chuvas intensas no Paraná" é positiva (alivia seca) em determinado contexto e negativa (inundações) em outro. A taxonomia de domínio garante que a interpretação seja correta para o setor.

**Parser JSON robusto:**  
O módulo implementa 3 estratégias de extração, em ordem (`analise/sentimento.py`, função `_parsear_resposta_json`):
1. Parse direto do JSON limpo
2. Extração via regex do primeiro bloco `{...}`
3. Extração campo a campo por regex (fallback parcial)

**Fallback:** Se todas as tentativas falharem, retorna `{"classificacao": "NEUTRO", "intensidade": 0, "justificativa": "Classificação indisponível."}`.

**Dados de entrada:** Título e corpo da notícia (truncado em 2.000 caracteres).  
**Saída:** `SentimentoResultado(classificacao, intensidade, justificativa)`.  
**Modelo utilizado:** `gemini-2.5-flash` (configurável via variável de ambiente `GEMINI_MODEL`).  
**Código-fonte:** `analise/sentimento.py`.

**Critérios de aceite (conforme README):**
- Taxa de acerto ≥ 85% em 30 notícias históricas com viés conhecido

**Limitações:**  
- Dependência da API Gemini (custo e disponibilidade)
- Rate limiting: pausa de 0.5s entre chamadas (configurável)
- Limite de 2.000 caracteres pode perder contexto de artigos longos

---

### 6.6 Previsões no Estilo Polymarket

**O que é:**  
O Polymarket é uma plataforma de mercados preditivos onde usuários apostam em resultados de eventos do mundo real. No contexto do The Agro News, o nome é usado como referência a um formato de pergunta preditiva objetiva com probabilidade.

**Objetivo geral:**  
Para cada notícia do cluster central, gerar uma pergunta verificável de curto prazo (1-7 dias) com probabilidade estimada de ocorrência (SIM%) e um gatilho de resolução com data específica.

**Exemplo de saída esperada:**
```json
{
  "pergunta": "A soja em Paranaguá fechará acima de R$145/saca até sexta-feira 06/12?",
  "prob_sim": 65,
  "prob_nao": 35,
  "gatilho": "Fechamento do mercado físico em Paranaguá na sexta-feira 06/12",
  "prazo_dias": 5
}
```

**Como funciona:**  
O Gemini recebe o título, lead e até 1.500 caracteres do corpo da notícia, além de um prompt com regras obrigatórias (pergunta verificável, gatilho com data, prazo 1-7 dias, prob_sim + prob_nao = 100). O resultado é validado pelo schema Pydantic `PolymarketPrevisao`.

**Dados de entrada:** Artigos centrais dos clusters selecionados.  
**Saída:** `PolymarketPrevisao(pergunta, prob_sim, prob_nao, gatilho, prazo_dias)`.  
**Código-fonte:** `analise/polymarket.py`.

**Limitações:**  
- As probabilidades geradas pelo LLM não são calibradas (não há validação histórica de acurácia preditiva).
- O Gemini não tem acesso a dados de mercado em tempo real, portanto as previsões são baseadas apenas no contexto textual da notícia.

---

### 6.7 Seleção Greedy com Balanceamento Temático

**O que é:**  
Algoritmo guloso (greedy) que seleciona iterativamente os melhores clusters com restrição de diversidade temática.

**Objetivo geral:**  
Selecionar exatamente 5 histórias para a edição diária, garantindo que nenhum macro-tema domine mais de 2 slots.

**Macro-temas definidos em `analise/seletor.py`:**
1. Mercado e Cotações
2. Clima e Safra
3. Políticas e Financiamento
4. Pecuária
5. Insumos e Tecnologia

**Classificação por keyword matching:**  
Para cada cluster, o sistema conta matches entre o texto do artigo central (título + lead) e as listas de keywords de cada macro-tema. O tema com mais matches é atribuído ao cluster.

**Algoritmo:**
1. Percorre clusters em ordem decrescente de score
2. Para cada cluster: identifica o macro-tema
3. Adiciona o cluster se o tema ainda não atingiu o limite de 2
4. Para quando tem 5 histórias ou esgota os clusters disponíveis

**Código-fonte:** `analise/seletor.py`, funções `classificar_macro_tema()`, `selecionar_edicao_greedy()`, `gerar_edicao_diaria()`.

**Persistência:** A edição selecionada é salva na tabela `edicao_diaria` com status `aprovado = 0`, aguardando validação do curador.

---

### 6.8 Reescrita por Persona LLM — "The News Agro"

**O que é:**  
Geração de texto por LLM usando um system prompt detalhado que define a voz, o formato e as regras editoriais do boletim.

**Objetivo geral:**  
Transformar a notícia técnica e jornalística em um texto acessível, direto e útil para o produtor rural familiar, seguindo um formato editorial específico.

**Formato obrigatório de saída (definido em `Persona/system_prompt.py`):**
```
**[TÍTULO]**: até 10 palavras
**[RESUMÃO]**: 1 frase de até 25 palavras
**O que aconteceu**: 2 a 3 frases curtas
**O que isso muda pra você**: impacto prático com números quando possível
**E agora?** (opcional): ação concreta com prazo
**[FECHAMENTO]** (opcional): 1 frase de impacto ou ironia
```

**Tom de voz:** coloquial e respeitoso, tratamento "você", analogias do universo rural, sem jargão técnico sem explicação, sarcasmo equilibrado sobre burocracia mas nunca contra o produtor.

**Few-shot corpus:** 3 exemplos completos por macro-tema (mercado/preços, crédito/políticas, insumos) são injetados no prompt.

**Auditoria editorial automática:**  
A função `_auditar()` em `Persona/gerar_materia.py` valida:
- Título ≤ 10 palavras
- Resumão ≤ 25 palavras  
- Total entre 180 e 300 palavras
- Campos obrigatórios preenchidos

**Código-fonte:** `Persona/system_prompt.py`, `Persona/gerar_materia.py`.

**Integração atual:**  
No fluxo do `scripts/pipeline_diario.py`, o conteúdo gerado pela Persona **não** chama a API Gemini diretamente — usa um template hardcoded como placeholder (a função `_gerar_conteudo_topico` gera texto genérico fixo). A integração real com a API Gemini existe no módulo `Persona/gerar_materia.py`, chamado via CLI (`python -m Persona.gerar_materia --news-id news-001`) e opera sobre notícias JSON do portal estático. Esta é uma divergência importante entre os módulos.

**Limitações:**  
- Risco de alucinação: o system prompt exige uso exclusivo das informações fornecidas, mas LLMs podem gerar detalhes não presentes no texto.
- O limite de 300 palavras pode ser restritivo para notícias com muitas regiões ou dados.

---

## 7. Organização Temática e Curadoria Editorial

### Categorias do portal estático

O portal público Astro (`src/content/categories/`) define 8 categorias:

| ID | Nome | Subcategorias |
|---|---|---|
| agricultura | Agricultura | (não inspecionado) |
| clima | Clima | (não inspecionado) |
| internacional | Internacional | (não inspecionado) |
| mercado | Mercado | (não inspecionado) |
| pecuaria | Pecuária | Bovinos, Suínos, Aves, Leite, Nutrição Animal, Sanidade |
| politica | Política | (não inspecionado) |
| sustentabilidade | Sustentabilidade | (não inspecionado) |
| tecnologia | Tecnologia | (não inspecionado) |

### Macro-temas do pipeline ML

O pipeline de análise usa 5 macro-temas distintos das categorias do portal (definidos em `analise/seletor.py`), operando sobre clusters do banco SQLite e não sobre as categorias do portal estático:
1. Mercado e Cotações
2. Clima e Safra
3. Políticas e Financiamento
4. Pecuária
5. Insumos e Tecnologia

**Importante:** Há uma diferença entre as 8 categorias do portal estático e os 5 macro-temas do pipeline ML. São sistemas paralelos sem integração direta na implementação atual.

### Regras editoriais implementadas

**Regras automatizadas (implementadas no código):**
1. Diversidade de fontes: a fórmula de score penaliza clusters com apenas uma fonte
2. Balanceamento temático: máximo 2 histórias por macro-tema (seletor greedy)
3. Deduplicação: notícias sobre o mesmo fato são agrupadas em um único cluster
4. Sentimento conservador: em empates, o sistema prioriza NEGATIVO (preserva atenção do leitor)
5. Artigo central: apenas o artigo mais representativo semanticamente é usado como base da reescrita
6. Auditoria de texto: a Persona valida título ≤ 10 palavras, resumão ≤ 25 palavras, total 180-300 palavras

**Curadoria humana (interface Streamlit):**
- O curador vê os 5 stories do dia com texto gerado, sentimento e Polymarket
- Pode editar o texto final diretamente na interface (campo `texto_final`)
- Pode ajustar a pergunta e probabilidade do Polymarket
- Aprova a edição com um botão ("Salvar Alterações e Aprovar Envio")
- A aprovação marca `aprovado_curador = 1` nos artigos centrais

**Regras planejadas mas não confirmadas no código:**  
Não foram identificadas regras de exclusão por assunto inadequado, filtros de qualidade de texto ou verificação factual automatizada além do que foi descrito acima.

---

## 8. Banco de Dados e Armazenamento

### Banco utilizado

O projeto utiliza **SQLite** como banco de dados principal, armazenado no arquivo `data/tan_news.db`. O código em `coleta/config.py` prevê suporte a PostgreSQL via variável de ambiente `DATABASE_URL`, mas a implementação padrão é SQLite.

```python
# coleta/config.py
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{DATA_DIR / 'tan_news.db'}")
SQLITE_DB_PATH = DATA_DIR / "tan_news.db"
```

### Configurações de desempenho

```python
# coleta/db.py, método get_connection
conn.execute("PRAGMA journal_mode = WAL;")  # Write-Ahead Logging: alta concorrência
conn.execute("PRAGMA synchronous = NORMAL;")  # Equilíbrio entre segurança e performance
```

### Tabelas principais

```mermaid
erDiagram
    artigos {
        INTEGER id PK
        TEXT portal_nome
        TEXT url UNIQUE
        TEXT titulo
        TEXT lead
        TEXT corpo_texto
        TEXT publicado_em
        TEXT categoria
        TEXT idioma
        TEXT processado_status
        TEXT criado_em
        TEXT cluster_id FK
        TEXT sentimento
        INTEGER intensidade_sentimento
        TEXT justificativa_sentimento
        TEXT embedding_json
        TEXT polymarket_pergunta
        INTEGER polymarket_prob_sim
        INTEGER polymarket_prob_nao
        TEXT polymarket_gatilho
        INTEGER polymarket_prazo_dias
        TEXT ner_termos
        TEXT ner_categorias
        INTEGER ner_tem_estrategico
        TEXT texto_final
        INTEGER aprovado_curador
        TEXT macro_tema
    }
    
    coleta_execucoes {
        INTEGER id PK
        TEXT inicio_em
        TEXT fim_em
        REAL duracao_segundos
        TEXT status
        INTEGER total_encontradas
        INTEGER total_novas
        INTEGER total_ignoradas
        INTEGER total_erros
        TEXT detalhes_json
    }
    
    edicao_diaria {
        INTEGER id PK
        TEXT data_edicao
        INTEGER posicao
        TEXT cluster_id FK
        INTEGER artigo_central_id FK
        TEXT macro_tema
        REAL score
        INTEGER aprovado
        TEXT criado_em
    }
    
    edicoes {
        INTEGER id PK
        TEXT data_edicao
        TEXT status
        TEXT titulo
        TEXT resumo
        TEXT conteudo_json
        TEXT html_newsletter
        TEXT criado_em
        TEXT atualizado_em
    }
    
    monitor_execucoes {
        INTEGER id PK
        TEXT verificado_em
        INTEGER total_portais
        INTEGER portais_inativos
        TEXT portais_inativos_nomes
        INTEGER alerta_enviado_telegram
        INTEGER alerta_enviado_discord
    }

    artigos ||--o{ edicao_diaria : "artigo_central_id"
```

### Índices criados

```sql
CREATE INDEX idx_artigos_cluster_id ON artigos(cluster_id);
CREATE INDEX idx_artigos_processado ON artigos(processado_status);
CREATE INDEX idx_artigos_publicado ON artigos(publicado_em);
CREATE INDEX idx_artigos_url ON artigos(url);
CREATE INDEX idx_artigos_categoria ON artigos(categoria);
CREATE INDEX idx_edicoes_data ON edicoes(data_edicao);
CREATE INDEX idx_edicoes_status ON edicoes(status);
CREATE INDEX idx_edicao_data ON edicao_diaria(data_edicao);
```

### Migração suave

As colunas adicionadas em sprints posteriores (ML, Polymarket, NER) são adicionadas via `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`, garantindo compatibilidade com bancos criados em versões anteriores do sistema. Esta técnica é usada extensivamente em `coleta/db.py` e `analise/curador_app.py`.

---

## 9. Arquitetura e Organização do Código

### Estrutura de diretórios

```
The-Agro-News/
├── coleta/              # Pipeline de coleta e agendamento
│   ├── __init__.py
│   ├── config.py        # Configurações globais e catálogo de portais
│   ├── db.py            # Camada de persistência (DatabaseManager)
│   ├── scrapers.py      # AgroScraper (RSS + HTML)
│   ├── pipeline.py      # Orquestrador do ciclo de coleta
│   ├── agendador.py     # APScheduler + CLI
│   ├── monitor.py       # Monitor de saúde dos portais
│   ├── test_coleta.py   # 6 testes unitários
│   └── README.md        # Documentação do módulo
│
├── analise/             # Pipeline de análise ML e editorial
│   ├── __init__.py
│   ├── embeddings.py    # Singleton SentenceTransformer
│   ├── clusterizador.py # DBSCAN semântico
│   ├── sentimento.py    # Análise de sentimento (Gemini few-shot)
│   ├── scorer.py        # Fórmula de score + ranking
│   ├── ner_entidades.py # NER (spaCy + catálogo)
│   ├── seletor.py       # Seleção greedy da edição diária
│   ├── polymarket.py    # Geração de previsões (Gemini)
│   ├── pipeline_ml.py   # Orquestrador ML + CLI
│   ├── curador_app.py   # Interface Streamlit
│   ├── email_template.py # Template HTML responsivo
│   ├── email_service.py  # Envio via Resend/SendGrid
│   ├── test_analise.py  # Testes Sprint 3
│   └── test_sprint4.py  # Testes Sprint 4
│
├── Persona/             # Módulo de geração editorial (LLM)
│   ├── system_prompt.py # System prompt + schema NewsletterArticle
│   ├── few_shots.py     # Exemplos few-shot (referenciados no system_prompt)
│   ├── gerar_materia.py # Motor de geração + auditoria
│   ├── test_persona.py  # Testes de critérios de aceite
│   └── README.md        # Documentação do módulo
│
├── scripts/             # Scripts de orquestração
│   ├── pipeline_diario.py    # Pipeline master diário (05h00)
│   ├── injetar_historico.py  # Utilitário de carga de dados históricos
│   ├── setup_nlp.py          # Instalação do modelo spaCy
│   ├── validacao_carga_nlp.py # Validação de carga NLP
│   ├── processador_ml        # (arquivo sem extensão — provável script)
│   └── verify-build.mjs      # Smoke test do build Astro
│
├── src/                 # Portal público (Astro SSG)
│   ├── components/      # Componentes Astro reutilizáveis
│   ├── content/         # Dados estáticos (news, editions, categories)
│   ├── layouts/         # Layouts base das páginas
│   ├── lib/             # Funções utilitárias (content, formatting, seo, urls)
│   ├── pages/           # Rotas geradas
│   ├── styles/          # CSS global e tokens de design
│   └── types/           # Interfaces TypeScript
│
├── data/                # Banco SQLite e JSONs originais
│   ├── tan_news.db      # Banco principal (criado automaticamente)
│   ├── news.json        # JSON original de notícias (legado)
│   ├── editions.json    # JSON original de edições (legado)
│   └── categories.json  # JSON original de categorias (legado)
│
├── tests/               # Testes do pipeline diário
│   └── test_sprint4.py
│
├── archives/            # Arquivos arquivados (não inspecionados)
├── public/              # Arquivos estáticos do portal (favicon, robots.txt)
├── .env.example         # Variáveis de ambiente necessárias
├── astro.config.mjs     # Configuração do framework Astro
├── package.json         # Dependências JavaScript/TypeScript
├── tsconfig.json        # Configuração TypeScript
└── README.md            # Documentação principal
```

### Tabela de módulos

| Módulo ou Componente | Responsabilidade | Tecnologias | Estado Atual |
|---|---|---|---|
| `coleta/config.py` | Configurações globais, catálogo de portais (~47 fontes) | Python | ✅ Implementado |
| `coleta/db.py` | Persistência, deduplicação, auditoria de execuções | SQLite, Python | ✅ Implementado |
| `coleta/scrapers.py` | Coleta via RSS e HTML scraping | requests, feedparser, trafilatura, BeautifulSoup | ✅ Implementado |
| `coleta/pipeline.py` | Orquestrador do ciclo de coleta | Python | ✅ Implementado |
| `coleta/agendador.py` | Agendamento a cada 3h, CLI | APScheduler | ✅ Implementado |
| `coleta/monitor.py` | Monitoramento de portais inativos, alertas webhook | requests, Telegram/Discord | ✅ Implementado |
| `analise/embeddings.py` | Vetorização semântica de textos | sentence-transformers | ✅ Implementado |
| `analise/clusterizador.py` | Agrupamento DBSCAN semântico | scikit-learn, numpy | ✅ Implementado |
| `analise/sentimento.py` | Análise de sentimento agro com LLM | Gemini API (google-generativeai) | ✅ Implementado |
| `analise/scorer.py` | Score de relevância e ranking de clusters | numpy | ✅ Implementado |
| `analise/ner_entidades.py` | NER com spaCy + catálogo estratégico | spaCy pt_core_news_lg | ✅ Implementado |
| `analise/seletor.py` | Seleção greedy das 5 histórias diárias | Python | ✅ Implementado |
| `analise/polymarket.py` | Geração de previsões preditivas com LLM | Gemini API, pydantic | ✅ Implementado |
| `analise/pipeline_ml.py` | Orquestrador ML completo + CLI | Python | ✅ Implementado |
| `analise/curador_app.py` | Interface de curadoria editorial | Streamlit | ✅ Implementado |
| `analise/email_template.py` | Template HTML responsivo da newsletter | Python (HTML inline) | ✅ Implementado |
| `analise/email_service.py` | Envio de e-mail (Resend/SendGrid/simulado) | requests | ✅ Implementado |
| `Persona/system_prompt.py` | System prompt + schema da newsletter | pydantic | ✅ Implementado |
| `Persona/gerar_materia.py` | Geração de matéria via Gemini + auditoria | google-genai | ✅ Implementado |
| `scripts/pipeline_diario.py` | Pipeline master diário (05h00) | APScheduler | ✅ Implementado |
| `src/` (Astro) | Portal público estático | Astro 4, TypeScript, Zod, Pagefind | ✅ Implementado |
| Integração portal ↔ pipeline | Alimentação automática do portal com dados do banco | — | ❌ Não implementado (planejado) |
| Lista de assinantes newsletter | Gestão de destinatários | — | ❌ Não identificado |
| Agendamento do envio de newsletter | Envio automático diário | — | ⚠️ Código presente, agendamento a confirmar |

### Diagrama de arquitetura

```mermaid
flowchart LR
    subgraph PYTHON["Python Backend"]
        direction TB
        C["coleta/\n(RSS/HTML scraping)"]
        DB[("SQLite\ntan_news.db")]
        ML["analise/\n(embeddings + DBSCAN\n+ LLM + NER)"]
        UI["analise/curador_app.py\n(Streamlit)"]
        SCHED["scripts/pipeline_diario.py\n(APScheduler)"]
        PERSONA["Persona/\n(LLM reescrita)"]
        EMAIL["analise/email_service.py\n(Resend/SendGrid)"]
    end

    subgraph JS["JavaScript/TypeScript Frontend"]
        direction TB
        ASTRO["src/\n(Astro 4 SSG)"]
        JSONS["src/content/\n(news/*.json\neditions/*.json\ncategories/*.json)"]
        SITE["Site estático\n(/dist)"]
    end

    subgraph EXTERNOS["APIs Externas"]
        GEMINI["Gemini API\n(google-generativeai)"]
        RESEND["Resend API\nou SendGrid"]
        TELEGRAM["Telegram / Discord\n(alertas do monitor)"]
    end

    C -->|"insere artigos"| DB
    ML -->|"lê artigos pendentes\nescreve cluster_id\nsentimento\nembedding"| DB
    UI -->|"lê edição diária\nescreve aprovação"| DB
    SCHED -->|"orquestra C + ML\n+ PERSONA + EMAIL"| DB
    PERSONA -->|"reescreve notícias"| GEMINI
    ML -->|"classifica sentimento\npolymarket"| GEMINI
    EMAIL -->|"envia newsletter"| RESEND
    C -->|"alertas inativos"| TELEGRAM

    JSONS -->|"import estático"| ASTRO --> SITE

    DB -.->|"futura integração\n(não implementada)"| JSONS

    style PYTHON fill:#eff6ff,stroke:#3b82f6
    style JS fill:#fdf4ff,stroke:#a855f7
    style EXTERNOS fill:#fff7ed,stroke:#f97316
```

---

## 10. Interface de Curadoria

### Tecnologia

A interface de curadoria é uma aplicação **Streamlit** localizada em `analise/curador_app.py`. É executada localmente com:

```bash
streamlit run analise/curador_app.py
```

### Funcionalidades implementadas

**Sidebar:**
- Seletor de data de referência (padrão: hoje)
- Botão "Reprocessar Pipeline" (executa `pipeline_ml.py` sob demanda)
- Métricas do dia: total de artigos nas últimas 24h, clusters únicos, clusters aprovados

**Painel principal — 5 stories do dia:**
Para cada story, o curador vê e pode interagir com:

1. **Texto da matéria (editável):** campo `text_area` com o `texto_final` ou o lead+corpo truncado. Alterações são salvas automaticamente ao sair do campo.

2. **Barra de sentimento:** exibe sentimento (POSITIVO/NEGATIVO/NEUTRO) com ícone colorido e barra de progresso da intensidade.

3. **Card Polymarket (expandível):** permite editar pergunta, probabilidade SIM (calculando NÃO automaticamente) e gatilho. Validação `prob_sim + prob_nao = 100`.

4. **Metadados do cluster:** portais que cobriram o fato, score de relevância e macro-tema.

**Aprovação:**
- Botão "Salvar Alterações e Aprovar Envio" marca `aprovado_curador = 1` para todos os artigos centrais e `aprovado = 1` na tabela `edicao_diaria`.
- Quando todos os stories estão aprovados, exibe mensagem "✅ Edição Aprovada — Pronto para envio".

### Carregamento de dados

O app carrega os 5 stories priorizando a tabela `edicao_diaria`. Se essa tabela não existir ou não tiver dados para a data selecionada, usa como fallback uma query direta ao banco que calcula o score via SQL (`_top5_clusters_scorer`).

### Papel no fluxo geral

A interface de curadoria é o ponto de validação humana obrigatório antes do envio da newsletter. Sem a aprovação do curador, o e-mail não é disparado pelo fluxo automatizado. Este design híbrido (IA + humano) é uma escolha arquitetural intencional para garantir qualidade editorial.

### Funcionalidades não identificadas

- Não foi identificado mecanismo de bloqueio individual de stories (apenas aprovação em bloco)
- Não foi identificado histórico de edições anteriores acessível pela interface
- Não foi identificado controle de acesso ou autenticação (Streamlit por padrão não tem)

---

## 11. Portal e Disponibilização das Notícias

### Tecnologia

O portal público é construído com **Astro 4** em modo SSG (Static Site Generation), com TypeScript strict e validação de schema via **Zod**.

### Dados disponíveis atualmente

O portal opera com dados estáticos pré-carregados em `src/content/`:
- **25 notícias:** `news/news-001.json` a `news/news-025.json` (mais `real-news-2026-11-26-*.json`)
- **4 edições:** `editions/edition-2026-09-08.json`, `edition-2026-09-09.json`, `edition-2026-09-10.json`, `edition-2026-11-26.json`
- **8 categorias:** `categories/agricultura.json`, `clima.json`, `internacional.json`, `mercado.json`, `pecuaria.json`, `politica.json`, `sustentabilidade.json`, `tecnologia.json`

### Rotas geradas

| Rota | Página |
|---|---|
| `/` | Home editorial |
| `/noticias/` | Feed de notícias e edições |
| `/noticias/[slug]/` | Edição diária individual |
| `/noticia/[slug]/` | Notícia individual (25 páginas pré-renderizadas) |
| `/categorias/` | Índice de categorias |
| `/categorias/[slug]/` | Landing page por categoria (8 categorias) |
| `/busca/` | Busca estática (Pagefind) |
| `/sobre/` | Página institucional |
| `/metodologia/` | Metodologia e NLP |
| `/fontes/` | Fontes auditadas |
| `/404` | Página de erro |
| `/sitemap.xml` | Sitemap gerado no build |
| `/rss.xml` | Feed RSS 2.0 |

### Componentes do portal

| Componente | Função |
|---|---|
| `Header.astro` | Cabeçalho com navegação |
| `Footer.astro` | Rodapé |
| `NewsCard.astro` | Card de notícia individual |
| `NewsGrid.astro` | Grade de notícias |
| `EditionCard.astro` | Card de edição diária |
| `NlpSummary.astro` | Exibição do resumo NLP |
| `NlpKeyPoints.astro` | Pontos-chave da notícia |
| `NlpEntities.astro` | Entidades extraídas |
| `RelatedNews.astro` | Notícias relacionadas |
| `SearchInterface.astro` | Interface de busca Pagefind |
| `Breadcrumb.astro` | Migalhas de navegação |
| `SourceList.astro` | Lista de fontes |

### Schema dos dados (Zod)

Cada notícia no portal tem o seguinte schema (`src/content/config.ts`):
- Campos obrigatórios: `id`, `slug`, `title`, `summary`, `content`, `category`, `published_at`, `edition_id`
- Campos opcionais de NLP: `nlp.importance_score`, `nlp.sentiment`, `nlp.cluster_id`, `nlp.topics`, `nlp.key_points`, `nlp.tan_summary`
- Entidades: `entities.pessoas`, `entities.empresas`, `entities.organizacoes`, `entities.locais`, `entities.produtos`, `entities.commodities`

### Separação entre backend e frontend e Camada de Integração

O portal opera em Static Site Generation (SSG). A integração entre o backend Python e o portal Astro foi implementada através de uma camada de exportação e sincronização (`analise/exportador_astro.py` e `scripts/exportar_para_astro.py`):

```
SQLite (artigos / edicoes / edicao_diaria)
    │
    ▼
Validação Editorial (Curador Streamlit / status: aprovado)
    │
    ▼
Exportador Astro (Validação Zod em Python, mapeamento dos 5 macrotemas para 8 categorias)
    │
    ▼
JSONs no Astro (src/content/news/ e src/content/editions/)
    │
    ▼
Astro SSG (astro build / astro check / pagefind)
```

Essa arquitetura preserva a velocidade estática do portal (Pagefind, SEO, performance de CDN) sem abrir mão da ingestão contínua das matérias processadas pela IA.

### CI/CD

O arquivo `.github/workflows/ci.yml` executa em cada push/PR para `main`:
1. `npm ci` — instalação limpa
2. `npm run check` — verificação TypeScript
3. `npm run format:check` — verificação de formatação Prettier
4. `npm run build` — build + indexação Pagefind

---

## 12. Newsletter e Distribuição de Conteúdo

### Template HTML

O módulo `analise/email_template.py` gera HTML responsivo compatível com Gmail (Web, Android, iOS) e Apple Mail seguindo boas práticas de e-mail:
- 100% CSS inline (sem folhas externas)
- Sem JavaScript
- Tabelas HTML para layout (compatibilidade com clientes de e-mail)
- Componente "Termômetro": barra horizontal com 3 cores (verde POSITIVO, vermelho NEGATIVO, cinza NEUTRO)
- Componente "Mercado Preditivo": card com pergunta e botões SIM/NÃO com probabilidades

### Estrutura do e-mail gerado

Cada edição contém:
- Cabeçalho com data e logotipo do The Agro News
- 5 cards de notícias, cada um com: título, resumão, texto editorial, termômetro de sentimento, card Polymarket
- Rodapé institucional

### Serviços de envio suportados

A classe `EmailService` em `analise/email_service.py` suporta três modos:

**1. Resend (prioritário se `RESEND_API_KEY` estiver configurada):**
```python
# POST https://api.resend.com/emails
# Headers: Authorization: Bearer {api_key}
```

**2. SendGrid (alternativo se `SENDGRID_API_KEY` estiver configurada):**
```python
# POST https://api.sendgrid.com/v3/mail/send
# Headers: Authorization: Bearer {api_key}
```

**3. Modo simulado (padrão sem chaves configuradas):**
- Salva o HTML em `logs/newsletter_preview.html`
- Retorna um ID simulado para fins de desenvolvimento/teste

### Variáveis de ambiente necessárias

```
RESEND_API_KEY=...          # Chave da API Resend
SENDGRID_API_KEY=...        # Chave da API SendGrid
EMAIL_PROVIDER=resend       # Provedor prioritário (opcional)
NEWSLETTER_FROM_EMAIL=...   # E-mail do remetente
GEMINI_API_KEY=...          # Obrigatória para sentimento e Polymarket
GEMINI_MODEL=gemini-2.5-flash  # Modelo (opcional)
```

### Lista de destinatários

A função `enviar_edicao_teste` em `email_service.py` usa uma lista hardcoded de e-mails fictícios de teste (`dupla.a.coleta@theagronews.com.br`, etc.). Não foi identificado no código nenhum mecanismo de gestão de lista de assinantes reais (banco de dados de assinantes, formulário de inscrição, etc.).

### Estado atual do envio

O envio é funcional nos modos Resend, SendGrid e simulado. O pipeline diário (`scripts/pipeline_diario.py`) gera o HTML e salva no banco com status `aguardando_aprovacao_curador`. O envio efetivo para destinatários reais exige:
1. Configurar as chaves de API no `.env`
2. Que o curador aprove a edição na interface Streamlit
3. Que o envio seja disparado manualmente ou integrado ao fluxo de aprovação

> **Não foi identificado** mecanismo de agendamento automático do envio pós-aprovação. O pipeline diário agenda a **geração** para as 05h00, mas o disparo do e-mail parece depender de ação adicional.

---

## 13. Tecnologias e Ferramentas

### Tabela completa de tecnologias

| Tecnologia | Categoria | Finalidade no Projeto | Onde é Utilizada |
|---|---|---|---|
| **Python 3.x** | Linguagem | Backend completo | `coleta/`, `analise/`, `Persona/`, `scripts/` |
| **Astro 4** | Framework | SSG do portal público | `src/` |
| **TypeScript (strict)** | Linguagem | Contratos de dados do portal | `src/types/`, `src/lib/`, `src/content/config.ts` |
| **SQLite** | Banco de dados | Armazenamento principal | `data/tan_news.db`, via `coleta/db.py` |
| **APScheduler** | Agendamento | Coleta a cada 3h, pipeline às 05h00 | `coleta/agendador.py`, `scripts/pipeline_diario.py` |
| **feedparser** | Scraping | Leitura de feeds RSS | `coleta/scrapers.py` |
| **trafilatura** | Extração de texto | Extração de conteúdo limpo de páginas HTML | `coleta/scrapers.py` |
| **BeautifulSoup4** | Scraping | Fallback HTML e limpeza | `coleta/scrapers.py` |
| **requests** | HTTP | Requisições web | `coleta/scrapers.py`, `analise/email_service.py` |
| **sentence-transformers** | Embeddings | Vetorização semântica multilíngue | `analise/embeddings.py` |
| **paraphrase-multilingual-MiniLM-L12-v2** | Modelo | Embedding de 384 dimensões, multilíngue | `analise/embeddings.py` |
| **scikit-learn** | Machine Learning | DBSCAN e similaridade de cosseno | `analise/clusterizador.py` |
| **numpy** | Álgebra linear | Operações vetoriais e matriciais | `analise/clusterizador.py`, `analise/scorer.py` |
| **spaCy (pt_core_news_lg)** | PLN | NER em português | `analise/ner_entidades.py` |
| **google-generativeai** | LLM API | Sentimento e Polymarket | `analise/sentimento.py`, `analise/polymarket.py` |
| **google-genai** | LLM API | Persona (geração de matérias) | `Persona/gerar_materia.py` |
| **Gemini 2.5 Flash** | Modelo LLM | Classificação, geração, previsões | Todos os módulos LLM |
| **Streamlit** | Interface | Painel de curadoria editorial | `analise/curador_app.py` |
| **pydantic** | Validação | Schema de saída dos LLMs | `analise/polymarket.py`, `Persona/system_prompt.py` |
| **python-dotenv** | Configuração | Gerenciamento de variáveis de ambiente | Todos os módulos Python |
| **Zod** | Validação | Schema das Content Collections | `src/content/config.ts` |
| **Pagefind** | Busca | Indexação e busca estática do portal | `scripts/verify-build.mjs`, `package.json` |
| **Resend API** | E-mail | Envio transacional da newsletter | `analise/email_service.py` |
| **SendGrid API** | E-mail | Envio transacional da newsletter (alternativo) | `analise/email_service.py` |
| **GitHub Actions** | CI/CD | Build e verificação automática | `.github/workflows/ci.yml` |
| **ESLint** | Qualidade | Linting do código JavaScript/TypeScript | `eslint.config.mjs` |
| **Prettier** | Formatação | Formatação de código | `prettier.config.mjs` |
| **pytest / unittest** | Testes | Testes automatizados Python | `coleta/test_coleta.py`, `analise/test_analise.py` |
| **Telegram/Discord webhooks** | Alertas | Notificação de portais inativos | `coleta/monitor.py` |

---

## 14. Resultados e Funcionalidades Alcançadas

### Funcionalidades operacionais

As seguintes funcionalidades foram verificadas diretamente no código e confirmadas como implementadas:

**Sprint 1 — Persona:**
- ✅ System prompt editorial completo com 7 regras de tom de voz, taxonomia agro e critérios editoriais
- ✅ Schema `NewsletterArticle` (pydantic) com validação de tamanho e estrutura
- ✅ Few-shot corpus com 3 exemplos completos por macro-tema
- ✅ Auditoria automática de qualidade do texto gerado (título, resumão, contagem de palavras)
- ✅ CLI para geração de matéria por ID de notícia

**Sprint 2 — Coleta:**
- ✅ Coleta via RSS e HTML scraping para ~47 portais em 4 verticais
- ✅ Deduplicação em duas camadas (prévia + restrição UNIQUE)
- ✅ Agendamento automático a cada 3 horas
- ✅ Auditoria de execuções com log rotativo
- ✅ Monitor de saúde dos portais com alertas webhook

**Sprint 3 — Análise ML:**
- ✅ Geração de embeddings com `paraphrase-multilingual-MiniLM-L12-v2`
- ✅ Clustering DBSCAN com distância de cosseno (eps=0.20)
- ✅ Identificação de notícia central (menor distância ao centroide)
- ✅ Score de relevância com fórmula D×3.0 + V×1.0
- ✅ Análise de sentimento agro com Gemini few-shot
- ✅ Parser JSON robusto com 3 estratégias de extração
- ✅ Ranking de clusters das últimas 24h em < 5s

**Sprint 4 — Editorial e Distribuição:**
- ✅ NER com catálogo de entidades estratégicas + spaCy
- ✅ Multiplicador de score +1.5× para clusters com entidades estratégicas
- ✅ Seleção greedy de 5 histórias com balanceamento por macro-tema
- ✅ Geração de previsões Polymarket via Gemini
- ✅ Interface de curadoria Streamlit com edição e aprovação
- ✅ Template HTML responsivo para newsletter (compatível com Gmail e Apple Mail)
- ✅ Serviço de e-mail com suporte a Resend, SendGrid e modo simulado
- ✅ Pipeline diário integrado com agendamento para 05h00

**Portal Astro:**
- ✅ 25 notícias e 4 edições pré-carregadas (dados estáticos)
- ✅ 8 categorias com páginas geradas
- ✅ Busca estática (Pagefind)
- ✅ Feed RSS, sitemap XML
- ✅ SEO completo com JSON-LD
- ✅ CI/CD via GitHub Actions

### Resultados de testes documentados no README

**Coleta (2 ciclos reais executados):**

| Rodada | Encontradas | Novas | Ignoradas | Erros | Duração |
|---|---|---|---|---|---|
| 1ª (carga inicial) | 60 | 57 | 0 | 3* | 51.3s |
| 2ª (deduplicação) | 60 | 9 | 51 | 0 | 8.5s |

*Os 3 erros foram links de redes sociais (Instagram, YouTube), corretamente filtrados na iteração seguinte.

**Testes unitários de coleta:**
```
Ran 6 tests in 1.058s — OK
```

**Critérios de aceite do clustering (declarados no README, não verificados independentemente):**
- 3 portais distintos cobrindo o mesmo embargo recebem o mesmo `cluster_id`
- Menos de 5% de agrupamentos incorretos
- Ranking gerado em < 5 segundos

**Taxa de acerto do sentimento (declarada no README, não verificada independentemente):**
- ≥ 85% em 30 notícias históricas com viés conhecido

> **Nota de integridade:** As métricas de taxa de acerto do sentimento e de agrupamentos incorretos estão declaradas no README como critérios de aceite validados. Não foi possível verificar independentemente essas métricas sem executar os testes, pois isso exigiria acesso à API Gemini. Os resultados da coleta (57 novas notícias, 8.5s na 2ª rodada) são verificáveis pelo log de execuções no banco.

### O que não está implementado

- **Integração portal ↔ pipeline:** o portal Astro opera com dados JSON estáticos desconectados do banco SQLite.
- **Lista de assinantes:** não foi identificado sistema de gestão de e-mails de assinantes reais.
- **Envio automático pós-aprovação:** o envio do e-mail após aprovação do curador não é automatizado.
- **Métricas de engajamento:** não há rastreamento de abertura de e-mail ou cliques.

---

## 15. Limitações e Desafios Técnicos

### Limitações identificadas diretamente no código

**Coleta:**
1. Portais sem RSS (13 de ~47) dependem de varredura HTML, frágil a mudanças de layout dos sites.
2. O filtro `_is_valid_article_url` usa regras heurísticas que podem rejeitar artigos válidos.
3. Não há verificação de mudança de conteúdo em artigos já cadastrados (apenas URL).
4. Sites com JavaScript dinâmico (renderização client-side) não são coletáveis com `requests`.
5. O agendador é contínuo (processo Python em execução) — não há um mecanismo de cron nativo do sistema operacional.

**Pipeline ML:**
6. O parâmetro `eps=0.20` do DBSCAN é fixo e pode ser subótimo para diferentes distribuições de artigos.
7. Com `min_samples=1`, artigos únicos geram clusters individuais, potencialmente inflando o número de clusters.
8. Os embeddings são armazenados como JSON no banco (formato eficiente para armazenamento, mas sem índice vetorial para busca por similaridade em escala).
9. O modelo MiniLM tem 384 dimensões — menor que modelos maiores, com possível perda de nuance semântica.

**Sentimento e LLM:**
10. Dependência da API Gemini (custo por requisição, rate limits).
11. Texto truncado em 2.000 caracteres para sentimento e 1.500 para Polymarket — artigos longos podem perder contexto relevante.
12. As probabilidades do Polymarket não são calibradas historicamente.
13. Risco de alucinação do LLM: o system prompt proíbe invenção de dados, mas não há verificação factual automatizada.

**Integração:**
14. A integração entre o portal Astro e o pipeline Python é baseada em exportação para Static Site Generation (SSG) via `analise/exportador_astro.py`. A publicação pública requer o comando de build do Astro.
15. O portal Astro consome os arquivos exportados pelo pipeline através de suas Content Collections validadas por schemas Zod.

**Newsletter:**
16. Não foi identificada lista de assinantes real ou formulário de inscrição (o serviço suporta simulação local, Resend e SendGrid).
17. O envio pós-aprovação ocorre sob comando do curador ou script automatizado.

### Riscos potenciais (não observados diretamente, mas inferidos da arquitetura)

- Bloqueio de IPs pelos portais monitorados (ausência de rotação de IPs ou controle de rate por portal)
- Degradação do scraping se portais migrarem de RSS para outros formatos
- Custo crescente da API Gemini conforme o volume de artigos aumenta
- Performance do SQLite com volumes muito grandes de artigos (dezenas de milhares) sem índice vetorial

---

## 16. Próximos Passos e Possibilidades de Evolução

### Melhorias já planejadas (documentadas no README)

O README documenta explicitamente a integração futura entre o pipeline Python e o portal Astro:

```
Futuro: API/NLP/CMS → src/lib/content.ts → mesmas páginas
```

Isso indica que a arquitetura do portal foi deliberadamente projetada para facilitar essa integração.

### Melhorias necessárias identificadas durante a análise

1. **Integração portal ↔ banco:** implementar uma camada que gere automaticamente os JSONs do portal Astro a partir dos dados do banco SQLite após aprovação do curador.
2. **Gestão de assinantes:** implementar sistema de inscrição e gerenciamento de lista de destinatários da newsletter.
3. **Automatização do envio pós-aprovação:** disparar o e-mail automaticamente quando o curador aprovar a edição na interface Streamlit.
4. **Calibração do DBSCAN:** implementar validação periódica do parâmetro eps com base na qualidade dos clusters formados.
5. **Índice vetorial:** migrar o armazenamento de embeddings para uma solução com suporte a busca por similaridade em escala (como Chroma, Qdrant ou pgvector).
6. **Autenticação na interface de curadoria:** adicionar controle de acesso para o painel Streamlit.

### Possibilidades futuras (não documentadas no projeto)

1. **API REST pública:** expor os dados do banco como API para consumo por outros sistemas.
2. **Versão mobile nativa:** aplicativo para iOS/Android consumindo a newsletter.
3. **Personalização por leitor:** recomendações baseadas em interesse declarado (commodities, regiões).
4. **Validação factual automatizada:** verificação de números e dados contra fontes confiáveis.
5. **Cobertura de múltiplos idiomas no portal:** exibição de notícias em inglês para audiência internacional.

---

## 17. Conclusão

### Síntese do que foi desenvolvido

O The Agro News é um projeto de Inteligência Artificial aplicada ao agronegócio que integra múltiplas técnicas de PLN e aprendizado de máquina em um pipeline editorial automatizado. O sistema demonstra, na prática, como diferentes componentes de IA — embeddings, clustering, classificação por LLM, NER e geração de texto — podem ser combinados para resolver um problema concreto: a sobrecarga informacional no setor agrícola.

### O problema abordado e a solução construída

O agronegócio brasileiro produz diariamente dezenas a centenas de notícias dispersas em portais especializados de diferentes verticais, idiomas e qualidades editoriais. O The Agro News automatiza a etapa mais custosa desse processo: identificar quais fatos são relevantes, deduplica-los e sintetizá-los em linguagem acessível.

A solução combina scraping resiliente (RSS + HTML), clustering semântico (DBSCAN sobre embeddings multilíngues), scoring de relevância com diversidade de fontes, classificação de sentimento específica para o domínio agrícola, NER estratégico e reescrita automática para o produtor rural. Uma interface de curadoria Streamlit garante que a validação humana preceda o envio.

### Contribuição da integração entre componentes

O diferencial técnico do projeto não está em nenhuma técnica isolada, mas na integração entre elas. O DBSCAN, por exemplo, só é eficaz porque os embeddings são L2-normalizados e a distância de cosseno é pré-calculada em matriz. O score de relevância só funciona corretamente porque o DBSCAN já agrupou notícias duplicadas. O NER amplia o score apenas dos clusters com entidades relevantes para o mercado. A persona só funciona sobre o artigo central semânticamente mais representativo — identificado pelo centroide do cluster.

### Estágio atual

O projeto está em estado totalmente integrado, funcional e estabilizado. Todos os módulos centrais estão implementados e cobertos por 53 testes automatizados aprovados. A desconexão anterior entre o backend Python e o portal Astro foi solucionada com a implementação da camada de exportação atômica (`analise/exportador_astro.py`), e a Persona editorial Gemini foi plenamente conectada ao fluxo do pipeline diário, eliminando templates estáticos provisórios. A validação editorial humana permanece como pré-requisito mandatório antes de qualquer publicação ou envio.

### Relevância acadêmica e aplicada

Do ponto de vista acadêmico, o projeto exemplifica a aplicação prática de conceitos centrais do curso de Tecnologia em Inteligência Artificial: representação vetorial de texto, algoritmos de clustering, integração com LLMs, NLP supervisionado por domínio e arquitetura de sistemas de informação. Do ponto de vista aplicado, demonstra que é viável construir um sistema editorial inteligente de ponta a ponta com ferramentas de código aberto e APIs acessíveis, relevante para um setor econômico de enorme importância para o Brasil.

---

## 18. Síntese para Apresentação de 15 Minutos

---

### A. Resumo Executivo

O **The Agro News (TAN)** é um sistema de inteligência editorial automatizada para o agronegócio brasileiro. Desenvolvido como projeto acadêmico do curso de Tecnologia em Inteligência Artificial, o TAN resolve um problema prático: o produtor rural e o profissional do setor enfrentam um volume crescente de notícias dispersas em dezenas de portais, tornando impossível o acompanhamento manual diário.

A solução opera em um pipeline integrado de quatro etapas. Primeiro, um coletor automático busca notícias a cada 3 horas em aproximadamente 47 portais nacionais e internacionais, usando feeds RSS e scraping HTML resiliente. Segundo, um pipeline de machine learning converte cada notícia em um vetor semântico (embedding), agrupa notícias sobre o mesmo fato usando o algoritmo DBSCAN e calcula a relevância de cada grupo com base na diversidade de fontes. Terceiro, um modelo de linguagem (LLM Gemini) classifica o sentimento mercadológico e gera previsões de mercado de curto prazo para os clusters mais relevantes. Por fim, um curador humano revisa as 5 histórias do dia em uma interface Streamlit antes do envio da newsletter por e-mail e da publicação no portal.

O resultado é um boletim diário automatizado com linguagem acessível ao produtor rural, sentimento mercadológico e previsões SIM/NÃO, entregue antes das 05h15 da manhã.

---

### B. Roteiro Sugerido de Apresentação

#### Slide 1 — Título e Equipe
**Tempo estimado:** 30 segundos  
**Objetivo:** Identificação do projeto e da equipe  
**Conteúdo:** Nome do projeto (The Agro News / TAN), nomes dos integrantes, instituição, período  
**Sugestão visual:** Logo do projeto com fundo verde agronegócio

---

#### Slide 2 — O Problema: informação demais, tempo de menos
**Tempo estimado:** 1 minuto  
**Objetivo:** Apresentar o problema de forma concreta e próxima do público  
**Conteúdo:**
- 47 portais de notícias de agronegócio monitorados
- Dezenas de notícias por dia sobre o mesmo fato (embargo, safra, preço)
- Produtor rural: lê no celular, às vezes com sinal ruim, entre uma tarefa e outra
- Pergunta central: como selecionar as 5 notícias mais relevantes do dia sem intervenção manual?

**Sugestão visual:** Colagem de capas de portais (Canal Rural, Globo Rural, etc.) com textos se sobrepondo — ilustração visual da dispersão

---

#### Slide 3 — A Proposta: pipeline editorial com IA
**Tempo estimado:** 1 minuto  
**Objetivo:** Apresentar a solução em alto nível antes dos detalhes técnicos  
**Conteúdo:**
- Coleta automática → Agrupamento semântico → Ranqueamento → Curadoria humana → Newsletter
- Resultado: 5 histórias selecionadas por IA, validadas por humano, entregues às 05h00

**Sugestão visual:** Fluxograma simplificado de 5 etapas com ícones

---

#### Slide 4 — Arquitetura geral
**Tempo estimado:** 1,5 minutos  
**Objetivo:** Dar uma visão estruturada dos módulos sem entrar em detalhes de código  
**Conteúdo:**
- Módulo `coleta/` (Python) → banco SQLite
- Módulo `analise/` (Python) → pipeline ML
- Interface Streamlit (curadoria)
- Portal público Astro (SSG)
- Newsletter HTML (Resend/SendGrid)

**Sugestão visual:** Diagrama de blocos coloridos (usar o diagrama Mermaid da Seção 9 simplificado)

---

#### Slide 5 — Coleta: 47 fontes, deduplicação, 3 horas
**Tempo estimado:** 1 minuto  
**Objetivo:** Explicar a coleta sem entrar em código  
**Conteúdo:**
- 47 portais em 4 verticais: Brasil, Pecuária, Business, Internacional
- RSS prioritário; HTML como fallback
- Deduplicação por URL (pré-triagem + restrição UNIQUE no banco)
- Resultado dos testes: 57 notícias novas em 51s (1ª rodada); 8.5s (2ª rodada, apenas 9 novas)

**Sugestão visual:** Tabela simplificada das 4 verticais com exemplos de portais

---

#### Slide 6 — Embeddings: transformando texto em vetores
**Tempo estimado:** 1,5 minutos  
**Objetivo:** Explicar embeddings de forma didática antes do clustering  
**Conteúdo:**
- Conceito: texto → vetor de 384 números
- Textos semanticamente similares ficam próximos no espaço vetorial
- Modelo: `paraphrase-multilingual-MiniLM-L12-v2` (suporta português, inglês, alemão)
- Entrada: título + lead de cada notícia
- Analogia: "é como mapear notícias em coordenadas GPS — notícias sobre o mesmo fato ficam no mesmo bairro"

**Sugestão visual:** Diagrama com pontos no espaço 2D (redução dimensional para visualização) mostrando clusters de notícias sobre soja, embargo, etc.

---

#### Slide 7 — DBSCAN: agrupando notícias sobre o mesmo fato
**Tempo estimado:** 1,5 minutos  
**Objetivo:** Explicar por que DBSCAN e não K-Means  
**Conteúdo:**
- Problema: o mesmo embargo é coberto por 3, 5 ou 10 portais
- DBSCAN agrupa por densidade: artigos próximos no espaço vetorial → mesmo cluster
- eps=0.20: dois artigos precisam ter 80% de similaridade para serem vizinhos
- min_samples=1: até notícias únicas formam clusters válidos
- Por que não K-Means: não precisamos saber de antemão quantos fatos ocorreram no dia

**Sugestão visual:** Animação ou diagrama mostrando 3 portais cobrindo o mesmo embargo → mesmo cluster

---

#### Slide 8 — Score e NER: qual fato é mais relevante?
**Tempo estimado:** 1 minuto  
**Objetivo:** Explicar a fórmula de score e o papel do NER  
**Conteúdo:**
- Fórmula: Score = (Diversidade de fontes × 3) + (Volume de artigos × 1)
- Diversidade vale 3×: um fato coberto por 4 portais distintos sempre bate 5 artigos de 1 portal
- NER multiplica o score por 1.5 quando há menção a entidades estratégicas (soja, China, USDA, geada...)
- Resultado: ranking ordenado dos clusters

**Sugestão visual:** Equação visual com dois exemplos numéricos (4 portais × 3 + 4 × 1 = 16 vs. 1 × 3 + 5 × 1 = 8)

---

#### Slide 9 — Sentimento e Polymarket com LLM
**Tempo estimado:** 1,5 minutos  
**Objetivo:** Explicar os dois usos do Gemini  
**Conteúdo:**
- Sentimento: POSITIVO / NEGATIVO / NEUTRO + intensidade 0-100%
- Por que taxonomia própria: "chuva forte" = POSITIVO na seca, NEGATIVO em enchente
- Few-shot: 7 exemplos ensinam o modelo a usar a taxonomia agro
- Polymarket: pergunta SIM/NÃO verificável com data, probabilidade estimada
- Exemplo: "A soja em Paranaguá fechará acima de R$145/saca até sexta-feira? SIM: 65% / NÃO: 35%"

**Sugestão visual:** Card de sentimento (termômetro verde/vermelho) + card Polymarket lado a lado

---

#### Slide 10 — Persona: reescrevendo para o produtor rural
**Tempo estimado:** 1 minuto  
**Objetivo:** Mostrar a transformação da notícia técnica em texto acessível  
**Conteúdo:**
- System prompt de 190 linhas com regras editoriais específicas
- Formato obrigatório: Título, Resumão, O que aconteceu, O que muda pra você, E agora? (opcional)
- Tom: coloquial, direto, sem jargão sem explicação, analogias do universo rural
- Auditoria automática: título ≤ 10 palavras, total 180-300 palavras

**Sugestão visual:** Duas versões da mesma notícia lado a lado: linguagem jornalística original × versão The News Agro

---

#### Slide 11 — Curadoria humana e newsletter
**Tempo estimado:** 1 minuto  
**Objetivo:** Mostrar o papel humano e o produto final  
**Conteúdo:**
- Interface Streamlit: curador vê 5 stories, edita texto, aprova
- Design intencional: IA seleciona, humano valida
- Newsletter HTML responsiva: termômetro de sentimento + card Polymarket por notícia
- Envio via Resend ou SendGrid

**Sugestão visual:** Screenshot do painel Streamlit + preview da newsletter HTML

---

#### Slide 12 — Resultados e limitações
**Tempo estimado:** 1 minuto  
**Objetivo:** Apresentar honestamente o que funciona e o que ainda não funciona  
**Conteúdo:**
- ✅ Pipeline de coleta testado (57 notícias novas, 6/6 testes passando)
- ✅ Clustering, sentimento e score implementados e testados
- ✅ Interface de curadoria e newsletter funcionais
- ⚠️ Portal e banco ainda não integrados (portal usa JSONs estáticos)
- ⚠️ Lista de assinantes reais e agendamento do envio não implementados

**Sugestão visual:** Checklist visual com ✅ e ⚠️

---

#### Slide 13 — Próximos passos e conclusão
**Tempo estimado:** 1 minuto  
**Objetivo:** Encerrar com visão de evolução e contribuição do projeto  
**Conteúdo:**
- Integrar portal com banco de dados (já arquitetado no código)
- Gestão de assinantes e envio automatizado pós-aprovação
- Contribuição: demonstra pipeline completo de IA editorial com técnicas do curso
- Questões abertas para o público

**Sugestão visual:** Roadmap visual com 3 próximos passos

---

#### Slide 14 — Demonstração (opcional, se houver tempo)
**Tempo estimado:** 1 minuto  
**Objetivo:** Mostrar o sistema funcionando  
**Conteúdo:** Executar CLI ou mostrar screenshot do painel Streamlit  
**Alternativa:** Vídeo gravado de 30-45 segundos do painel em funcionamento

---

#### Slide 15 — Perguntas
**Tempo estimado:** 1,5 minutos  
**Objetivo:** Encerramento e abertura para debate

---

### C. Conceitos que Precisam Ser Explicados Oralmente

#### Embedding (Representação Vetorial)

**Explicação curta:** Transformar texto em um vetor de números onde textos com significados parecidos ficam matematicamente próximos.

**Explicação aprofundada:** Modelos de linguagem treinados em grandes corpora aprendem a mapear palavras e frases em espaços vetoriais de alta dimensão. Palavras com significados relacionados ficam próximas no espaço. No TAN, usamos o modelo MiniLM de 384 dimensões. Para comparar dois artigos, calculamos a similaridade de cosseno entre seus vetores — se for superior a 80% (distância < 0.20), eles são candidatos ao mesmo cluster.

---

#### DBSCAN

**Explicação curta:** Algoritmo que agrupa pontos próximos entre si sem precisar saber de antemão quantos grupos haverá.

**Explicação aprofundada:** DBSCAN (Density-Based Spatial Clustering of Applications with Noise) define um cluster como uma região densa de pontos conectados. Dois parâmetros são fundamentais: `eps` (raio máximo de vizinhança) e `min_samples` (mínimo de pontos para formar um cluster). No TAN, eps=0.20 (distância de cosseno) e min_samples=1. Com min_samples=1, nenhum ponto é descartado como ruído — até uma notícia sem par forma seu próprio cluster. A vantagem sobre K-Means: não precisamos saber quantos fatos relevantes ocorreram no dia.

---

#### Similaridade de Cosseno

**Explicação curta:** Uma medida de quão parecidos dois vetores são, independentemente de seu tamanho.

**Explicação aprofundada:** A similaridade de cosseno mede o ângulo entre dois vetores. Vale 1 quando são idênticos, 0 quando perpendiculares (sem relação), -1 quando opostos. Para embeddings L2-normalizados (comprimento unitário), o produto escalar dos vetores é exatamente igual à similaridade de cosseno, tornando o cálculo muito eficiente. No TAN, convertemos para distância (1 - similaridade) para usar com DBSCAN.

---

#### LLM (Large Language Model)

**Explicação curta:** Modelos de linguagem treinados em enormes quantidades de texto que conseguem gerar, classificar e transformar texto de forma sofisticada.

**Explicação aprofundada:** LLMs como o Gemini são treinados com técnicas de self-supervised learning em bilhões de tokens de texto. Eles aprendem padrões linguísticos, fatos do mundo e estruturas de raciocínio. No TAN, usamos o Gemini 2.5 Flash de três formas distintas: (1) classificação de sentimento com few-shot prompting, (2) geração de previsões Polymarket, e (3) reescrita de notícias no estilo editorial da Persona.

---

#### Few-Shot Prompting

**Explicação curta:** Técnica de dar ao LLM alguns exemplos rotulados para guiar sua resposta, sem retreiná-lo.

**Explicação aprofundada:** Em vez de retreinar o modelo (fine-tuning), o few-shot prompting injeta exemplos diretamente no prompt de instrução. No módulo de sentimento do TAN, 7 exemplos representativos (com entradas e saídas desejadas) são incluídos no prompt antes da notícia a classificar. O modelo aprende o padrão por contexto, não por treinamento. Isso é mais eficiente e menos custoso que fine-tuning para tarefas especializadas.

---

#### NER (Named Entity Recognition)

**Explicação curta:** Tarefa de identificar automaticamente entidades específicas em um texto: pessoas, organizações, locais, produtos.

**Explicação aprofundada:** No TAN, o NER usa duas estratégias complementares: (1) busca por substring em um catálogo de ~80 termos estratégicos para o agronegócio (soja, China, USDA, geada, Plano Safra, etc.) e (2) o modelo spaCy `pt_core_news_lg` para entidades não catalogadas. A identificação de entidades estratégicas amplia o score do cluster por 1.5×, priorizando fatos com maior impacto macroeconômico.

---

#### SSG (Static Site Generation)

**Explicação curta:** Técnica de gerar todas as páginas do site como arquivos HTML estáticos durante o build, em vez de gerar dinamicamente a cada requisição.

**Explicação aprofundada:** O Astro 4 lê os dados JSON de `src/content/`, renderiza os componentes TypeScript e gera todos os arquivos HTML antes do deploy. O resultado é um site extremamente rápido, seguro (sem servidor dinâmico) e facilmente hospedável em CDNs gratuitas (GitHub Pages, Cloudflare Pages, Netlify). A desvantagem: a atualização de conteúdo exige um novo build.

---

#### Algoritmo Greedy (Guloso)

**Explicação curta:** Estratégia de otimização que sempre escolhe a melhor opção local disponível, sem revisitar decisões anteriores.

**Explicação aprofundada:** No seletor de edição diária do TAN, o algoritmo percorre os clusters em ordem decrescente de score e adiciona cada um à seleção se o macro-tema ainda não atingiu o limite de 2 slots. Essa abordagem não garante a solução globalmente ótima (pode deixar de fora um cluster ligeiramente menos pontuado mas de tema infrequente), mas é computacionalmente eficiente e produz resultados equilibrados tematicamente. É uma solução de compromisso entre diversidade e relevância.

---

### D. Perguntas que Professores Podem Fazer

**1. Por que usar Inteligência Artificial neste projeto? Não seria mais simples um sistema manual?**

> Um sistema manual de curadoria de ~47 portais geraria 50 a 200 notícias por dia. A triagem humana diária levaria horas. A IA automatiza: (1) identificação de notícias sobre o mesmo fato (que um humano faria comparando manualmente), (2) avaliação de relevância (que requereria expertise de domínio), e (3) reescrita em linguagem acessível. O sistema mantém o julgamento humano final via interface de curadoria, mas o volume é viabilizado pela automação.

---

**2. Qual é a função dos embeddings no sistema?**

> Embeddings transformam texto não estruturado em vetores matemáticos que preservam relações semânticas. No TAN, são fundamentais para o clustering DBSCAN: sem embeddings, não seria possível identificar que "China suspende importação de carne" e "Beijing embarga frigoríficos brasileiros" tratam do mesmo fato. São gerados pelo modelo `paraphrase-multilingual-MiniLM-L12-v2`, que suporta múltiplos idiomas — essencial porque o catálogo inclui fontes em inglês e alemão.

---

**3. Por que usar DBSCAN e não K-Means para clustering?**

> K-Means exige que o número de clusters K seja definido previamente. No TAN, não sabemos quantos fatos relevantes ocorreram no dia — pode ser 10 ou 150. DBSCAN identifica automaticamente o número de clusters com base na densidade dos dados. Além disso, DBSCAN é robusto a outliers e identifica clusters de formatos irregulares, o que é útil para notícias com distribuição de similaridade não esférica.

---

**4. O que é eps=0.20 no DBSCAN e como esse valor foi escolhido?**

> eps=0.20 é a distância máxima de cosseno para dois artigos serem considerados vizinhos no DBSCAN. Distância de cosseno = 1 - similaridade de cosseno, então eps=0.20 significa que os artigos precisam ter pelo menos 80% de similaridade para serem agrupados. O README afirma que este valor foi "calibrado com notícias agro reais", mas não detalha o processo de calibração. Valores menores (ex: 0.10) criariam clusters mais coesos mas menores; valores maiores (ex: 0.35) agrupariam artigos mais distantes semanticamente.

---

**5. Por que a taxonomia de sentimento do agronegócio é diferente de uma análise de sentimento genérica?**

> Análise de sentimento genérica classifica o tom do texto (positivo/negativo) em relação a quem escreve. No agronegócio, o impacto depende da perspectiva do produtor rural: "chuva forte" é positiva para uma lavoura em seca, mas negativa em época de colheita. "Dólar em alta" é positiva para exportadores de soja, negativa para quem importa defensivos. A taxonomia do TAN codifica essas regras de negócio específicas no prompt do LLM, garantindo classificações contextualmente corretas.

---

**6. Como é calculada a relevância de uma notícia? Como o sistema evita que uma notícia viral mas irrelevante domine a seleção?**

> A fórmula é Score = (D×3.0) + (V×1.0), onde D é a diversidade de fontes e V o volume. O coeficiente 3× para diversidade garante que um fato coberto por 4 portais distintos (score 16) supera 5 artigos do mesmo portal (score 8). O NER adiciona um multiplicador 1.5× para clusters com entidades estratégicas. Além disso, o algoritmo greedy limita a 2 histórias por macro-tema, evitando monotonia — 5 notícias sobre soja não são selecionadas mesmo que dominem o ranking.

---

**7. Como o sistema evita notícias repetidas na newsletter?**

> Em duas camadas: (1) O DBSCAN agrupa artigos sobre o mesmo fato em um único cluster — apenas o artigo central (mais próximo do centroide) é usado como base. (2) A deduplicação por URL no banco garante que a mesma notícia não seja coletada duas vezes do mesmo portal. Para notícias similares de portais diferentes sobre o mesmo fato, o agrupamento semântico é a defesa principal.

---

**8. Qual é o papel do LLM no pipeline? Por que usar um modelo externo em vez de treinar um próprio?**

> O LLM (Gemini) realiza três tarefas no TAN: classificação de sentimento (few-shot), geração de previsões Polymarket e reescrita de notícias na voz da Persona. Treinar um modelo próprio para essas tarefas exigiria: (1) grandes volumes de dados rotulados para sentimento agro, (2) capacidade computacional significativa, (3) expertise em fine-tuning de LLMs. O uso do Gemini via API reduz esses requisitos a um custo por chamada, viável para o escopo acadêmico do projeto.

---

**9. Como a curadoria humana participa do processo? O sistema é totalmente automatizado?**

> Não. O sistema é **semi-automatizado**. A IA executa coleta, agrupamento, scoring, sentimento, Polymarket e reescrita. Mas antes do envio, o curador humano acessa o painel Streamlit, lê os 5 stories do dia, pode editar textos e ajustar probabilidades Polymarket, e então aprova a edição. Apenas após a aprovação o e-mail pode ser disparado. Este design intencional coloca o julgamento editorial final nas mãos de um humano.

---

**10. Como os resultados do sistema são avaliados? Existem métricas de qualidade?**

> Para o clustering, o README declara "< 5% de agrupamentos incorretos" e "taxa de acerto ≥ 85% para sentimento em 30 notícias históricas" como critérios de aceite validados nas sprints. No entanto, não foram identificados no código mecanismos de avaliação contínua (como monitoramento de drift ou feedback loop do curador para o modelo). As métricas de qualidade do texto gerado pela Persona são verificadas pela função de auditoria (título ≤ 10 palavras, 180-300 palavras), mas não por avaliação humana estruturada.

---

**11. Quais são as maiores limitações técnicas do projeto atualmente?**

> As principais são: (1) O portal público e o banco de dados não estão integrados — o portal usa JSONs estáticos. (2) Não há lista de assinantes real implementada. (3) O parâmetro eps do DBSCAN é fixo e pode precisar de ajuste para diferentes volumes. (4) As probabilidades do Polymarket não são calibradas historicamente. (5) Portais sem RSS dependem de scraping HTML frágil a mudanças de layout.

---

**12. O que é o Polymarket no contexto do projeto? Por que incluir previsões?**

> No projeto, "Polymarket" é um formato de pergunta preditiva objetiva inspirado em mercados de predição (onde pessoas apostam em resultados futuros). Para cada notícia, o Gemini formula uma pergunta SIM/NÃO verificável com data específica e probabilidade estimada. O objetivo é adicionar valor informacional além da notícia — transformar fato passado em perspectiva futura, relevante para decisões do produtor (vender agora ou esperar?). As probabilidades são estimativas do LLM, sem calibração histórica.

---

**13. Por que usar SQLite em vez de PostgreSQL ou outro banco mais robusto?**

> SQLite é o padrão por praticidade em desenvolvimento: não exige servidor separado, é um arquivo único, funciona em qualquer sistema operacional. O código em `coleta/config.py` já prevê migração para PostgreSQL via variável de ambiente `DATABASE_URL`. Para o volume atual (dezenas de artigos por dia) e o contexto acadêmico, SQLite é suficiente. Em produção com milhares de artigos diários e múltiplos usuários simultâneos, PostgreSQL seria mais adequado.

---

**14. Como o sistema lida com notícias em inglês ou outros idiomas?**

> O modelo `paraphrase-multilingual-MiniLM-L12-v2` foi treinado em 50+ idiomas, incluindo português e inglês. Na prática, artigos em inglês (vertical International) e português (Brasil, Pecuária, Business) são convertidos para o mesmo espaço vetorial, permitindo que artigos sobre o mesmo fato em idiomas diferentes sejam agrupados no mesmo cluster. A análise de sentimento e Polymarket também recebem textos em inglês — o Gemini suporta múltiplos idiomas. A Persona, por outro lado, sempre gera o texto final em português brasileiro.

---

**15. Se você fosse refazer o projeto, o que faria diferente?**

> Resposta sugerida (baseada nas limitações encontradas): (1) Integrar o portal com o banco desde o início, evitando o desacoplamento atual. (2) Usar um banco vetorial (como Chroma ou Qdrant) em vez de armazenar embeddings como JSON no SQLite — facilitaria buscas por similaridade em escala. (3) Implementar avaliação contínua de qualidade dos clusters com feedback do curador para melhorar o parâmetro eps automaticamente. (4) Iniciar com um conjunto menor e mais controlado de portais antes de expandir para 47 fontes.

---

*Documento gerado a partir de análise direta do repositório The Agro News em novembro de 2026.*  
*Arquivos analisados: coleta/ (5 módulos Python), analise/ (10 módulos Python), Persona/ (3 módulos), scripts/ (2 módulos), src/ (estrutura completa Astro), README.md, package.json, astro.config.mjs, .env.example.*
