# dan. — rodar e publicar

## Estrutura

```
dan/                  pacote da aplicação
  __init__.py         create_app() — monta o app
  config.py           configurações por ambiente (APP_ENV)
  extensions.py       db, migrações, login
  models.py           tabelas
  security.py         CSRF, cabeçalhos (CSP), limite de tentativas
  cli.py              comandos: criar-admin, migrar-uploads
  routes/             publico, orcamento, admin, erros
  services/           regras: imagens, orçamentos, conteúdo, inspirações
  templates/ static/
migrations/           histórico do banco (Flask-Migrate / Alembic)
tests/                testes automáticos (pytest)
instance/             banco local + uploads — NÃO vai para o repositório
app.py                servidor de desenvolvimento
wsgi.py               entrada de produção (gunicorn)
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

## Produção (Render, Railway ou VPS Linux)

1. **Variáveis de ambiente** (no painel da hospedagem, nunca no código):
   - `APP_ENV=producao`
   - `SECRET_KEY` — gere com `python -c "import secrets; print(secrets.token_urlsafe(48))"`
   - `DATABASE_URL` — PostgreSQL da hospedagem
   - `UPLOAD_DIR` — caminho de um **disco persistente** (ex.: `/var/data/uploads`).
     Sem disco persistente, as fotos somem a cada deploy.
   - `PROXIES_CONFIAVEIS=1` — a hospedagem fica na frente do app
   - `STUDIO_WHATSAPP`, `STUDIO_INSTAGRAM`
2. **Build:** `pip install -r requirements.txt`
3. **Antes de iniciar (release):** `flask --app wsgi db upgrade`
4. **Iniciar:** `gunicorn wsgi:app` (lê `gunicorn.conf.py`; porta via `$PORT`)
5. **Primeiro acesso:** rode uma vez `flask --app wsgi criar-admin` no shell da hospedagem.
6. Acesse `/admin`, confira os dados em **estúdio** e envie as fotos da galeria.

O app **não inicia** em produção sem `SECRET_KEY` forte e `DATABASE_URL` — de propósito.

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
Os limites de tentativas ficam na memória de cada processo do gunicorn. Para um site
deste porte é suficiente; se crescer, troque por Redis.
