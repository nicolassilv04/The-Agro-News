# Guia de desenvolvimento da equipe

## Pré-requisitos

- Python e Node.js instalados; o workflow atual usa Python 3.11 e Node.js 20.
- Dependências Python em `requirements.txt` e Node em `package-lock.json`.
- Não é necessário configurar Neon, chaves de IA, SMTP ou webhooks para rodar
  testes unitários ou a CI.

## Preparar ambiente local

PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
npm ci
```

Não copie credenciais para o repositório. Use `.env.example` somente como
referência e mantenha `.env` fora do Git.

## Testes seguros

Execute a suíte sem credenciais nem URLs de banco:

```powershell
$env:TAN_ENV = 'test'
Remove-Item Env:DATABASE_URL,Env:NEON_DATABASE_URL,Env:TEST_DATABASE_URL -ErrorAction SilentlyContinue
python -m pytest -q
```

Os testes que usam banco devem criar SQLite em diretório temporário e removê-lo
ao final. A integração PostgreSQL fica ignorada sem `TEST_DATABASE_URL`; ela
deve apontar exclusivamente para servidor PostgreSQL local descartável, com
`TAN_TEST_DATABASE_HOST` e `TAN_ALLOW_TEST_DATABASE` definidos. Nunca use
`DATABASE_URL` como fallback, nunca use Neon como banco de teste e nunca execute
os scripts de coleta para “validar” a suíte.

Os testes de e-mail forçam simulação e não devem ler `.env` nem fazer chamadas
externas. Inspecione qualquer teste novo que grave arquivo fora de `tmp_path` ou
use rede antes de incluí-lo na suíte.

## Verificações do portal

```powershell
npm run check
npm run build
```

O build consome conteúdo estático local; não publica o site. O workflow
`.github/workflows/ci.yml` executa essas verificações e os testes Python em
pushes e pull requests, sem segredos, deploy, coleta ou envio.

## Migrações de desenvolvimento

Para experimentar migrações, use arquivo exclusivo no diretório temporário:

```powershell
$env:TAN_ENV = 'test'
$dbPath = Join-Path $env:TEMP ("tan-migration-" + [guid]::NewGuid().ToString('N') + ".sqlite")
python -m coleta.migrations --db-path $dbPath upgrade --confirm-upgrade
python -m coleta.migrations --db-path $dbPath check
```

Não execute `baseline` em banco real como atalho. Ele só reconhece o schema
canônico ou a variante legada estrita descrita pelas migrações; qualquer outra
diferença deve ser investigada em cópia descartável antes de se escrever uma
migração.

## Revisão e contribuição

Antes de abrir pull request:

1. Identifique efeitos colaterais em banco, rede, logs, e-mail e serviços de IA.
2. Adicione testes focados para o comportamento novo, mantendo as assertions
   funcionais existentes.
3. Execute a verificação Python isolada e as verificações Astro/TypeScript
   pertinentes.
4. Documente contratos, variáveis novas e validações pendentes.
5. Não inclua `.env`, dumps de banco, backups ou arquivos de preview.

## Operações externas

Coleta, scheduler, pipelines que gravam, migrações de produção e e-mail são
operações separadas de testes. Exigem destino explícito e confirmações próprias
documentadas em `.env.example`. Não habilite cron, job de nuvem ou envio para
assinantes até aprovação operacional, teste em cópias e verificação de backup.

