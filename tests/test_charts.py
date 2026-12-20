"""Testes unitários para o módulo de geração de gráficos com Matplotlib."""

from __future__ import annotations

import pytest

from assistente_financeiro.charts import formatar_moeda_brl, gerar_grafico_despesas
from assistente_financeiro.database import FinanceDatabase

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@pytest.fixture
def db_populado(tmp_path) -> FinanceDatabase:
    db = FinanceDatabase(db_path=tmp_path / "charts_test.db")
    db.salvar_transacao("Alimentação", "Saída", 145.50, "Supermercado", contexto="Pessoal")
    db.salvar_transacao("Transporte", "Saída", 64.00, "Uber", contexto="Pessoal")
    db.salvar_transacao("Material", "Saída", 210.00, "Papéis especiais", contexto="Lalá Paper")
    db.salvar_transacao("Vendas", "Entrada", 500.00, "Pedido", contexto="Lalá Paper")
    return db


def test_gerar_grafico_barras_horizontais_padrao(db_populado: FinanceDatabase, tmp_path):
    saida = tmp_path / "relatorio_despesas.png"
    resultado = gerar_grafico_despesas(db=db_populado, caminho_saida=saida)

    assert resultado == saida
    assert saida.exists()
    conteudo = saida.read_bytes()
    assert len(conteudo) > 1000
    assert conteudo.startswith(PNG_SIGNATURE)


def test_gerar_grafico_pizza_com_filtro_contexto(db_populado: FinanceDatabase, tmp_path):
    saida = tmp_path / "subpasta" / "pizza_lala.png"
    resultado = gerar_grafico_despesas(
        db=db_populado,
        caminho_saida=saida,
        tipo_grafico="pizza",
        contexto="Lalá Paper",
    )

    assert resultado == saida
    assert saida.exists()
    assert saida.read_bytes().startswith(PNG_SIGNATURE)


def test_gerar_grafico_sem_despesas_retorna_none(tmp_path):
    db_vazio = FinanceDatabase(db_path=tmp_path / "vazio.db")
    db_vazio.salvar_transacao("Vendas", "Entrada", 100.0, "Apenas entrada")

    saida = tmp_path / "nao_deve_existir.png"
    resultado = gerar_grafico_despesas(db=db_vazio, caminho_saida=saida)

    assert resultado is None
    assert not saida.exists()


def test_gerar_grafico_tipo_invalido(db_populado: FinanceDatabase, tmp_path):
    with pytest.raises(ValueError, match="Tipo de gráfico inválido"):
        gerar_grafico_despesas(
            db=db_populado,
            caminho_saida=tmp_path / "invalido.png",
            tipo_grafico="linha",
        )


def test_formatar_moeda_brl():
    assert formatar_moeda_brl(0) == "R$ 0,00"
    assert formatar_moeda_brl(45.9) == "R$ 45,90"
    assert formatar_moeda_brl(1234.56) == "R$ 1.234,56"
