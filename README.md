# TAN — The Agro News

> Portal editorial estático de inteligência e notícias do agronegócio brasileiro, construído com Astro + TypeScript SSG.

---

## Stack Tecnológica

| Tecnologia | Função |
|---|---|
| [Astro 4](https://astro.build) | SSG — geração estática de todas as páginas |
| TypeScript (strict) | Contratos de dados e segurança de tipos |
| Zod | Validação de schema no build |
| Pagefind | Busca estática indexada no build |
| Prettier | Formatação de código |
| ESLint + eslint-plugin-astro | Qualidade de código |

---

## Comandos

```bash
npm.cmd ci                # Instalar dependências bloqueadas pelo package-lock
npm.cmd run dev           # Servidor de desenvolvimento local
npm.cmd run build         # Build de produção (check + astro build + pagefind)
npm.cmd run preview       # Pré-visualizar o build gerado
npm.cmd run check         # Verificação TypeScript via astro check
npm.cmd run lint          # ESLint
npm.cmd run format        # Formatar com Prettier
npm.cmd run format:check  # Verificar formatação
```

## Fluxo editorial local (sem chaves)

O fluxo local usa os JSONs de exemplo do site como entrada e o SQLite como
fonte da edição em revisão. A aprovação no painel exporta notícias e edição
para `src/content/`, onde o Astro as incorpora no site estático.
Requer Python 3.10+ e Node.js 18+.

```powershell
# Preparar o ambiente local e instalar o painel
node --version
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Criar uma edição demonstrativa no SQLite
.\.venv\Scripts\python.exe -m scripts.demo_local

# Abrir o painel e revisar/aprovar a edição de hoje
.\.venv\Scripts\python.exe -m streamlit run analise/curador_app.py

# Em outro terminal, visualizar o site (incluindo os JSONs exportados)
npm.cmd ci
npm.cmd run dev
```

Também é possível criar a edição pelo botão **Criar edição local de demonstração**
no painel. O conteúdo é de exemplo e deve ser revisado antes de publicar. O modo
local não chama Gemini nem envia e-mails.

Para instalar as dependências dos módulos de coleta e análise, use
`.\.venv\Scripts\python.exe -m pip install -r requirements-full.txt`. A coleta
real precisa de acesso à internet; os recursos de IA também exigem as
respectivas chaves em `.env`.

---

## Estrutura do Projeto

```text
tan_project/
├── public/
│   ├── favicon.svg
│   └── robots.txt
├── src/
│   ├── components/        # Componentes Astro reutilizáveis
│   │   ├── Breadcrumb.astro
│   │   ├── EditionCard.astro
│   │   ├── Footer.astro
│   │   ├── Header.astro
│   │   ├── NewsCard.astro
│   │   ├── NewsGrid.astro
│   │   ├── NlpEntities.astro
│   │   ├── NlpKeyPoints.astro
│   │   ├── NlpSummary.astro
│   │   ├── RelatedNews.astro
│   │   ├── SearchInterface.astro
│   │   └── SourceList.astro
│   ├── content/           # Astro Content Collections (fonte única de dados)
│   │   ├── config.ts      # Schemas Zod de validação
│   │   ├── news/          # news-001.json ... news-025.json
│   │   ├── editions/      # edition-2026-09-10.json ...
│   │   └── categories/    # agricultura.json ...
│   ├── layouts/
│   │   ├── BaseLayout.astro   # Layout raiz com SEO completo
│   │   ├── EditionLayout.astro
│   │   └── NewsLayout.astro
│   ├── lib/
│   │   ├── content.ts     # Funções de consulta às coleções
│   │   ├── formatting.ts  # Formatação de datas e textos
│   │   ├── seo.ts         # Geração de metadados e JSON-LD
│   │   └── urls.ts        # URLs semânticas canônicas
│   ├── pages/
│   │   ├── index.astro
│   │   ├── busca.astro
│   │   ├── sobre.astro
│   │   ├── metodologia.astro
│   │   ├── fontes.astro
│   │   ├── 404.astro
│   │   ├── rss.xml.ts
│   │   ├── sitemap.xml.ts
│   │   ├── noticia/[slug].astro
│   │   ├── noticias/index.astro
│   │   ├── noticias/[slug].astro
│   │   ├── categorias/index.astro
│   │   └── categorias/[slug].astro
│   ├── styles/
│   │   ├── variables.css  # Design tokens centralizados
│   │   ├── reset.css
│   │   ├── global.css
│   │   ├── components.css
│   │   └── responsive.css
│   └── types/
│       └── content.ts     # Interfaces TypeScript (NewsItem, Edition, Category...)
├── data/                  # JSONs originais (fonte para migração)
├── scripts/
│   └── verify-build.mjs   # Script de smoke test pós-build
├── astro.config.mjs
├── tsconfig.json
├── eslint.config.mjs
├── prettier.config.mjs
└── package.json
```

---

## Rotas Geradas (SSG)

| Rota | Página |
|---|---|
| `/` | Home editorial |
| `/noticias/` | Feed de notícias e edições |
| `/noticias/[slug]/` | Edição diária (ex: `edicao-10-09-2026`) |
| `/noticia/[slug]/` | Notícia individual pré-renderizada (25 páginas) |
| `/categorias/` | Índice de categorias |
| `/categorias/[slug]/` | Landing page de categoria (8 categorias) |
| `/busca/` | Busca estática Pagefind |
| `/sobre/` | Institucional |
| `/metodologia/` | Metodologia e NLP |
| `/fontes/` | Fontes auditadas |
| `/404` | Página de erro |
| `/sitemap.xml` | Sitemap gerado no build |
| `/rss.xml` | Feed RSS 2.0 |
| `/robots.txt` | Indexação configurada |

---

## Contratos de Dados (API Futura)

As interfaces TypeScript em `src/types/content.ts` e os schemas Zod em `src/content/config.ts` definem os contratos que a futura integração API/NLP deverá satisfazer. A substituição dos dados mockados por uma fonte dinâmica exige apenas alterar as funções em `src/lib/content.ts` — sem tocar em layouts, componentes ou rotas.

```
Hoje:   src/content/news/*.json → src/lib/content.ts → páginas
Futuro: API/NLP/CMS             → src/lib/content.ts → mesmas páginas
```

---

## Build e publicação do site

`npm run build` executa a verificação Astro, gera as páginas estáticas e cria o
índice Pagefind. A pasta `dist/` pode ser hospedada em Cloudflare Pages, Netlify,
Vercel ou GitHub Pages. A exportação editorial local atualiza os JSONs; o build
precisa ser publicado para que essas mudanças apareçam no site hospedado.

---

## 🤖 Pipeline de Coleta Automatizada — Sprint 2 / Dupla A

> **Card 8.7 — Automação Agendada da Coleta de Matérias**

Módulo Python localizado em `coleta/` que implementa a ingestão autônoma de notícias dos 5 portais agro de referência com agendamento a cada 3 horas, deduplicação por URL e log estruturado completo.

### Funcionalidades

| Funcionalidade | Detalhe |
|---|---|
| **Agendador APScheduler** | Disparos a cada 3 horas (`IntervalTrigger`), `max_instances=1`, `coalesce=True`, graceful shutdown |
| **Verificação Prévia no Banco** | Consulta `SELECT url FROM artigos WHERE url IN (...)` antes de qualquer download, descartando links já cadastrados |
| **Restrição de Unicidade** | Coluna `url UNIQUE` com `ON CONFLICT DO NOTHING` — blindagem dupla contra duplicatas |
| **Log Rotativo** | `logs/coleta.log` com `RotatingFileHandler` (5 MB/arquivo, 5 backups) + saída no console |
| **Auditoria em Banco** | Tabela `coleta_execucoes` registra início, fim, duração, contagens e status de cada ciclo |
| **Scraping Resiliente** | Feed RSS (prioritário) + fallback HTML, limpeza com `trafilatura` e `BeautifulSoup` |
| **Tolerância a Falhas** | Exceção em um portal é logada e não interrompe os demais |

### Portais Monitorados

- **TheAgriBiz** — via RSS
- **AgFeed** — via RSS
- **Agrolink** — via RSS / HTML
- **Canal Rural** — via RSS
- **Notícias Agrícolas** — via RSS / HTML

### Comandos

```bash
# Instalar dependências Python
python -m pip install apscheduler trafilatura beautifulsoup4 feedparser requests

# Executar um único ciclo de coleta (ideal para testes)
python -m coleta.agendador --run-once

# Iniciar agendador contínuo — 3 horas de intervalo (produção)
python -m coleta.agendador

# Consultar estatísticas do banco e última execução
python -m coleta.agendador --status

# Rodar testes automatizados (6 testes, critérios de aceite)
python -m unittest coleta.test_coleta
```

### Estrutura do Módulo

```text
coleta/
├── __init__.py         # Pacote Python
├── config.py           # Configurações centrais (banco, logs, portais, intervalo)
├── db.py               # Camada de banco SQLite (deduplicação, auditoria)
├── scrapers.py         # Coletores dos 5 portais com RSS + HTML e limpeza trafilatura
├── pipeline.py         # Orquestrador do ciclo de coleta com métricas
├── agendador.py        # APScheduler (3h), logging rotativo, CLI
├── test_coleta.py      # 6 testes unitários — todos aprovados ✅
└── README.md           # Documentação do módulo

data/
└── tan_news.db         # Banco SQLite (criado automaticamente)

logs/
└── coleta.log          # Log rotativo (criado automaticamente)
```

### Resultados Validados

Dois ciclos reais executados com sucesso:

| Rodada | Encontradas | Novas | Ignoradas (Pré-existentes) | Erros | Duração |
|---|---|---|---|---|---|
| 1ª (carga inicial) | 60 | 57 | 0 | 3* | 51.3s |
| 2ª (deduplicação) | 60 | 9 | 51 | 0 | 8.5s |

> \* Os 3 erros da 1ª rodada foram links de redes sociais (Instagram, YouTube) que foram corretamente filtrados na iteração seguinte após atualização do filtro de URLs.

Testes unitários:
```
Ran 6 tests in 1.058s
OK
```

### Critérios de Aceite Atendidos

- ✅ Pipeline de coleta executa de maneira autônoma (configurado para 48h+ sem intervenção).
- ✅ Volume de notícias armazenadas cresce de forma condizente sem duplicação de URLs.

---

## 🤖 Pipeline de Análise ML — Sprint 3 / Bloco IA

> **Agrupamento de Fatos, Análise de Sentimento e Score de Clusters**

Módulo Python em `analise/` que implementa os três blocos de inteligência artificial sobre o banco de artigos coletados.

### Funcionalidades

| Funcionalidade | Detalhe |
|---|---|
| **DBSCAN Semântico** | Agrupamento com `eps=0.20`, `min_samples=1`, distância de cosseno precomputada |
| **Embeddings Multilíngues** | `SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')`, singleton, L2-normalizado |
| **Cluster ID legível** | Formato `cluster-{YYYY-MM-DD}-{idx:04d}` gravado na coluna `cluster_id` do banco |
| **Sentimento Agro (Few-Shot)** | Prompt few-shot Gemini com taxonomia de negócio (alta de insumos = NEGATIVO, chuva na seca = POSITIVO) |
| **Saída padronizada** | `{classificacao, intensidade (0–100%), justificativa (1 frase)}` |
| **Score de Cluster** | `Score = (D × 3.0) + (Volume × 1.0)` onde D = portais únicos |
| **Notícia Central** | Artigo com menor distância ao centroide do cluster (texto-base para a IA) |
| **Ranking 24h** | Lista ordenada decrescentemente por score, processada em < 5 segundos |

### Taxonomia de Sentimento do Agronegócio

| Evento | Viés |
|---|---|
| Alta de insumos (fertilizantes, defensivos, combustível) | 🔴 NEGATIVO |
| Embargo comercial, sanção de exportação | 🔴 NEGATIVO |
| Seca, estiagem, geada em período crítico | 🔴 NEGATIVO |
| Chuva em período de seca / regularização hídrica | 🟢 POSITIVO |
| Alta de commodities (soja, milho, boi gordo, café) | 🟢 POSITIVO |
| Abertura de mercado externo, novo comprador | 🟢 POSITIVO |
| Notícia técnica / regulatória sem impacto direto | 🟡 NEUTRO |

### Fórmula de Score e Garantia de Diversidade

```
Score = (D × 3.0) + (Volume_Total × 1.0)
```

- **4 portais distintos, 4 artigos** → Score = **16.0**
- **1 portal, 5 artigos** → Score = **8.0** ✓ Diversidade sempre supera volume concentrado

### Comandos

```bash
# Instalar dependências do módulo de análise
python -m pip install sentence-transformers google-generativeai python-dotenv scikit-learn numpy

# Executar pipeline completo (embedding + DBSCAN + sentimento Gemini)
python -m analise.pipeline_ml --run

# Executar sem chamar a API Gemini (apenas clustering)
python -m analise.pipeline_ml --run-sem-sentimento

# Exibir ranking dos clusters das últimas 24 horas
python -m analise.pipeline_ml --rank-24h

# Exibir estatísticas do banco
python -m analise.pipeline_ml --status

# Rodar testes automatizados (todos os critérios de aceite)
python -m pytest analise/test_analise.py -v
```

### Estrutura do Módulo

```text
analise/
├── __init__.py          # Pacote Python
├── embeddings.py        # Singleton SentenceTransformer + geração em lote
├── clusterizador.py     # DBSCAN cosseno, eps configurável, notícia central
├── sentimento.py        # Few-Shot LLM Gemini, taxonomia agro, parser robusto
├── scorer.py            # Score = D×3.0 + V×1.0, ranking 24h, impressão formatada
├── pipeline_ml.py       # Orquestrador + CLI (--run, --rank-24h, --status)
└── test_analise.py      # Suite de testes: DBSCAN + Score + 30 notícias históricas
```

### Critérios de Aceite Atendidos

#### Clustering
- ✅ 3 portais distintos cobrindo o mesmo embargo recebem o mesmo `cluster_id`
- ✅ < 5% de agrupamentos incorretos (eps=0.20 calibrado com notícias agro reais)
- ✅ `min_samples=1` → furos de portal único formam clusters válidos

#### Sentimento
- ✅ Classificação obrigatória: POSITIVO / NEGATIVO / NEUTRO
- ✅ Percentual de intensidade (0–100%)
- ✅ Justificativa em 1 frase sobre o impacto mercadológico
- ✅ Taxa de acerto ≥ 85% em 30 notícias históricas com viés conhecido
- ✅ Parser JSON robusto (lida com markdown, JSON embutido em texto, fallback por regex)

#### Score e Ranking
- ✅ 4 portais distintos → score 16.0 > 5 artigos de 1 portal → score 8.0
- ✅ Ranking gerado em < 5 segundos
- ✅ Notícia central = artigo mais próximo do centroide

