"""Testes unitários para os handlers do bot do Telegram (sem chamadas reais às APIs)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from assistente_financeiro.database import FinanceDatabase
from assistente_financeiro.telegram_bot import (
    FinanceBotHandlers,
    criar_aplicacao_telegram,
    interpretar_argumentos_resumo,
)


def _criar_update_mock(texto: str = "") -> SimpleNamespace:
    mensagem = SimpleNamespace(
        text=texto,
        reply_text=AsyncMock(),
        reply_photo=AsyncMock(),
    )
    return SimpleNamespace(message=mensagem)


def _criar_context_mock(args: list[str] | None = None) -> SimpleNamespace:
    return SimpleNamespace(args=args or [])


def _criar_gemini_mock(texto_resposta: str) -> MagicMock:
    cliente = MagicMock()
    cliente.models.generate_content.return_value = SimpleNamespace(text=texto_resposta)
    return cliente


@pytest.mark.parametrize(
    "args,esperado",
    [
        ([], (None, "barras")),
        (["Pessoal"], ("Pessoal", "barras")),
        (["Lalá", "Paper"], ("Lalá Paper", "barras")),
        (["lala"], ("Lalá Paper", "barras")),
        (["pizza"], (None, "pizza")),
        (["Lalá", "Paper", "pizza"], ("Lalá Paper", "pizza")),
    ],
)
def test_interpretar_argumentos_resumo(args, esperado):
    assert interpretar_argumentos_resumo(args) == esperado


def test_comando_start(tmp_path):
    db = FinanceDatabase(db_path=tmp_path / "bot.db")
    handlers = FinanceBotHandlers(db=db, gemini_client=MagicMock())
    update = _criar_update_mock("/start")

    asyncio.run(handlers.start(update, _criar_context_mock()))

    update.message.reply_text.assert_awaited_once()
    texto_enviado = update.message.reply_text.call_args.args[0]
    assert "/resumo" in texto_enviado
    assert "/grafico" in texto_enviado


def test_processar_mensagem_extrai_json_e_salva_no_banco(tmp_path):
    db = FinanceDatabase(db_path=tmp_path / "bot.db")
    gemini = _criar_gemini_mock(
        'Aqui está o JSON: {"tipo": "Saída", "valor": 89.90, '
        '"categoria": "Material", "contexto": "Lalá Paper", '
        '"descricao": "Papel adesivo glossy"}'
    )
    handlers = FinanceBotHandlers(db=db, gemini_client=gemini)
    update = _criar_update_mock("Comprei 89,90 de papel adesivo glossy para a Lalá Paper")

    asyncio.run(handlers.processar_mensagem(update, _criar_context_mock()))

    registros = db.listar_transacoes()
    assert len(registros) == 1
    assert registros[0]["categoria"] == "Material"
    assert registros[0]["contexto"] == "Lalá Paper"
    assert registros[0]["valor"] == 89.9

    update.message.reply_text.assert_awaited_once()
    confirmacao = update.message.reply_text.call_args.args[0]
    assert "Transação registrada" in confirmacao
    assert "R$ 89,90" in confirmacao


def test_processar_mensagem_invalida_responde_com_erro_amigavel(tmp_path):
    db = FinanceDatabase(db_path=tmp_path / "bot.db")
    gemini = _criar_gemini_mock("Resposta totalmente sem JSON")
    handlers = FinanceBotHandlers(db=db, gemini_client=gemini)
    update = _criar_update_mock("Olá tudo bem?")

    asyncio.run(handlers.processar_mensagem(update, _criar_context_mock()))

    assert db.listar_transacoes() == []
    update.message.reply_text.assert_awaited_once()
    resposta = update.message.reply_text.call_args.args[0]
    assert "Não consegui registrar" in resposta


def test_comando_resumo_envia_grafico_e_filtra_por_contexto(tmp_path):
    db = FinanceDatabase(db_path=tmp_path / "bot.db")
    db.salvar_transacao("Alimentação", "Saída", 60.0, "Mercado", contexto="Pessoal")
    db.salvar_transacao("Material", "Saída", 150.0, "Cartolina", contexto="Lalá Paper")
    db.salvar_transacao("Vendas", "Entrada", 400.0, "Encomenda", contexto="Lalá Paper")

    chart_file = tmp_path / "relatorio_despesas.png"
    handlers = FinanceBotHandlers(db=db, gemini_client=MagicMock(), chart_path=chart_file)

    # Resumo geral
    update_geral = _criar_update_mock("/resumo")
    asyncio.run(handlers.enviar_resumo(update_geral, _criar_context_mock()))
    update_geral.message.reply_photo.assert_awaited_once()
    legenda_geral = update_geral.message.reply_photo.call_args.kwargs["caption"]
    assert "(Geral)" in legenda_geral
    assert "R$ 210,00" in legenda_geral
    assert chart_file.exists()

    # Resumo filtrado por contexto ("Lalá Paper") + pizza
    update_lala = _criar_update_mock("/resumo Lalá Paper pizza")
    asyncio.run(
        handlers.enviar_resumo(update_lala, _criar_context_mock(["Lalá", "Paper", "pizza"]))
    )
    update_lala.message.reply_photo.assert_awaited_once()
    legenda_lala = update_lala.message.reply_photo.call_args.kwargs["caption"]
    assert "(Lalá Paper)" in legenda_lala
    assert "R$ 150,00" in legenda_lala


def test_comando_resumo_sem_transacoes_e_sem_despesas(tmp_path):
    db = FinanceDatabase(db_path=tmp_path / "bot.db")
    handlers = FinanceBotHandlers(
        db=db,
        gemini_client=MagicMock(),
        chart_path=tmp_path / "relatorio.png",
    )

    # Sem nenhuma transação
    update_vazio = _criar_update_mock("/resumo")
    asyncio.run(handlers.enviar_resumo(update_vazio, _criar_context_mock()))
    update_vazio.message.reply_text.assert_awaited_once()
    update_vazio.message.reply_photo.assert_not_awaited()

    # Com apenas uma Entrada (sem Saída para gráfico)
    db.salvar_transacao("Vendas", "Entrada", 200.0, "Caderno", contexto="Lalá Paper")
    update_sem_saida = _criar_update_mock("/grafico")
    asyncio.run(handlers.enviar_resumo(update_sem_saida, _criar_context_mock()))
    update_sem_saida.message.reply_text.assert_awaited_once()
    update_sem_saida.message.reply_photo.assert_not_awaited()
    assert "Ainda não há despesas" in update_sem_saida.message.reply_text.call_args.args[0]


def test_criar_aplicacao_sem_token_lanca_erro(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN"):
        criar_aplicacao_telegram()
