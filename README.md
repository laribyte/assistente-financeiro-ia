# 💰 Assistente Financeiro IA — Lalá Paper & Pessoal

Assistente financeiro desenvolvido em Python que combina a API do **Google Gemini**, banco de dados **SQLite** com queries parametrizadas, gráficos de despesas em **Matplotlib** e integração com **bot do Telegram** (`python-telegram-bot`) para organizar finanças pessoais e o fluxo de caixa da **Lalá Paper**.

## 🚀 Funcionalidades

- **Extração Confiável com Gemini (JSON Estruturado):** interpreta mensagens em linguagem natural (ex.: *"Gastei 45,90 no mercado"* ou *"Comprei 120 de papel fotográfico para a Lalá Paper"*), força retorno em JSON, trata respostas com texto extra/Markdown, normaliza valores monetários e aplica *retry* em falhas transitórias da API.
- **Banco de Dados SQL Seguro (SQLite):** armazena e consulta transações em SQLite (`financas.db`) usando exclusivamente **queries parametrizadas** para prevenção contra SQL injection.
- **Gestão Híbrida (Lalá Paper & Pessoal):** separa movimentações pessoais e da empresa, mantendo o cálculo automático de lucro nas vendas pelo menu CLI e permitindo filtrar relatórios por contexto.
- **Gráficos de Despesas com Matplotlib:** gera gráficos de despesas por categoria em imagem PNG (`relatorio_despesas.png`) — **barras horizontais** por padrão (otimizado para leitura no celular) com suporte opcional a gráfico de **pizza**.
- **Bot do Telegram:** registra gastos/ganhos por texto livre e envia resumos financeiros com gráfico diretamente na conversa.

## 🗂️ Estrutura do Projeto

```text
assistente-financeiro-ia/
├── assistente_financeiro/
│   ├── __init__.py
│   ├── database.py        # Persistência SQLite com queries parametrizadas (CRUD e agregações)
│   ├── gemini_service.py  # Extração estruturada em JSON, validação, retry e insights
│   ├── charts.py          # Geração de gráficos de despesas com Matplotlib (barras e pizza)
│   └── telegram_bot.py    # Handlers do bot do Telegram (/start, /resumo, /grafico, texto livre)
├── tests/                 # Testes unitários (sem dependência de chamadas reais às APIs)
├── main.py                # Interface interativa de linha de comando (CLI)
├── bot.py                 # Ponto de entrada para executar o bot do Telegram
├── requirements.txt       # Dependências do projeto
├── pyproject.toml         # Metadados do projeto e configuração do pytest
└── .env.example           # Modelo de variáveis de ambiente
```

## 🛠️ Tecnologias Utilizadas

- **Python 3.12+**
- **Google GenAI SDK (`google-genai`)** — modelo padrão `models/gemini-2.5-flash`
- **SQLite (`sqlite3`)** — banco relacional local com queries parametrizadas
- **Matplotlib** — geração de gráficos de despesas em modo *headless* (`Agg`)
- **python-telegram-bot** — interface conversacional no Telegram
- **pytest** — testes unitários automatizados

## ⚙️ Configuração do Ambiente

### 1. Clone o repositório

```bash
git clone https://github.com/laribyte/assistente-financeiro-ia.git
cd assistente-financeiro-ia
```

### 2. Instale as dependências

**Opção A — com `pip` e `requirements.txt`:**

```bash
python -m venv .venv
source .venv/bin/activate  # No Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**Opção B — com `uv`:**

```bash
uv sync --extra dev
```

### 3. Configure as variáveis de ambiente

Copie o arquivo `.env.example` para `.env` e preencha suas credenciais:

```bash
cp .env.example .env
```

Conteúdo esperado no `.env`:

```env
GEMINI_API_KEY=sua_chave_gemini_aqui
TELEGRAM_BOT_TOKEN=seu_token_telegram_aqui
ALLOWED_TELEGRAM_IDS=123456789,987654321
GEMINI_MODEL=models/gemini-2.5-flash
DATABASE_PATH=financas.db
FORCE_IPV4=false
```

- **`GEMINI_API_KEY`:** gere no [Google AI Studio](https://aistudio.google.com/apikey).
- **`TELEGRAM_BOT_TOKEN`:** crie um bot conversando com o `@BotFather` no Telegram (`/newbot`).
- **`ALLOWED_TELEGRAM_IDS` (opcional, recomendado):** lista de `user_id` inteiros do Telegram separados por vírgula autorizados a interagir com o bot (ex.: `123456789` ou `123456789,987654321`). Quando preenchida, qualquer outro usuário recebe `"Acesso não autorizado."` em todos os comandos e mensagens. Você pode descobrir seu `user_id` enviando `/start` para o `@userinfobot`.

## ▶️ Como Executar

### Interface de Terminal (CLI)

```bash
python main.py
```

*(ou `uv run python main.py`)*

Pelo menu interativo você pode registrar vendas da Lalá Paper com cálculo automático de lucro, lançar gastos manuais ou em texto livre com o Gemini, gerar o gráfico `relatorio_despesas.png` e pedir conselhos financeiros à IA.

### Bot do Telegram

```bash
python bot.py
```

*(ou `uv run python bot.py`)*

Comandos disponíveis no chat do bot:
- `/start` — mensagem de boas-vindas e instruções rápidas.
- **Mensagem de texto comum** — envia ao Gemini, extrai o JSON, salva no SQLite e confirma o lançamento (ex.: *"Gastei 38,50 no Uber"* ou *"Comprei 90 de papel adesivo para a Lalá Paper"*).
- `/resumo` ou `/grafico` — exibe totais (entradas, saídas, saldo) e envia o gráfico de despesas por categoria (barras horizontais).
- **Filtros opcionais:**
  - `/resumo Lalá Paper` ou `/resumo Pessoal` — filtra o resumo e o gráfico por contexto.
  - `/grafico pizza` ou `/resumo Lalá Paper pizza` — gera o gráfico no formato pizza.

## 🧪 Testes Automatizados

Os testes cobrem o parse/validação do JSON do Gemini, o CRUD no SQLite (incluindo proteção contra SQL injection), a geração dos arquivos PNG de gráfico e os handlers do bot do Telegram — tudo sem chamadas reais às APIs externas.

```bash
pytest -v
```

*(ou `uv run pytest -v`)*

## 🛡️ Segurança e Privacidade

- Nunca versionar chaves ou tokens reais: o arquivo `.env`, bancos locais (`*.db`, `*.sqlite3`), CSVs e gráficos gerados (`relatorio_despesas.png`) estão listados no `.gitignore`.
- Todas as operações no banco de dados utilizam consultas parametrizadas (`?`) no SQLite.
- Controle de acesso no Telegram via `ALLOWED_TELEGRAM_IDS`: restringe todos os comandos (`/start`, `/resumo`, `/grafico`) e mensagens de texto apenas aos `user_id` autorizados.

---

Desenvolvido por Larissa Lacerda — Estudante de Ciência da Computação 🎓