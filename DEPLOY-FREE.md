# Deploy GRÁTIS — Racha Aí (R$ 0, sem cartão) — verificado 20/12/2026

## Por que PythonAnywhere e NÃO Render/Railway (fatos, não opinião)

- Render free: filesystem EFÊMERO — qualquer SQLite morre a cada
  spin-down (15 min sem tráfego) ou redeploy; o "Postgres grátis"
  EXPIRA em 30 dias e é DELETADO depois. O dado da família morreria
  no primeiro mês. (render.com/docs/free, dez/2026)
- Railway free: mesmo problema (storage efêmero sem volume pago).
- PythonAnywhere Beginner $0: disco PERSISTENTE (SQLite sobrevive),
  subdomínio com HTTPS, cadastro sem cartão (só username+email+senha),
  web app NÃO conta nos 100 CPU-segundos/dia, CDNs carregam no
  navegador do usuário (o servidor não faz chamada externa nenhuma).
  Limites honestos: 1 web app, 512MB, 1 worker, sem SSH (console web),
  app SEM USO expira em 1 mês (família usando = nunca expira),
  internet de saída restrita a allowlist (este app não usa nenhuma).

## Passo a passo (~15 min)

0. Pacote limpo já gerado: /home/dev_prime/projects/racha-ai-deploy.zip
   (só código-fonte versionado; sem venv, sem DB).

1. Conta: pythonanywhere.com/pricing → "Create a Beginner account".
   Sem cartão. O username vira o domínio: SEUUSER.pythonanywhere.com
   (sugestão: rachaai → rachaai.pythonanywhere.com).

2. Files → Upload a File → racha-ai-deploy.zip. Abre um Bash console:

       unzip racha-ai-deploy.zip -d racha-ai
       mkvirtualenv rachaai --python=/usr/bin/python3.13
       pip install -r ~/racha-ai/requirements.txt

   (Se não houver 3.13, use o Python 3.12+ mais alto disponível —
   o Django 6.1 exige 3.12+.)

3. Migrações (mesmo console):

       cd ~/racha-ai
       SECRET_KEY=<uma-chave-longa-aleatoria> DEBUG=0 \
       ALLOWED_HOSTS=SEUUSER.pythonanywhere.com \
       python manage.py migrate

4. Web tab → Add a new web app → Manual configuration →
   mesma versão de Python. Configure:
   - Code: /home/SEUUSER/racha-ai
   - Virtualenv: /home/SEUUSER/.virtualenvs/rachaai
   - WSGI configuration file: substitua TODO o conteúdo por:

       import os
       import sys

       path = '/home/SEUUSER/racha-ai'
       if path not in sys.path:
           sys.path.insert(0, path)
       os.environ['SECRET_KEY'] = '<a MESMA chave do passo 3>'
       os.environ['DEBUG'] = '0'
       os.environ['ALLOWED_HOSTS'] = 'SEUUSER.pythonanywhere.com'
       os.environ['PIX_CITY'] = 'SAO PAULO'

       from config.wsgi import application

5. Reload (botão verde) → https://SEUUSER.pythonanywhere.com
   Testa: cria um grupo, gera um QR PIX, escaneia com o app do banco.

## Manutenção (grátis continua grátis se)

- Um acesso qualquer a cada ~3 semanas (app sem uso expira em 1 mês).
- Backup do dado: Files → baixar /home/SEUUSER/racha-ai/db.sqlite3.

## Ponte para HOJE (sem conta nenhuma)

Túnel da sua máquina (expõe o teu WSL; só com o teu OK; máquina
ligada): ALLOWED_HOSTS='*' ssh -R 80:127.0.0.1:8010 nokey@localhost.run
— serve pra mostrar pra família hoje à noite, não é deploy.

## Quando o app crescer além do free

Aí sim Render/Fly/VPS com Postgres — mas só depois de validar que
grupos reais grudam. Zero capital = zero custo até existir demanda.
