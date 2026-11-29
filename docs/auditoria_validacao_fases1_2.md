# Auditoria independente — persistência, Fases 1 e 2

## Parecer executivo

As Fases 1 e 2 trouxeram controles úteis: o destino do banco é selecionado explicitamente, testes SQLite exigem caminhos temporários, PostgreSQL de teste não usa `DATABASE_URL` como fallback, o `DatabaseManager` não cria schema automaticamente e a CLI de migrações exige autorizações distintas para produção.

**Ainda não recomendo avançar para a Fase 3 nem executar a migração de dados.** Permanecem bloqueios de segurança operacional, compatibilidade com schemas legados, validação PostgreSQL e consistência transacional. Não foi feita conexão ao Neon ou ao banco SQLite local de desenvolvimento nesta auditoria.

## Escopo e método

- Revisão estática das configurações, adaptadores, migrações, scripts operacionais, pipelines, curadoria e testes.
- Reprodução de dois comportamentos usando somente código de conversão SQL e SQLite temporário: falha pós-commit na validação de uma migração e erro ao converter uma consulta JSONB parametrizada.
- Suíte executada com `TAN_ENV=test`, sem `DATABASE_URL`, `NEON_DATABASE_URL` ou `TEST_DATABASE_URL`.
- Nenhum script de coleta, migração, limpeza, e-mail ou operação de banco real foi executado.
- O teste de e-mail simulado foi excluído da execução porque grava `logs/newsletter_preview.html`. O teste não envia e-mail, mas alteraria um arquivo persistente fora de um diretório temporário.

## Achados

### A-01 — Entradas de pipeline contornam confirmações específicas de produção

**Severidade: alta — corrigir antes da operação da Fase 3.**

O `DatabaseManager` exige `TAN_ALLOW_PRODUCTION_READS` ou `TAN_ALLOW_PRODUCTION_WRITES` para abrir uma conexão de produção. Isso impede o uso acidental baseado apenas na existência de `DATABASE_URL`. Porém, os controles adicionais de execução estão apenas em algumas CLIs:

- [`scripts/pipeline_diario.py`](../scripts/pipeline_diario.py) exige flags e `TAN_ALLOW_PRODUCTION_PIPELINE` dentro de `main()`.
- [`coleta/agendador.py`](../coleta/agendador.py) cria o `DatabaseManager` e executa coleta; seu job agendado importa e chama `PipelineDiarioOrquestrador` diretamente, sem passar por esse `main()`.
- [`analise/pipeline_ml.py`](../analise/pipeline_ml.py) expõe `--run` sem confirmação específica de pipeline; o botão do curador também chama `PipelineML.executar()` diretamente.

Consequentemente, quando o processo já dispõe do token de escrita, essas rotas podem gravar sem a confirmação de pipeline que a CLI correspondente exige. O token de escrita continua sendo uma barreira real, mas não substitui controles de execução consistentes em todos os pontos de entrada.

**Recomendação:** centralizar a autorização de execução de produção no serviço/orquestrador usado por CLI, scheduler e interface, e testar explicitamente cada ponto de entrada. O monitor também pode persistir resultados e emitir alertas externos; sua CLI não aplica uma confirmação específica de produção.

### A-02 — `upgrade()` pode lançar erro depois de confirmar as alterações

**Severidade: média — corrigir antes de aplicar migrações em dados existentes.**

Em [`coleta/migrations/runner.py`](../coleta/migrations/runner.py), `MigrationRunner.upgrade()` confirma a transação e só depois chama `self.check()`. A validação rejeita views e triggers adicionais. Foi reproduzido em SQLite temporário: com uma view preexistente, a migração cria e confirma o schema e o histórico; a validação posterior lança exceção, embora as alterações já estejam persistidas.

Isso produz um resultado ambíguo para o operador: a CLI reporta falha, mas o banco não voltou ao estado anterior. O teste existente cobre rollback quando a função de migração falha durante DDL, mas não esse erro de validação pós-commit.

**Recomendação:** validar o schema final antes do commit, dentro da mesma transação, e adicionar um teste que confirme rollback quando existir um objeto adicional.

### A-03 — Baseline estrito não acomoda o schema SQLite legado conhecido

**Severidade: alta — bloqueador de compatibilidade para a migração.**

O schema canônico em [`coleta/migrations/versions/0001_initial_schema.py`](../coleta/migrations/versions/0001_initial_schema.py) exige o índice `idx_artigos_criado_em`. O inicializador SQLite anterior, registrado em `HEAD:coleta/db.py`, criava os índices de cluster, status, publicação, URL e categoria, mas não esse índice. O comparador de schema exige igualdade exata dos índices; portanto, um banco criado somente pelo inicializador anterior será recusado pelo `baseline()`.

Além disso, a única migração disponível é a inicial. `upgrade()` recusa bancos que já tenham tabelas sem histórico, enquanto `baseline()` não altera o schema e só aceita uma correspondência exata. Não há migração versionada que adapte essa diferença legada. Isso não prova qual é a estrutura atual do Neon ou do arquivo SQLite local — ambos ficaram fora do escopo de leitura —, mas prova que a rota genérica de adoção do schema anterior não está coberta.

**Recomendação:** inventariar schemas de origem em cópias descartáveis, definir uma migração explícita para cada formato legado suportado e testar que dados e IDs sobrevivam. Não registrar baseline nem aplicar DDL em produção para contornar essa incompatibilidade.

### A-04 — Conversão de operador JSONB falha com chave parametrizada

**Severidade: média — corrigir ou delimitar antes de depender do adaptador PostgreSQL.**

Em [`coleta/db.py`](../coleta/db.py), a conversão de placeholders não distingue corretamente o operador JSONB `?` do placeholder na consulta `payload ? ?`. O caso com chave parametrizada foi reproduzido e termina em `ValueError` por contagem incompatível de parâmetros.

O teste existente em [`tests/test_persistence_phase2.py`](../tests/test_persistence_phase2.py) cobre operadores JSONB com literais (`payload ? 'categoria'`), mas não o caso parametrizado. Não foi identificado uso atual dessa forma na aplicação; o impacto conhecido é, portanto, de compatibilidade do adaptador, não de uma consulta atualmente localizada.

**Recomendação:** incluir casos parametrizados para `?`, `?|`, `?&` e `@?`, e executar a integração em PostgreSQL descartável.

### A-05 — Fase 2 ainda não foi validada em PostgreSQL

**Severidade: bloqueador de validação.**

O teste [`tests/test_database_integration.py`](../tests/test_database_integration.py) ignora a integração PostgreSQL quando `TEST_DATABASE_URL` não está definida. Na execução desta auditoria, essa variável foi removida e o teste PostgreSQL foi ignorado, conforme esperado. Os testes SQLite e os testes do adaptador não validam a interação real entre SQLAlchemy, psycopg, tipos/identidades PostgreSQL, introspecção do schema, transações e permissões `READ ONLY`.

O código do `DatabaseManager` adiciona `sslmode=require` para determinados hosts Neon/AWS; scripts que usam `psycopg.connect()` diretamente dependem dos parâmetros SSL presentes na URL. Não foi estabelecida uma conexão para verificar TLS, schema ou comportamento do servidor.

**Recomendação:** executar primeiro uma matriz de integração em PostgreSQL local descartável, incluindo upgrade, baseline, leitura, escrita, rollback e os operadores JSONB. Validar separadamente a configuração TLS dos scripts diretos, sem usar o Neon.

### A-06 — O isolamento do serviço de e-mail depende do chamador

**Severidade: média — fortalecer antes de ampliar testes ou automações.**

[`analise/email_service.py`](../analise/email_service.py) carrega `.env` também em `TAN_ENV=test` e não exige confirmação própria antes de enviar por Resend ou SendGrid. O script de validação impõe autorização para `--enviar-email`, mas uma chamada direta a `EmailService()` pode selecionar um provedor real a partir do ambiente. Os testes atuais usam explicitamente `provider="simulado"`; não foi observado envio real na suíte executada.

Há ainda um fallback para simulação quando o provedor selecionado não tem chave configurada, o que pode aparentar sucesso sem realizar o envio esperado.

**Recomendação:** tornar o modo simulado obrigatório em testes e exigir autorização explícita no próprio serviço para envio externo; diferenciar erro de configuração de simulação deliberada.

### A-07 — Datas de negócio e timestamps usam contratos diferentes

**Severidade: média, condicional ao fuso do servidor.**

[`coleta/time_utils.py`](../coleta/time_utils.py) define valores sem fuso como UTC; isso foi confirmado em execução. Já [`analise/curador_app.py`](../analise/curador_app.py) forma intervalos diários a partir de `datetime.combine(data_ref, ...)`, que é ingênuo, e [`scripts/pipeline_diario.py`](../scripts/pipeline_diario.py) obtém o rótulo da edição com a hora local e a data persistida com UTC em chamadas separadas.

Se o servidor operar em um fuso diferente de UTC, o início/fim do dia editorial pode deslocar-se, e a data exibida pode não corresponder à data gravada perto da meia-noite. O impacto depende do fuso configurado no ambiente, que não foi consultado nesta auditoria.

**Recomendação:** definir um fuso editorial explícito e calcular rótulo, janela de consulta e data persistida a partir do mesmo instante; cobrir virada de dia e limites de fuso em testes.

## Controles confirmados

- [`coleta/config.py`](../coleta/config.py) exige `TAN_ENV` explícito; em testes, caminhos SQLite precisam estar no diretório temporário. PostgreSQL de teste exige `TEST_DATABASE_URL`, host local, confirmação específica e verificação de identidade contra as URLs de produção; não há fallback para `DATABASE_URL`.
- O `DatabaseManager` não inicializa schema automaticamente; em produção, conexões são somente leitura sem o token de escrita. A CLI de migrações tem autorizações separadas para leitura, upgrade e baseline.
- Os testes de integração PostgreSQL são condicionais; a execução feita aqui não teve URL de banco e não acessou produção.
- O script de migração SQLite → PostgreSQL usa simulação como padrão e exige confirmações adicionais para escrita. Contudo, a coleta prévia das URLs do destino e as inserções ocorrem em conexões distintas; uma inserção concorrente pode fazer `ON CONFLICT DO NOTHING` não recuperar o ID vencedor, deixando sem mapeamento um `artigo_central_id` de `edicao_diaria`. A execução futura deve ocorrer com escritores suspensos e reconciliação posterior.
- Os 500 artigos locais, as tabelas do Neon e quaisquer credenciais não foram lidos. Este relatório não afirma quantidade, compatibilidade ou integridade de dados reais.

## Validação executada

Comando, com variáveis de banco removidas e sem gravar cache do pytest:

```powershell
$env:TAN_ENV = 'test'
$env:PYTHONDONTWRITEBYTECODE = '1'
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
Remove-Item Env:NEON_DATABASE_URL -ErrorAction SilentlyContinue
Remove-Item Env:TEST_DATABASE_URL -ErrorAction SilentlyContinue
python -m pytest -q -p no:cacheprovider -k 'not test_email_service_disparo_simulado'
```

Resultado real: **91 aprovados, 1 ignorado, 1 desmarcado**, 1 aviso (`google.generativeai` está depreciado), em 201,48 s. O teste ignorado foi a integração PostgreSQL sem `TEST_DATABASE_URL`; o desmarcado foi a simulação de e-mail que grava um arquivo em `logs/`. Portanto, esta não é uma execução de todos os testes sem exclusões. Nenhuma conexão ao Neon foi feita.

## Decisão e próximos passos

**Parecer: Fase 1 parcialmente aprovada para isolamento de testes; Fase 2 parcialmente aprovada como arquitetura inicial, mas não aprovada para uso/migração de produção. Fase 3 deve aguardar.**

Antes de reconsiderar:

1. Fechar os caminhos de execução de pipeline/scheduler que contornam a confirmação operacional.
2. Corrigir a validação pós-commit e adicionar o teste de rollback correspondente.
3. Definir e testar o caminho versionado para os schemas legados, incluindo o índice ausente.
4. Corrigir/cobrir os placeholders JSONB e validar tudo em PostgreSQL descartável.
5. Fortalecer as proteções do serviço de e-mail e fixar o fuso editorial.
6. Só então preparar uma migração ensaiada em cópias, com escritores suspensos, backup verificável, reconciliação de URLs/IDs/relacionamentos e consultas de validação antes de qualquer execução autorizada.

## Estado do repositório

No início da auditoria, a branch era `dev2`, sem alterações staged; já havia alterações preexistentes no worktree (15 arquivos rastreados modificados e 23 entradas não rastreadas). Não foram alterados código, `.env`, dados ou essas mudanças preexistentes. O único arquivo criado por esta auditoria é este relatório.
