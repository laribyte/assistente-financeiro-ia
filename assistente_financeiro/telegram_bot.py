"""Estrutura do bot do Telegram para registrar transações e gerar gráficos."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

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
)

logger = logging.getLogger(__name__)

MENSAGEM_ACESSO_NAO_AUTORIZADO = "Acesso não autorizado."


def carregar_ids_autorizados(raw_ids: str | None = None) -> set[int]:
    """Lê e converte ALLOWED_TELEGRAM_IDS (IDs inteiros separados por vírgula).

    Se a variável estiver ausente ou vazia, retorna um conjunto vazio (sem restrição).
    """
    valor = raw_ids if raw_ids is not None else os.getenv("ALLOWED_TELEGRAM_IDS", "")
    if not valor or not valor.strip():
        return set()

    ids: set[int] = set()
    for item in valor.split(","):
        limpo = item.strip()
        if not limpo:
            continue
        try:
            ids.add(int(limpo))
        except ValueError as exc:
            raise ValueError(
                f"ID inválido em ALLOWED_TELEGRAM_IDS: {limpo!r}. "
                "Informe apenas números inteiros separados por vírgula."
            ) from exc
    return ids


def interpretar_argumentos_resumo(args: list[str] | None) -> tuple[str | None, str]:
    """Extrai filtro opcional de contexto e tipo de gráfico dos argumentos de comando.

    Exemplos:
        [] -> (None, "barras")
        ["Lalá", "Paper"] -> ("Lalá Paper", "barras")
        ["Pessoal"] -> ("Pessoal", "barras")
        ["pizza"] -> (None, "pizza")
        ["Lalá", "Paper", "pizza"] -> ("Lalá Paper", "pizza")
    """
    if not args:
        return None, "barras"

    tipo_grafico = "barras"
    termos_contexto: list[str] = []

    for token in args:
        limpo = token.strip()
        if not limpo:
            continue
        lower = limpo.lower()
        if lower in ("pizza", "barras"):
            tipo_grafico = lower
        else:
            termos_contexto.append(limpo)

    contexto = normalizar_contexto(" ".join(termos_contexto)) if termos_contexto else None
    return contexto, tipo_grafico


class FinanceBotHandlers:
    """Agrupa os handlers assíncronos do bot com dependências injetáveis."""

    def __init__(
        self,
        db: FinanceDatabase,
        gemini_client: Any | None = None,
        chart_path: str | Path = DEFAULT_CHART_PATH,
        allowed_user_ids: Iterable[int] | None = None,
    ) -> None:
        self.db = db
        self.gemini_client = gemini_client
        self.chart_path = Path(chart_path)
        if allowed_user_ids is not None:
            self.allowed_user_ids: set[int] = {int(uid) for uid in allowed_user_ids}
        else:
            self.allowed_user_ids = carregar_ids_autorizados()

    async def _verificar_autorizacao(self, update: Any) -> bool:
        """Valida se o usuário atual está autorizado quando ALLOWED_TELEGRAM_IDS está preenchida."""
        if not self.allowed_user_ids:
            return True

        effective_user = getattr(update, "effective_user", None)
        user_id = getattr(effective_user, "id", None)
        if user_id is not None and user_id in self.allowed_user_ids:
            return True

        logger.warning("Tentativa de acesso não autorizado bloqueada (user_id=%s).", user_id)
        message = getattr(update, "message", None)
        if message is not None:
            await message.reply_text(MENSAGEM_ACESSO_NAO_AUTORIZADO)
        return False

    async def start(self, update: Any, context: Any) -> None:
        """Handler do comando /start com boas-vindas e instruções rápidas."""
        if not await self._verificar_autorizacao(update):
            return
        if not update.message:
            return

        mensagem = (
            "👋 Olá! Sou seu *Assistente Financeiro com IA* (Lalá Paper & Pessoal).\n\n"
            "📝 *Como registrar transações:*\n"
            "Basta enviar uma mensagem de texto comum, por exemplo:\n"
            "• `Gastei 45,90 no almoço`\n"
            "• `Comprei 120 de papel fotográfico para a Lalá Paper`\n"
            "• `Vendi 3 agendas por 240 na Lalá Paper`\n\n"
            "📊 *Comandos disponíveis:*\n"
            "• `/resumo` — resumo geral + gráfico de despesas por categoria\n"
            "• `/resumo Pessoal` ou `/resumo Lalá Paper` — filtrar por contexto\n"
            "• `/grafico` (ou `/grafico pizza`) — gerar gráfico de despesas\n"
            "• `/start` — exibir estas instruções"
        )
        await update.message.reply_text(mensagem, parse_mode="Markdown")

    async def processar_mensagem(self, update: Any, context: Any) -> None:
        """Extrai JSON via Gemini, salva no SQLite e confirma ao usuário."""
        if not await self._verificar_autorizacao(update):
            return
        if not update.message or not update.message.text:
            return

        texto_usuario = update.message.text.strip()
        if not texto_usuario:
            return

        try:
            transacao_extraida = await asyncio.to_thread(
                extrair_transacao,
                texto_usuario,
                self.gemini_client,
            )
            salvo = self.db.salvar_transacao(
                categoria=transacao_extraida["categoria"],
                tipo=transacao_extraida["tipo"],
                valor=transacao_extraida["valor"],
                descricao=transacao_extraida["descricao"],
                contexto=transacao_extraida.get("contexto", "Pessoal"),
                data=transacao_extraida.get("data"),
            )
        except (GeminiExtractionError, ValueError) as exc:
            logger.warning("Erro ao processar mensagem do usuário: %s", exc)
            await update.message.reply_text(
                "❌ Não consegui registrar essa transação.\n"
                f"Motivo: {exc}\n\n"
                "Tente enviar algo como: 'Gastei 35,50 no mercado' ou "
                "'Recebi 150 de venda na Lalá Paper'."
            )
            return

        emoji = "🟢" if salvo["tipo"] == "Entrada" else "🔴"
        confirmacao = (
            f"✅ Transação registrada (#{salvo['id']})!\n"
            f"{emoji} Tipo: {salvo['tipo']}\n"
            f"🏷️ Contexto: {salvo['contexto']}\n"
            f"📂 Categoria: {salvo['categoria']}\n"
            f"💰 Valor: {formatar_moeda_brl(salvo['valor'])}\n"
            f"📝 Descrição: {salvo['descricao']}"
        )
        await update.message.reply_text(confirmacao)

    async def enviar_resumo(self, update: Any, context: Any) -> None:
        """Handler dos comandos /resumo e /grafico (com filtro opcional de contexto)."""
        if not await self._verificar_autorizacao(update):
            return
        if not update.message:
            return

        args = getattr(context, "args", None) or []
        contexto_filtro, tipo_grafico = interpretar_argumentos_resumo(args)

        resumo = self.db.resumo_geral(contexto=contexto_filtro)
        rotulo_contexto = f" ({contexto_filtro})" if contexto_filtro else " (Geral)"

        if resumo["quantidade"] == 0:
            await update.message.reply_text(
                f"ℹ️ Nenhuma transação registrada{rotulo_contexto} ainda.\n"
                "Envie uma mensagem de texto para registrar sua primeira movimentação!"
            )
            return

        legenda = (
            f"📊 Resumo Financeiro{rotulo_contexto}\n"
            f"🟢 Entradas: {formatar_moeda_brl(resumo['total_entradas'])}\n"
            f"🔴 Saídas: {formatar_moeda_brl(resumo['total_saidas'])}\n"
            f"💰 Saldo: {formatar_moeda_brl(resumo['saldo'])}\n"
            f"🧾 Lançamentos: {resumo['quantidade']}"
        )

        caminho_imagem = await asyncio.to_thread(
            gerar_grafico_despesas,
            self.db,
            self.chart_path,
            tipo_grafico,
            contexto_filtro,
        )

        if caminho_imagem is None:
            await update.message.reply_text(
                f"{legenda}\n\n"
                "ℹ️ Ainda não há despesas (saídas) registradas para gerar o gráfico."
            )
            return

        with open(caminho_imagem, "rb") as arquivo_imagem:
            await update.message.reply_photo(photo=arquivo_imagem, caption=legenda)


def criar_aplicacao_telegram(
    token: str | None = None,
    db: FinanceDatabase | None = None,
    gemini_client: Any | None = None,
    chart_path: str | Path = DEFAULT_CHART_PATH,
    allowed_user_ids: Iterable[int] | None = None,
) -> Any:
    """Monta e retorna a aplicação configurada do python-telegram-bot."""
    bot_token = token or os.getenv("TELEGRAM_BOT_TOKEN")
    if not bot_token or not bot_token.strip():
        raise ValueError(
            "Variável de ambiente TELEGRAM_BOT_TOKEN não configurada. "
            "Defina-a no arquivo .env."
        )

    from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters

    banco = db if db is not None else FinanceDatabase()
    cliente = gemini_client if gemini_client is not None else criar_cliente_gemini()
    handlers = FinanceBotHandlers(
        db=banco,
        gemini_client=cliente,
        chart_path=chart_path,
        allowed_user_ids=allowed_user_ids,
    )

    app = ApplicationBuilder().token(bot_token.strip()).build()
    app.add_handler(CommandHandler("start", handlers.start))
    app.add_handler(CommandHandler("resumo", handlers.enviar_resumo))
    app.add_handler(CommandHandler("grafico", handlers.enviar_resumo))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.processar_mensagem)
    )
    return app


def configurar_logging_bot() -> None:
    """Configura o logging do bot evitando expor o token nas URLs logadas por httpx/httpcore."""
    logging.basicConfig(
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        level=logging.INFO,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("assistente_financeiro.telegram_bot").setLevel(logging.INFO)
    logging.getLogger("telegram.ext.Application").setLevel(logging.INFO)


def iniciar_bot() -> None:
    """Carrega variáveis de ambiente e inicia o bot em modo polling."""
    load_dotenv()
    aplicar_configuracao_rede_opcional()
    configurar_logging_bot()
    app = criar_aplicacao_telegram()
    logger.info("Bot do Telegram iniciado. Aguardando mensagens...")
    app.run_polling()
