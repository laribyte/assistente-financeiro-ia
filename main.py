"""Interface CLI do Assistente Financeiro IA (Lalá Paper & Pessoal)."""

from __future__ import annotations

from dotenv import load_dotenv

from assistente_financeiro.charts import (
    DEFAULT_CHART_PATH,
    formatar_moeda_brl,
    gerar_grafico_despesas,
)
from assistente_financeiro.database import FinanceDatabase, normalizar_contexto
from assistente_financeiro.gemini_service import (
    GeminiExtractionError,
    aplicar_configuracao_rede_opcional,
    criar_cliente_gemini,
    extrair_transacao,
    gerar_conselho_financeiro,
)


def _ler_valor_monetario(mensagem: str) -> float:
    """Lê um valor numérico do terminal aceitando vírgula ou ponto decimal."""
    while True:
        bruto = input(mensagem).strip().replace("R$", "").replace(" ", "")
        if "," in bruto and "." in bruto:
            bruto = bruto.replace(".", "").replace(",", ".")
        else:
            bruto = bruto.replace(",", ".")
        try:
            valor = round(float(bruto), 2)
            if valor < 0:
                print("⚠️ O valor não pode ser negativo.")
                continue
            return valor
        except ValueError:
            print("⚠️ Digite um valor numérico válido (ex.: 45,90).")


def menu() -> None:
    """Executa o menu interativo no terminal usando SQLite, Gemini e Matplotlib."""
    load_dotenv()
    aplicar_configuracao_rede_opcional()

    db = FinanceDatabase()
    client = None

    def obter_cliente_gemini():
        nonlocal client
        if client is None:
            client = criar_cliente_gemini()
        return client

    while True:
        print(f"\n{'=' * 48}")
        print("      FINANÇAS: LARISSA & LALÁ PAPER (SQLite)")
        print(f"{'=' * 48}")
        print("1. [LALÁ PAPER] Registrar Venda (Entrada + Custo + Lucro)")
        print("2. [LALÁ PAPER] Registrar Gasto (Saída)")
        print("3. [PESSOAL] Registrar Gasto ou Ganho Extra")
        print("4. ✨ Registrar transação por texto livre (IA Gemini)")
        print("5. 📊 Gerar gráfico de despesas por categoria (PNG)")
        print("6. 🤖 Ver resumo financeiro e conselhos da IA")
        print("7. ❌ Apagar último registro (Correção)")
        print("8. 🧹 Limpar tudo (Resetar banco)")
        print("9. Sair")

        opcao = input("\nEscolha uma opção: ").strip()

        if opcao == "1":
            valor = _ler_valor_monetario("Valor da venda (R$): ")
            custo = _ler_valor_monetario("Custo de material deste item (R$): ")
            desc = input("O que foi vendido?: ").strip() or "Venda Lalá Paper"

            lucro = round(valor - custo, 2)
            db.salvar_transacao(
                categoria="Vendas",
                tipo="Entrada",
                valor=valor,
                descricao=f"Venda: {desc}",
                contexto="Lalá Paper",
            )
            if custo > 0:
                db.salvar_transacao(
                    categoria="Material",
                    tipo="Saída",
                    valor=custo,
                    descricao=f"Material: {desc}",
                    contexto="Lalá Paper",
                )
            if lucro >= 0:
                db.salvar_transacao(
                    categoria="Lucro Lalá Paper",
                    tipo="Entrada",
                    valor=lucro,
                    descricao=f"Lucro Lalá Paper: {desc}",
                    contexto="Pessoal",
                )
                print(
                    f"\n✅ Venda registrada! Lucro de {formatar_moeda_brl(lucro)} enviado ao Pessoal."
                )
            else:
                print(
                    f"\n✅ Venda registrada! Atenção: prejuízo de {formatar_moeda_brl(abs(lucro))} neste item."
                )

        elif opcao == "2":
            valor = _ler_valor_monetario("Valor do gasto (R$): ")
            categoria = input("Categoria (Enter para 'Material'): ").strip() or "Material"
            desc = input("Descrição do material/gasto: ").strip() or "Gasto Lalá Paper"
            db.salvar_transacao(
                categoria=categoria,
                tipo="Saída",
                valor=valor,
                descricao=desc,
                contexto="Lalá Paper",
            )
            print("\n✅ Gasto da empresa registrado.")

        elif opcao == "3":
            tipo = input("Tipo (E para Ganho / S para Gasto): ").strip().upper()
            tipo_txt = "Entrada" if tipo == "E" else "Saída"
            valor = _ler_valor_monetario("Valor (R$): ")
            categoria = (
                input("Categoria (ex.: Alimentação, Transporte, Outros): ").strip() or "Outros"
            )
            desc = input("Descrição: ").strip() or "Movimentação pessoal"
            db.salvar_transacao(
                categoria=categoria,
                tipo=tipo_txt,
                valor=valor,
                descricao=desc,
                contexto="Pessoal",
            )
            print("\n✅ Movimentação pessoal registrada.")

        elif opcao == "4":
            texto = input(
                "Descreva a transação (ex.: 'Gastei 45,90 no mercado'): "
            ).strip()
            if not texto:
                print("\n⚠️ Nenhuma mensagem informada.")
                continue
            try:
                extraido = extrair_transacao(texto, client=obter_cliente_gemini())
                salvo = db.salvar_transacao(
                    categoria=extraido["categoria"],
                    tipo=extraido["tipo"],
                    valor=extraido["valor"],
                    descricao=extraido["descricao"],
                    contexto=extraido.get("contexto", "Pessoal"),
                    data=extraido.get("data"),
                )
                print(
                    f"\n✅ Registrado (#{salvo['id']}): [{salvo['contexto']}] "
                    f"{salvo['tipo']} | {salvo['categoria']} | "
                    f"{formatar_moeda_brl(salvo['valor'])} — {salvo['descricao']}"
                )
            except (GeminiExtractionError, ValueError) as exc:
                print(f"\n❌ Não foi possível registrar: {exc}")

        elif opcao == "5":
            ctx_raw = input(
                "Filtrar contexto (Enter para Geral, 'Pessoal' ou 'Lalá Paper'): "
            ).strip()
            ctx = normalizar_contexto(ctx_raw) if ctx_raw else None
            tipo_raw = input("Tipo de gráfico (Enter para barras, ou 'pizza'): ").strip().lower()
            tipo_grafico = "pizza" if tipo_raw == "pizza" else "barras"
            caminho = gerar_grafico_despesas(
                db=db,
                caminho_saida=DEFAULT_CHART_PATH,
                tipo_grafico=tipo_grafico,
                contexto=ctx,
            )
            if caminho is None:
                print("\n⚠️ Não há despesas registradas para gerar o gráfico.")
            else:
                print(f"\n✅ Gráfico salvo em: {caminho}")

        elif opcao == "6":
            resumo = db.resumo_geral()
            print(
                f"\n📊 RESUMO GERAL ({resumo['quantidade']} lançamentos)\n"
                f"   Entradas: {formatar_moeda_brl(resumo['total_entradas'])}\n"
                f"   Saídas:   {formatar_moeda_brl(resumo['total_saidas'])}\n"
                f"   Saldo:    {formatar_moeda_brl(resumo['saldo'])}"
            )
            dados = db.listar_transacoes(limite=15)
            if not dados:
                print("\nNenhum dado registrado ainda.")
                continue
            print("\n🤖 Consultando o Gemini para gerar insights...")
            try:
                insight = gerar_conselho_financeiro(dados, client=obter_cliente_gemini())
                print(f"\n--- 💡 INSIGHT DO ASSISTENTE ---\n{insight}\n")
            except GeminiExtractionError as exc:
                print(f"\n❌ {exc}")

        elif opcao == "7":
            confirma = input("Apagar último registro? (S/N): ").strip().upper()
            if confirma == "S":
                removido = db.excluir_ultima_transacao()
                if removido:
                    print(
                        f"\n✅ REMOVIDO (#{removido['id']}): {removido['contexto']} | "
                        f"{removido['categoria']} - {removido['descricao']} "
                        f"({formatar_moeda_brl(removido['valor'])})"
                    )
                else:
                    print("\n⚠️ Não há dados para excluir.")

        elif opcao == "8":
            confirma = input(
                "⚠️ Isso apagará TODOS os dados. Digite 'APAGAR' para confirmar: "
            ).strip()
            if confirma == "APAGAR":
                apagados = db.limpar_transacoes()
                print(f"\n✅ Sistema resetado! {apagados} registro(s) apagado(s).")

        elif opcao == "9":
            print("\nAté logo! Sucesso com a Lalá Paper! 🚀")
            break
        else:
            print("\n⚠️ Opção inválida. Escolha de 1 a 9.")


if __name__ == "__main__":
    menu()