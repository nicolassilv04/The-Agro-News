# Revisão independente da Fase 1 — Segurança da persistência

## Escopo e limite da revisão

Revisei a seleção de ambiente e destino em `coleta/config.py`, o acesso a dados
em `coleta/db.py`, o setup de testes e as alterações nos scripts que podem ler
ou gravar dados. A revisão foi estática e executada apenas com bancos SQLite
temporários. Não consultei o Neon nem o SQLite local de desenvolvimento, não
executei coleta, pipeline, exportação, migração de dados ou envio de e-mail.

## Conclusões

- O processo precisa selecionar explicitamente `TAN_ENV`. Em `test`, não carrega
  `.env`; SQLite exige um caminho explícito dentro do diretório temporário. A
  suíte PostgreSQL exige `TEST_DATABASE_URL` local e confirmação própria, sem
  fallback para `DATABASE_URL`.
- Em `development`, destinos PostgreSQL e `NEON_DATABASE_URL` são recusados.
  Em `production`, o resolver aceita somente `DATABASE_URL` PostgreSQL.
- O construtor de `DatabaseManager` não cria nem altera schema. Operações em
  produção exigem autorização explícita; conexões de produção são read-only
  quando o token de escrita não foi concedido.
- Scripts operacionais exigem ambiente e confirmações específicas; efeitos de
  importação, como configuração de logging e criação do diretório de logs,
  foram movidos para os pontos de execução.
- Scripts de inserção sintética e validação NLP agora exigem SQLite temporário.
  Persistência, limpeza prévia e e-mail são opcionais e explicitamente
  autorizados.

## Ajuste durante a revisão

A revisão da curadoria encontrou que a nova carga de uma edição diária contava
somente artigos publicados naquela data, enquanto a implementação anterior
agregava todos os artigos pertencentes ao cluster. Isso poderia reduzir
artificialmente volume e diversidade de portais. A carga agora consulta todos
os artigos do cluster pela camada persistente, preservando o comportamento
anterior sem SQL específico de SQLite na interface.

## Validação e limites residuais

Os resultados atuais das suítes e verificações estáticas estão documentados em
[implementacao_fase2_arquitetura_persistencia.md](./implementacao_fase2_arquitetura_persistencia.md).
Os testes PostgreSQL reais não foram executados: exigiriam uma instância local
descartável, distinta da produção. Assim, a segurança do destino foi validada
por configuração e testes locais, não por conexão ao Neon. A autorização via
variáveis de ambiente também não substitui permissões mínimas no próprio banco;
em produção, processos somente de leitura devem usar credenciais read-only.

Nenhuma operação de banco real foi executada durante esta revisão.
