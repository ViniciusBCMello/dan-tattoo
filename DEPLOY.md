# dan. — rodar e publicar

## Estrutura

```
dan/                  pacote da aplicação
  __init__.py         create_app() — monta o app
  config.py           configurações por ambiente (APP_ENV)
  extensions.py       db, migrações, login
  models.py           tabelas
  security.py         CSRF, cabeçalhos (CSP), limite de tentativas
  cli.py              comandos: criar-admin, preparar-supabase, enviar-uploads, copiar-dados
  routes/             publico, orcamento, admin, tarefas (cron), erros
  services/           regras: imagens, armazenamento, e-mail, orçamentos, conteúdo
  templates/ static/
migrations/           histórico do banco (Flask-Migrate / Alembic)
tests/                testes automáticos (pytest)
instance/             banco local + uploads — NÃO vai para o repositório
api/index.py          entrada na Vercel
vercel.json           rotas, região (São Paulo) e cron diário
app.py                servidor de desenvolvimento
wsgi.py               entrada num servidor próprio (gunicorn)
```

## Desenvolvimento

```
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
copy .env.example .env          (e preencha SECRET_KEY)
.venv\Scripts\flask --app wsgi db upgrade
.venv\Scripts\flask --app wsgi criar-admin
.venv\Scripts\python app.py      → http://127.0.0.1:5000
.venv\Scripts\python -m pytest   → roda os testes
```

## Produção: Vercel + Supabase

O site roda como função Python na Vercel (região São Paulo, `gru1`). O banco é o PostgreSQL
do Supabase e as imagens ficam no Supabase Storage:
- bucket **público** `publico`: galeria e imagens do site, entregues pela CDN do Supabase
- bucket **privado** `privado`: referências dos clientes, que só saem pelo admin logado

### 1. Supabase
1. Crie o projeto na região **South America (São Paulo)**.
2. Anote em **Project Settings**:
   - **API → Project URL** → `SUPABASE_URL` (ex.: `https://abcd.supabase.co`)
   - **API Keys → secret key** (`sb_secret_...`, ou a antiga `service_role`) → `SUPABASE_SERVICE_KEY`.
     Essa chave tem acesso total: só no `.env` e na Vercel, nunca no navegador nem no Git.
   - **Database → Connect** (ou o botão **Connect** no topo), duas URLs:
     - **Transaction pooler** (porta **6543**) → `DATABASE_URL` da Vercel
     - **Session pooler** (porta **5432**) → para rodar as migrações do seu computador

### 2. Preparar o banco e as imagens (do seu computador, uma vez)
No `.env` local, coloque temporariamente `SUPABASE_URL` e `SUPABASE_SERVICE_KEY`. Depois, no PowerShell:

```
# cria as tabelas no Supabase (URL do Session pooler)
$env:DATABASE_URL = "postgresql://postgres.abcd:SENHA@aws-0-sa-east-1.pooler.supabase.com:5432/postgres"
.venv\Scripts\flask --app wsgi db upgrade
Remove-Item Env:DATABASE_URL

# copia os dados do banco local (galeria, textos, FAQ, admin) para o Supabase
.venv\Scripts\flask --app wsgi copiar-dados --sem-pedidos --destino "postgresql://postgres.abcd:SENHA@aws-0-sa-east-1.pooler.supabase.com:5432/postgres"

# define uma senha forte para o admin no Supabase (a do banco local é copiada junto)
$env:DATABASE_URL = "postgresql://postgres.abcd:SENHA@aws-0-sa-east-1.pooler.supabase.com:5432/postgres"
.venv\Scripts\flask --app wsgi criar-admin --usuario admin
Remove-Item Env:DATABASE_URL

# cria os buckets e envia as fotos que estão em instance/uploads
.venv\Scripts\flask --app wsgi preparar-supabase
.venv\Scripts\flask --app wsgi enviar-uploads
```
Tire o `--sem-pedidos` se quiser levar também os orçamentos de teste. Os comandos não duplicam
nada: `copiar-dados` recusa se o destino já tiver dados e `enviar-uploads` pode rodar de novo.

Depois, **apague `SUPABASE_URL` e `SUPABASE_SERVICE_KEY` do `.env` local**. Com eles preenchidos,
o site no seu computador também passa a gravar fotos no Supabase.

### 3. Vercel
1. **Add New → Project** → importe o repositório `dan-tattoo`. Framework Preset: **Other**.
2. Em **Settings → Environment Variables** (Production):

| variável | valor |
|---|---|
| `APP_ENV` | `producao` |
| `SECRET_KEY` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATABASE_URL` | URL do **Transaction pooler** (porta 6543) |
| `SUPABASE_URL` | Project URL |
| `SUPABASE_SERVICE_KEY` | secret key |
| `PROXIES_CONFIAVEIS` | `1` |
| `CRON_SECRET` | outro valor aleatório, gerado como a SECRET_KEY |
| `SITE_URL` | `https://seudominio.com.br` |
| `STUDIO_WHATSAPP` | número do estúdio |
| `SMTP_*` | veja "E-mail" abaixo (opcional) |

3. **Deploy**. A cada `git push` na `main` a Vercel publica de novo.
4. Para mudanças futuras no banco (novas migrações), rode `flask db upgrade` do seu computador
   com a URL do Session pooler **antes** do push.

### 4. Cron: manter o Supabase ativo
Projetos gratuitos do Supabase são pausados depois de um período sem uso. O `vercel.json`
agenda `/cron/manter-banco` todo dia às 9h (Brasília). Essa rota grava um registro no banco
e apaga tentativas de login antigas. A Vercel envia o `CRON_SECRET` automaticamente.
Sem `CRON_SECRET`, a rota responde 404. Para conferir: **Vercel → Settings → Cron Jobs**
(dá para rodar na hora) e, no admin, nada muda.

### O que muda em relação a um servidor comum
- **Fotos:** o navegador reduz cada foto (máx. 2000 px) antes de enviar. A Vercel recusa
  requisições acima de ~4,5 MB, e no 4G o envio fica muito mais rápido. A galeria do admin
  envia uma foto por vez.
- **E-mail:** é enviado antes de responder ao cliente (a função congela depois da resposta).
  O pedido leva 1–2 s a mais quando o aviso está ligado.
- **Limite de tentativas:** fica no banco (tabela `tentativas`), então vale para todas as instâncias.

### Servidor próprio (alternativa)
Sem as variáveis `SUPABASE_*`, as imagens ficam no disco (`UPLOAD_DIR`) e o site roda com
`gunicorn wsgi:app` (lê `gunicorn.conf.py`). Precisa de disco persistente para as fotos.

### E-mail (aviso de pedido novo e resposta ao cliente)
O site envia e-mail por SMTP. A conta e a senha ficam **só nas variáveis de ambiente**;
no admin (**estúdio → avisos por e-mail**) o estúdio escolhe apenas quem recebe os avisos.

| variável | exemplo (Gmail) |
|---|---|
| `SMTP_HOST` | `smtp.gmail.com` |
| `SMTP_PORTA` | `587` |
| `SMTP_SEGURANCA` | `starttls` (ou `ssl` na porta 465) |
| `SMTP_USUARIO` | a conta que envia |
| `SMTP_SENHA` | uma **senha de app** (myaccount.google.com/apppasswords), nunca a senha normal |
| `SMTP_REMETENTE` | o endereço que aparece como remetente (igual ao usuário, no Gmail) |
| `SITE_URL` | `https://seudominio.com.br` — para os links do e-mail |

Para volume maior ou domínio próprio, serviços como Brevo, Resend ou Amazon SES também
oferecem SMTP — é só trocar os valores. Depois de configurar, use **enviar e-mail de teste**
no admin. Sem essas variáveis o site funciona normalmente, só não envia e-mails.

### Checklist de segurança (já implementado)
- debug desligado em produção; páginas de erro sem detalhes internos
- cookies `Secure`, `HttpOnly`, `SameSite=Lax`; HSTS em produção
- CSP sem JavaScript inline; `X-Frame-Options`, `nosniff`, `Referrer-Policy`
- todo `/admin` exige login + token CSRF; bloqueio após 5 senhas erradas
- referências de clientes ficam fora da área pública (só o admin vê)
- uploads verificados com Pillow, sem metadados (GPS), limite de tamanho e de pixels
- limite de pedidos de orçamento por IP + campo anti-robô
- dependências auditadas com `pip-audit` (rode de novo antes de cada deploy)

### Observação
Os planos e limites gratuitos da Vercel e do Supabase mudam com o tempo. Confira as regras
atuais, em especial o uso comercial no plano Hobby da Vercel e a pausa por inatividade do Supabase.
