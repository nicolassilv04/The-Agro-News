# Auditoria da migração SQLite → Neon PostgreSQL

> **Nota de atualização (2026-11-29):** as contagens, os esquemas e as
> comparações com Neon abaixo são observações da auditoria read-only original,
> não uma nova consulta ao banco nesta etapa. **A conclusão abaixo sobre os
> 500 artigos serem sintéticos foi supersedida pela instrução do responsável:
> todos devem ser tratados como dados reais e preservados para a migração.**
> Essa classificação anterior não pode ser usada para excluir ou descartar
> registros. O estado atual, a simulação read-only e as salvaguardas estão em
> [finalização da integração](finalizacao_integracao_banco.md). A migração
> continua sem autorização de escrita e não deve ser executada até aprovação
> específica. As conclusões e classificações das seções seguintes são o
> registro da hipótese antiga e não representam a orientação atual do projeto.

## 1. Conclusão executiva da auditoria original (histórica)

**A auditoria original recomendou não executar a migração.** Essa recomendação
foi baseada na hipótese de que o conjunto era sintético, hipótese que não deve
ser usada para descartar ou excluir os dados.

O conjunto local não é uma captura comprovada de notícias reais: os 500 URLs
correspondem ao formato emitido pelo gerador de cenário
[scripts/injetar_historico.py](../scripts/injetar_historico.py), que descreve
explicitamente uma simulação histórica. O conteúdo, as datas de publicação e o
intervalo de criação dos registros corroboram essa origem. Portanto, esses
registros devem ser tratados como massa sintética de demonstração/teste, não
como acervo editorial de produção.

O Neon, após a limpeza autorizada anteriormente, contém 50 artigos originais,
IDs 1–50, e nenhuma URL em comum com o conjunto sintético local. Os IDs locais
1–50 colidem com os IDs Neon 1–50, mas representam URLs diferentes. Qualquer
uso futuro de um conjunto de artigos legítimo exige IDs novos gerados pelo
PostgreSQL e remapeamento explícito de todos os relacionamentos.

O script atual de migração também não está pronto para aplicação: além de não
verificar a procedência editorial, não remapeia IDs dentro de
`edicoes.conteudo_json`, pode ignorar versões de edição com a mesma data e não
faz validação completa após a gravação. **O script não foi executado.**

## 2. Escopo, método e limites

Foram inspecionados:

- Banco local `data/tan_news.db`.
- Banco Neon PostgreSQL, consultado sem exibir credenciais ou URL.
- [coleta/db.py](../coleta/db.py), que define a persistência e os esquemas.
- [scripts/migrar_sqlite_postgres.py](../scripts/migrar_sqlite_postgres.py).
- [scripts/injetar_historico.py](../scripts/injetar_historico.py).
- Pipeline, seletor, curador e exportador Astro descritos adiante.
- Histórico Git disponível para o gerador.

As consultas SQLite usaram conexão `mode=ro`; a sessão PostgreSQL foi marcada
`READ ONLY`. Não foram executados DML, DDL, migrações, testes, scripts de
coleta, gerador de massa ou script de migração. Não foram alterados dados de
nenhum banco. Nenhum código, configuração ou dependência foi alterado; este é
o relatório solicitado.

Durante a inspeção foram observados os sidecars SQLite
`data/tan_news.db-wal` (0 bytes) e `data/tan_news.db-shm` (32 KiB). Eles foram
deixados intactos; não são backup dos dados e não devem ser removidos enquanto
houver algum processo usando o banco.

O diretório `logs/` não continha arquivos de log consultáveis. O histórico Git
comprova que o gerador foi adicionado no commit `4ce8f5d` (26/11/2026), mas não
comprova sozinho a hora em que foi executado. A origem dos dados é sustentada
pelo formato e conteúdo observados, não por um log de execução.

## 3. Inventário de tabelas e contagens

| Tabela | SQLite local | Neon após limpeza | Observação |
|---|---:|---:|---|
| `artigos` | 500 | 50 | SQLite sintético; Neon preserva IDs 1–50 |
| `coleta_execucoes` | 0 | 0 | Nenhuma linha local a migrar |
| `monitor_execucoes` | 0 | 0 | Nenhuma linha local a migrar |
| `edicoes` | 7 | 0 | Seis linhas com marcador de teste; uma edição derivada dos artigos sintéticos |
| `edicao_diaria` | 5 | 0 | Cinco posições da edição local de 29/11/2026 |

O SQLite possui também `sqlite_sequence`, tabela interna do AUTOINCREMENT:
`artigos=500`, `edicoes=7` e `edicao_diaria=5`. Ela não é dado editorial e
não deve ser copiada para o PostgreSQL.

## 4. Modelo lógico e relacionamentos

Não há chaves estrangeiras declaradas em nenhuma das cinco tabelas, nem no
SQLite nem no esquema público do Neon. `PRAGMA foreign_key_check` não reportou
linhas, mas a ausência de FKs significa que essa verificação não prova
integridade de referências. As relações abaixo são mantidas pela aplicação:

```mermaid
graph LR
  A[artigos]
  D[edicao_diaria]
  E[edicoes]
  C[coleta_execucoes]
  M[monitor_execucoes]
  A -->|"artigo_central_id: referência lógica, sem FK"| D
  A -->|"cluster_id: agrupamento lógico, sem FK"| D
  E -->|"data_edicao: associação por data, não é chave única/FK"| D
```

- `coleta_execucoes` e `monitor_execucoes` são tabelas independentes, sem
  ligação relacional com as demais.
- `edicao_diaria.artigo_central_id` aponta para `artigos.id`; a coluna é
  anulável.
- `artigos.cluster_id` e `edicao_diaria.cluster_id` identificam o cluster
  editorial, sem tabela de clusters.
- `edicoes` e `edicao_diaria` são associadas pela data na lógica da aplicação.
  `edicoes.data_edicao` não é única e não existe `edicao_id` em
  `edicao_diaria`.
- `coleta_execucoes` e `monitor_execucoes` são históricos independentes; não
  referenciam artigos por coluna estruturada.
- O JSON da edição também pode conter IDs e clusters de artigos; esses valores
  não são cobertos por constraints relacionais.

## 5. Perfil e qualidade dos dados SQLite

### `artigos`

- 500 linhas, IDs contínuos de 1 a 500; 500 URLs únicas.
- Nenhuma linha sem portal, URL, título ou corpo; nenhum corpo vazio ou menor
  que 100 caracteres.
- Status: 500 `pendente`; idioma: 500 `pt`.
- Portais: Canal Rural 105; Notícias Agrícolas 103; TheAgriBiz 102; Agrolink
  97; AgFeed 93.
- Categorias: `brasil` 176; `business` 169; `pecuaria` 99;
  `sustentabilidade` 16; `agricultura` 14; `tecnologia` 14;
  `internacional` 12.
- Publicação entre 14 e 21/09/2024. Criação entre
  `2026-11-29T11:47:23.765559Z` e `2026-11-29T11:47:27.337941Z`.
- `cluster_id` e `embedding_json` preenchidos em 200 linhas cada; os 200
  embeddings são JSON válido em formato lista.
- `sentimento`, `intensidade_sentimento`, `justificativa_sentimento`,
  `polymarket_prazo_dias`, `macro_tema`, `ner_termos` e `ner_categorias` estão
  nulos nas 500 linhas.
- `texto_final`, pergunta/probabilidades/gatilho de Polymarket estão
  preenchidos em apenas 5 linhas. `aprovado_curador` é 1 em 5 linhas.
- Nenhum status fora de `pendente`, `processado` ou `erro`; nenhum valor de
  probabilidade fora do intervalo 0–100 foi encontrado.

### Tabelas editoriais

- `edicoes`: 7 linhas; `conteudo_json` é JSON válido (objeto) nas sete.
  `html_newsletter` é nulo em seis.
- Seis edições têm `data_edicao='2026-11-26'` e o conteúdo literal
  `{"teste": true, "topicos": 5}`. São registros de teste confirmados pelo
  próprio payload. A sétima, ID local 6, tem data 29/11/2026, status
  `aprovado_curador` e cinco tópicos.
- `edicao_diaria`: cinco linhas para 29/11/2026, posições 1–5, sem duplicação
  de `(data_edicao, posicao)`. Todos os `artigo_central_id` existem; o cluster
  do artigo central coincide com o cluster salvo em cada posição.
- Os cinco pares de IDs/clusters da edição local ID 6 também aparecem nos
  tópicos de seu `conteudo_json`. A edição e suas posições dependem, portanto,
  dos IDs dos artigos sintéticos.

### Integridade e índices

`artigos.url` é único no SQLite; `(data_edicao, posicao)` é único em
`edicao_diaria`. Há índices SQLite para URL, cluster, status, publicação,
categoria e data/status de edição. Não há FKs declaradas. Os registros atuais
não apresentam órfãos nas relações lógicas verificadas.

## 6. Procedência dos 500 artigos

O [gerador de histórico](../scripts/injetar_historico.py):

1. declara um **“Cenário Histórico Simulado”** e descreve explicitamente
   matérias geradas;
2. produz 500 itens por padrão, com datas aleatórias de publicação em uma
   janela de sete dias de setembro de 2024;
3. constrói URLs com o padrão `/noticias/YYYYMMDD/materia-NNNN-NNNNN`;
4. gera títulos, leads e corpos a partir de templates e pautas locais;
5. chama `DatabaseManager.inserir_artigo` para inserir os itens.

**Os 500/500 URLs locais correspondem ao formato do gerador**, cobrindo os
índices 1–500. A distribuição dos cinco portais e as datas também correspondem
ao código. As 500 criações concentradas em aproximadamente 3,6 segundos são
compatíveis com uma inserção em lote. Classifico o conjunto como massa
sintética do simulador, com alta confiança; sem log de execução, não afirmo
qual invocação concreta produziu essas linhas.

O script tem `limpar_anteriores=True` por padrão e executa
`DELETE FROM artigos WHERE url LIKE '%/materia-%'` antes de inserir. Ele não
foi executado durante esta auditoria e **não deve ser usado para validar ou
recriar dados**.

## 7. Estado do Neon e comparação com SQLite

Consulta somente de leitura no estado atual:

- `artigos`: 50 linhas; IDs distintos e contínuos 1–50; 50 URLs distintas.
- `coleta_execucoes`, `monitor_execucoes`, `edicoes` e `edicao_diaria`: zero
  linhas cada.
- Zero URLs coincidentes entre os 500 artigos SQLite e os 50 artigos Neon.
- Os IDs 1–50 existem nos dois bancos, mas cada par de IDs iguais tem URL
  diferente. **ID não é uma chave de reconciliação entre essas bases.**
- Os 50 artigos originais Neon permanecem preservados; não foi executada
  operação de escrita nesta auditoria.

O backup criado para a limpeza anterior contém registros artificiais Neon
removidos e não é backup dos 500 artigos SQLite nem dos 50 artigos originais.
Ele não substitui um backup pré-migração independente.

## 8. Comparação dos esquemas SQLite e Neon

As duas tabelas `artigos` têm os mesmos 27 nomes de coluna. Diferenças
relevantes:

| Campo/Regra | SQLite | Neon | Implicação |
|---|---|---|---|
| `id` | `INTEGER PRIMARY KEY AUTOINCREMENT` | `BIGINT GENERATED ALWAYS AS IDENTITY` | Não copiar IDs antigos; capturar o novo ID gerado |
| `url` | `UNIQUE` | `UNIQUE` | Candidato natural à deduplicação, não o ID |
| `publicado_em` | `TEXT` ISO-8601 | `TIMESTAMPTZ` | Validar timezone e parsing antes da carga |
| `criado_em` | `TEXT NOT NULL` | `TIMESTAMPTZ`, nullable, default atual | Preservar o timestamp de origem explicitamente |
| `corpo_texto` | `TEXT NOT NULL` | `TEXT` nullable | Os dados atuais têm corpo, mas validar na origem |
| `processado_status` | nullable, sem `CHECK` | `NOT NULL` e `CHECK` para `pendente`, `processado`, `erro` | Validar valores antes da inserção |
| `edicao_diaria` | `UNIQUE(data_edicao, posicao)` | `UNIQUE(data_edicao, posicao)` | Constraint composta conferida diretamente no catálogo PostgreSQL |
| relações | sem FKs | sem FKs | A aplicação precisa validar todas as referências |

`coleta_execucoes`, `monitor_execucoes`, `edicoes` e `edicao_diaria` têm nomes
de colunas e tipos de alto nível compatíveis. O PostgreSQL gera IDs para essas
tabelas; o migrador atual não copia os IDs locais dessas tabelas.

O PostgreSQL atual mantém a constraint composta
`uq_edicao_diaria_data_pos UNIQUE (data_edicao, posicao)`. A consulta
`pg_constraint` confirmou essa definição; ela permite cinco posições por dia,
como no SQLite.

### Colunas das tabelas

- `artigos` (27): `id`, `portal_nome`, `url`, `titulo`, `lead`,
  `corpo_texto`, `publicado_em`, `categoria`, `idioma`,
  `processado_status`, `criado_em`, `cluster_id`, `sentimento`,
  `intensidade_sentimento`, `justificativa_sentimento`, `embedding_json`,
  `texto_final`, `polymarket_pergunta`, `polymarket_prob_sim`,
  `polymarket_prob_nao`, `polymarket_gatilho`, `polymarket_prazo_dias`,
  `macro_tema`, `aprovado_curador`, `ner_termos`, `ner_categorias`,
  `ner_tem_estrategico`.
- `coleta_execucoes` (10): `id`, `inicio_em`, `fim_em`,
  `duracao_segundos`, `status`, `total_encontradas`, `total_novas`,
  `total_ignoradas`, `total_erros`, `detalhes_json`.
- `monitor_execucoes` (7): `id`, `verificado_em`, `total_portais`,
  `portais_inativos`, `portais_inativos_nomes`,
  `alerta_enviado_telegram`, `alerta_enviado_discord`.
- `edicoes` (9): `id`, `data_edicao`, `status`, `titulo`, `resumo`,
  `conteudo_json`, `html_newsletter`, `criado_em`, `atualizado_em`.
- `edicao_diaria` (9): `id`, `data_edicao`, `posicao`, `cluster_id`,
  `artigo_central_id`, `macro_tema`, `score`, `aprovado`, `criado_em`.

## 9. Tabelas auxiliares e registros editoriais

| Conjunto | Classificação | Evidência | Tratamento recomendado |
|---|---|---|---|
| `coleta_execucoes` local | Sem registros | Contagem 0 | Nada a migrar |
| `monitor_execucoes` local | Sem registros | Contagem 0 | Nada a migrar |
| `edicoes` IDs locais 1–5 e 7 | Teste confirmado | `conteudo_json` contém `teste: true`; mesma data repetida | Não migrar para produção; manter no arquivo local de auditoria |
| `edicoes` ID local 6 | Derivada de dados sintéticos; não é edição editorial de produção comprovada | Tópicos apontam para artigos gerados; status `aprovado_curador` não atesta autenticidade da notícia | Preservar localmente; não migrar sem revisão editorial |
| `edicao_diaria` IDs locais 1–5 | Dependência dos artigos sintéticos | IDs 292, 345, 26, 321 e 317; clusters conferem com os artigos e com o JSON da edição 6 | Não migrar como conteúdo editorial de produção |

O termo `aprovado_curador` é um estado da aplicação, não evidência independente
de que as fontes e notícias são reais. Não há linhas atuais dessas tabelas no
Neon.

## 10. Fluxo de IDs e consumidores

- [scripts/pipeline_diario.py](../scripts/pipeline_diario.py) salva uma edição
  em `edicoes`, guarda `artigo_central_id` e `cluster_id` em cada tópico do
  JSON e salva as mesmas relações em `edicao_diaria`.
- [analise/seletor.py](../analise/seletor.py) também persiste os artigos
  centrais selecionados em `edicao_diaria`.
- [analise/curador_app.py](../analise/curador_app.py) consulta artigos por
  `artigo_central_id` e sincroniza aprovação com as tabelas de artigos,
  edições e posições diárias.
- [analise/exportador_astro.py](../analise/exportador_astro.py) converte a
  edição para arquivos do site; [scripts/exportar_para_astro.py](../scripts/exportar_para_astro.py)
  executa essa exportação.
- [src/content/config.ts](../src/content/config.ts) define coleções Astro com
  IDs textuais (`news-*`, `edition-*`) e suas próprias referências. Os arquivos
  estáticos `data/editions.json` e `data/categories.json` não são chaves
  relacionais do banco.

Assim, a migração de artigos sem migrar/remapear as edições pode deixar
referências válidas sintaticamente, mas apontando para artigos errados.

## 11. Dependências observadas

O workspace declara dependências relevantes de banco (`SQLAlchemy`,
`psycopg[binary]` e `python-dotenv`) em [requirements.txt](../requirements.txt).
O scan de imports do Pylance neste workspace resolveu esses módulos. Ele
também marcou `streamlit` e `psutil` como não resolvidos, embora ambos estejam
declarados, e `sentence_transformers` e `spacy` como não resolvidos e não
declarados. Isso é uma observação do ambiente/editor, não uma execução de
instalação ou teste. Esses módulos de interface/ML não são necessários para
uma migração de linhas; nenhuma dependência foi instalada ou alterada.

## 12. Revisão do script de migração atual

O arquivo [scripts/migrar_sqlite_postgres.py](../scripts/migrar_sqlite_postgres.py)
não foi executado. Inspeção estática encontrou:

1. O modo padrão é simulação, mas o parser não define `--dry-run`, apesar do
   docstring; passar essa opção resulta em argumento não reconhecido.
2. A aplicação requer `--execute --confirm-neon`, mas seleciona o destino por
   `NEON_DATABASE_URL` **ou fallback para `DATABASE_URL`**, sem verificar que
   o alvo é um banco de migração separado nem exigir uma confirmação ligada a
   uma identidade de destino conhecida.
3. A leitura SQLite usa conexão normal, não URI explicitamente somente de
   leitura.
4. O preflight lê URLs do Neon em uma conexão e a gravação acontece em outra;
   os registros não são todos revalidados dentro da transação de escrita.
5. A carga de artigos usa IDs novos e constrói `id_map` em memória, mas esse
   mapa não é persistido como artefato de auditoria.
6. `edicao_diaria.artigo_central_id` recebe `NULL` quando o ID antigo não está
   no mapa; o script não interrompe a migração para reportar uma referência
   sem correspondência.
7. `edicoes.conteudo_json` é copiado sem remapear os
   `artigo_central_id` internos. A edição local ID 6 contém cinco IDs de
   artigos; seus valores locais não podem ser presumidos iguais aos novos IDs
   Neon.
8. A inserção de `edicoes` verifica apenas se já existe uma edição com a mesma
   data. Como seis edições locais de teste têm `2026-11-26`, a lógica migraria
   no máximo uma delas e descartaria silenciosamente as demais. Sem `ORDER BY`,
   não há escolha explícita e determinística da versão.
9. `coleta_execucoes` e `monitor_execucoes` não são migradas. Hoje ambas têm
   zero linhas locais, mas isso não é contabilizado no script.
10. Não há verificação completa de contagens, referências, igualdade dos
    campos ou hash de conteúdo após a escrita.
11. A gravação está agrupada no contexto transacional do Psycopg, o que oferece
    rollback em exceção nessa fase; isso não corrige as ausências de
    validação e de reconciliação antes/depois.

Com o estado observado, uma execução tentaria inserir 500 artigos sintéticos:
não há URLs preexistentes para deduplicar. Também tentaria inserir uma das seis
edições de teste de 26/11, além da edição de 29/11; a escolha da edição de
teste não é garantida. Não execute esse script até substituir os dados por um
acervo legítimo e corrigir os pontos acima.

## 13. Riscos classificados

| Severidade | Risco |
|---|---|
| **Crítico** | Inserir como notícias de produção 500 linhas com evidência forte de origem em um simulador. |
| **Alto** | Referências a artigos dentro de `edicoes.conteudo_json` não são remapeadas e podem apontar a registros distintos. |
| **Alto** | O script pode escolher e inserir uma edição com `teste: true`; as outras versões da mesma data são descartadas sem relatório. |
| **Alto** | `--confirm-neon` não valida o destino e o migrador aceita `DATABASE_URL` como fallback de destino. |
| **Alto** | Um ID referenciado sem mapeamento vira `NULL` em `edicao_diaria` sem falha explícita. |
| **Médio** | A ausência de FKs no banco permite órfãos se a validação de aplicação for incompleta. |
| **Médio** | O inicializador PostgreSQL de `DatabaseManager` cria/altera objetos durante a inicialização; não se deve confundir inicialização da aplicação com uma migração controlada. |
| **Médio** | A proteção de teste em `DatabaseManager` permite `db_path` explícito; se um chamador passar também `database_url`, a validação aceita o caminho explícito, mas a URL tem precedência na seleção final. É uma combinação que merece correção em etapa de código separada. |
| **Baixo** | Categorias SQLite (`brasil`, `business`) não são idênticas à taxonomia Astro; o exportador tem normalização própria, que deve ser usada em vez de assumir igualdade literal. |

## 14. Estratégia correta de IDs

Para qualquer futura migração de dados legítimos:

1. Nunca inserir os IDs SQLite 1–500 como IDs Neon. O intervalo 1–50 já pertence
   aos artigos originais e IDs após exclusões não precisam ser contínuos.
2. Usar URL normalizada apenas como chave de correspondência aprovada por uma
   política definida; comparar também portal, título e conteúdo quando houver
   conflito ou URL reescrita.
3. Capturar e persistir uma tabela/arquivo de correspondência
   `id_sqlite → id_neon` dentro do backup e do relatório da migração.
4. Exigir correspondência para cada `artigo_central_id`; falhar a transação se
   houver um ID órfão, nunca substituí-lo silenciosamente por `NULL`.
5. Remapear IDs em todas as estruturas JSON, em especial
   `edicoes.conteudo_json.topicos[].artigo_central_id`, além de
   `edicao_diaria.artigo_central_id`.
6. Validar que o artigo mapeado conserva o mesmo URL e cluster esperado.
7. Deixar o PostgreSQL gerar IDs; não resetar sequências nem inferir que o
   próximo ID será 51.

## 15. Plano recomendado em fases

### Fase 0 — Bloquear a carga atual

- Não migrar os 500 artigos atuais para produção.
- Preservar o SQLite como conjunto de simulação; não executar
  `injetar_historico.py` nem o migrador.
- Identificar e validar um conjunto de notícias reais com proveniência,
  licenças e URLs verificáveis.

### Fase 1 — Preparar fonte e backup

- Congelar uma cópia consistente do banco-fonte e registrar SHA-256, contagens,
  esquema e intervalo de IDs.
- Separar explicitamente artigos reais, fixtures de teste, edições e logs.
- Criar backup independente do Neon original e verificar sua recuperação em
  ambiente isolado.

### Fase 2 — Corrigir o desenho da migração

- Tornar a fonte SQLite somente de leitura.
- Exigir URL de destino específica de ambiente de staging e bloquear
  explicitamente produção durante validação.
- Definir como preservar múltiplas edições por data; excluir as linhas com
  marcador de teste por uma regra explícita e auditável.
- Implementar remapeamento de IDs também dentro do JSON e bloquear referências
  ausentes.
- Definir se logs operacionais devem ser arquivados ou migrados; não os ignorar
  silenciosamente.

### Fase 3 — Simulação e staging

- Gerar relatório de linhas inseridas, existentes, conflitantes e excluídas do
  escopo, mais o mapa completo de IDs.
- Executar primeiro em PostgreSQL isolado, nunca no Neon de produção.
- Validar por tabela: contagens, unicidade de URLs, igualdade de campos,
  timestamps, status, JSON, edição por data/versão, IDs e clusters.
- Confirmar ausência de órfãos em relações SQL e JSON.

### Fase 4 — Produção, somente após aprovação separada

- Obter autorização explícita após revisão do backup, destino, mapa de IDs e
  relatório de staging.
- Usar transação e abortar em qualquer divergência; não redefinir sequences.
- Fazer verificação read-only imediatamente após a transação.
- Manter os 50 artigos originais e comparar seus campos com a referência
  pré-migração.

## 16. Checklist de aceite para uma futura migração

- [ ] A origem foi confirmada como notícia real, não fixture ou massa simulada.
- [ ] Backup do SQLite e Neon verificado por checksum e recuperação isolada.
- [ ] Destino de staging identificado e isolado da produção.
- [ ] Nenhum ID de origem será copiado; mapa de IDs será arquivado.
- [ ] URLs, constraints, status e timestamps passaram pela validação prévia.
- [ ] JSON de edição e referências em `edicao_diaria` foram remapeados.
- [ ] Versões de edição e registros por data têm política explícita.
- [ ] Contagens e integridade pós-carga correspondem ao relatório de staging.
- [ ] Os artigos originais Neon foram comparados antes/depois e permanecem
  inalterados.
- [ ] Há autorização humana independente para a aplicação em produção.

## 17. Resultado desta auditoria

- **Banco SQLite:** 500 artigos com evidência forte de origem sintética, 7
  edições (6 testes explícitos) e 5 posições diárias; zero registros de
  coleta/monitoramento.
- **Neon:** 50 artigos originais IDs 1–50; zero linhas nas quatro tabelas
  auxiliares.
- **Procedência:** evidência forte de que o conjunto local foi produzido no
  formato e cenário do gerador histórico simulado; não deve ser tratado como
  acervo de notícias reais.
- **Migração:** script existente requer correções e validação em staging; não
  foi executado.
- **Alterações de banco:** nenhuma operação de escrita foi executada.
- **Alterações de código/configuração:** nenhuma. Este relatório foi criado;
  os sidecars WAL/SHM observados foram deixados intactos.
