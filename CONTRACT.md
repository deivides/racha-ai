# CONTRATO DE BUILD — Racha Aí MVP v1

Orquestrador: Hermes · 2026-12-20 · Prazo duro do produto: 18:22 GMT
Repo: /home/dev_prime/projects/racha-ai · venv .venv (deps JÁ instaladas; Django 6.1.4)

## 0. Regras globais (invioláveis)

1. Identificadores em inglês; TODO texto de UI em pt-BR vivendo NOS TEMPLATES.
2. Dinheiro = int em centavos (amount_cents). Nunca float/Decimal em model/view/service.
3. Aspas simples (padrão de casa, ruff).
4. PRG: todo POST termina em redirect('group_detail', token=...).
5. Sem login, sem admin no v1. O acesso ao grupo é o link com token.
6. PROIBIDO a ambos: pip install, git commit, runserver, editar arquivos fora da sua lista (§1).
7. Desvio necessário = implemente o mínimo e REPORTE no relatório final. Não trave, não pergunte (não há usuário te ouvindo).
8. Se um comando for barrado por guard de aprovação (turno não assistido), contorne escrevendo um script .py com write_file e executando-o normalmente (nunca via -c/-e); se persistir, entregue o código e reporte o bloqueio.

## 1. Propriedade de arquivos

- BACKEND: core/models.py, core/services.py, core/pix.py, core/views.py, core/tests.py, core/admin.py, core/migrations/* (via makemigrations).
- FRONTEND: templates/base.html, templates/landing.html, templates/group.html, templates/pix.html, templates/partials/_members.html, templates/partials/_expenses.html, templates/partials/_balances.html, templates/partials/_settlements.html.
- ORQUESTRADOR (JÁ PRONTO, não mexa): config/settings.py, config/urls.py, core/templatetags/moeda.py, core/templatetags/__init__.py, manage.py, requirements*.txt, .gitignore, Dockerfile, docker-compose.yml, .env.example, CONTRACT.md.

## 2. Rotas (config/urls.py já existe assim)

| name           | path                     |
|----------------|--------------------------|
| landing        | ''                       |
| group_detail   | g/<str:token>/           |
| group_balances | g/<str:token>/saldos/    |
| member_add     | g/<str:token>/membro/    |
| expense_add    | g/<str:token>/despesa/   |
| payment_add    | g/<str:token>/pagar/     |
| pix_qr         | g/<str:token>/pix/       |

Views em core/views.py, assinaturas: landing(request); group_detail(request, token); group_balances(request, token); member_add(request, token); expense_add(request, token); payment_add(request, token); pix_qr(request, token).

## 3. Models (core/models.py)

- Group: name = CharField(80); token = CharField(24, unique=True, db_index=True, default=secrets.token_urlsafe(8)); created_at = auto_now_add; __str__ = self.name.
- Member: group = FK(Group, related_name='members', on_delete=CASCADE); name = CharField(80); pix_key = CharField(120, blank=True, default=''); created_at; Meta.ordering = ['id'].
- Expense: group = FK(Group, related_name='expenses', CASCADE); description = CharField(200); amount_cents = BigIntegerField(validators=[MinValueValidator(1)]); paid_by = FK(Member, related_name='expenses_paid', CASCADE); created_at; Meta.ordering = ['-created_at'].
- Payment: group = FK(Group, related_name='payments', CASCADE); from_member = FK(Member, related_name='payments_made', CASCADE); to_member = FK(Member, related_name='payments_received', CASCADE); amount_cents = BigIntegerField(validators=[MinValueValidator(1)]); created_at; Meta.ordering = ['-created_at'].

## 4. core/services.py

- parse_amount_cents(text) -> int | None
  Aceita '12,50', '12.50', '12,5', 'R$ 12,50' -> 1250. None se vazio/inválido/<=0/> 100_000_000 (R$ 1 milhão).
- balances(group) -> dict[member.id, net_cents]
  net[m] = somatório(expenses pagas por m) - somatório(owed por despesa) + somatório(payments de m) - somatório(payments recebidas por m).
  Owed por despesa: split igual entre TODOS os members atuais: owed_each = amount_cents // n; o RESTO (amount_cents % n) é absorvido PELO PAGADOR da despesa; n = members.count() (n >= 1 sempre).
  Simplificação v1 (documentada): membro novo entra no cálculo das despesas antigas.
- settlements(group) -> list[dict]
  Só para quem tem net != 0. Greedy dois-ponteiros: devedores por dívida DESC, credores por crédito DESC (empate: menor member.id primeiro). Item: {'from_member': Member, 'to_member': Member, 'amount_cents': int}. Ordenação final: (amount_cents DESC, from_member.id ASC).

## 5. core/pix.py — base: código JÁ TESTADO em /home/dev_prime/projects/_racha_research/A-tecnico.md (§1), adaptado para centavos

- crc16_ccitt_false(data: str) -> str (4 hex maiúsculos; poly 0x1021, init 0xFFFF; check: crc16('123456789') == '29B1').
- ascii_fold(text: str) -> str (NFKD -> ASCII, upper, colapsa espaços, strip; 'São Paulo' -> 'SAO PAULO').
- pix_payload(key, receiver_name, city, txid, amount_cents) -> str
  TLV: '00'='01'; '26'={'00'='br.gov.bcb.pix' (MINÚSCULAS, como no manual BCB), '01'=key}; '52'='0000'; '53'='986'; '54'=f'{amount_cents // 100}.{amount_cents % 100:02d}'; '58'='BR'; '59'=ascii_fold(receiver_name)[:25]; '60'=ascii_fold(city)[:15]; '62'={'05'= txid filtrado [A-Za-z0-9]{1,25} ou '***' se vazio}; fecha com '6304' + CRC calculado sobre TODO o payload INCLUSIVE o '6304'.
- txid_for(group, from_id, to_id) -> str = f'RA{group.id}D{from_id}P{to_id}' (sempre <=25, alnum).
- qr_data_uri(payload) -> 'data:image/png;base64,...' (qrcode.QRCode com error_correction=ERROR_CORRECT_M, box_size=8, border=4; PNG em memória via BytesIO + base64 — receita exata no A-tecnico.md §2).

GOLDEN VECTOR (obrigatório em teste byte-a-byte; veio do A-tecnico.md, validado contra copiaecola):
input: key='7f9c24e6-54a1-4b07-8b7c-3d2b1a9e5f4a', receiver_name='FULANO DE TAL', city='BRASILIA', txid='RACHA123', amount_cents=15000
output exato:
00020126580014br.gov.bcb.pix01367f9c24e6-54a1-4b07-8b7c-3d2b1a9e5f4a5204000053039865406150.005802BR5913FULANO DE TAL6008BRASILIA62120508RACHA1236304BF0F

## 6. Views (core/views.py) — contextos EXATOS (os templates dependem deles)

- landing(request): GET -> render('landing.html', {}). POST (group_name, member_name, pix_key opc): se group_name.strip() ou member_name.strip() vazio -> render('landing.html', {'error': True}); senão cria Group + Member criador (com pix_key se dado) e redirect('group_detail', token=group.token).
- group_detail(request, token): group = get_object_or_404(Group, token=token); render('group.html', {'group': group, 'members': group.members.all(), 'expenses': group.expenses.all(), 'balances_list': [{'member': m, 'cents': net}] na ordem de member.id, 'settlements': services.settlements(group), 'share_url': request.build_absolute_uri(reverse('group_detail', args=[token]))}).
- group_balances(request, token): mesmo group; render('partials/_balances.html', {'group': group, 'balances_list': ..., 'settlements': ...}) — consumido por hx-get a cada 5s.
- member_add(request, token): POST (name, pix_key opc); name vazio -> ignora; senão cria Member; redirect group_detail.
- expense_add(request, token): POST (description, amount, paid_by); parse_amount_cents + paid_by pertence ao grupo; inválido -> ignora (nada cria); senão cria Expense; redirect.
- payment_add(request, token): POST (from_member, to_member, amount_cents); valida membros do grupo e amount_cents int > 0; senão cria Payment; redirect.
- pix_qr(request, token): GET querystring to=<member_id>&from=<member_id>&amount=<cents>; receiver = membro 'to' (404 se ausente/inválido; amount inválido -> 404).
  Se receiver.pix_key vazio -> render('pix.html', {'group', 'receiver', 'amount_cents', 'pix_str': None, 'qr_uri': None}).
  Senão pix_str = pix.pix_payload(receiver.pix_key, receiver.name, settings.PIX_CITY, pix.txid_for(group, from_id ou 0, receiver.id), amount_cents) e qr_uri = pix.qr_data_uri(pix_str); render('pix.html', {...}).
- Cidade vem de settings.PIX_CITY. Token inexistente em qualquer view -> Http404.

## 7. Templates (FRONTEND) — contrato exato

Scripts no base.html:
  <script src="https://cdn.tailwindcss.com"></script>
  <!-- Nota de segurança: o Tailwind Play CDN é gerador dinâmico sem hash SRI pinável
       (doc oficial: "not intended for production"). Tradeoff aceito só para o MVP v1 —
       migrar para build local (@tailwindcss/cli) após validação. Fonte: A-tecnico.md §5. -->
  <script src="https://unpkg.com/htmx.org@2.0.9/dist/htmx.min.js" integrity="sha384-ESlCao+z/oasnu2Uc/5K1LQTI7YCF2KKO4xakCPQCFuiHhCh8Oa/R5NwHY6guZ3m" crossorigin="anonymous" defer></script>

Design: mobile-first (landing mx-auto max-w-md; grupo/pix mx-auto max-w-2xl), emerald-600 primário, slate neutros, cards bg-white rounded-2xl shadow-sm, SEM fontes/imagens externas, <html lang="pt-BR">, meta viewport.
Filtro de moeda (já existe, do orquestrador): {% load moeda %} e {{ cents|moeda }} -> "R$ 12,34" / "-R$ 12,34".

base.html: head (charset, viewport, {% block title %}Racha Aí{% endblock %}), scripts acima, {% block content %}, footer centralizado: "Racha Aí — grátis · sem login · sem anúncios". JS global utilitário:
  function copiar(texto, botao): navigator.clipboard.writeText com fallback (textarea + select + execCommand); feedback no botão ("Copiado!") por ~2s.

landing.html (context: {} ou {'error': True}): hero "Racha Aí" + tagline "Divide a conta do grupo. Cada um paga sua parte no PIX." + sub "Grátis, sem cadastro, sem anúncios." Form method="post" action="{% url 'landing' %}" com {% csrf_token %}: input name="group_name" (placeholder "Nome do grupo (ex.: Casa Dublin)"), input name="member_name" (placeholder "Seu nome"), input name="pix_key" (placeholder "Sua chave PIX (opcional)"), botão "Criar grupo". {% if error %} aviso "Preenche o nome do grupo e o teu nome." {% endif %}. Três bullets: "Lance as despesas — o app calcula quem deve pra quem", "Cada um recebe um QR PIX com o valor exato", "Manda o link no WhatsApp e pronto".

group.html (context do §6 group_detail):
  Header: {{ group.name }} + share bar: input readonly value="{{ share_url }}" + botão copiar (usa JS global) + <a href="https://wa.me/?text={{ share_url|urlencode }}" target="_blank" rel="noopener">Compartilhar no WhatsApp</a>.
  Seletor "Quem está vendo?": <select id="quem-sou"> com options de members (value={{ m.id }}, texto {{ m.name }}); JS: salva localStorage('racha_me', id), marca "(você)" nos nomes e pré-seleciona paid_by no form de despesa; ao carregar a página, restaura do localStorage (se existir).
  Seção Membros: {% include 'partials/_members.html' %} + form POST {% url 'member_add' group.token %}: name="name", name="pix_key" (opc), botão "Adicionar".
  Seção Despesas: form POST {% url 'expense_add' group.token %}: name="description", name="amount" (inputmode="decimal", placeholder "0,00"), select name="paid_by" (options members), botão "Lançar"; lista {% include 'partials/_expenses.html' %}.
  Seção Saldos: {% include 'partials/_balances.html' %}.

partials/_members.html: lista {{ m.name }} {% if m.pix_key %} badge "PIX ok" {% else %} badge cinza "sem chave PIX" {% endif %}; JS marca "(você)" quando m.id == localStorage racha_me.
partials/_expenses.html: lista {{ e.description }}, {{ e.amount_cents|moeda }}, "pagou {{ e.paid_by.name }}", {{ e.created_at|date:'d/m H:i' }}.
partials/_balances.html (context: group, balances_list, settlements): wrapper <div id="saldos" hx-get="{% url 'group_balances' group.token %}" hx-trigger="every 5s" hx-swap="outerHTML"> com: chips por membro {{ b.member.name }} {{ b.cents|moeda }} (verde se cents > 0, vermelho se < 0, neutro se 0); depois bloco "Como quitar": para cada s em settlements: "s.from_member.name paga {{ s.amount_cents|moeda }} para s.to_member.name" + <a href="{% url 'pix_qr' group.token %}?to={{ s.to_member.id }}&from={{ s.from_member.id }}&amount={{ s.amount_cents }}">Pagar com PIX</a> + form inline POST {% url 'payment_add' group.token %} com hidden from_member/to_member/amount_cents e botão "Já paguei". Se settlements vazio: "Tudo quitado — ninguém deve nada."

pix.html (context: group, receiver, amount_cents, pix_str, qr_uri): link voltar <a href="{% url 'group_detail' group.token %}">← voltar pro grupo</a>; {% if pix_str %}: título "Pague {{ amount_cents|moeda }} para {{ receiver.name }}", <img src="{{ qr_uri }}" alt="QR Code PIX" class mx-auto>, label "PIX copia e cola", <input readonly value="{{ pix_str }}"> + botão copiar. {% else %}: "{{ receiver.name }} ainda não tem chave PIX no grupo — peça pra cadastrar lá e gere o QR depois." {% endif %}.
Todos os forms: method="post" + {% csrf_token %}.

## 8. Runbook BACKEND (nesta ordem, tudo com .venv/bin/python)

  manage.py makemigrations core
  manage.py migrate
  manage.py check
  manage.py test core -v 1

Tests obrigatórios (django.test.TestCase):
  (a) crc16('123456789') == '29B1';
  (b) golden vector do §5 byte-a-byte;
  (c) parse: '12,50'->1250; '12.5'->1250; 'R$ 12,50'->1250; 'abc'->None; '0'->None;
  (d) ascii_fold('São Paulo')=='SAO PAULO' e payload com 'José Ribeiro' não contém acento;
  (e) split com resto: Expense 100 cents paga por m1 com 3 membros -> m1:+66, m2:-33, m3:-33;
  (f) settlements: cenário >=4 membros com resultado mínimo de transferências conhecido (assert fixo);
  (g) Payment ajusta balances e a transferência some do settlements.
NÃO teste renderização de views (templates podem ainda não existir — o irmão FRONT escreve em paralelo).

## 9. Parse-check FRONTEND (seu único comando de execução)

Escreva /home/dev_prime/projects/racha-ai/parse_check.py com write_file, exatamente com este conteúdo:

  import django
  from django.conf import settings

  settings.configure(
      DEBUG=True,
      TEMPLATES=[{
          'BACKEND': 'django.template.backends.django.DjangoTemplates',
          'DIRS': ['templates'],
          'LIBRARIES': {'moeda': ['core.templatetags.moeda']},
      }],
  )
  django.setup()
  from django.template.loader import get_template

  names = ['base.html', 'landing.html', 'group.html', 'pix.html',
           'partials/_members.html', 'partials/_expenses.html',
           'partials/_balances.html', 'partials/_settlements.html']
  [get_template(name) for name in names]
  print('DTL OK:', len(names), 'templates')

Rode: cd /home/dev_prime/projects/racha-ai && .venv/bin/python parse_check.py
Cole a saída no relatório. Apague parse_check.py depois (ou deixe — o orquestrador limpa).

## 10. Relatório final (ambos, <=300 palavras)

- Back: arquivos criados; saída do check e do test (N testes ok); o payload golden gerado (cole a string); desvios do contrato.
- Front: arquivos criados; saída do parse-check; desvios do contrato.
