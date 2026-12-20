"""Pacote principal do Assistente Financeiro IA."""

from assistente_financeiro.charts import formatar_moeda_brl, gerar_grafico_despesas
from assistente_financeiro.database import FinanceDatabase, normalizar_contexto
from assistente_financeiro.gemini_service import (
    GeminiExtractionError,
    criar_cliente_gemini,
    extrair_transacao,
    gerar_conselho_financeiro,
    parse_transacao_json,
)

__all__ = [
    "FinanceDatabase",
    "GeminiExtractionError",
    "criar_cliente_gemini",
    "extrair_transacao",
    "formatar_moeda_brl",
    "gerar_conselho_financeiro",
    "gerar_grafico_despesas",
    "normalizar_contexto",
    "parse_transacao_json",
]
