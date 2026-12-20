"""Testes unitários para os handlers do bot do Telegram (sem chamadas reais às APIs)."""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from assistente_financeiro.database import FinanceDatabase
from assistente_financeiro.telegram_bot import (
    MENSAGEM_ACESSO_NAO_AUTORIZADO,
    FinanceBotHandlers,
    carregar_ids_autorizados,
    configurar_logging_bot,
    criar_aplicacao_telegram,
    interpretar_argumentos_resumo,
)


@pytest.fixture(autouse=True)
def _limpar_allowed_ids(monkeypatch):
    monkeypatch.delenv("ALLOWED_TELEGRAM_IDS", raising=False)


def _criar_update_mock(
    texto: str = "",
    user_id: int | None = 123456,
) -> SimpleNamespace:
    mensagem = SimpleNamespace(
        text=texto,
        reply_text=AsyncMock(),
        reply_photo=AsyncMock(),
    )
    effective_user = SimpleNamespace(id=user_id) if user_id is not None else None
    return SimpleNamespace(message=mensagem, effective_user=effective_user)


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


@pytest.mark.parametrize(
    "raw_value,esperado",
    [
        ("", set()),
        ("   ", set()),
        ("123456", {123456}),
        ("111, 222,333,", {111, 222, 333}),
    ],
)
def test_carregar_ids_autorizados_validos(raw_value, esperado):
    assert carregar_ids_autorizados(raw_value) == esperado


def test_carregar_ids_autorizados_invalido_lanca_erro():
    with pytest.raises(ValueError, match="ALLOWED_TELEGRAM_IDS"):
        carregar_ids_autorizados("123, nao_numero")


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


def test_usuario_autorizado_via_env_acessa_todos_os_handlers(tmp_path, monkeypatch):
    monkeypatch.setenv("ALLOWED_TELEGRAM_IDS", "111, 222")
    db = FinanceDatabase(db_path=tmp_path / "bot_auth.db")
    gemini = _criar_gemini_mock(
        '{"tipo": "Saída", "valor": 50.0, "categoria": "Alimentação", '
        '"contexto": "Pessoal", "descricao": "Mercado"}'
    )
    chart_file = tmp_path / "relatorio_auth.png"
    handlers = FinanceBotHandlers(db=db, gemini_client=gemini, chart_path=chart_file)

    # /start autorizado
    update_start = _criar_update_mock("/start", user_id=111)
    asyncio.run(handlers.start(update_start, _criar_context_mock()))
    update_start.message.reply_text.assert_awaited_once()
    assert "/resumo" in update_start.message.reply_text.call_args.args[0]

    # Mensagem de texto autorizada (outro ID permitido)
    update_msg = _criar_update_mock("Gastei 50 no mercado", user_id=222)
    asyncio.run(handlers.processar_mensagem(update_msg, _criar_context_mock()))
    assert len(db.listar_transacoes()) == 1
    assert "Transação registrada" in update_msg.message.reply_text.call_args.args[0]

    # /resumo e /grafico autorizados
    update_resumo = _criar_update_mock("/resumo", user_id=111)
    asyncio.run(handlers.enviar_resumo(update_resumo, _criar_context_mock()))
    update_resumo.message.reply_photo.assert_awaited_once()
    assert chart_file.exists()


def test_usuario_bloqueado_recebe_acesso_nao_autorizado_em_todos_os_handlers(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("ALLOWED_TELEGRAM_IDS", "111,222")
    db = FinanceDatabase(db_path=tmp_path / "bot_blocked.db")
    db.salvar_transacao("Alimentação", "Saída", 40.0, "Lanche", contexto="Pessoal")
    gemini = _criar_gemini_mock(
        '{"tipo": "Saída", "valor": 99.0, "categoria": "Outros", '
        '"contexto": "Pessoal", "descricao": "Não deveria salvar"}'
    )
    chart_file = tmp_path / "relatorio_blocked.png"
    handlers = FinanceBotHandlers(db=db, gemini_client=gemini, chart_path=chart_file)

    # /start bloqueado
    update_start = _criar_update_mock("/start", user_id=999)
    asyncio.run(handlers.start(update_start, _criar_context_mock()))
    update_start.message.reply_text.assert_awaited_once_with(MENSAGEM_ACESSO_NAO_AUTORIZADO)

    # Mensagem de texto bloqueada (não chama Gemini nem salva no banco)
    update_msg = _criar_update_mock("Gastei 99 em algo", user_id=999)
    asyncio.run(handlers.processar_mensagem(update_msg, _criar_context_mock()))
    update_msg.message.reply_text.assert_awaited_once_with(MENSAGEM_ACESSO_NAO_AUTORIZADO)
    gemini.models.generate_content.assert_not_called()
    assert len(db.listar_transacoes()) == 1  # Apenas o lançamento inicial

    # /resumo bloqueado (não gera gráfico nem envia foto)
    update_resumo = _criar_update_mock("/resumo", user_id=999)
    asyncio.run(handlers.enviar_resumo(update_resumo, _criar_context_mock()))
    update_resumo.message.reply_text.assert_awaited_once_with(MENSAGEM_ACESSO_NAO_AUTORIZADO)
    update_resumo.message.reply_photo.assert_not_awaited()
    assert not chart_file.exists()

    # /grafico bloqueado também quando effective_user está ausente
    update_sem_user = _criar_update_mock("/grafico", user_id=None)
    asyncio.run(handlers.enviar_resumo(update_sem_user, _criar_context_mock()))
    update_sem_user.message.reply_text.assert_awaited_once_with(
        MENSAGEM_ACESSO_NAO_AUTORIZADO
    )
    update_sem_user.message.reply_photo.assert_not_awaited()


def test_criar_aplicacao_sem_token_lanca_erro(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN"):
        criar_aplicacao_telegram()


def test_configurar_logging_bot_silencia_httpx_e_httpcore():
    configurar_logging_bot()

    assert logging.getLogger("httpx").level == logging.WARNING
    assert logging.getLogger("httpcore").level == logging.WARNING
    assert logging.getLogger("assistente_financeiro.telegram_bot").level == logging.INFO
    assert logging.getLogger("telegram.ext.Application").level == logging.INFO
