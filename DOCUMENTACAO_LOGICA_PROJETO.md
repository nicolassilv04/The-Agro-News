# The Agro News — lógica e funcionamento do projeto

**Tipo:** documento de referência para apresentação e comparação de projetos  
**Escopo:** visão de produto, arquitetura, fluxo de dados, regras editoriais e estado atual da implementação  
**Nome usado nos artefatos:** TAN — The Agro News. Nos documentos de origem também aparece como AgroSentimento News.

---

## 1. Resumo executivo

O The Agro News (TAN) é um projeto de inteligência editorial para o agronegócio. A proposta é reunir notícias de diferentes fontes, identificar coberturas do mesmo acontecimento, priorizar os fatos mais relevantes, acrescentar contexto de mercado e apresentar o resultado em uma leitura rápida para profissionais do setor.

O produto combina duas partes:

1. **Portal estático de notícias**, gerado com Astro a partir de arquivos JSON.
2. **Pipeline editorial em Python**, com módulos de coleta, análise, seleção, curadoria e preparação de uma edição.

A visão de produto é uma edição diária curta, com até cinco temas, preparada automaticamente e revisada por uma pessoa antes de ser enviada ou publicada. Essa revisão humana é importante porque sentimento e previsões são interpretações editoriais, não garantias de mercado.

**Distinção importante:** o repositório contém a maior parte dos componentes dessa visão, mas nem todos fazem parte de um único processo automático. O caminho local de demonstração usa conteúdo de exemplo; o pipeline de coleta/ML tem comandos e agendadores próprios; a integração com publicação web estática acontece quando uma edição aprovada é exportada para os JSONs do Astro.

---

## 2. Ideia do produto

### Problema

Quem acompanha o agronegócio precisa consultar vários portais. A cobertura de um mesmo fato aparece repetida, com títulos e enfoques diferentes, e os conteúdos podem ser extensos ou técnicos. Isso dificulta identificar rapidamente:

- o que realmente aconteceu;
- quantas fontes estão cobrindo o assunto;
- qual é a relevância daquele fato;
- como ele pode afetar produtores, empresas ou mercados.

### Proposta de valor

O TAN pretende converter muitas matérias em uma visão editorial única:

> **Do monitoramento de fontes a uma edição curta, organizada, contextualizada e revisada por uma pessoa.**

Em vez de apenas republicar links, o projeto busca agrupar matérias que falam do mesmo evento e destacar a relação do acontecimento com o mercado agropecuário.

### Público-alvo

- produtores e gestores rurais;
- profissionais e empresas do agronegócio;
- investidores e analistas do setor;
- consultores, pesquisadores e estudantes;
- leitores interessados em mercado, clima, política agrícola, tecnologia e pecuária.

### Experiência desejada

O leitor deve conseguir:

1. encontrar as notícias e edições recentes;
2. navegar por categoria;
3. compreender rapidamente o contexto de uma notícia;
4. consultar fontes relacionadas;
5. perceber, como sinal informativo, o sentimento de mercado atribuído à cobertura.

A referência editorial é uma newsletter de leitura rápida, com títulos diretos, blocos curtos e linguagem acessível. O portal atual também oferece arquivo de edições, busca, páginas de notícia, categorias, RSS e sitemap.

---

## 3. Visão de arquitetura

### 3.1 Componentes principais

| Componente | Responsabilidade | Tecnologia |
|---|---|---|
| Portal público | Exibir notícias, edições, categorias e páginas institucionais | Astro, TypeScript, CSS |
| Coleções do site | Armazenar o conteúdo que será compilado no portal | JSON em `src/content/` |
| Coleta | Descobrir, extrair e deduplicar matérias de portais externos | Python, RSS/HTML, SQLite |
| Análise | Criar embeddings, agrupar notícias e calcular relevância | Sentence Transformers, scikit-learn, NumPy |
| Análise editorial | Classificar sentimento e gerar previsões opcionais | Gemini, quando configurado |
| Curadoria | Revisar, editar e aprovar uma edição | Streamlit |
| Exportação | Converter uma edição aprovada para o formato das coleções Astro | Python, JSON |
| Busca estática | Indexar as páginas do site durante o build | Pagefind |
| E-mail | Renderizar uma newsletter e oferecer provedores de envio ou simulação | Python, Resend/SendGrid |

### 3.2 Visão do fluxo

```text
Portais externos
      │
      ▼
Coleta RSS/HTML ──► deduplicação por URL ──► SQLite: artigos
                                                │
                                                ▼
                             embeddings ──► clusters semânticos
                                                │
                                                ▼
                                  score e seleção editorial
                                                │
                          ┌─────────────────────┴────────────────────┐
                          ▼                                          ▼
                 análise opcional                            texto editorial
               sentimento/previsão                         (com revisão humana)
                          └─────────────────────┬────────────────────┘
                                                ▼
                                  SQLite: edição em rascunho
                                                │
                                                ▼
                                     Painel de curadoria
                                                │ aprovação
                                                ▼
                           JSONs em src/content/news e editions
                                                │
                                                ▼
                                     Build estático Astro
                                                │
                                                ▼
                                       Portal publicado
```

O diagrama representa a arquitetura pretendida. Os componentes de coleta e ML também podem ser executados separadamente. No modo local sem chaves, a entrada é o conteúdo de exemplo já versionado no portal, e não uma coleta ao vivo.

---

## 4. Funcionamento completo, etapa por etapa

### Etapa 1 — Coleta de notícias

O catálogo de fontes e suas configurações ficam em [`coleta/config.py`](./coleta/config.py). Há fontes separadas por verticais, como Brasil, Pecuária, Business e Internacional. Dependendo da fonte, a descoberta usa feed RSS ou páginas HTML; a extração e limpeza ficam em [`coleta/scrapers.py`](./coleta/scrapers.py).

O [`coleta/pipeline.py`](./coleta/pipeline.py) coordena uma rodada:

1. seleciona todas as fontes, uma vertical ou fontes específicas;
2. descobre links candidatos;
3. consulta o banco antes de baixar matérias já conhecidas;
4. extrai título, lead, corpo, data, portal e categoria;
5. insere matérias novas;
6. contabiliza sucessos, itens ignorados e erros;
7. registra uma auditoria da execução.

A URL possui restrição de unicidade no SQLite, além da consulta prévia. Isso reduz downloads repetidos e impede duplicação por link idêntico.

### Etapa 2 — Persistência e monitoramento

O banco local padrão é `data/tan_news.db`, gerenciado por [`coleta/db.py`](./coleta/db.py). O banco armazena:

- matérias coletadas;
- URL, portal, texto, categoria, idioma e data de publicação;
- estado e campos derivados da análise, como cluster e sentimento;
- métricas de execução da coleta;
- verificações de saúde de portais;
- edições da newsletter.

O módulo [`coleta/monitor.py`](./coleta/monitor.py) verifica a saúde das fontes e pode enviar alertas via Telegram ou Discord quando essas integrações estão configuradas. Os arquivos de log ficam em `logs/`.

**Limite atual:** a persistência implementada é SQLite local. Não se deve tratar `DATABASE_URL` ou PostgreSQL como suporte funcional deste projeto.

### Etapa 3 — Embeddings e agrupamento semântico

O módulo [`analise/embeddings.py`](./analise/embeddings.py) prepara o texto indexável e gera vetores semânticos. A ideia é representar notícias com redações diferentes em um espaço vetorial para comparar seus significados.

O [`analise/clusterizador.py`](./analise/clusterizador.py) agrupa os vetores usando DBSCAN e distância de cosseno. Em termos editoriais:

- matérias próximas podem pertencer à mesma cobertura;
- matérias isoladas continuam podendo formar seu próprio grupo;
- o resultado é persistido como `cluster_id`;
- os vetores podem ser guardados no banco para análises posteriores.

O objetivo não é remover as fontes: é consolidar várias matérias sobre um fato em uma única unidade editorial, mantendo os portais de origem para referência.

### Etapa 4 — Relevância e priorização

O [`analise/scorer.py`](./analise/scorer.py) consolida matérias por cluster e calcula uma pontuação base:

```text
Score = (número de portais distintos × 3) + (número de matérias × 1)
```

A diversidade de fontes pesa mais do que o volume bruto. Um cluster coberto por vários portais tende, portanto, a subir no ranking em relação a muitas matérias repetidas de uma única fonte.

O scorer também identifica uma matéria central para representar o cluster. Quando há embeddings válidos, busca a matéria mais próxima do centroide do grupo; sem embeddings válidos, usa uma alternativa disponível no conjunto.

O módulo [`analise/ner_entidades.py`](./analise/ner_entidades.py) busca entidades estratégicas, como commodities, países, órgãos, eventos climáticos e termos regulatórios. A implementação do scorer pode multiplicar por 1,5 o score de clusters com termos estratégicos. O NER usa um catálogo textual e, se instalado, o modelo spaCy em português.

### Etapa 5 — Sentimento e previsões opcionais

O [`analise/sentimento.py`](./analise/sentimento.py) classifica o impacto mercadológico em:

- **POSITIVO**;
- **NEGATIVO**;
- **NEUTRO**.

A classificação inclui intensidade de 0 a 100 e uma justificativa curta. O prompt usa regras específicas do agro, por exemplo, a diferença entre alta de custos de insumos e valorização de uma commodity.

O [`analise/polymarket.py`](./analise/polymarket.py) pode gerar uma pergunta binária de curto prazo, probabilidades de SIM/NÃO e um critério de resolução. O módulo valida a soma das probabilidades e limita o prazo previsto a até sete dias.

Esses recursos dependem das bibliotecas de análise e de uma chave de API configurada. São sinais auxiliares, não previsões garantidas nem recomendação financeira.

### Etapa 6 — Seleção da edição

Há dois caminhos de seleção no código:

1. [`analise/seletor.py`](./analise/seletor.py) classifica clusters em cinco macrotemas e seleciona os de maior score, com limite de dois por macrotema.
2. [`scripts/pipeline_diario.py`](./scripts/pipeline_diario.py) contém um orquestrador diário próprio. Ele usa a categoria majoritária do cluster, também tenta limitar repetição de categoria e escolhe até cinco tópicos.

Essa diferença é importante para comparação: existem componentes semelhantes em mais de um caminho. O resultado depende de qual orquestrador foi executado.

### Etapa 7 — Geração de texto

O projeto tem um módulo Persona em [`Persona/gerar_materia.py`](./Persona/gerar_materia.py). Ele usa instruções editoriais e exemplos para gerar uma matéria estruturada, valida campos e critérios de tamanho e pode salvar o resultado em um JSON de notícia.

Porém, a geração Persona não está integrada ao pipeline diário principal. Além disso, seu comando atual espera IDs no formato `news-<número>`, enquanto alguns conteúdos atuais usam outros formatos de ID.

No orquestrador diário, os textos dos tópicos são montados por uma função local com frases fixas e derivadas do título, lead e metadados. Apesar dos comentários do módulo descreverem geração por LLM, esse caminho não chama Gemini para produzir a matéria. As probabilidades e a pergunta também têm valores determinísticos nesse trecho; devem ser entendidas como dados demonstrativos, não como previsões calculadas pelo modelo.

### Etapa 8 — Edição em rascunho e curadoria

O orquestrador pode gravar um objeto de edição e HTML de newsletter na tabela `edicoes`, com status `aguardando_aprovacao_curador`.

O [`analise/curador_app.py`](./analise/curador_app.py) oferece uma interface Streamlit para:

- localizar a edição pela data;
- editar título, abertura e conteúdo dos tópicos;
- salvar rascunho;
- aprovar a edição;
- exportar os JSONs usados pelo site.

A aprovação é uma etapa editorial separada. No fluxo de edição completa, o painel salva o conteúdo no SQLite, muda o status para `aprovada` e chama o exportador.

### Etapa 9 — Exportação para o portal

O [`scripts/exportar_edicao.py`](./scripts/exportar_edicao.py) recebe a edição aprovada e converte os tópicos para o schema do Astro. Ele gera:

- um JSON por notícia em `src/content/news/`;
- um JSON de edição em `src/content/editions/`.

O exportador normaliza categorias, cria IDs e slugs estáveis e escapa o texto editorial ao gerar HTML. O build do Astro valida esses documentos contra os schemas Zod de [`src/content/config.ts`](./src/content/config.ts).

O site é estático: exportar os JSONs atualiza a fonte do portal, mas a versão publicada só muda quando um novo build é servido ou implantado.

### Etapa 10 — Portal, busca e distribuição

O Astro usa as coleções JSON para gerar páginas estáticas de notícias, edições e categorias. O portal inclui páginas institucionais, busca, RSS e sitemap. O Pagefind cria o índice de busca durante `npm run build`.

O [`analise/email_service.py`](./analise/email_service.py) oferece envio via Resend ou SendGrid e um modo simulado que salva uma prévia HTML. Esse serviço está separado da aprovação no painel: aprovar uma edição **não** dispara e-mail automaticamente. O formulário de inscrição do portal também é apenas uma demonstração visual e não cadastra assinantes.

---

## 5. Dois modos de operação

### 5.1 Modo local de demonstração, sem chaves

O [`scripts/demo_local.py`](./scripts/demo_local.py) lê as notícias da edição de exemplo mais recente já presente em `src/content/` e cria uma edição de demonstração para a data atual no SQLite.

O caminho é:

```text
JSONs de exemplo do site
  → scripts.demo_local
  → tabela edicoes / status aguardando_aprovacao_curador
  → painel Streamlit
  → edição revisada e aprovada
  → scripts.exportar_edicao
  → JSONs de notícias e edição em src/content/
  → Astro recompila as páginas
```

Esse modo não chama Gemini, não coleta portais e não envia e-mails. Os textos de demonstração devem ser revisados antes de qualquer publicação externa.

Comandos Windows descritos no [`README.md`](./README.md):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.demo_local
.\.venv\Scripts\python.exe -m streamlit run analise/curador_app.py

# Em outro terminal
npm.cmd ci
npm.cmd run dev
```

`requirements.txt` contém o mínimo para o painel local. `requirements-full.txt` declara dependências adicionais de coleta, ML e integrações externas.

### 5.2 Modo de coleta e análise

O coletor pode ser usado uma vez ou como processo contínuo. O agendador em [`coleta/agendador.py`](./coleta/agendador.py) prevê:

- coleta periódica, por padrão a cada três horas;
- monitoramento periódico das fontes;
- execução do pipeline diário às 05h00.

O módulo [`analise/pipeline_ml.py`](./analise/pipeline_ml.py) é executável separadamente para processar matérias pendentes, gerar embeddings e clusters, opcionalmente pedir sentimento e previsões à API, e produzir uma seleção diária.

Essas tarefas precisam de dependências adicionais; as chamadas de IA exigem configuração de credenciais. O processo agendado precisa continuar em execução e ter acesso persistente ao banco. Hospedar apenas o `dist/` estático não mantém o agendador Python ativo.

---

## 6. Dados e contratos

### 6.1 Banco SQLite

As tabelas mais relevantes são:

| Tabela | Papel |
|---|---|
| `artigos` | Matérias coletadas e campos de análise, como cluster, sentimento e embedding |
| `coleta_execucoes` | Métricas e resultado de cada rodada de coleta |
| `monitor_execucoes` | Registro de verificações das fontes |
| `edicao_diaria` | Seleção de clusters e referências a matérias centrais |
| `edicoes` | Conteúdo completo da newsletter, HTML e estado editorial |

Na prática, `edicao_diaria` e `edicoes` representam estruturas diferentes criadas por etapas diferentes. A curadoria da edição completa utiliza `edicoes`; o caminho legado da curadoria também sabe consultar `edicao_diaria` ou calcular um fallback a partir dos artigos.

### 6.2 Coleções JSON do Astro

O schema Zod define três coleções:

- **news:** ID, slug, título, resumo, conteúdo, categoria, data, fonte, tags, entidades e dados NLP;
- **editions:** ID, slug, data, título, resumo, notícia em destaque e IDs das notícias;
- **categories:** nome, slug, descrição, subcategorias e ícone opcional.

Esses JSONs são a fonte de leitura do site no build. O banco SQLite é a fonte de edição e aprovação no fluxo Python. Após a aprovação, a exportação sincroniza uma edição para as coleções Astro.

---

## 7. Agendamento e execução

Existem mecanismos para execução manual e agendada:

- `python -m coleta.agendador --run-once`: uma coleta;
- `python -m coleta.agendador`: processo de coleta contínuo;
- `python -m analise.pipeline_ml --run`: processamento ML com recursos externos;
- `python -m analise.pipeline_ml --run-sem-sentimento`: embeddings e clustering sem a chamada de sentimento;
- `python -m scripts.demo_local`: edição local com dados de exemplo;
- painel Streamlit: revisão e aprovação;
- `npm.cmd run dev` / `npm.cmd run build`: visualização e geração do portal.

O agendador de coleta também registra um job diário que chama o orquestrador de [`scripts/pipeline_diario.py`](./scripts/pipeline_diario.py). Esse arquivo oferece outro modo de agendamento próprio. Deve-se escolher um único mecanismo para o job diário para evitar duas execuções concorrentes.

---

## 8. Credenciais e dependências externas

As chaves são configuração de ambiente, não parte do código. Há um modelo em [`.env.example`](./.env.example); o arquivo `.env` é ignorado pelo Git.

Variáveis usadas pelos módulos incluem:

- `GEMINI_API_KEY` e `GEMINI_MODEL`: sentimento, previsões e Persona;
- `RESEND_API_KEY` ou `SENDGRID_API_KEY`, além de `EMAIL_PROVIDER`: envio de e-mail;
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` ou `DISCORD_WEBHOOK_URL`: alertas;
- `DBSCAN_EPS` e `DBSCAN_MIN_SAMPLES`: parâmetros de agrupamento.

O modo de demonstração local não precisa dessas chaves. A coleta real precisa de acesso à internet e dos pacotes opcionais. A análise ML precisa de dependências científicas e do modelo de embeddings; o NER avançado também pode precisar do modelo spaCy em português.

---

## 9. Estado atual: implementado, parcial e não conectado

| Capacidade | Estado atual |
|---|---|
| Portal Astro com conteúdo estático | Implementado; build validado |
| Busca Pagefind, RSS e sitemap | Gerados no build |
| Catálogo e módulos de coleta | Implementados; disponibilidade de cada fonte precisa ser validada em operação |
| SQLite e deduplicação por URL | Implementados |
| Agendamento de coleta e job diário | Código presente; depende de processo Python contínuo |
| Embeddings e DBSCAN | Implementados; dependências completas não estão instaladas neste ambiente |
| Score, diversidade e seleção | Implementados em módulos; há mais de uma lógica de seleção |
| NER estratégico | Implementado com fallback por catálogo; modelo spaCy é opcional |
| Sentimento e Polymarket por Gemini | Implementados em módulos separados; dependem de chave |
| Persona editorial | Implementada como ferramenta separada; não chamada pelo orquestrador diário |
| Edição local sem chaves | Implementada a partir dos JSONs de exemplo |
| Curadoria de `edicoes` | Implementada para editar, salvar e aprovar |
| Exportação da edição aprovada para o Astro | Implementada |
| Disparo de e-mail após aprovação | Não conectado |
| Cadastro real de assinantes no portal | Não implementado; formulário é demonstrativo |
| Pipeline completo em um único comando com scraping, ML, Persona e publicação | Parcial; os módulos ainda não formam uma única automação |
| CI/CD versionado | Não encontrado no repositório |
| PostgreSQL | Não implementado; o banco suportado atualmente é SQLite |

### Validação conhecida

Na validação registrada anteriormente, 27 testes Python existentes passaram e o build Astro gerou 50 páginas. A suíte específica de análise ML não executou porque `sentence-transformers` não estava instalado. O fluxo de demonstração e exportação não foi validado ponta a ponta nessa execução.

---

## 10. Como comparar este projeto com outro documento

Use esta matriz como linha de base. Ao receber o outro documento, compare cada item, e registre se o outro projeto cobre o requisito, como o implementa e se é produção ou demonstração.

| Dimensão | TAN — referência atual |
|---|---|
| Problema que resolve | Fragmentação, repetição e densidade das notícias do agronegócio |
| Usuário principal | Profissionais do agro, produtores, investidores e leitores do setor |
| Entrada de dados | RSS/HTML de fontes configuradas; JSON de exemplo no modo local |
| Persistência operacional | SQLite local |
| Deduplicação | URL na coleta e agrupamento semântico por embeddings/DBSCAN |
| Priorização | Diversidade de fontes + volume; possível ajuste de NER |
| Interpretação de impacto | Sentimento positivo, negativo ou neutro, com intensidade |
| Previsão | Pergunta binária de curto prazo quando o módulo de IA é usado |
| Curadoria humana | Painel Streamlit para revisar, editar e aprovar |
| Saída web | JSONs consumidos pelo Astro e páginas estáticas |
| Saída de e-mail | Template e serviço disponíveis, mas não ligados à aprovação |
| Operação | Site pode ser hospedado estaticamente; automações precisam de processo Python ativo |
| Dependência de chaves | Nenhuma para demo local; Gemini, e-mail e alertas exigem configuração |
| Maturidade | Protótipo/MVP com componentes implementados e integração parcial |

Perguntas úteis para a comparação:

1. O outro projeto coleta dados ou depende de inserção manual?
2. Como identifica duplicatas e consolida fontes?
3. Como prioriza as notícias: volume, relevância, diversidade ou critérios editoriais?
4. Como representa incerteza em sentimento e previsões?
5. Existe aprovação humana antes da distribuição?
6. A saída é uma página web, newsletter, API ou combinação?
7. O conteúdo aprovado chega automaticamente ao canal de publicação?
8. Quais serviços, chaves, custos e processos contínuos são necessários?
9. O que foi validado em testes e o que é apenas objetivo de projeto?

---

## 11. Resumo sugerido para slides

Uma apresentação pode ser organizada em seis slides:

1. **Problema:** notícias agro dispersas, repetidas e difíceis de priorizar.
2. **Proposta:** uma edição curta que consolida cobertura e contextualiza impacto.
3. **Como funciona:** coleta → deduplicação semântica → ranking → análise → curadoria.
4. **Produto:** portal estático, páginas de notícias, categorias, busca e edição diária.
5. **Humano no ciclo:** painel revisa e aprova antes da exportação/publicação.
6. **Estado e próximos passos:** demo local disponível; integrar coleta, ML, Persona, envio e publicação em um fluxo operacional único.

---

## 12. Arquivos de referência

- [README.md](./README.md): instalação e execução local.
- [coleta/](./coleta/): coleta, banco, configuração e monitoramento.
- [analise/](./analise/): embeddings, scoring, sentimento, previsões e curadoria.
- [Persona/](./Persona/): instruções editoriais e geração de matéria.
- [scripts/pipeline_diario.py](./scripts/pipeline_diario.py): orquestrador diário.
- [scripts/demo_local.py](./scripts/demo_local.py): edição de demonstração sem chaves.
- [scripts/exportar_edicao.py](./scripts/exportar_edicao.py): exportação para o Astro.
- [src/content/config.ts](./src/content/config.ts): contratos de conteúdo do site.
