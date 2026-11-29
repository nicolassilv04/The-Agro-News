# Contratos entre módulos

## Objetivo e limites

Este documento registra os contratos internos usados hoje pelo The Agro News.
Não define uma API pública entre serviços: o site Astro ainda lê conteúdo
estático, e os módulos Python compartilham persistência por `DatabaseManager`.
Os contratos não significam que a implantação em nuvem ou a migração de dados
estejam aprovadas.

## Fluxos e responsabilidades

| Módulo | Entrada/saída principal | Responsabilidade e efeitos |
|---|---|---|
| `coleta.config` | `TAN_ENV` e variáveis de banco → `DatabaseTarget` | Resolve um único destino, sem fallback entre ambientes; exige caminho SQLite temporário em testes e fixa identidade/TLS em produção. |
| `coleta.db.DatabaseManager` | Caminho SQLite ou destino resolvido → métodos de persistência | Valida schema sem DDL automático; concentra artigos, execuções de coleta/monitoramento, edições e seleção diária. |
| `coleta.pipeline.PipelineColeta` | Scraper + `DatabaseManager` → métricas do ciclo | Descobre, deduplica por URL, extrai e persiste matérias; registra métricas e pode disparar monitoramento. |
| `analise.pipeline_ml.PipelineML` | Artigos pendentes → clusters/análises/edição diária | Calcula embeddings, clusterização, sentimento e dados editoriais; pode chamar serviços externos de IA quando habilitados. |
| `analise.seletor` | Artigos recentes → clusters selecionados | Ranqueia e seleciona até cinco histórias, com no máximo duas por macrotema, e persiste a seleção diária. |
| `scripts.pipeline_diario.PipelineDiarioOrquestrador` | Artigos e dados de análise → edição aguardando curadoria | Orquestra conteúdo editorial e HTML; salva a edição, mas não deve enviar newsletter automaticamente. |
| `analise.curador_app` | Edição persistida → edição revisada/aprovada | Interface Streamlit de revisão humana; exige autenticação e controle de acesso antes de exposição pública. |
| `analise.email_service.EmailService` | Assunto, HTML e destinatários → resultado de envio | Simula em testes; envio real requer provedor, chave e autorização específica do ambiente. |
| Astro (`src/content`, `src/lib`) | JSON estático validado por Zod → páginas SSG | Gera o portal estático. Não consome diretamente o Neon nem a API Python no estado atual. |

## Persistência e dados

- `artigos.url` é a chave natural única para deduplicação. Não trate título como
  identificador.
- Artigo persistido deve incluir portal, URL, título, corpo e `criado_em`;
  publicação, lead, categoria e processamento são campos distintos e podem ter
  regras próprias de ausência.
- `coleta_execucoes` e `monitor_execucoes` são trilhas de execução; não são
  fontes de verdade para conteúdo editorial.
- `edicao_diaria.artigo_central_id` referencia logicamente `artigos.id`, mas o
  schema atual não declara chave estrangeira. Migrações e limpeza devem validar
  essa relação explicitamente e não presumir cascata.
- `edicoes.conteudo_json` é persistido como JSON serializado em texto. Alterar a
  forma desse conteúdo requer atualização coordenada dos produtores e leitores.
- O schema canônico é versionado em `coleta/migrations/versions/`. A migração
  `0001_initial_schema` é imutável depois de publicada; diferenças devem entrar
  em novas migrações.

## Regras de ambiente

| `TAN_ENV` | Destino permitido | Regra |
|---|---|---|
| `test` | SQLite em diretório temporário | `DATABASE_URL` não é fallback. PostgreSQL só via `TEST_DATABASE_URL` para host local e instância descartável autorizada. |
| `development` | SQLite local | `NEON_DATABASE_URL` e PostgreSQL em `DATABASE_URL` são recusados. |
| `production` | PostgreSQL definido por `DATABASE_URL` | Host e database devem corresponder a `TAN_EXPECTED_PRODUCTION_HOST` e `TAN_EXPECTED_PRODUCTION_DATABASE`; TLS é obrigatório. |

O chamador deve preservar a distinção entre operações de leitura, escrita,
migração de schema, pipeline de produção e envio de e-mail. Não repasse URLs,
tokens ou chaves em logs, relatórios ou fixtures.

## Contratos de falha e operação

- Falhas de configuração devem interromper a operação; não substituir conexão,
  provedor ou banco por defaults que pareçam sucesso.
- `DatabaseManager` não cria schema. Use migrações explícitas apenas em banco
  isolado durante desenvolvimento/testes.
- Os testes PostgreSQL são opcionais e devem ser ignorados quando
  `TEST_DATABASE_URL` não está configurada.
- O envio simulado não equivale a uma mensagem enviada. Em testes, previews
  devem ser gravados em diretório temporário.
- O site estático e o backend Python são componentes distintos até existir e
  ser validado um contrato de API versionado.

