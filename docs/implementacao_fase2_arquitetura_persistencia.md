# Implementação da Fase 2 — Schema versionado e persistência

## Resultado

A persistência agora usa migrações versionadas e um schema canônico comum a
SQLite e PostgreSQL. O schema inicial é
[0001_initial_schema.py](../coleta/migrations/versions/0001_initial_schema.py);
seu checksum SHA-256 é armazenado em `schema_migrations`. O runner valida a
ordem e integridade do histórico e compara tabelas, colunas, tipos, defaults,
constraints, índices, chaves estrangeiras, checks, views e triggers.

O `DatabaseManager` não cria ou altera schema durante a inicialização. Ele
valida o histórico e a estrutura em modo somente leitura e falha claramente se
o destino estiver vazio, não gerenciado ou divergente. A configuração de
testes continua exigindo SQLite temporário ou PostgreSQL local explicitamente
configurado; `DATABASE_URL` não é fallback de `TEST_DATABASE_URL`.

## Interface de migrações

Use `python -m coleta.migrations status` para inspecionar, sem escrever.
`check` valida se o schema está integralmente atualizado. Ambos são consultas
read-only, e produção exige `TAN_ENV=production` mais
`TAN_ALLOW_PRODUCTION_READS=CONFIRM_PRODUCTION_READ_ONLY`; o token de escrita
não substitui essa confirmação de leitura.

`upgrade` e `baseline` são operações explícitas, transacionais e recusam schemas
existentes sem histórico até que o operador escolha `baseline`. Esse comando
compara integralmente a estrutura antes de criar o histórico, sem alterar as
tabelas de negócio. Em produção, além das flags CLI, `upgrade` requer:

- `TAN_ALLOW_PRODUCTION_WRITES=CONFIRM_PRODUCTION_WRITES`
- `TAN_ALLOW_PRODUCTION_SCHEMA=CONFIRM_SCHEMA_CHANGES`
- `TAN_ALLOW_PRODUCTION_SCHEMA_MIGRATIONS=CONFIRM_PRODUCTION_SCHEMA_MIGRATIONS`

`baseline` requer:

- `TAN_ALLOW_PRODUCTION_WRITES=CONFIRM_PRODUCTION_WRITES`
- `TAN_ALLOW_PRODUCTION_SCHEMA=CONFIRM_SCHEMA_CHANGES`
- `TAN_ALLOW_PRODUCTION_BASELINE=CONFIRM_PRODUCTION_BASELINE`

Nenhum comando de status, baseline ou upgrade foi executado contra Neon ou
SQLite local. Não aplique `baseline` em produção até executar uma auditoria
read-only, confirmar que o schema existente corresponde exatamente ao schema
canônico e aprovar formalmente o registro de histórico.

## Compatibilidade e transações

- O adaptador PostgreSQL traduz placeholders posicionais `?` com scanner que
  ignora literais, identificadores, comentários e strings dollar-quoted; também
  preserva operadores JSON `?`, `?|`, `?&` e `@?`.
- `RETURNING` só é acrescentado quando o SQL o solicita. `executemany` usa
  execução em lote, e exceções propagadas permitem rollback.
- Conexões SQLite fecham ao sair do contexto, confirmando transações em sucesso
  e revertendo-as em erro.
- O DDL de NER foi removido do fluxo de aplicação; todo DDL fica concentrado no
  sistema versionado de migrações.
- Helpers em `coleta/time_utils.py` normalizam timestamps para UTC. Consultas
  SQLite de intervalo comparam valores em offsets distintos por instante, e
  PostgreSQL usa `TIMESTAMPTZ` para publicação e criação de artigos.

## Validação

Os testes de migração, integridade, scanner SQL, lote, rollback, ciclo de vida
SQLite, UTC e isolamento são executados com bancos temporários:

```text
python -m pytest -q
92 passed, 1 skipped, 1 warning in 191.70s

python -m pytest -q tests/test_persistence_phase2.py tests/test_persistence_safety.py
33 passed in 3.52s
```

Os comandos foram executados com `TAN_ENV=test` e sem `DATABASE_URL`,
`NEON_DATABASE_URL` ou `TEST_DATABASE_URL` no processo; o teste PostgreSQL foi
ignorado por ausência de `TEST_DATABASE_URL`. `git diff --check` passou. As
verificações de sintaxe Pylance não encontraram erros. Seus diagnósticos
registraram somente alertas de variáveis não utilizadas em `coleta/db.py` e
`analise/curador_app.py`, além do import `streamlit` não resolvido no ambiente
Pylance, embora o pacote esteja declarado em `requirements.txt`.

Não foi provisionado PostgreSQL local para validar o driver e as introspecções
de schema em execução real; essa validação permanece pendente em ambiente
descartável. As conexões de produção verificadas pelos testes são simuladas;
nenhuma conexão ao Neon foi aberta. A suíte usa bancos SQLite temporários, não o
arquivo SQLite local de desenvolvimento.

Nenhuma migração de dados foi executada. A migração dos 500 artigos do SQLite
para PostgreSQL permanece fora do escopo desta fase.

## Atualização — correções de segurança e compatibilidade

O runner agora valida histórico e schema final antes de confirmar a transação;
falhas de validação revertem DDL e histórico. A nova migração
[`0002_artigos_criado_em_index.py`](../coleta/migrations/versions/0002_artigos_criado_em_index.py)
preserva o checksum de `0001` e cria o índice sem reescrever a migração
publicada. O `baseline` aceita somente a variante legada que corresponde ao
schema conhecido exceto pela ausência desse índice; ela fica registrada em
versão 1, e `upgrade` aplica a versão 2. Outras divergências continuam
recusadas.

O scanner de placeholders também cobre o operador JSON `payload ? ?` com chave
parametrizada. Testes focados verificam essa tradução, o rollback quando há
view preexistente e a preservação de dados no baseline legado. Esta cobertura
foi executada somente em SQLite temporário; a validação PostgreSQL continua
pendente.
