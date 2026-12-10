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
| SQLite | Banco de dados (desenvolvimento) |

---

## 🔄 Como funciona o fluxo

```
[Usuário] ──POST /comprar/──► [Django]
                                 │  reserva os ingressos (transação atômica)
                                 │  cria a Compra (AGUARDANDO_PAGAMENTO)
                                 ▼
                      fila "pagamentos"  ──► processar_pagamento
                                 │  PROCESSANDO_PAGAMENTO (5 a 10 s, aprovação aleatória)
                                 ├── recusado ► PAGAMENTO_RECUSADO (fim)
                                 ▼ aprovado
                      fila "ingressos"   ──► emitir_ingressos
                                 │  EMITINDO_INGRESSOS (3 a 5 s, gera 1 UUID por ingresso)
                                 ▼
                      fila "notificacoes" ──► enviar_notificacao
                                 │  AGUARDANDO_NOTIFICACAO → registra a Notificação
                                 ▼
                             CONCLUIDO
```

- Cada tarefa tenta de novo até **3 vezes** se der erro (`max_retries=3`).
- `acks_late` + `reject_on_worker_lost`: se o worker cair no meio, a mensagem volta para a fila e não se perde.
- `prefetch_multiplier = 1`: cada worker pega uma mensagem por vez.
- A baixa de estoque usa `F()` dentro de `transaction.atomic()`, o que impede vender mais ingressos do que existem.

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
│   ├── views.py             # Lista de eventos e compra
│   ├── tasks.py             # Fila "pagamentos"
│   ├── tasks_ingressos.py   # Fila "ingressos"
│   ├── tasks_notificacoes.py# Fila "notificacoes"
│   ├── admin.py
│   └── templates/eventos/
├── manage.py
└── requirements.txt
```

---

## ✅ Pré-requisitos

- **Python 3.12 ou mais novo**
- **RabbitMQ** rodando em `localhost:5672` (o jeito mais fácil é com **Docker**)
- Git

---

## 🚀 Como rodar o projeto

Você vai usar **5 terminais**: um para o RabbitMQ, um para o Django e um para cada worker do Celery (pagamentos, ingressos e notificações).

### 1. Clonar o repositório

```bash
git clone <url-do-repositorio>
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

1. Acesse o admin em **http://127.0.0.1:8000/admin/** e entre com o superusuário.
2. Em **Eventos**, cadastre um evento com status **Ativo** e `quantidade_disponivel` maior que 0.
3. Acesse **http://127.0.0.1:8000/** para ver os eventos disponíveis.
4. Clique em **Comprar ingresso**, preencha o formulário e envie.
5. Acompanhe os terminais dos workers. Cada um mostra a sua etapa:

   ```
   Processando pagamento da compra 1...
   Pagamento da compra 1 aprovado!
   Emitindo ingressos da compra 1...
   Ingressos da compra 1 emitidos!
   Notificação da compra 1 registrada!
   ```

6. No admin, confira:
   - **Compras**: o status muda até `Concluído` (ou `Pagamento recusado`).
   - **Ingressos**: um registro com código UUID para cada ingresso comprado.
   - **Notificações**: a mensagem registrada para o e-mail do cliente.
   - **Task results** (Celery Results): o histórico de cada tarefa executada.

> O pagamento é **simulado**: a aprovação é sorteada (50% de chance). Se uma compra for recusada, faça outra.

---

## 🌐 Rotas

| URL | Descrição |
|---|---|
| `/` | Lista os eventos ativos com ingressos disponíveis |
| `/comprar/` | Formulário de compra |
| `/admin/` | Painel administrativo |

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
