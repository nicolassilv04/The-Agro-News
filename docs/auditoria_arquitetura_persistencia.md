# Auditoria da arquitetura de persistência

> **Nota de atualização (2026-11-29):** este arquivo é um snapshot histórico,
> não uma descrição garantida do estado atual. Desde a auditoria, o código
> passou a exigir `TAN_ENV`, separou `TEST_DATABASE_URL`, bloqueou DDL no
> `DatabaseManager`, adotou migrações versionadas e desativou o script
> incremental antigo. Algumas afirmações deste snapshot sobre `conftest.py`,
> configuração, proteção de testes e scripts não refletem o código atual.
> A classificação antiga dos 500 artigos SQLite como sintéticos também foi
> supersedida pela instrução do responsável: o conjunto deve ser tratado como
> real e preservado para a migração; não se deve descartar nenhum registro
> com base naquela classificação. A leitura read-only mais recente encontrou
> 500 artigos locais e 50 artigos Neon, sem correspondências por URL/hash.
> O relatório [finalização da integração](finalizacao_integracao_banco.md)
> registra o estado e os limites mais recentes. Nenhuma escrita ou migração
> no Neon foi executada.

**Escopo:** auditoria estática da persistência, dos fluxos de escrita, dos testes e da relação com o portal Astro.

**Restrição:** nenhum arquivo preexistente foi alterado; nenhum banco, teste, script, pipeline ou serviço externo foi executado nesta auditoria.

## 1. Conclusão executiva

A aplicação usa uma camada híbrida SQLite/PostgreSQL, mas a escolha do destino depende principalmente de variáveis de ambiente e não de uma separação explícita entre desenvolvimento, teste e produção. Essa configuração deixa caminhos reais de escrita vulneráveis a uma `DATABASE_URL` inesperada.

O principal risco não é uma limitação do Neon, mas a ambiguidade de configuração combinada com rotinas que fazem escrita automaticamente:

- `DatabaseManager()` usa `DATABASE_URL` quando não recebe `db_path` ou `database_url`; o fallback local é SQLite. A inicialização da classe executa DDL.
- Alguns scripts priorizam `NEON_DATABASE_URL`, enquanto a aplicação principal usa `DATABASE_URL`. Os dois caminhos podem apontar a destinos diferentes.
- O gerador de dados sintéticos chama `DatabaseManager()` sem fixar SQLite e, por padrão, apaga artigos que correspondem a um padrão de URL antes de inserir 500 itens.
- O script incremental do Neon contém DDL e um `UPDATE` e executa essas operações no nível do módulo, sem exigir confirmação.
- O isolamento de teste bloqueia alguns usos acidentais, mas há uma combinação de parâmetros que o contorna: `db_path` explícito faz a validação passar mesmo quando `database_url` também foi fornecida; a seleção final então prioriza `database_url`.

O estado de dados de referência abaixo vem da auditoria read-only anterior, não de uma nova consulta nesta tarefa: 500 artigos sintéticos no SQLite; 50 artigos originais no Neon, IDs 1–50; zero linhas nas tabelas auxiliares do Neon após a limpeza autorizada. A conclusão anterior foi não migrar o conjunto sintético de 500 itens como acervo editorial.

**Recomendação:** não iniciar a migração definitiva enquanto a origem dos dados e o destino de cada processo não forem explícitos. Primeiro, tornar a configuração fail-closed, separar credenciais e privilégios, retirar DDL do startup, formalizar migrações e validar um banco PostgreSQL descartável. Migrar somente conteúdo editorial validado — não a massa sintética conhecida.

## 2. Escopo, método e limites

Foram inspecionados estaticamente a camada [coleta/db.py](../coleta/db.py), configuração, coletor, monitor, processamento e seleção editorial, curador, scripts de banco, testes, documentação e fontes Astro.

A busca por referências a `DatabaseManager`, conexão e configuração de banco encontrou **60 ocorrências em 28 arquivos Python**. Esse número conta referências encontradas, não 60 operações independentes. Foram identificados oito módulos de teste com nomes convencionais (`test_*.py`/`*_test.py`) e `tests/conftest.py`; há ainda `scripts/testar_insert_neon.py`, que não segue o padrão normal de descoberta do pytest, mas executa operações no nível do módulo.

Limites:

- Nenhuma conexão a SQLite ou PostgreSQL foi aberta nesta auditoria; não houve nova confirmação do estado ao vivo do Neon.
- Não foram executados testes, scripts, scraping, tarefas agendadas, builds ou chamadas a APIs.
- Nenhum arquivo de log foi aberto nesta etapa. A auditoria anterior registrou que `logs/` não continha arquivos de log consultáveis.
- Não foi possível confirmar o ambiente efetivo de deploy nem a configuração de secrets da hospedagem.
- Os arquivos `.env` não foram reproduzidos nem seus valores incluídos neste relatório.

## 3. Inventário de dados e persistência

O snapshot abaixo é o resultado documentado na auditoria anterior:

| Tabela | SQLite local | Neon após a limpeza autorizada | Observação |
|---|---:|---:|---|
| `artigos` | 500 | 50 | Os 500 locais foram classificados como massa sintética; Neon preserva os IDs originais 1–50 |
| `coleta_execucoes` | 0 | 0 | Histórico |
| `monitor_execucoes` | 0 | 0 | Histórico |
| `edicoes` | 7 | 0 | Seis edições locais tinham payload de teste; uma dependia dos artigos sintéticos |
| `edicao_diaria` | 5 | 0 | Posições locais associadas aos artigos sintéticos |

O código usa cinco tabelas principais: `artigos`, `coleta_execucoes`, `monitor_execucoes`, `edicoes` e `edicao_diaria`. O arquivo [data/tan_news.db](../data/tan_news.db) é o destino SQLite padrão; o portal Astro, em separado, usa JSONs versionados em [src/content/](../src/content/).

## 4. Fluxo da arquitetura atual

```mermaid
flowchart LR
  F[Feeds e páginas de portais] --> C[Pipeline de coleta]
  C --> DBM[DatabaseManager]
  DBM -->|DATABASE_URL ausente| SQ[(SQLite local)]
  DBM -->|DATABASE_URL configurada| PG[(PostgreSQL / Neon)]
  C --> M[Monitor de portais]
  DBM --> ML[Pipeline ML e seleção diária]
  ML --> ED[edicoes e edicao_diaria]
  ED --> CUR[Curador Streamlit]
  CUR --> EXP[Exportador Astro]
  EXP --> JSON[src/content/*.json]
  JSON --> SSG[Astro SSG + Pagefind]
  SSG --> WEB[Hospedagem estática]
```

O caminho até o banco é compartilhado por coleta e análise, mas o portal público não consulta o banco em tempo de requisição: o build estático consome coleções locais.

## 5. Camada `DatabaseManager`

[DatabaseManager](../coleta/db.py#L26) centraliza a maior parte do acesso e escolhe SQLite ou PostgreSQL com base nos argumentos e no ambiente. Quando não recebe configuração explícita, usa `DATABASE_URL`; sem essa variável, usa o caminho SQLite padrão. `NEON_DATABASE_URL` não é a variável central da aplicação.

Na construção, a classe:

1. cria engine/pool para PostgreSQL ou prepara o caminho SQLite;
2. cria o diretório do SQLite quando necessário;
3. chama `inicializar_banco()` automaticamente.

Esse último passo executa DDL e alterações incrementais ao instanciar o gerenciador. Portanto, uma operação aparentemente de leitura — por exemplo, consultar status por um comando que cria `DatabaseManager()` — pode necessitar de permissões de escrita no schema e pode modificar o banco.

Pontos positivos: há métodos compartilhados para inserção, deduplicação por URL, métricas e operações editoriais; a inserção de artigo usa unicidade de URL; operações transacionais do wrapper PostgreSQL fazem commit no fim do contexto e rollback quando uma exceção escapa.

Pontos frágeis: a abstração preserva a API SQLite por meio de tradução textual de SQL, não de um mapeamento de dialeto completo; há SQL específico duplicado por backend; o ciclo de vida do schema está ligado ao startup; e a escolha do banco não é injetada obrigatoriamente nos consumidores.

## 6. Configuração e seleção do banco

[coleta/config.py](../coleta/config.py#L13) carrega `.env` com `override=False`, cria `data/` e `logs/` ao importar e define `DATABASE_URL` com fallback para SQLite. O processo pode, portanto, herdar um destino diferente do fallback local sem alteração do código.

Há duas convenções concorrentes:

- aplicação e `DatabaseManager`: `DATABASE_URL`;
- scripts Neon: `NEON_DATABASE_URL` e, como fallback, `DATABASE_URL`.

Se as duas variáveis estiverem definidas e divergirem, a aplicação e os scripts diretos podem operar em bancos diferentes. Se somente `NEON_DATABASE_URL` estiver definida, a aplicação principal não a usa. A existência de `DB_PATH` em [analise/curador_app.py](../analise/curador_app.py#L24) não força SQLite: a variável é definida, mas o gerenciador global é construído sem `db_path`.

**Risco confirmado:** o destino pode ser selecionado implicitamente pelo ambiente local ou pelo serviço que inicia o processo. Não há um identificador de ambiente obrigatório que faça a aplicação recusar inicialização diante de uma configuração ambígua.

## 7. Schema e relacionamentos

O schema é criado em dois locais: [DatabaseManager](../coleta/db.py#L112) e [scripts/aplicar_schema_incremental_neon.py](../scripts/aplicar_schema_incremental_neon.py#L1). O schema PostgreSQL do gerenciador adiciona colunas e cria tabelas auxiliares, mas pressupõe que `public.artigos` já exista: não cria a tabela base em um banco vazio.

Diferenças documentadas entre as bases:

- IDs de artigo: SQLite usa `INTEGER PRIMARY KEY AUTOINCREMENT`; Neon usa identidade `BIGINT`. Os IDs não são intercambiáveis.
- `publicado_em`: SQLite `TEXT` ISO-8601; Neon `TIMESTAMPTZ`.
- `criado_em`: SQLite `TEXT`; Neon `TIMESTAMPTZ`.
- `corpo_texto`: não nulo no schema SQLite original; nullable no Neon observado.
- `processado_status`: validação mais estrita no Neon do que no SQLite.
- `edicoes.data_edicao` não tem unicidade; repetir a geração pode criar múltiplas edições para a mesma data.
- `edicao_diaria` tem unicidade em `(data_edicao, posicao)`, mas não há chave estrangeira para `artigos.id`.

A auditoria anterior não encontrou chaves estrangeiras declaradas nas cinco tabelas. `edicao_diaria.artigo_central_id` e `cluster_id` são relações lógicas mantidas pela aplicação. `edicoes` se relaciona com `edicao_diaria` pela data, sem `edicao_id` ou constraint. Os JSONs de edição também podem carregar IDs de artigos sem proteção referencial.

```mermaid
erDiagram
  ARTIGOS ||--o{ EDICAO_DIARIA : "artigo_central_id lógico, sem FK"
  EDICOES }o--o{ EDICAO_DIARIA : "associação por data, sem constraint"
  COLETA_EXECUCOES
  MONITOR_EXECUCOES
```

## 8. Compatibilidade SQL, datas e serialização

O código mantém consultas separadas para alguns filtros temporais. SQLite compara valores ISO armazenados como texto com `datetime('now', ...)`; PostgreSQL usa `NOW()`, `INTERVAL` e casts para `TIMESTAMPTZ`. A comparação textual pode divergir da comparação cronológica quando os timestamps têm offsets ou formatos diferentes. Os dados também misturam horários UTC e relógio local em pontos diferentes do pipeline.

Há um ponto positivo em `obter_artigos_periodo`: o ramo PostgreSQL faz cast explícito para `TIMESTAMPTZ`. Ainda assim, a migração precisa validar tipo, timezone e nulos antes de depender de filtros usados pela coleta e curadoria.

O wrapper PostgreSQL converte cada `?` em `:pN` percorrendo o texto SQL caractere a caractere. A conversão não reconhece aspas, comentários ou operadores, então um `?` literal pode ser interpretado como placeholder. O wrapper também acrescenta `RETURNING id` a todo `INSERT` que não declare esse retorno e executa `executemany` como repetição de instruções individuais. Isso exige testes de compatibilidade específicos antes de ampliar o uso PostgreSQL.

## 9. Transações e consistência editorial

`sincronizar_aprovacao_edicao()` atualiza `edicoes`, `edicao_diaria` e artigos centrais no mesmo contexto transacional, o que é preferível a atualizações separadas.

Há, porém, caminhos não atômicos:

- O pipeline diário atualiza artigos durante o processamento, depois grava `edicoes` e `edicao_diaria` em operações distintas. Falha entre essas etapas pode deixar estado parcial.
- `salvar_edicao()` sempre insere; não há idempotência por data.
- `salvar_edicao_diaria()` faz upsert por data/posição e redefine `aprovado=0`, mesmo quando a posição já existia. Uma reexecução pode desfazer aprovação anterior.
- A aprovação por data atualiza todas as linhas de `edicoes` daquela data, pois a data não é única.
- Não há constraint de FK para impedir que posições apontem a artigo inexistente.

O conjunto atual permite duplicidade de versões e divergência entre payload JSON, edição diária, artigo e status de aprovação.

## 10. Coleta e monitoramento

`PipelineColeta` descobre links, consulta URLs existentes, extrai apenas candidatos novos, insere artigos e registra métricas em `coleta_execucoes`. A unicidade da URL protege contra duplicidade concorrente, mas a consulta de pré-checagem e a gravação são operações distintas; o `ON CONFLICT` é a defesa final.

Ao final do ciclo, o pipeline também executa `executar_verificacao_completa()` quando não há filtro de categoria. O monitor grava `monitor_execucoes` e pode enviar alertas para Telegram/Discord se um portal estiver inativo.

[coleta/agendador.py](../coleta/agendador.py#L111) agenda coleta recorrente, monitoramento diário e pipeline diário às 05:00; por padrão, executa também uma coleta ao iniciar. [scripts/pipeline_diario.py](../scripts/pipeline_diario.py#L460) possui seu próprio agendador às 05:00. Iniciar ambos pode duplicar a geração diária. O monitor também é executado ao final da coleta e por um job diário independente, o que pode produzir linhas repetidas.

## 11. Processamento ML e pipeline diário

O pipeline diário lê artigos recentes, calcula embeddings e clusters, persiste resultados e escolhe até cinco tópicos. Para cada tópico pode chamar Persona/Gemini e previsão Polymarket; depois atualiza campos do artigo central, salva a edição, salva posições diárias e aguarda aprovação.

O script [scripts/validacao_carga_nlp.py](../scripts/validacao_carga_nlp.py#L135) não é somente uma validação sem efeitos: constrói `DatabaseManager()` sem destino explícito, atualiza cluster/embedding de artigos e invoca uma rotina de disparo de edição de teste. Dependendo das credenciais e do provedor configurado, isso pode escrever no banco escolhido por `DATABASE_URL` e enviar e-mail real.

A escolha de `DatabaseManager()` por padrão também torna os caminhos de execução do coletor, seletor, monitor e pipeline diário dependentes do ambiente de cada processo.

## 12. Curador editorial

[analise/curador_app.py](../analise/curador_app.py#L24) instancia `DatabaseManager()` no nível global; iniciar a interface já inicializa o banco e seu schema. A interface salva alterações de texto e previsão durante a interação, além de aprovar as matérias e exportar edições. Assim, o destino é o configurado por `DATABASE_URL`, não necessariamente o `DB_PATH` declarado no arquivo.

O botão de exportação aciona o exportador com `forcar_status=True`. O fluxo da interface verifica o estado de aprovação dos stories, mas a opção `force` também existe na CLI e permite ignorar o status quando usada diretamente.

O curador depende de IDs numéricos de artigo e de relações lógicas sem FK. A atualização de aprovação por data pode atingir versões duplicadas de `edicoes`.

## 13. Identidade e referências de IDs

Os IDs locais 1–50 coincidem numericamente com os IDs originais do Neon, mas representam URLs distintas. Logo, igualdade de ID não é evidência de identidade entre bancos. A auditoria anterior encontrou zero URLs comuns entre os 500 artigos SQLite e os 50 artigos Neon.

O migrador atual não copia os IDs dos artigos e captura os IDs PostgreSQL retornados para formar um mapa. Essa é a direção correta, mas o mapa não é aplicado a todos os lugares:

- `edicao_diaria.artigo_central_id` sem mapeamento vira `NULL`, sem falha obrigatória;
- o JSON de `edicoes.conteudo_json` é inserido sem remapear IDs incorporados;
- referências entre edição e artigo não têm constraint para detectar inconsistência.

No Astro, IDs de notícia e edição são strings determinísticas baseadas em data e posição, não nos IDs do banco. O vínculo com o artigo original e a URL de origem não é preservado como identidade referencial no documento exportado.

## 14. Revisão do migrador SQLite → PostgreSQL

[scripts/migrar_sqlite_postgres.py](../scripts/migrar_sqlite_postgres.py#L60) é dry-run sem flags; para gravar exige `--execute --confirm-neon`. Ele compara URLs normalizadas, evita inserir URLs já existentes, cria IDs novos para artigos e executa a escrita dentro do contexto transacional do Psycopg.

Ainda não é suficiente para produção:

1. Usa `NEON_DATABASE_URL` ou `DATABASE_URL`, sem validar nome/ambiente do destino.
2. A leitura SQLite não usa URI `mode=ro`; não é um mecanismo formalmente read-only.
3. A leitura de URLs do Neon e a gravação são conexões distintas, criando uma janela de concorrência. `ON CONFLICT` protege artigos por URL, mas não resolve todas as colisões de edição.
4. `edicoes` existentes são tratadas por data, sem identificar versão/payload; várias edições do mesmo dia podem ser ignoradas.
5. IDs em `conteudo_json` não são remapeados.
6. Referências de `edicao_diaria` não mapeadas são convertidas para `NULL`.
7. Não valida integralmente o resultado após a gravação nem apresenta um plano de rollback de negócio.
8. Não prova a procedência editorial dos registros de origem.

A aprovação de duas flags não substitui backup independente, ambiente staging, validação do destino, reconciliação de relacionamentos e autorização operacional.

## 15. Scripts auxiliares e efeitos possíveis

| Arquivo | Comportamento observado | Risco/controle |
|---|---|---|
| [scripts/injetar_historico.py](../scripts/injetar_historico.py#L232) | Gera 500 itens sintéticos; `limpar_anteriores=True` por padrão executa `DELETE` por padrão de URL; usa `DatabaseManager()` sem fixar SQLite | **Crítico:** se `DATABASE_URL` apontar ao Neon, limpeza e carga podem atingir produção. O histórico Git comprova a existência do gerador, não a hora de execução |
| [scripts/aplicar_schema_incremental_neon.py](../scripts/aplicar_schema_incremental_neon.py#L1) | Conecta no nível do módulo; executa `ALTER TABLE`, `UPDATE` em artigos e cria índices/tabelas; usa fallback de URL | **Crítico:** sem flag de confirmação, backup ou `main` guard; importar o arquivo também executa a rotina |
| [scripts/testar_insert_neon.py](../scripts/testar_insert_neon.py#L1) | No nível do módulo, conecta via `NEON_DATABASE_URL`/`DATABASE_URL`, insere ID fixo 99999 e depois o exclui dentro de `engine.begin()` | **Alto:** não deixa a linha de teste quando termina com sucesso, mas realiza escrita real e a transação confirma o insert+delete; não exige autorização |
| [scripts/validacao_carga_nlp.py](../scripts/validacao_carga_nlp.py#L135) | Atualiza clusters/embeddings e chama envio de edição de teste | **Alto:** pode escrever no banco padrão e, conforme configuração do e-mail, enviar mensagem externa |
| [scripts/limpar_registros_teste_neon.py](../scripts/limpar_registros_teste_neon.py#L1) | Simulação padrão read-only; `--apply` exige flags, variável de confirmação, backup com hash e comparação dos registros no banco | Controle mais forte entre os scripts de mutação; ainda depende de URL fornecida pelo ambiente e precisa manter as validações do snapshot |
| [scripts/backup_registros_teste_neon.py](../scripts/backup_registros_teste_neon.py#L1) | Faz SELECT das fixtures e grava JSON local; escolhe `NEON_DATABASE_URL` ou `DATABASE_URL` | É um backup forense limitado, não backup integral; conexão não é marcada `READ ONLY`; o nome usa timestamp de segundos e `write_text` pode sobrescrever arquivo com mesmo nome |
| [scripts/auditar_neon_direto.py](../scripts/auditar_neon_direto.py#L1), [check_seq.py](../scripts/check_seq.py#L1), [checar_sequence_neon.py](../scripts/checar_sequence_neon.py#L1), [comparar_dados.py](../scripts/comparar_dados.py#L1) | Consultas diretas; os scripts de sequência consultam estado/metadados | O SQL observado é de leitura, mas as sessões não impõem `READ ONLY`; não usar como prova de read-only estrutural |
| [scripts/auditar_sqlite.py](../scripts/auditar_sqlite.py#L1) | Auditoria SQLite com conexão normal | Executa consultas de leitura, mas não usa URI `mode=ro`; abrir caminho inexistente pode criar arquivo vazio |

Nenhum script desta tabela foi executado nesta auditoria.

## 16. Testes e isolamento

Os testes unitários de coleta, análise, curadoria e exportação usam caminhos temporários SQLite em vários casos e removem diretórios/arquivos ao final. [tests/test_database_integration.py](../tests/test_database_integration.py#L61) também testa SQLite isolado e tem um teste PostgreSQL opt-in via `TEST_DATABASE_URL`, que insere e depois apaga um artigo.

As proteções existentes são incompletas:

- [tests/conftest.py](../tests/conftest.py#L6) define `TAN_TEST_MODE=1` e compara `TEST_DATABASE_URL` somente com `DATABASE_URL`; não compara com `NEON_DATABASE_URL`.
- Se `db_path` e `database_url` forem fornecidos simultaneamente, a validação de teste considera `db_path` suficiente, mas a seleção final prioriza `database_url`. É possível, portanto, validar uma configuração SQLite e usar um destino PostgreSQL.
- A integração PostgreSQL pode modificar qualquer base apontada por `TEST_DATABASE_URL`; não verifica host, database name, usuário ou segregação de schema em relação à produção.
- O teste opt-in compartilha tabelas da base apontada, executa a inicialização de schema e usa uma URL de fixture fixa; isso não garante isolamento contra paralelismo ou uso compartilhado.
- A variável `TAN_TEST_MODE` protege apenas caminhos que passam pelo `DatabaseManager`; scripts com Psycopg/SQLAlchemy diretos não passam pelo guard.
- [scripts/testar_insert_neon.py](../scripts/testar_insert_neon.py#L1) não segue o nome padrão `test_*.py`, mas continua sendo executável/importável e tem efeitos no nível do módulo.

Em uma etapa anterior, a suíte foi reportada como 59 aprovados, 1 teste PostgreSQL ignorado e 0 falhas. **Esse resultado não foi revalidado aqui**, pois a missão atual proíbe executar testes.

## 17. Portal Astro e publicação

[astro.config.mjs](../astro.config.mjs) define saída estática; [package.json](../package.json) executa `astro check`, `astro build` e Pagefind. [src/lib/content.ts](../src/lib/content.ts) consulta exclusivamente as coleções locais do Astro, e [src/content/config.ts](../src/content/config.ts) define schemas Zod para notícias, edições e categorias. Não foi encontrada referência a Neon ou driver de banco nas fontes Astro examinadas.

[ExportadorAstro](../analise/exportador_astro.py#L207) grava JSONs em `src/content/news/` e `src/content/editions/`. Os IDs são gerados por data/posição (`real-news-...` e `edition-...`), e arquivos podem ser substituídos em reexportações. A exportação não é uma transação atômica do conjunto inteiro; cada arquivo temporário é substituído individualmente. O processo de geração de estáticos e o banco são, portanto, duas fontes de estado que precisam ser reconciliadas.

O [README](../README.md) descreve um workflow `.github/workflows/ci.yml`, mas esse arquivo não está presente no checkout nem entre os arquivos rastreados consultados. Não foi encontrada configuração rastreada de deploy de backend. A hospedagem e o deploy efetivos não foram verificados; o projeto disponível descreve o Astro como SSG estático.

## 18. Segredos, logs e backups

O `.env` local está ignorado pelo Git, assim como o diretório `backups/`; o valor de qualquer credencial não é reproduzido aqui. O `.env.example` é o lugar apropriado para placeholders, nunca para valores reais. A auditoria anterior encontrou sidecars `data/tan_news.db-wal` e `data/tan_news.db-shm`; eles ficaram intactos. O [`.gitignore`](../.gitignore) ignora `data/tan_news.db`, mas não contém regra explícita para os sufixos `-wal` e `-shm`, que apareceram como arquivos não rastreados no estado verificado.

Os logs da coleta usam rotação local conforme a configuração, mas a presença de arquivo de log não foi confirmada nesta etapa. Erros de conexão são registrados em alguns caminhos; mensagens de exceção não devem ser tratadas como seguramente sanitizadas. Nunca registrar URL completa, tokens ou parâmetros de conexão.

Os backups de dados de teste do Neon são snapshots direcionados às fixtures e tabelas da limpeza anterior. Eles não substituem backup verificável do SQLite, dos 50 artigos originais Neon ou do banco completo. Os backups precisam de retenção, checksum, política de não sobrescrita e teste de restauração isolada.

## 19. Matriz de riscos

| Prioridade | Risco | Evidência | Consequência |
|---|---|---|---|
| **Crítica** | Destino de banco implícito e divergência `DATABASE_URL`/`NEON_DATABASE_URL` | Seleção diferente em `DatabaseManager` e scripts diretos | Escrita em produção por comando executado localmente ou em serviço mal configurado |
| **Crítica** | Gerador sintético pode apagar e inserir usando o banco padrão | [injetar_historico.py](../scripts/injetar_historico.py#L232), limpeza ativada por padrão e ausência de `db_path` explícito | Perda/contaminação de dados no banco que `DATABASE_URL` resolver |
| **Crítica** | Script de schema faz DDL/DML sem confirmação e ao importar | [aplicar_schema_incremental_neon.py](../scripts/aplicar_schema_incremental_neon.py#L1) executa no nível do módulo | Alteração de estrutura e preenchimento de artigos fora de uma migração revisada |
| **Alta** | Guard de teste contornável com ambos os parâmetros; Neon não comparado | `DatabaseManager.__init__` e `tests/conftest.py` | Teste ou integração pode usar destino de produção |
| **Alta** | NER tenta alterar schema durante persistência e engole erro de DDL | `_garantir_colunas_ner()` executa `ALTER TABLE` e captura exceções amplamente | DDL em runtime, falha de schema mascarada e escrita inconsistente |
| **Alta** | Pipeline diário não é atômico e pode duplicar/retirar aprovação | Escritas separadas; `salvar_edicao` insere; upsert diário redefine aprovação | Edição parcial, duplicada ou aprovação perdida |
| **Alta** | IDs e relações de edição não são completamente remapeados/constraintados | Sem FK; IDs em JSON sem remapeamento no [migrador](../scripts/migrar_sqlite_postgres.py#L201) | Edições órfãs ou ligadas ao artigo errado após migração |
| **Alta** | Execução simultânea de agendadores | Dois schedulers diários e monitor adicional ao fim da coleta | Duplicação de edição, coleta e históricos |
| **Média** | Comparação temporal divergente entre formatos/timezones | SQLite textual, timestamps locais/UTC e tipos diferentes | Seleção incorreta de notícias por período |
| **Média** | Exportação Astro e banco não são uma única publicação transacional | JSON gerado por arquivos com IDs próprios | Portal pode ficar em estado parcial ou desatualizado |
| **Média** | Backups auxiliares sem sessão read-only e sem proteção robusta contra colisão de nome | Scripts de backup/auditoria | Risco operacional e snapshot incompleto/sobrescrito |
| **Baixa/Média** | README referencia CI não presente no checkout | Workflow não encontrado | Expectativa incorreta de validação automática |

“Crítica” indica possibilidade de impacto direto em dados de produção se o caminho for executado com variável apontando ao Neon; não significa que essas rotinas tenham sido executadas nesta auditoria.

## 20. Arquitetura recomendada e etapas futuras

### Arquitetura alvo

1. **Configuração explícita e fail-closed:** um único ponto de configuração tipado; ambiente (`test`, `development`, `production`) obrigatório; nenhuma escolha de banco por fallback silencioso. Testes unitários devem receber caminho temporário SQLite; testes PostgreSQL só aceitam uma base descartável explicitamente designada.
2. **Barreira de produção para testes:** comparar destino normalizado — host, database e usuário — contra todos os destinos de produção; recusar qualquer coincidência. Não aceitar `db_path` como prova de isolamento se também houver URL PostgreSQL.
3. **Privilégios separados:** runtime da aplicação sem `ALTER`/`CREATE`; migrações executadas por identidade distinta. Tarefas de leitura usam credencial read-only e `SET TRANSACTION READ ONLY`.
4. **Schema versionado:** migrações numeradas e revisadas; startup do `DatabaseManager` sem DDL. Declarar FKs e constraints quando os dados tiverem sido reconciliados; manter `artigo_central_id` referencialmente íntegro.
5. **Persistência atômica:** edição, posições, estado dos artigos e auditoria devem ser gravados numa transação por edição. Definir idempotência/versionamento e evitar redefinir aprovação em reexecuções não aprovadas.
6. **IDs e proveniência:** IDs do PostgreSQL como chaves locais; `url` normalizada com política documentada para deduplicação; mapa de IDs obrigatório em todos os campos relacionais e JSON; armazenar URL/ID de origem na publicação estática.
7. **Pipeline único:** um único scheduler de produção com lock distribuído ou mecanismo equivalente para impedir execução concorrente; chamadas externas e alertas desligados em testes.
8. **Astro:** manter SSG se esse for o modelo de publicação, mas tratar exportação como etapa versionada e revisável, validando todo o conjunto antes de publicar e evitando sobrescritas silenciosas por posição.

### Plano por fases e critérios de aceite

**Fase 0 — Preservação e reconciliação**

- Fazer snapshots independentes do SQLite e Neon, checksum e restauração em ambiente isolado.
- Confirmar procedência e conjunto de URLs antes de qualquer migração.
- **Aceite:** backups verificáveis e estado dos 50 artigos originais documentado; nenhuma alteração de produção.

**Fase 1 — Isolamento de ambientes**

- Tornar obrigatória a configuração explícita; bloquear ambiguidade entre `DATABASE_URL`, `NEON_DATABASE_URL` e `TEST_DATABASE_URL`.
- Executar testes unitários em SQLite temporário e integração PostgreSQL em base separada e descartável.
- **Aceite:** teste configurado com URL de produção falha antes de abrir conexão; sem variável de teste, integração PostgreSQL é ignorada; nenhuma escrita sai do ambiente temporário.

**Fase 2 — Schema e contratos**

- Criar migrações versionadas; remover DDL de startup e das rotinas NER; tipar datas como `TIMESTAMPTZ`; resolver unicidade e FKs com plano de dados.
- Corrigir idempotência da edição e preservar estado aprovado.
- **Aceite:** banco vazio pode ser criado somente por migração; reexecuções não duplicam versões nem desfazem aprovação; integridade referencial verificada em staging.

**Fase 3 — Migração ensaiada**

- Preparar uma carga validada por proveniência, converter timestamps, reconciliar URLs, produzir mapa de IDs e reescrever todos os relacionamentos e JSONs.
- Ensaiar em cópia PostgreSQL, comparar contagens, amostras e checksums e testar rollback/restauração.
- **Aceite:** zero órfãos, duplicatas explicadas e conteúdo editorial aprovado; plano de rollback executado em staging.

**Fase 4 — Cutover controlado**

- Fazer snapshot imediatamente anterior, interromper escritores, carregar em transação ou lote recuperável, reconciliar contagens e liberar somente após aprovação humana.
- Não reutilizar IDs numéricos do SQLite. Não migrar a massa sintética de 500 artigos identificada na auditoria anterior como conteúdo real.
- **Aceite:** 50 artigos originais permanecem intactos; registros novos têm proveniência aprovada; contagens e relações batem com o manifesto; monitoramento e rollback disponíveis.

**Fase 5 — Publicação e operação**

- Exportar para o Astro a partir de uma versão editorial aprovada, validar os JSONs e executar build/deploy por fluxo CI rastreado.
- **Aceite:** publicação é reproduzível, IDs e fontes são auditáveis, e o deploy não depende de acesso direto do frontend ao Neon.

## Referências principais

- [Camada de persistência](../coleta/db.py#L26)
- [Configuração de coleta](../coleta/config.py#L13)
- [Isolamento de testes](../tests/conftest.py#L6)
- [Teste PostgreSQL opt-in](../tests/test_database_integration.py#L61)
- [Gerador de histórico sintético](../scripts/injetar_historico.py#L232)
- [Migração SQLite → PostgreSQL](../scripts/migrar_sqlite_postgres.py#L60)
- [Script incremental de schema](../scripts/aplicar_schema_incremental_neon.py#L1)
- [Validação NLP com escrita e envio](../scripts/validacao_carga_nlp.py#L135)
- [Curador Streamlit](../analise/curador_app.py#L24)
- [Exportador Astro](../analise/exportador_astro.py#L202)
- [Coleções Astro locais](../src/content/config.ts)
- [Consulta das coleções pelo portal](../src/lib/content.ts)
- [Auditoria anterior de dados](./auditoria_migracao_sqlite_neon.md)
