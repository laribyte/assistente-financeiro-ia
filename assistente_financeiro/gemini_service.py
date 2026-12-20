"""Integração com a API do Google Gemini para extração estruturada em JSON e insights."""

from __future__ import annotations

import json
import math
import os
import re
import socket
import time
from typing import Any

from assistente_financeiro.database import normalizar_contexto, normalizar_tipo

DEFAULT_MODEL = "models/gemini-2.5-flash"

CATEGORIAS_SUGERIDAS = (
    "Alimentação",
    "Transporte",
    "Material",
    "Moradia",
    "Saúde",
    "Lazer",
    "Educação",
    "Vendas",
    "Serviços",
    "Assinaturas",
    "Outros",
)

_RE_CODE_FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)
_ERROS_TRANSITORIOS = ("503", "429", "unavailable", "resource_exhausted", "overloaded", "timeout")


class GeminiExtractionError(Exception):
    """Erro lançado quando não é possível extrair ou validar uma transação via Gemini."""


def aplicar_configuracao_rede_opcional() -> None:
    """Aplica workaround de IPv4/DNS apenas quando FORCE_IPV4=true no ambiente."""
    if os.getenv("FORCE_IPV4", "").strip().lower() not in {"1", "true", "yes", "sim"}:
        return

    old_getaddrinfo = socket.getaddrinfo

    def new_getaddrinfo(*args: Any, **kwargs: Any) -> list[Any]:
        responses = old_getaddrinfo(*args, **kwargs)
        return [res for res in responses if res[0] == socket.AF_INET]

    socket.getaddrinfo = new_getaddrinfo  # type: ignore[assignment]
    os.environ["GRPC_DNS_RESOLVER"] = "native"
    os.environ["no_proxy"] = "*"


def criar_cliente_gemini(api_key: str | None = None) -> Any:
    """Cria e retorna um cliente da SDK google-genai."""
    chave = api_key or os.getenv("GEMINI_API_KEY")
    if not chave or not chave.strip():
        raise GeminiExtractionError(
            "Chave GEMINI_API_KEY não configurada. Defina-a no arquivo .env."
        )

    from google import genai

    return genai.Client(api_key=chave.strip(), http_options={"api_version": "v1beta"})


def _converter_valor_monetario(valor_bruto: Any) -> float:
    """Converte número ou string monetária (ex.: 'R$ 1.250,50', '45,90') para float."""
    if isinstance(valor_bruto, bool):
        raise GeminiExtractionError("Campo 'valor' inválido (booleano não permitido).")

    if isinstance(valor_bruto, (int, float)):
        numero = float(valor_bruto)
    elif isinstance(valor_bruto, str):
        texto = valor_bruto.strip()
        texto = re.sub(r"(?i)r\$", "", texto).strip()
        texto = texto.replace(" ", "")
        if not texto:
            raise GeminiExtractionError("Campo 'valor' está vazio.")

        if "," in texto and "." in texto:
            # Ex.: "1.250,50" -> "1250.50" | "1,250.50" -> "1250.50"
            if texto.rfind(",") > texto.rfind("."):
                texto = texto.replace(".", "").replace(",", ".")
            else:
                texto = texto.replace(",", "")
        elif "," in texto:
            texto = texto.replace(",", ".")

        try:
            numero = float(texto)
        except ValueError as exc:
            raise GeminiExtractionError(
                f"Não foi possível converter o campo 'valor': {valor_bruto!r}"
            ) from exc
    else:
        raise GeminiExtractionError(f"Tipo inválido para 'valor': {type(valor_bruto).__name__}")

    if not math.isfinite(numero) or numero <= 0:
        raise GeminiExtractionError("O campo 'valor' deve ser um número maior que zero.")

    return round(numero, 2)


def _extrair_objeto_json(texto: str) -> dict[str, Any]:
    """Extrai o primeiro objeto JSON válido de uma resposta textual, mesmo com texto extra."""
    candidatos: list[str] = []

    for match in _RE_CODE_FENCE.finditer(texto):
        conteudo = match.group(1).strip()
        if conteudo:
            candidatos.append(conteudo)

    candidatos.append(texto.strip())

    decoder = json.JSONDecoder()

    for candidato in candidatos:
        try:
            objeto = json.loads(candidato)
            if isinstance(objeto, list) and len(objeto) == 1 and isinstance(objeto[0], dict):
                return objeto[0]
            if isinstance(objeto, dict):
                return objeto
        except json.JSONDecodeError:
            pass

        # Busca incremental por '{' quando há texto antes ou depois do JSON
        for idx, char in enumerate(candidato):
            if char != "{":
                continue
            try:
                objeto, _ = decoder.raw_decode(candidato, idx)
                if isinstance(objeto, dict):
                    return objeto
            except json.JSONDecodeError:
                continue

    raise GeminiExtractionError(
        "A resposta da IA não continha um objeto JSON válido."
    )


def parse_transacao_json(texto_bruto: str) -> dict[str, Any]:
    """Faz o parse e a validação estrita do JSON de transação retornado pelo Gemini."""
    if not isinstance(texto_bruto, str) or not texto_bruto.strip():
        raise GeminiExtractionError("A resposta da IA veio vazia.")

    dados = _extrair_objeto_json(texto_bruto)

    # Suporte defensivo caso o modelo aninhe em {"transacao": {...}}
    if (
        "transacao" in dados
        and isinstance(dados["transacao"], dict)
        and "tipo" not in dados
        and "valor" not in dados
    ):
        dados = dados["transacao"]

    tipo_bruto = dados.get("tipo")
    if not isinstance(tipo_bruto, str) or not tipo_bruto.strip():
        raise GeminiExtractionError("Campo obrigatório 'tipo' ausente no JSON retornado.")
    try:
        tipo = normalizar_tipo(tipo_bruto)
    except ValueError as exc:
        raise GeminiExtractionError(str(exc)) from exc

    if "valor" not in dados or dados["valor"] is None:
        raise GeminiExtractionError("Campo obrigatório 'valor' ausente no JSON retornado.")
    valor = _converter_valor_monetario(dados["valor"])

    categoria_bruta = dados.get("categoria")
    if not isinstance(categoria_bruta, str) or not categoria_bruta.strip():
        raise GeminiExtractionError("Campo obrigatório 'categoria' ausente no JSON retornado.")
    categoria = categoria_bruta.strip()

    descricao_bruta = dados.get("descricao") or dados.get("descrição")
    if not isinstance(descricao_bruta, str) or not descricao_bruta.strip():
        raise GeminiExtractionError("Campo obrigatório 'descricao' ausente no JSON retornado.")
    descricao = descricao_bruta.strip()

    contexto_bruto = dados.get("contexto")
    contexto = normalizar_contexto(contexto_bruto) if isinstance(contexto_bruto, str) else None
    if contexto not in ("Pessoal", "Lalá Paper"):
        contexto = "Pessoal"

    resultado: dict[str, Any] = {
        "tipo": tipo,
        "valor": valor,
        "categoria": categoria,
        "contexto": contexto,
        "descricao": descricao,
    }

    data_bruta = dados.get("data")
    if isinstance(data_bruta, str) and data_bruta.strip():
        resultado["data"] = data_bruta.strip()

    return resultado


def _montar_prompt_extracao(texto_usuario: str) -> str:
    categorias = ", ".join(CATEGORIAS_SUGERIDAS)
    return (
        "Você é um extrator de transações financeiras para a Larissa (finanças pessoais e "
        "da papelaria personalizada 'Lalá Paper').\n"
        "Extraia os dados da mensagem do usuário e responda EXCLUSIVAMENTE com um objeto JSON "
        "válido, sem comentários, sem markdown e sem texto adicional.\n\n"
        "Formato obrigatório do JSON:\n"
        "{\n"
        '  "tipo": "Entrada" ou "Saída",\n'
        '  "valor": número positivo com ponto decimal (ex: 45.90),\n'
        f'  "categoria": categoria curta (ex: {categorias}),\n'
        '  "contexto": "Lalá Paper" (se for venda/material/despesa da empresa) ou "Pessoal",\n'
        '  "descricao": "descrição curta e clara da transação"\n'
        "}\n\n"
        f"Mensagem do usuário: {texto_usuario}"
    )


def _eh_erro_transitorio(exc: Exception) -> bool:
    mensagem = str(exc).lower()
    return any(termo in mensagem for termo in _ERROS_TRANSITORIOS)


def extrair_transacao(
    texto_usuario: str,
    client: Any | None = None,
    model: str | None = None,
    max_tentativas: int = 3,
    delay_retry: float = 2.0,
) -> dict[str, Any]:
    """Envia uma mensagem em linguagem natural ao Gemini e retorna um dicionário validado."""
    if not isinstance(texto_usuario, str) or not texto_usuario.strip():
        raise GeminiExtractionError("Informe uma mensagem descrevendo a transação.")

    cliente = client if client is not None else criar_cliente_gemini()
    modelo = model or os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    prompt = _montar_prompt_extracao(texto_usuario.strip())

    config: Any = {"response_mime_type": "application/json", "temperature": 0.1}
    try:
        from google.genai import types

        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.1,
        )
    except Exception:
        pass

    ultimo_erro: Exception | None = None
    for tentativa in range(max_tentativas):
        try:
            response = cliente.models.generate_content(
                model=modelo,
                contents=prompt,
                config=config,
            )
            texto_resposta = getattr(response, "text", None)
            return parse_transacao_json(texto_resposta or "")
        except GeminiExtractionError as exc:
            # Se o modelo respondeu texto malformado, tenta novamente até o limite
            ultimo_erro = exc
            if tentativa < max_tentativas - 1 and delay_retry > 0:
                time.sleep(delay_retry)
        except Exception as exc:
            ultimo_erro = exc
            if _eh_erro_transitorio(exc) and tentativa < max_tentativas - 1:
                if delay_retry > 0:
                    time.sleep(delay_retry)
                continue
            raise GeminiExtractionError(
                f"Falha ao consultar a API do Gemini: {exc}"
            ) from exc

    raise GeminiExtractionError(
        f"Não foi possível extrair um JSON válido da resposta da IA: {ultimo_erro}"
    ) from ultimo_erro


def gerar_conselho_financeiro(
    dados: list[dict[str, Any]],
    client: Any | None = None,
    model: str | None = None,
    max_tentativas: int = 3,
    delay_retry: float = 5.0,
) -> str:
    """Envia o histórico recente ao Gemini para gerar insights financeiros práticos."""
    if not dados:
        return "Nenhum dado registrado ainda para análise."

    cliente = client if client is not None else criar_cliente_gemini()
    modelo = model or os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    historico = dados[:15]

    prompt = (
        "Eu sou a Larissa, estudante de TI e dona da Lalá Paper. "
        f"Analise meus últimos registros financeiros: {historico}. "
        "Separe o que é faturamento da empresa e o que é meu resultado pessoal. "
        "Dê um conselho prático e objetivo para eu melhorar meus lucros ou economizar."
    )

    for tentativa in range(max_tentativas):
        try:
            response = cliente.models.generate_content(model=modelo, contents=prompt)
            texto = getattr(response, "text", None)
            if not texto or not texto.strip():
                raise GeminiExtractionError("A IA retornou uma resposta vazia.")
            return texto.strip()
        except Exception as exc:
            if _eh_erro_transitorio(exc) and tentativa < max_tentativas - 1:
                if delay_retry > 0:
                    time.sleep(delay_retry)
                continue
            raise GeminiExtractionError(
                f"Não foi possível obter análise agora: {exc}"
            ) from exc

    raise GeminiExtractionError("Não foi possível obter análise da IA no momento.")
