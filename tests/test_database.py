"""Testes unitários para o banco SQLite com queries parametrizadas (CRUD e SQL injection)."""

from __future__ import annotations

import pytest

from assistente_financeiro.database import FinanceDatabase


@pytest.fixture
def db(tmp_path) -> FinanceDatabase:
    return FinanceDatabase(db_path=tmp_path / "test_financas.db")


def test_crud_completo(db: FinanceDatabase):
    # Create
    t1 = db.salvar_transacao(
        categoria="Alimentação",
        tipo="Saída",
        valor=42.5,
        descricao="Almoço",
        contexto="Pessoal",
        data="2026-05-01 12:30:00",
    )
    t2 = db.salvar_transacao(
        categoria="Vendas",
        tipo="Entrada",
        valor=150.0,
        descricao="Venda de caderno",
        contexto="Lalá Paper",
        data="2026-05-01 15:00:00",
    )

    assert t1["id"] == 1
    assert t2["id"] == 2

    # Read (busca por ID e listagem com filtros)
    buscado = db.buscar_transacao_por_id(t1["id"])
    assert buscado is not None
    assert buscado["descricao"] == "Almoço"

    todas = db.listar_transacoes()
    assert len(todas) == 2
    assert todas[0]["id"] == t2["id"]  # Mais recente primeiro

    somente_empresa = db.listar_transacoes(contexto="lala paper")
    assert len(somente_empresa) == 1
    assert somente_empresa[0]["categoria"] == "Vendas"

    # Update
    atualizado = db.atualizar_transacao(
        t1["id"],
        valor=49.9,
        descricao="Almoço executivo",
    )
    assert atualizado is not None
    assert atualizado["valor"] == 49.9
    assert atualizado["descricao"] == "Almoço executivo"

    # Delete por ID
    assert db.excluir_transacao(t1["id"]) is True
    assert db.buscar_transacao_por_id(t1["id"]) is None
    assert db.excluir_transacao(9999) is False

    # Excluir última e limpar
    removido = db.excluir_ultima_transacao()
    assert removido is not None
    assert removido["id"] == t2["id"]
    assert db.excluir_ultima_transacao() is None


def test_resumo_despesas_por_categoria_e_resumo_geral(db: FinanceDatabase):
    db.salvar_transacao("Alimentação", "Saída", 50.0, "Mercado", contexto="Pessoal")
    db.salvar_transacao("Alimentação", "Saída", 30.0, "Padaria", contexto="Pessoal")
    db.salvar_transacao("Transporte", "Saída", 25.0, "Uber", contexto="Pessoal")
    db.salvar_transacao("Material", "Saída", 120.0, "Papel adesivo", contexto="Lalá Paper")
    db.salvar_transacao("Vendas", "Entrada", 300.0, "Encomenda", contexto="Lalá Paper")

    # Resumo geral (sem filtro)
    resumo_total = db.resumo_geral()
    assert resumo_total == {
        "total_entradas": 300.0,
        "total_saidas": 225.0,
        "saldo": 75.0,
        "quantidade": 5,
    }

    # Resumo filtrado por contexto
    resumo_empresa = db.resumo_geral(contexto="Lalá Paper")
    assert resumo_empresa == {
        "total_entradas": 300.0,
        "total_saidas": 120.0,
        "saldo": 180.0,
        "quantidade": 2,
    }

    # Agregação de despesas por categoria (apenas Saídas, ordenado decrescente)
    despesas_gerais = db.resumo_despesas_por_categoria()
    assert despesas_gerais == [
        ("Material", 120.0),
        ("Alimentação", 80.0),
        ("Transporte", 25.0),
    ]

    despesas_pessoal = db.resumo_despesas_por_categoria(contexto="Pessoal")
    assert despesas_pessoal == [
        ("Alimentação", 80.0),
        ("Transporte", 25.0),
    ]


def test_prevencao_contra_sql_injection(db: FinanceDatabase):
    db.salvar_transacao("Alimentação", "Saída", 20.0, "Lanche legítimo", contexto="Pessoal")

    payload_drop = "Outros'); DROP TABLE transacoes; --"
    payload_or = "' OR '1'='1"

    salvo = db.salvar_transacao(
        categoria=payload_drop,
        tipo="Saída",
        valor=99.9,
        descricao=payload_or,
        contexto="Pessoal",
    )

    # A tabela continua intacta e o texto malicioso foi salvo literalmente como dado
    todas = db.listar_transacoes()
    assert len(todas) == 2
    assert salvo["categoria"] == payload_drop
    assert salvo["descricao"] == payload_or

    # Uma consulta com payload de injeção no filtro não deve vazar registros
    vazamento = db.listar_transacoes(categoria=payload_or)
    assert vazamento == []

    # Limpar tudo ainda funciona normalmente
    assert db.limpar_transacoes() == 2
    assert db.listar_transacoes() == []


def test_validacoes_de_entrada(db: FinanceDatabase):
    with pytest.raises(ValueError):
        db.salvar_transacao("", "Saída", 10.0, "Sem categoria")
    with pytest.raises(ValueError):
        db.salvar_transacao("Outros", "Invalido", 10.0, "Tipo inválido")
    with pytest.raises(ValueError):
        db.salvar_transacao("Outros", "Saída", -5.0, "Valor negativo")
    with pytest.raises(ValueError):
        db.salvar_transacao("Outros", "Saída", 10.0, "")
