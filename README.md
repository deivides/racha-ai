# Racha Aí

Divide a conta do grupo. Cada um paga sua parte no PIX.

App grátis, sem login, sem anúncios: cria um grupo por link, lança as
despesas, o app calcula quem deve pra quem e cada devedor quita
escaneando um QR PIX estático ("copia e cola") com o valor exato.

Stack: Django 6.1 + DTL + Tailwind (CDN) + htmx, SQLite em dev,
Docker/gunicorn em prod. Dinheiro sempre em centavos inteiros.

## Rodar (dev)

```bash
cd /home/dev_prime/projects/racha-ai
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver 127.0.0.1:8010
```

Abra http://127.0.0.1:8010 — crie um grupo e mande o link no WhatsApp.

Nota: a porta 8000 desta WSL está ocupada por um listener externo
(mirrored networking do Windows) — use 8010 (ou outra livre).

## Testes

```bash
.venv/bin/python manage.py test core -v 1   # 16 testes unitários (PIX, split, settlement)
.venv/bin/python manage.py runserver 127.0.0.1:8010 --noreload &  # servidor no ar
.venv/bin/python e2e_check.py                # E2E real: 36 verificações HTTP/CSRF/PRG
```

O E2E cobre o fluxo inteiro por HTTP real: criar grupo, membros,
despesas, saldos, QR PIX (data-URI + copia-e-cola com CRC16 validado),
"já paguei" e 404 de token inválido.

## Resetar o banco (limpar tudo)

```bash
rm db.sqlite3 && .venv/bin/python manage.py migrate
```

## Docker (prod-like)

```bash
cp .env.example .env        # ajuste SECRET_KEY e ALLOWED_HOSTS
docker compose up --build   # sobe em :8000 com volume pro SQLite
```

## Deploy público (família usar de fora)

Custo ZERO: siga DEPLOY-FREE.md — PythonAnywhere é o único free tier
onde o SQLite sobrevive (Render free apaga o dado; ver o guia).

Opções, em ordem de preferência:

1. VPS (Docker): copie o repo, `docker compose up --build -d`, aponte
   ALLOWED_HOSTS pro domínio/IP. SQLite resolve bem pra grupos pequenos.
2. Free tier (Render/Railway/Fly): Dockerfile pronto; sete as envs do
   compose como variáveis da plataforma.
3. Túnel (demo rápida, zero conta): `ssh -R 80:127.0.0.1:8010
   nokey@localhost.run` — use `ALLOWED_HOSTS=*` só durante o túnel.
   Expõe sua máquina: feche quando terminar.

Para RECEBER via QR PIX, o membro precisa de conta bancária BR com PIX.
Para pagar, qualquer conta serve.

## Decisões de produto (documentadas, 20/12/2026)

- v1 100% grátis, sem paywall: o nicho BR já tem apps gratuitos
  (Rateei, Balizar, Racha Conta etc. — ver docs de pesquisa) e o
  Splitwise é odiado por anúncios/limites. Cobrar no dia 1 não converte.
- Monetização SE o experimento sobreviver: padrão Balizar — o
  ORGANIZADOR paga R$9,90/mês em grupos com mais de 5 membros; membros
  nunca pagam. PIX offline = custo marginal zero.
- Critérios de morte (4-6 semanas): uso dos grupos reais sem puxão do
  fundador + 1 grupo estranho espontâneo via WhatsApp. Sem isso, o
  produto morre com honra e vira portfólio.
- Simplificações v1: split igual entre todos os membros atuais;
  pagamento confirmado manualmente ("Já paguei") — QR estático não tem
  webhook sem PSP.

## Segurança/notas técnicas

- PIX gerado offline (BR Code EMV + CRC-16/CCITT-FALSE), validado
  byte-a-byte contra lib de referência (ver _racha_research/A-tecnico.md)
  e com teste golden no suite. Prova final: escanear com o app do seu
  banco (2 min).
- Tailwind via Play CDN é dev-only por design; migrar pra build local
  após validação. htmx carregado com SRI.
- Dinheiro: inteiros em centavos do banco até o payload (nunca float).

## Pesquisa que fundamenta o produto

- /home/dev_prime/projects/_racha_research/A-tecnico.md (técnica: PIX,
  QR, htmx, benchmarks de libs)
- /home/dev_prime/projects/_racha_research/B-mercado.md (mercado:
  concorrentes, spec BCB, freemium BR, métodos de validação)
