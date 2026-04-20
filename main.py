import os
import socket
import csv
import time
from datetime import datetime
from google import genai
from dotenv import load_dotenv

# --- CAMADA DE REDE ULTRA-ROBUSTA ---
# Força o sistema a ignorar IPv6 em todas as conexões do programa
def force_ipv4():
    old_getaddrinfo = socket.getaddrinfo
    def new_getaddrinfo(*args, **kwargs):
        responses = old_getaddrinfo(*args, **kwargs)
        return [res for res in responses if res[0] == socket.AF_INET]
    socket.getaddrinfo = new_getaddrinfo

force_ipv4()

# Força o Python a ignorar problemas de DNS locais usando a biblioteca nativa
os.environ['GRPC_DNS_RESOLVER'] = 'native'
# Desativa o uso de proxy que o Windows possa estar tentando forçar
os.environ['no_proxy'] = '*'

# --- 2. CONFIGURAÇÕES DE DADOS ---
ARQUIVO_DADOS = "financas_larissa.csv"

def salvar_registro(categoria, tipo, valor, descricao):
    """Salva um registro no arquivo CSV no SSD."""
    arquivo_existe = os.path.isfile(ARQUIVO_DADOS)
    with open(ARQUIVO_DADOS, mode='a', newline='', encoding='utf-8') as f:
        campos = ["data", "categoria", "tipo", "valor", "descricao"]
        escritor = csv.DictWriter(f, fieldnames=campos)
        
        if not arquivo_existe:
            escritor.writeheader()
        
        registro = {
            "data": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "categoria": categoria, # 'Pessoal' ou 'Lalá Paper'
            "tipo": tipo,           # 'Entrada' ou 'Saída'
            "valor": round(float(valor), 2),
            "descricao": descricao
        }
        escritor.writerow(registro)
    return registro

def carregar_resumo():
    """Lê os dados do arquivo para enviar à IA."""
    if not os.path.isfile(ARQUIVO_DADOS):
        return "Nenhum dado registrado ainda."
    with open(ARQUIVO_DADOS, mode='r', encoding='utf-8') as f:
        return list(csv.DictReader(f))

def excluir_ultimo_registro():
    """Lê o arquivo, remove a última linha e sobrescreve (Função Delete)."""
    if not os.path.isfile(ARQUIVO_DADOS):
        print("\n⚠️ Não há dados para excluir.")
        return

    with open(ARQUIVO_DADOS, mode='r', encoding='utf-8') as f:
        linhas = list(csv.DictReader(f))
    
    if len(linhas) > 0:
        ultimo = linhas.pop()
        with open(ARQUIVO_DADOS, mode='w', newline='', encoding='utf-8') as f:
            campos = ["data", "categoria", "tipo", "valor", "descricao"]
            escritor = csv.DictWriter(f, fieldnames=campos)
            escritor.writeheader()
            escritor.writerows(linhas)
        print(f"\n✅ REMOVIDO: {ultimo['categoria']} - {ultimo['descricao']} (R$ {ultimo['valor']})")
    else:
        print("\n⚠️ O arquivo já está vazio.")

def limpar_tudo():
    """Deleta o arquivo físico do SSD."""
    if os.path.isfile(ARQUIVO_DADOS):
        os.remove(ARQUIVO_DADOS)
        print("\n✅ Sistema resetado! Todos os dados foram apagados.")


def consultar_ia(client, dados):
    """Envia os dados para o Gemini com lógica de re-tentativa (Retry)."""
    print("\n🤖 O Gemini está a analisar as tuas finanças (pode demorar um pouco se o servidor estiver cheio)...")
    
    tentativas = 3
    for i in range(tentativas):
        try:
            historico = dados[-15:]
            prompt = (
                f"Eu sou a Larissa, estudante de TI e dona da Lalá Paper. "
                f"Analise meus últimos registros: {historico}. "
                "Separe o que é faturamento da empresa e o que é meu lucro pessoal. "
                "Dê um conselho prático para eu melhorar meus lucros ou economizar."
            )
            response = client.models.generate_content(model="models/gemini-2.5-flash", contents=prompt)
            print(f"\n--- 💡 INSIGHT DO ASSISTENTE ---\n{response.text}\n")
            return # Sai da função se tiver sucesso
            
        except Exception as e:
            if "503" in str(e) and i < tentativas - 1:
                print(f"⚠️ Servidor ocupado (Tentativa {i+1}/{tentativas}). A aguardar 5 segundos...")
                time.sleep(5) # Espera 5 segundos antes de tentar de novo
            else:
                print(f"❌ Não foi possível obter análise agora: {e}")
                break

# --- 3. INTERFACE DO USUÁRIO (MENU) ---

def menu():
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    client = genai.Client(api_key=api_key, http_options={'api_version': 'v1beta'})
    
    while True:
        print(f"\n{'='*40}")
        print(f"     FINANÇAS: LARISSA & LALÁ PAPER")
        print(f"{'='*40}")
        print("1. [LALÁ PAPER] Registrar Venda (Entrada)")
        print("2. [LALÁ PAPER] Registrar Gasto (Saída)")
        print("3. [PESSOAL] Registrar Gasto ou Ganho Extra")
        print("4. 🤖 VER RESUMO E CONSELHOS DA IA")
        print("5. ❌ APAGAR ÚLTIMO REGISTRO (Correção)")
        print("6. 🧹 LIMPAR TUDO (Resetar Sistema)")
        print("7. Sair")
        
        opcao = input("\nEscolha uma opção: ")
        
        if opcao == '1':
            valor = input("Valor da venda (R$): ")
            custo = input("Custo de material deste item (R$): ")
            desc = input("O que foi vendido?: ")
            
            lucro = float(valor) - float(custo)
            # Registra o faturamento, o custo e o lucro pessoal
            salvar_registro("Lalá Paper", "Entrada", valor, f"Venda: {desc}")
            salvar_registro("Lalá Paper", "Saída", custo, f"Material: {desc}")
            salvar_registro("Pessoal", "Entrada", lucro, f"Lucro Lalá Paper: {desc}")
            print(f"\n✅ Venda registrada! Lucro de R${lucro:.2f} enviado ao Pessoal.")

        elif opcao == '2':
            valor = input("Valor do gasto (R$): ")
            desc = input("Descrição do material/gasto: ")
            salvar_registro("Lalá Paper", "Saída", valor, desc)
            print("\n✅ Gasto da empresa registrado.")

        elif opcao == '3':
            tipo = input("Tipo (E para Ganho / S para Gasto): ").upper()
            tipo_txt = "Entrada" if tipo == 'E' else "Saída"
            valor = input("Valor (R$): ")
            desc = input("Descrição: ")
            salvar_registro("Pessoal", tipo_txt, valor, desc)
            print(f"\n✅ Movimentação pessoal registrada.")

        elif opcao == '4':
            dados = carregar_resumo()
            if isinstance(dados, list):
                consultar_ia(client, dados)
            else:
                print(f"\n{dados}")
                
        elif opcao == '5':
            confirma = input("Apagar último registro? (S/N): ").upper()
            if confirma == 'S': excluir_ultimo_registro()

        elif opcao == '6':
            confirma = input("⚠️ Isso apagará TODOS os dados. Digite 'APAGAR' para confirmar: ")
            if confirma == 'APAGAR': limpar_tudo()
                
        elif opcao == '7':
            print("\nAté logo! Sucesso com a Lalá Paper! 🚀")
            break

if __name__ == "__main__":
    menu()