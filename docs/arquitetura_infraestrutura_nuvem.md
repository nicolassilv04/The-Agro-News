# Arquitetura e infraestrutura em nuvem

## Estado da arquitetura

Este documento descreve a arquitetura pretendida e distingue serviços existentes
no código de recursos provisionados. A leitura read-only do Neon confirmou
contagens atuais, mas não autoriza escrita nem comprova prontidão de produção.

```text
Conteúdo JSON ──> Astro / TypeScript ──> build SSG ──> hospedagem estática (a escolher)
                                      CI ──> check + build

Portais/RSS ──> coleta Python ──> DatabaseManager ──> SQLite local ou PostgreSQL
                                       │
                                       ├──> pipeline de análise/edição
                                       ├──> Streamlit para curadoria humana
                                       └──> EmailService (envio explícito após aprovação)
```

O diagrama representa fronteiras lógicas; o portal Astro não lê diretamente o
PostgreSQL. Não há API pública identificada entre o site estático e o backend.
O diagrama geral já existente em
[`DOCUMENTACAO_COMPLETA_THE_AGRO_NEWS.md`](DOCUMENTACAO_COMPLETA_THE_AGRO_NEWS.md)
continua preservado.

## Componentes e status conhecido

| Componente | Papel | Situação verificável no repositório |
|---|---|---|
| Astro + TypeScript + Zod + Pagefind | Portal estático e busca | Implementado como build local; provedor de hospedagem/deploy não configurado neste workflow. |
| Python `coleta/` | Ingestão e monitoramento | Código presente; executar exige configuração explícita e pode causar gravações ou requisições externas. |
| `analise/` + Streamlit | Ranking, NLP e curadoria | Código presente; autenticação/controle de acesso do painel não foi confirmado. |
| SQLite | Desenvolvimento/testes | Desenvolvimento usa arquivo local; testes usam arquivos temporários isolados. |
| PostgreSQL/Neon | Destino de produção pretendido | Consulta read-only confirmou 50 artigos (IDs 1–50) e zero linhas nas tabelas auxiliares; nenhuma escrita/migração foi autorizada ou executada. |
| Gemini | Análise de sentimento e previsões | Cliente atualizado para `google-genai`; validado por testes mockados, sem chamada externa nesta etapa. |
| Resend/SendGrid | Newsletter | Adaptadores presentes; formulário permanece inativo até haver endpoint/provedor e autorização para envio. |
| GitHub Actions | Integração contínua | Node 26.13.1/Python 3.13; lint, testes e build, sem deploy, coleta ou agendamento. |

## Banco e segredos

- Desenvolvimento usa SQLite. Testes usam SQLite temporário; PostgreSQL de teste
  é opt-in e limitado a servidor local descartável.
- Produção aceita apenas PostgreSQL por `DATABASE_URL`, com
  `TAN_EXPECTED_PRODUCTION_HOST`, `TAN_EXPECTED_PRODUCTION_DATABASE` e TLS.
- A configuração local atual ainda não define a identidade esperada de
  produção. Não habilite escrita no Neon até configurar esses valores no
  ambiente seguro e receber autorização específica.
- URLs e chaves devem ser armazenadas no gerenciador de segredos do ambiente de
  execução. Não os use em workflow de CI sem necessidade, não os imprima em
  logs e não os inclua em screenshots ou relatórios.
- Tokens de leitura, escrita, migração, pipeline e e-mail são independentes.
  Uma permissão de leitura não autoriza escrita nem migração.
- Migrações devem ser executadas separadamente do runtime, com backup, revisão
  de schema, aprovação e procedimento de rollback. Não há migração de dados
  configurada por este workflow.

## Segurança e operação

1. Mantenha CI sem segredos, permissões mínimas (`contents: read`) e sem
   privilégios de deploy.
2. Não configure execução agendada de coleta ou newsletter em GitHub Actions ou
   serviço de nuvem antes de provar idempotência, concorrência, supervisão e
   limites de custo/rede.
3. Restrinja Streamlit a rede privada ou adicione autenticação e autorização
   antes de disponibilizá-lo externamente.
4. Separe credenciais de desenvolvimento, teste e produção; confirme host e
   database esperados antes de qualquer conexão de produção.
5. Faça backup verificável antes de alterações de schema ou dados e ensaie a
   restauração em instância descartável.
6. O horário de 05:30 em `America/Sao_Paulo` está configurado. Ative somente
   um entrypoint de agendamento para evitar uma corrida entre processos.

## Pendências para ativação em nuvem

- Os testes de migração, transações e rollback passaram em PostgreSQL
  descartável local. A compatibilidade final do schema e das permissões do
  Neon ainda precisa ser confirmada antes de qualquer escrita.
- A consulta read-only confirmou contagens e relações observadas; ela não
  autoriza migração nem comprova que o Neon está pronto para escrita.
- Definir o provedor de hospedagem estática e criar deploy isolado com preview,
  aprovação e rollback; não existe deploy automático neste momento.
- Provisionar serviço privado para o backend/curadoria, com monitoramento,
  backups, retenção e controle de acesso.
- Projetar uma API versionada caso o portal passe a consumir dados dinâmicos.
- Aprovar o fuso editorial e o fluxo consentido de assinantes antes de habilitar
  agendamentos ou e-mail real.

