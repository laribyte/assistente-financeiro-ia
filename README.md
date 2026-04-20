# 💰 Assistente Financeiro IA - Lalá Paper & Pessoal

Este é um assistente financeiro inteligente desenvolvido em Python que utiliza a API do **Google Gemini 2.5 Flash** para organizar finanças pessoais e gerir o fluxo de caixa da minha empresa de papelaria personalizada, a **Lalá Paper**.

## 🚀 Funcionalidades

- **Gestão Híbrida:** Separação clara entre finanças empresariais (Lalá Paper) e pessoais no mesmo ecossistema.
- **Cálculo Automático de Lucro:** Ao registrar uma venda na Lalá Paper, o sistema solicita o custo do material, calcula o lucro real e o transfere automaticamente para o saldo pessoal.
- **Persistência de Dados:** Armazenamento local em formato `.csv`, permitindo portabilidade e abertura em softwares como Excel e Google Sheets.
- **Análise Inteligente (IA):** Integração com modelos de linguagem para fornecer insights, identificar padrões de gastos e sugerir melhorias financeiras.
- **Resiliência de Rede:** Implementação de lógica de *Retry* (re-tentativa) e patch de conectividade IPv4 para garantir estabilidade em redes com DNS instável.

## 🛠️ Tecnologias Utilizadas

- **Linguagem:** Python 3.12+
- **IA:** Google GenAI SDK (Modelo Gemini 2.5 Flash)
- **Gerenciador de Projetos:** `uv` (Astral)
- **Bibliotecas:** - `python-dotenv`: Gestão de variáveis de ambiente e segurança.
  - `csv`: Manipulação de base de dados local.
  - `socket`: Tratamento de protocolos de rede e resolução de DNS.

## 🔧 Como Rodar o Projeto

1 - **Clone o repositório:**
   ```bash
   git clone [https://github.com/seu-usuario/assistente-financeiro.git](https://github.com/seu-usuario/assistente-financeiro.git)
   cd assistente-financeiro

2 - Configure as variáveis de ambiente:

Crie um arquivo .env na raiz do projeto e adicione sua chave da API do Google AI Studio:

GEMINI_API_KEY=sua_chave_aqui

3 - Instale as dependências e execute:

uv run main.py


🛡️ Segurança e Privacidade
Para proteger dados sensíveis, o arquivo de banco de dados (financas_larissa.csv) e o arquivo de credenciais (.env) estão configurados no .gitignore. Isso garante que informações financeiras reais e chaves de API nunca sejam expostas em repositórios públicos.

Desenvolvido por Larissa Lacerda Estudante de Ciência da Computação - 3º Período 🎓