"""Testes unitários para o serviço de extração JSON e insights do Gemini (com mocks)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from assistente_financeiro.gemini_service import (
    GeminiExtractionError,
    extrair_transacao,
    gerar_conselho_financeiro,
    parse_transacao_json,
)


def _criar_cliente_mock(respostas: list[object]) -> MagicMock:
    """Cria um cliente Gemini simulado que retorna respostas ou lança exceções em sequência."""
    cliente = MagicMock()
    efeitos = []
    for item in respostas:
        if isinstance(item, Exception):
            efeitos.append(item)
        else:
            efeitos.append(SimpleNamespace(text=item))
    cliente.models.generate_content.side_effect = efeitos
    return cliente


def test_parse_json_valido_puro():
    bruto = (
        '{"tipo": "Saída", "valor": 45.9, "categoria": "Alimentação", '
        '"contexto": "Pessoal", "descricao": "Almoço no restaurante"}'
    )
    resultado = parse_transacao_json(bruto)
    assert resultado == {
        "tipo": "Saída",
        "valor": 45.9,
        "categoria": "Alimentação",
        "contexto": "Pessoal",
        "descricao": "Almoço no restaurante",
    }


def test_parse_json_com_bloco_markdown():
    bruto = """Aqui está a extração:
```json
{
  "tipo": "Entrada",
  "valor": 240.00,
  "categoria": "Vendas",
  "contexto": "Lalá Paper",
  "descricao": "Venda de 3 agendas personalizadas"
}
```
"""
    resultado = parse_transacao_json(bruto)
    assert resultado["tipo"] == "Entrada"
    assert resultado["valor"] == 240.0
    assert resultado["categoria"] == "Vendas"
    assert resultado["contexto"] == "Lalá Paper"
    assert resultado["descricao"] == "Venda de 3 agendas personalizadas"


def test_parse_json_com_texto_extra_antes_e_depois():
    bruto = (
        "Claro! Segue o JSON extraído da sua mensagem: "
        '{"tipo": "gasto", "valor": "R$ 1.250,75", "categoria": "Material", '
        '"contexto": "lala", "descricao": "Papel fotográfico e espirais"} '
        "Espero que ajude!"
    )
    resultado = parse_transacao_json(bruto)
    assert resultado["tipo"] == "Saída"
    assert resultado["valor"] == 1250.75
    assert resultado["categoria"] == "Material"
    assert resultado["contexto"] == "Lalá Paper"
    assert resultado["descricao"] == "Papel fotográfico e espirais"


def test_parse_json_valor_com_virgula_e_contexto_padrao():
    bruto = (
        '{"tipo": "despesa", "valor": "38,50", "categoria": "Transporte", '
        '"descricao": "Corrida de aplicativo"}'
    )
    resultado = parse_transacao_json(bruto)
    assert resultado["tipo"] == "Saída"
    assert resultado["valor"] == 38.5
    assert resultado["contexto"] == "Pessoal"


def test_parse_json_aninhado_em_lista_ou_chave_transacao():
    em_lista = '[{"tipo": "receita", "valor": 100, "categoria": "Serviços", "descricao": "Freela"}]'
    assert parse_transacao_json(em_lista)["tipo"] == "Entrada"

    aninhado = (
        '{"transacao": {"tipo": "Saída", "valor": 19.9, '
        '"categoria": "Assinaturas", "descricao": "Streaming"}}'
    )
    assert parse_transacao_json(aninhado)["valor"] == 19.9


@pytest.mark.parametrize(
    "entrada_invalida",
    [
        "",
        "   ",
        "Não consegui entender sua mensagem.",
        "{json quebrado: }",
        '{"valor": 50, "categoria": "Outros", "descricao": "Sem tipo"}',
        '{"tipo": "Desconhecido", "valor": 50, "categoria": "Outros", "descricao": "Tipo inválido"}',
        '{"tipo": "Saída", "categoria": "Outros", "descricao": "Sem valor"}',
        '{"tipo": "Saída", "valor": -10, "categoria": "Outros", "descricao": "Valor negativo"}',
        '{"tipo": "Saída", "valor": 0, "categoria": "Outros", "descricao": "Valor zero"}',
        '{"tipo": "Saída", "valor": true, "categoria": "Outros", "descricao": "Booleano"}',
        '{"tipo": "Saída", "valor": "abc", "categoria": "Outros", "descricao": "Texto no valor"}',
        '{"tipo": "Saída", "valor": 25, "categoria": "", "descricao": "Sem categoria"}',
        '{"tipo": "Saída", "valor": 25, "categoria": "Lazer", "descricao": ""}',
    ],
)
def test_parse_json_erros_de_validacao(entrada_invalida):
    with pytest.raises(GeminiExtractionError):
        parse_transacao_json(entrada_invalida)


def test_extrair_transacao_com_mock_sucesso():
    cliente = _criar_cliente_mock(
        [
            '{"tipo": "Saída", "valor": 62.40, "categoria": "Alimentação", '
            '"contexto": "Pessoal", "descricao": "Supermercado"}'
        ]
    )
    resultado = extrair_transacao(
        "Gastei 62,40 no supermercado",
        client=cliente,
        delay_retry=0,
    )
    assert resultado["valor"] == 62.4
    assert resultado["categoria"] == "Alimentação"
    assert cliente.models.generate_content.call_count == 1


def test_extrair_transacao_retry_em_erro_transitorio_503():
    cliente = _criar_cliente_mock(
        [
            RuntimeError("503 Service Unavailable"),
            '{"tipo": "Entrada", "valor": 180.0, "categoria": "Vendas", '
            '"contexto": "Lalá Paper", "descricao": "Kit cadernos"}',
        ]
    )
    resultado = extrair_transacao(
        "Vendi kit cadernos por 180 na Lalá Paper",
        client=cliente,
        max_tentativas=3,
        delay_retry=0,
    )
    assert resultado["tipo"] == "Entrada"
    assert resultado["contexto"] == "Lalá Paper"
    assert cliente.models.generate_content.call_count == 2


def test_extrair_transacao_falha_permanente_lanca_excecao():
    cliente = _criar_cliente_mock([RuntimeError("401 Invalid API key")])
    with pytest.raises(GeminiExtractionError, match="Falha ao consultar a API do Gemini"):
        extrair_transacao("Gastei 10 no café", client=cliente, max_tentativas=3, delay_retry=0)


def test_gerar_conselho_financeiro_com_mock():
    cliente = _criar_cliente_mock(["Separe 20% do lucro da Lalá Paper para reserva."])
    conselho = gerar_conselho_financeiro(
        [{"tipo": "Entrada", "valor": 200.0, "categoria": "Vendas", "descricao": "Cadernos"}],
        client=cliente,
        delay_retry=0,
    )
    assert "reserva" in conselho
    assert cliente.models.generate_content.call_count == 1
