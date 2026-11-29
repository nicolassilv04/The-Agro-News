# Implementação da Fase 1 — Segurança e isolamento da persistência

## Resumo

A seleção do banco agora exige `TAN_ENV` explícito (`development`, `test` ou
`production`). Não houve conexão ao Neon, alteração de schema/dados, execução de
migração, envio de e-mail ou execução de scripts operacionais durante esta fase.

## Política de ambientes

- **Testes:** o `conftest.py` da raiz define `TAN_ENV=test` antes da coleta. O
  `DatabaseManager` exige um `db_path` explícito dentro do diretório temporário
  do sistema para SQLite. `DATABASE_URL` e `NEON_DATABASE_URL` não são fallback.
- **PostgreSQL de teste:** requer `TEST_DATABASE_URL`, host local (`localhost`,
  `127.0.0.1` ou `::1`), correspondência com `TAN_TEST_DATABASE_HOST` e
  `TAN_ALLOW_TEST_DATABASE=CONFIRM_DISPOSABLE_TEST_DATABASE`. A identidade de
  host/porta/banco/usuário é comparada com URLs de produção disponíveis no
  processo e no `.env`; a URL remota e identidades coincidentes são recusadas.
  Sem `TEST_DATABASE_URL`, a integração PostgreSQL é ignorada.
- **Desenvolvimento:** aceita SQLite; bloqueia URLs PostgreSQL, `NEON_DATABASE_URL`
  e configurações conflitantes entre `DATABASE_URL` e `DB_PATH`.
- **Produção:** exige `TAN_ENV=production` e `DATABASE_URL` PostgreSQL, sem
  `DB_PATH`, `TEST_DATABASE_URL` ou fallback por `NEON_DATABASE_URL`.
  `DatabaseManager` não inicializa schema automaticamente e configura conexões
  PostgreSQL como somente leitura por padrão. Escritas exigem
  `TAN_ALLOW_PRODUCTION_WRITES=CONFIRM_PRODUCTION_WRITES`; inicialização de schema
  ocorre somente pela CLI versionada da Fase 2. `upgrade` em produção exige
  flags CLI e também `TAN_ALLOW_PRODUCTION_SCHEMA=CONFIRM_SCHEMA_CHANGES` e
  `TAN_ALLOW_PRODUCTION_SCHEMA_MIGRATIONS=CONFIRM_PRODUCTION_SCHEMA_MIGRATIONS`;
  `baseline` exige sua confirmação CLI e
  `TAN_ALLOW_PRODUCTION_BASELINE=CONFIRM_PRODUCTION_BASELINE`.

O arquivo `.env.example` documenta as variáveis e não contém credenciais.
`data/*.db-wal` e `data/*.db-shm` também estão cobertos pelo `.gitignore`.

## Proteções implementadas

- [coleta/config.py](../coleta/config.py) centraliza o resolver, valida
  identidades de PostgreSQL e não cria diretórios ao importar.
- [coleta/db.py](../coleta/db.py) usa somente o destino resolvido, impede
  inicialização de schema em produção sem autorização e oferece conexão SQLite
  efetivamente somente leitura.
- A configuração de testes foi movida para o `conftest.py` da raiz, abrangendo
  testes em `tests/` e `coleta/`. As fixtures existentes continuam usando
  caminhos temporários próprios.
- Scripts de consulta ao Neon exigem `TAN_ENV=production`, confirmação CLI e
  `TAN_ALLOW_PRODUCTION_READS=CONFIRM_PRODUCTION_READ_ONLY`; conexões de consulta
  são read-only.
- Scripts de schema, limpeza e migração passaram a exigir flags e autorizações
  específicas. O script de teste PostgreSQL usa somente `TEST_DATABASE_URL`
  local e reverte a transação.
- A injeção de dados sintéticos e a validação NLP agora exigem SQLite temporário;
  limpeza de dados anteriores, persistência NLP e e-mail são opcionais e exigem
  confirmação. O e-mail não é importado nem enviado por padrão.
- [scripts/auditar_sqlite.py](../scripts/auditar_sqlite.py) passou a abrir o
  SQLite em modo somente leitura e executar apenas sob `main()`.
- A configuração de logging e a criação do diretório de logs foram retiradas do
  import de scripts; [analise/curador_app.py](../analise/curador_app.py) executa
  a interface somente pelo ponto de entrada `main()`.

## Scripts operacionais

| Operação | Proteção obrigatória |
|---|---|
| Leitura/auditoria/backup do Neon | `--confirm-production-read`, `TAN_ENV=production` e `TAN_ALLOW_PRODUCTION_READS` |
| Migrações versionadas | `python -m coleta.migrations status/check`; `upgrade` exige `--confirm-upgrade` e, em produção, `--confirm-production-upgrade` mais tokens de schema e escrita |
| Baseline de schema existente | `python -m coleta.migrations baseline --confirm-baseline`; em produção também `--confirm-production-baseline` e tokens específicos de schema, baseline e escrita |
| Limpeza de fixtures | `--apply --confirm-cleanup --confirm-production-read`, tokens de limpeza existentes e `TAN_ALLOW_PRODUCTION_CLEANUP` |
| Migração SQLite → PostgreSQL | `--execute --confirm-neon --confirm-production-read --confirm-production-write` e `TAN_ALLOW_PRODUCTION_MIGRATION` |
| INSERT PostgreSQL de teste | `--apply --confirm-test-db`, `TAN_ENV=test` e URL/host/token PostgreSQL de teste local |
| Injeção sintética | `--db-path` dentro do temp, `--confirm-injection` e `TAN_ALLOW_SYNTHETIC_DATA`; exclusão anterior exige flags adicionais |
| Validação NLP | `--db-path` dentro do temp; persistência e envio de e-mail são explicitamente opcionais e autorizados separadamente |
| Pipeline diário | `--run`, `--agendar` ou `--benchmark`, `--confirm-write`; produção exige confirmação CLI e tokens próprios |
| Exportação Astro | `--confirm-export`; produção também exige confirmação de leitura |

Nenhum desses comandos foi executado nesta implementação.

## Arquivos alterados/criados

- Configuração e acesso: `coleta/config.py`, `coleta/db.py`, `.env.example`.
- Isolamento: `conftest.py`; removida a fixture restrita de `tests/conftest.py`.
- Proteção de scripts: `scripts/aplicar_schema_incremental_neon.py`,
  `scripts/auditar_neon_direto.py`, `scripts/auditar_sqlite.py`,
  `scripts/backup_registros_teste_neon.py`, `scripts/checar_sequence_neon.py`,
  `scripts/check_seq.py`, `scripts/comparar_dados.py`,
  `scripts/exportar_para_astro.py`, `scripts/injetar_historico.py`,
  `scripts/limpar_registros_teste_neon.py`,
  `scripts/migrar_sqlite_postgres.py`, `scripts/pipeline_diario.py`,
  `scripts/testar_insert_neon.py` e `scripts/validacao_carga_nlp.py`.
- Importações sem efeitos colaterais: `analise/email_service.py` e
  `analise/curador_app.py`.
- Testes: `tests/test_persistence_safety.py`.
- Exclusões de arquivos locais: `.gitignore`.

## Validação

Executado com as variáveis de conexão removidas do processo e `TAN_ENV=test`:

```text
python -m pytest -q
73 passed, 1 skipped, 1 warning in 186.00s
```

O teste PostgreSQL foi ignorado por ausência de `TEST_DATABASE_URL`. A suíte
isolada de segurança também passou: `14 passed`. Os testes verificam seleção
explícita de SQLite temporário, bloqueio de destinos remotos/ambíguos, conexão
PostgreSQL de produção somente leitura por padrão, falha de escrita em SQLite
read-only e ausência de conexão ao importar scripts protegidos.

Os verificadores de sintaxe Pylance não encontraram erros nos arquivos Python
alterados. O ambiente Pylance ainda reporta `psutil` e `streamlit` como imports
não resolvidos; ambos constam em `requirements.txt`. Os fluxos que dependem
desses módulos não foram executados.

## Pendências e riscos residuais

- Configurar `TAN_ENV` explicitamente nos ambientes de execução. Em produção,
  provisionar `DATABASE_URL` e conceder tokens de escrita/schema apenas ao
  processo operacional autorizado.
- O PostgreSQL de teste precisa ser um serviço local descartável e usar
  credenciais distintas da produção. Esta fase não o provisionou nem conectou.
- Scripts de NLP, exportação, coleta e pipeline não foram executados. Seus
  caminhos de autorização foram revisados estaticamente e por testes de
  bloqueio; a validação funcional dessas integrações exige ambiente isolado.
- A suíte reportou um aviso preexistente de descontinuação do pacote
  `google.generativeai`; não foi alterado nesta fase.
- O Neon e o SQLite local de desenvolvimento não foram consultados ou
  modificados para validar a implementação.
