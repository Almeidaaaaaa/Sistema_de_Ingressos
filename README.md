# 🎟️ Sistema de Compra de Ingressos — Mensageria

Sistema web de venda de ingressos feito em **Django**, com o processamento da compra feito de forma **assíncrona** por filas de mensagens (**Celery + RabbitMQ**).

O usuário faz o pedido na página e recebe a confirmação na hora. Depois, workers processam o pagamento, emitem os ingressos e registram a notificação em segundo plano, cada etapa na sua própria fila.

---

## 🧱 Tecnologias

| Tecnologia | Uso |
|---|---|
| Python 3.12+ | Linguagem |
| Django 6.1 | Framework web e painel admin |
| Celery 5 | Execução das tarefas assíncronas |
| RabbitMQ | Broker de mensagens (filas) |
| django-celery-results | Guarda o resultado das tarefas no banco |
| PostgreSQL 16 | Banco de dados (Docker) |
| SQLite | Banco de dados (execução local sem Docker) |
| Docker + Docker Compose | Serviços independentes: Django, banco, RabbitMQ e um container por worker |
| HTML, CSS e JavaScript | Páginas com atualização automática (polling) |

---

## 🔄 Como funciona o fluxo

```
[Usuário] ──POST /comprar/──► [Django]
                                 │  reserva os ingressos (transação atômica)
                                 │  cria a Compra (AGUARDANDO_PAGAMENTO)
                                 ▼
                      fila "pagamentos"  ──► processar_pagamento
                                 │  PROCESSANDO_PAGAMENTO (5 a 10 s, aprovação aleatória)
                                 ├── recusado ► PAGAMENTO_RECUSADO (ingressos devolvidos ao evento, fim)
                                 ▼ aprovado
                      fila "ingressos"   ──► emitir_ingressos
                                 │  EMITINDO_INGRESSOS (3 a 5 s, gera 1 UUID por ingresso)
                                 ▼
                      fila "notificacoes" ──► enviar_notificacao
                                 │  AGUARDANDO_NOTIFICACAO → registra a Notificação
                                 ▼
                             CONCLUIDO
```

- Cada etapa só é publicada **depois do commit** da etapa anterior (`transaction.on_commit`), respeitando a ordem do fluxo.
- Cada tarefa tenta de novo até **3 vezes** se der erro (`max_retries=3`), com **5 s de intervalo** (`RETRY_INTERVALO`). Esgotadas as tentativas, a compra vai para **`ERRO`** e o erro fica registrado em `erro_mensagem` e no log do worker.
- Falha definitiva no pagamento ou na emissão: os ingressos parciais são cancelados e a reserva volta ao evento. Falha na notificação: a compra vai para `ERRO`, mas os ingressos continuam válidos.
- `acks_late` + `reject_on_worker_lost`: se o worker cair no meio, a mensagem volta para a fila e não se perde.
- `prefetch_multiplier = 1`: cada worker pega uma mensagem por vez.
- A baixa de estoque usa `F()` dentro de `transaction.atomic()`, o que impede vender mais ingressos do que existem e deixar a quantidade negativa. O evento passa para `ESGOTADO` quando os ingressos acabam e volta para `ATIVO` se uma reserva for devolvida.

### Idempotência (reprocessamento de mensagens)

| Regra | Como é garantida |
|---|---|
| Não processar o mesmo pagamento duas vezes | O resultado fica gravado em `pagamento_aprovado`; a gravação só acontece se o campo ainda estiver vazio |
| Não devolver a mesma reserva duas vezes | Campo `reserva_liberada`, atualizado de forma condicional e atômica |
| Não emitir ingressos duplicados | Cada ingresso tem `numero` (1..quantidade) com restrição única `(compra, numero)` |
| Não enviar duas confirmações | Restrição única: uma `Notificacao` por compra |
| Respeitar a ordem do fluxo | Cada tarefa só age se a compra estiver no status esperado |

### Filas

| Fila | Tarefa | Responsabilidade | Worker (Docker) |
|---|---|---|---|
| `pagamentos` | `processar_pagamento` | Pagamento simulado (5 a 10 s), aprova ou recusa | `worker_pagamentos` |
| `ingressos` | `emitir_ingressos` | Emissão dos ingressos (3 a 5 s) | `worker_ingressos` |
| `notificacoes` | `enviar_notificacao` | Registro da confirmação ao cliente | `worker_notificacoes` |

---

## 📁 Estrutura do projeto

```
├── config/
│   ├── settings.py          # Configurações do Django e do Celery
│   ├── celery.py            # Instância do Celery
│   └── urls.py
├── eventos/
│   ├── models.py            # Evento, Compra, Ingresso, Notificacao
│   ├── forms.py             # Formulário de compra com validação
│   ├── views.py             # Eventos, compra, acompanhamento, dashboard e simulação
│   ├── services.py          # Reserva, devolução, ERRO, retries e simulação de falhas
│   ├── tasks.py             # Fila "pagamentos"
│   ├── tasks_ingressos.py   # Fila "ingressos"
│   ├── tasks_notificacoes.py# Fila "notificacoes"
│   ├── admin.py
│   └── templates/eventos/
├── Dockerfile
├── docker-compose.yml
├── manage.py
└── requirements.txt
```

---

## 🐳 Como rodar com Docker (recomendado)

Sobe tudo de uma vez: PostgreSQL, RabbitMQ, Django e os 3 workers, cada um no seu container.

```bash
git clone https://github.com/jlxmrts/Sistema-de-Compra-de-Ingressos---Mensageria-.git
cd Sistema-de-Compra-de-Ingressos---Mensageria-
docker compose up --build
```

Em outro terminal, crie o usuário administrador:

```bash
docker compose exec web python manage.py createsuperuser
```

| Serviço | Endereço |
|---|---|
| Aplicação | http://localhost:8000 |
| Dashboard | http://localhost:8000/dashboard/ |
| Admin (CRUD de eventos) | http://localhost:8000/admin/ |
| RabbitMQ Management | http://localhost:15672 (`guest` / `guest`) |

### Comandos úteis para a demonstração

```bash
# Escalar o worker de pagamentos (1, 2 ou 3 workers)
docker compose up -d --scale worker_pagamentos=3

# Desligar um worker (as mensagens se acumulam na fila)
docker compose stop worker_pagamentos

# Religar o worker (as mensagens pendentes são processadas)
docker compose start worker_pagamentos

# Interrupção abrupta (a mensagem não confirmada volta para a fila)
docker compose kill worker_pagamentos

# Ver os logs de um worker
docker compose logs -f worker_pagamentos
```

Os workers podem ser iniciados, parados e replicados sem reiniciar o Django.

---

## ✅ Pré-requisitos (execução sem Docker)

- **Python 3.12 ou mais novo**
- **RabbitMQ** rodando em `localhost:5672` (o jeito mais fácil é com **Docker**)
- Git

---

## 🚀 Como rodar o projeto

Você vai usar **5 terminais**: um para o RabbitMQ, um para o Django e um para cada worker do Celery (pagamentos, ingressos e notificações).

### 1. Clonar o repositório

```bash
git clone https://github.com/jlxmrts/Sistema-de-Compra-de-Ingressos---Mensageria-.git
cd Sistema-de-Compra-de-Ingressos---Mensageria-
```

### 2. Subir o RabbitMQ (Terminal 1)

Com Docker:

```bash
docker run -d --name rabbitmq -p 5672:5672 -p 15672:15672 rabbitmq:3-management
```

> Painel do RabbitMQ: http://localhost:15672 (usuário `guest`, senha `guest`).
> Lá você vê as filas `pagamentos`, `ingressos` e `notificacoes` recebendo mensagens.

Nas próximas vezes, basta iniciar o container que já existe:

```bash
docker start rabbitmq
```

### 3. Criar e ativar o ambiente virtual (Terminal 2)

**Windows (PowerShell):**

```powershell
python -m venv venv
venv\Scripts\activate
```

**Linux / macOS:**

```bash
python3 -m venv venv
source venv/bin/activate
```

### 4. Instalar as dependências

```bash
pip install -r requirements.txt
```

### 5. Criar o banco de dados

```bash
python manage.py migrate
```

### 6. Criar um usuário administrador

```bash
python manage.py createsuperuser
```

### 7. Iniciar o servidor Django

```bash
python manage.py runserver
```

### 8. Iniciar os workers do Celery (um terminal para cada worker)

Cada fila tem o seu próprio worker, e **cada worker roda num terminal separado**. Abra 3 terminais novos na pasta do projeto e, **em cada um**, ative o `venv` antes de rodar o comando:

```powershell
venv\Scripts\activate          # Windows
```
```bash
source venv/bin/activate       # Linux / macOS
```

#### Terminal 3 — Worker de pagamentos

**Windows:**
```powershell
celery -A config worker -l info -Q pagamentos -n pagamentos@%h --pool=solo
```
**Linux / macOS:**
```bash
celery -A config worker -l info -Q pagamentos -n pagamentos@%h
```

#### Terminal 4 — Worker de ingressos

**Windows:**
```powershell
celery -A config worker -l info -Q ingressos -n ingressos@%h --pool=solo
```
**Linux / macOS:**
```bash
celery -A config worker -l info -Q ingressos -n ingressos@%h
```

#### Terminal 5 — Worker de notificações

**Windows:**
```powershell
celery -A config worker -l info -Q notificacoes -n notificacoes@%h --pool=solo
```
**Linux / macOS:**
```bash
celery -A config worker -l info -Q notificacoes -n notificacoes@%h
```

> ⚠️ Os **3 workers precisam estar rodando** para a compra chegar até `Concluído`. Se faltar um, a compra para na etapa daquela fila.
>
> ⚠️ O `-Q` diz qual fila cada worker escuta, e o `-n` dá um nome diferente para cada worker. Sem nomes diferentes, o Celery avisa que há workers duplicados.
>
> ⚠️ No Windows, o `--pool=solo` é necessário porque o pool padrão do Celery não funciona bem nesse sistema.

#### Resumo dos terminais

| Terminal | O que roda |
|---|---|
| 1 | RabbitMQ (Docker) |
| 2 | Django (`runserver`) |
| 3 | Worker da fila `pagamentos` |
| 4 | Worker da fila `ingressos` |
| 5 | Worker da fila `notificacoes` |

---

## 🧪 Testando o sistema

> Com Docker, use `http://localhost:8000`. Sem Docker, `http://127.0.0.1:8000`.

1. Acesse o admin em **http://127.0.0.1:8000/admin/** e entre com o superusuário.
2. Em **Eventos**, cadastre um evento com status **Ativo** e `quantidade_disponivel` maior que 0.
3. Acesse **http://127.0.0.1:8000/** para ver os eventos disponíveis.
4. Clique em **Comprar ingresso**, preencha o formulário e envie.
5. Após a compra, clique em **Acompanhar minha compra**. A página `/compra/<id>/` se atualiza sozinha a cada 2 s, mostra a etapa atual e lista os ingressos quando forem emitidos.
6. Acompanhe também os terminais (ou `docker compose logs -f`) dos workers. Cada um mostra a sua etapa:

   ```
   Processando pagamento da compra 1...
   Pagamento da compra 1 aprovado!
   Emitindo ingressos da compra 1...
   Ingressos da compra 1 emitidos!
   Notificação da compra 1 registrada!
   ```

7. No admin, confira:
   - **Compras**: o status muda até `Concluído` (ou `Pagamento recusado`).
   - **Ingressos**: um registro com código UUID para cada ingresso comprado.
   - **Notificações**: a mensagem registrada para o e-mail do cliente.
   - **Task results** (Celery Results): o histórico de cada tarefa executada.

> O pagamento é **simulado**: por padrão a aprovação é sorteada (50% de chance). No dashboard dá para forçar **sempre aprovar** ou **sempre recusar**.

### Dashboard administrativo (`/dashboard/`)

Atualização automática a cada 2 s, com:

- Totais: eventos cadastrados, compras realizadas, pendentes, concluídas, pagamentos aprovados e recusados, ingressos emitidos e compras com falha;
- Disponibilidade de cada evento;
- Lista das últimas 100 compras com status (clique no número para acompanhar).

**Simulação de demanda:** gera **10, 50 ou 100** compras automáticas com as mesmas regras da compra normal (pode escolher o evento e quantos ingressos por compra). Pedidos acima da disponibilidade são recusados.

**Simulação de falhas:** define o resultado do pagamento (aleatório, sempre aprovar ou sempre recusar) e um percentual de falha temporária para cada etapa (pagamento, emissão e notificação). Vale na hora, sem reiniciar os workers. Com 100% de falha, a tarefa tenta 3 vezes (5 s entre elas) e depois a compra vai para `ERRO`.

### Roteiro dos testes obrigatórios

| Teste | Como demonstrar |
|---|---|
| Compra com pagamento aprovado | Dashboard → resultado "Sempre aprovar" → comprar → acompanhar até `Concluído` |
| Compra com pagamento recusado | Dashboard → "Sempre recusar" → comprar → a disponibilidade do evento volta |
| Worker desligado | `docker compose stop worker_pagamentos` → simular 10 compras → mensagens acumulam em `pagamentos` no RabbitMQ |
| Worker reiniciado | `docker compose start worker_pagamentos` → as mensagens pendentes são consumidas |
| Interrupção abrupta | Durante um pagamento, `docker compose kill worker_pagamentos` → a mensagem volta para `Ready` → ao religar, é processada |
| Múltiplos consumidores | `--scale worker_pagamentos=3` → aba *Queues* mostra 3 consumidores e os logs mostram a divisão |
| Pico de demanda | Simular 100 compras → ver acúmulo e consumo no RabbitMQ Management |
| Falha temporária | Dashboard → % de falha (ex.: 50) → logs mostram as novas tentativas |
| Compras simultâneas | Simular 50 ou 100 compras num evento com poucos ingressos → disponível nunca fica negativo |
| Reprocessamento | Mensagens reentregues não duplicam pagamento, ingressos nem notificação (ver *Idempotência*) |
| Comunicação assíncrona | A página de sucesso aparece na hora, antes do pagamento terminar |

### Testes de escalabilidade

Use a mesma quantidade de tarefas, o mesmo tempo simulado e `--concurrency=1` por worker (já configurado no `docker-compose.yml`):

```bash
docker compose up -d --scale worker_pagamentos=1   # depois 2 e 3
```

Em cada cenário, simule 50 compras pelo dashboard (resultado "Sempre aprovar") e anote o tempo até todas ficarem `Concluído` e o pico de mensagens na fila `pagamentos`.

| Workers de pagamento | Tarefas | Tempo total | Pico na fila `pagamentos` |
|---|---|---|---|
| 1 | 50 | _preencher_ | _preencher_ |
| 2 | 50 | _preencher_ | _preencher_ |
| 3 | 50 | _preencher_ | _preencher_ |

Como cada pagamento leva em média 7,5 s, o esperado é cerca de 6 min com 1 worker, cerca de 3 min com 2 e cerca de 2 min com 3.

---

## 🌐 Rotas

| URL | Descrição |
|---|---|
| `/` | Lista os eventos ativos com ingressos disponíveis |
| `/comprar/` | Formulário de compra (`?evento=<id>` já seleciona o evento) |
| `/compra/<id>/` | Acompanhamento da compra (atualização automática) |
| `/compra/<id>/status/` | Status da compra e ingressos em JSON |
| `/dashboard/` | Dashboard administrativo, simulação de demanda e de falhas |
| `/dashboard/dados/` | Dados do dashboard em JSON |
| `/admin/` | Django Admin (cadastro, edição e exclusão de eventos) |

---

## 🛠️ Problemas comuns

| Problema | Solução |
|---|---|
| `ConnectionRefusedError` / `[Errno 111]` ao comprar ou no worker | O RabbitMQ não está rodando. Use `docker start rabbitmq`. |
| A compra fica em "Aguardando pagamento" | O worker de `pagamentos` (Terminal 3) não está rodando. |
| A compra para em "Pagamento aprovado" | O worker de `ingressos` (Terminal 4) não está rodando. |
| A compra para em "Aguardando notificação" | O worker de `notificacoes` (Terminal 5) não está rodando. |
| Worker trava ou não executa nada no Windows | Inicie com `--pool=solo`. |
| `no such table` | Rode `python manage.py migrate`. |
| Compra em `ERRO` | Veja a coluna *Erro* no dashboard e confira se a simulação de falhas está zerada. |
| Nenhum evento aparece na página inicial | O evento precisa estar **Ativo** e ter `quantidade_disponivel` maior que 0. |

---

## 📌 Comandos rápidos (resumo)

```bash
# Terminal 1 – RabbitMQ
docker run -d --name rabbitmq -p 5672:5672 -p 15672:15672 rabbitmq:3-management

# Terminal 2 – Django
python -m venv venv
venv\Scripts\activate          # Windows  |  source venv/bin/activate (Linux/macOS)
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver

# Terminal 3 – Worker de pagamentos (com o venv ativado)
celery -A config worker -l info -Q pagamentos -n pagamentos@%h --pool=solo       # Windows
celery -A config worker -l info -Q pagamentos -n pagamentos@%h                   # Linux/macOS

# Terminal 4 – Worker de ingressos (com o venv ativado)
celery -A config worker -l info -Q ingressos -n ingressos@%h --pool=solo         # Windows
celery -A config worker -l info -Q ingressos -n ingressos@%h                     # Linux/macOS

# Terminal 5 – Worker de notificações (com o venv ativado)
celery -A config worker -l info -Q notificacoes -n notificacoes@%h --pool=solo   # Windows
celery -A config worker -l info -Q notificacoes -n notificacoes@%h               # Linux/macOS
```
