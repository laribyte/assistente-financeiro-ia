"""Camada de persistência segura em SQLite usando queries parametrizadas."""

from __future__ import annotations

import os
import sqlite3
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = "financas.db"
VALID_TIPOS = ("Entrada", "Saída")
VALID_CONTEXTOS = ("Pessoal", "Lalá Paper")

_MAPA_CONTEXTOS = {
    "pessoal": "Pessoal",
    "lala paper": "Lalá Paper",
    "lala": "Lalá Paper",
    "empresa": "Lalá Paper",
    "papelaria": "Lalá Paper",
}

_MAPA_TIPOS = {
    "entrada": "Entrada",
    "receita": "Entrada",
    "ganho": "Entrada",
    "venda": "Entrada",
    "saida": "Saída",
    "despesa": "Saída",
    "gasto": "Saída",
}


def _remover_acentos(texto: str) -> str:
    normalizado = unicodedata.normalize("NFKD", texto)
    return "".join(ch for ch in normalizado if not unicodedata.combining(ch))


def normalizar_contexto(valor: str | None) -> str | None:
    """Normaliza um nome de contexto ('Pessoal' ou 'Lalá Paper').

    Retorna None se o valor for None ou vazio. Caso o valor não corresponda a um
    atalho conhecido, retorna o texto limpo para permitir buscas flexíveis sem
    comprometer a parametrização SQL.
    """
    if valor is None:
        return None
    limpo = valor.strip()
    if not limpo:
        return None
    chave = " ".join(_remover_acentos(limpo).lower().split())
    return _MAPA_CONTEXTOS.get(chave, limpo)


def normalizar_tipo(valor: str) -> str:
    """Normaliza e valida o tipo da transação ('Entrada' ou 'Saída')."""
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError("O tipo da transação deve ser 'Entrada' ou 'Saída'.")
    chave = " ".join(_remover_acentos(valor.strip()).lower().split())
    normalizado = _MAPA_TIPOS.get(chave)
    if normalizado not in VALID_TIPOS:
        raise ValueError(
            f"Tipo de transação inválido: {valor!r}. Use 'Entrada' ou 'Saída'."
        )
    return normalizado


class FinanceDatabase:
    """Gerencia transações financeiras em SQLite com queries parametrizadas."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        caminho = db_path if db_path is not None else os.getenv("DATABASE_PATH", DEFAULT_DB_PATH)
        self.db_path = str(caminho)
        if self.db_path != ":memory:":
            parent = Path(self.db_path).parent
            if str(parent) not in ("", "."):
                parent.mkdir(parents=True, exist_ok=True)
        self.inicializar_banco()

    def _conectar(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def inicializar_banco(self) -> None:
        """Cria a tabela de transações caso ainda não exista."""
        with self._conectar() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS transacoes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    data TEXT NOT NULL,
                    contexto TEXT NOT NULL DEFAULT 'Pessoal',
                    categoria TEXT NOT NULL,
                    tipo TEXT NOT NULL CHECK(tipo IN ('Entrada', 'Saída')),
                    valor REAL NOT NULL CHECK(valor >= 0),
                    descricao TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_transacoes_tipo_categoria
                ON transacoes (tipo, categoria)
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_transacoes_contexto
                ON transacoes (contexto)
                """
            )

    def salvar_transacao(
        self,
        categoria: str,
        tipo: str,
        valor: float | int | str,
        descricao: str,
        contexto: str = "Pessoal",
        data: str | None = None,
    ) -> dict[str, Any]:
        """Insere uma nova transação usando query parametrizada."""
        categoria_limpa = str(categoria).strip()
        descricao_limpa = str(descricao).strip()
        if not categoria_limpa:
            raise ValueError("A categoria não pode ser vazia.")
        if not descricao_limpa:
            raise ValueError("A descrição não pode ser vazia.")

        tipo_normalizado = normalizar_tipo(tipo)
        contexto_normalizado = normalizar_contexto(contexto) or "Pessoal"

        try:
            valor_float = round(float(valor), 2)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Valor numérico inválido: {valor!r}") from exc

        if valor_float < 0:
            raise ValueError("O valor da transação não pode ser negativo.")

        data_registro = (
            data.strip()
            if isinstance(data, str) and data.strip()
            else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )

        with self._conectar() as conn:
            cursor = conn.execute(
                """
                INSERT INTO transacoes (data, contexto, categoria, tipo, valor, descricao)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    data_registro,
                    contexto_normalizado,
                    categoria_limpa,
                    tipo_normalizado,
                    valor_float,
                    descricao_limpa,
                ),
            )
            novo_id = cursor.lastrowid

        return {
            "id": novo_id,
            "data": data_registro,
            "contexto": contexto_normalizado,
            "categoria": categoria_limpa,
            "tipo": tipo_normalizado,
            "valor": valor_float,
            "descricao": descricao_limpa,
        }

    def buscar_transacao_por_id(self, transacao_id: int) -> dict[str, Any] | None:
        """Retorna uma transação pelo ID ou None se não encontrada."""
        with self._conectar() as conn:
            row = conn.execute(
                """
                SELECT id, data, contexto, categoria, tipo, valor, descricao
                FROM transacoes
                WHERE id = ?
                """,
                (transacao_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def listar_transacoes(
        self,
        limite: int | None = None,
        tipo: str | None = None,
        categoria: str | None = None,
        contexto: str | None = None,
        mais_recentes_primeiro: bool = True,
    ) -> list[dict[str, Any]]:
        """Lista transações com filtros opcionais usando queries parametrizadas."""
        clausulas: list[str] = []
        parametros: list[Any] = []

        if tipo is not None:
            clausulas.append("tipo = ?")
            parametros.append(normalizar_tipo(tipo))

        if categoria is not None and categoria.strip():
            clausulas.append("categoria = ?")
            parametros.append(categoria.strip())

        if contexto is not None and contexto.strip():
            clausulas.append("contexto = ?")
            parametros.append(normalizar_contexto(contexto))

        query = "SELECT id, data, contexto, categoria, tipo, valor, descricao FROM transacoes"
        if clausulas:
            query += " WHERE " + " AND ".join(clausulas)

        ordem = "DESC" if mais_recentes_primeiro else "ASC"
        query += f" ORDER BY id {ordem}"

        if limite is not None:
            if limite < 0:
                raise ValueError("O limite deve ser maior ou igual a zero.")
            query += " LIMIT ?"
            parametros.append(limite)

        with self._conectar() as conn:
            rows = conn.execute(query, tuple(parametros)).fetchall()

        return [dict(row) for row in rows]

    def atualizar_transacao(
        self,
        transacao_id: int,
        *,
        categoria: str | None = None,
        tipo: str | None = None,
        valor: float | int | str | None = None,
        descricao: str | None = None,
        contexto: str | None = None,
        data: str | None = None,
    ) -> dict[str, Any] | None:
        """Atualiza campos permitidos de uma transação existente."""
        updates: list[str] = []
        parametros: list[Any] = []

        if categoria is not None:
            cat_limpa = str(categoria).strip()
            if not cat_limpa:
                raise ValueError("A categoria não pode ser vazia.")
            updates.append("categoria = ?")
            parametros.append(cat_limpa)

        if tipo is not None:
            updates.append("tipo = ?")
            parametros.append(normalizar_tipo(tipo))

        if valor is not None:
            try:
                valor_float = round(float(valor), 2)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Valor numérico inválido: {valor!r}") from exc
            if valor_float < 0:
                raise ValueError("O valor da transação não pode ser negativo.")
            updates.append("valor = ?")
            parametros.append(valor_float)

        if descricao is not None:
            desc_limpa = str(descricao).strip()
            if not desc_limpa:
                raise ValueError("A descrição não pode ser vazia.")
            updates.append("descricao = ?")
            parametros.append(desc_limpa)

        if contexto is not None:
            ctx_norm = normalizar_contexto(contexto)
            if not ctx_norm:
                raise ValueError("O contexto não pode ser vazio.")
            updates.append("contexto = ?")
            parametros.append(ctx_norm)

        if data is not None:
            data_limpa = str(data).strip()
            if not data_limpa:
                raise ValueError("A data não pode ser vazia.")
            updates.append("data = ?")
            parametros.append(data_limpa)

        if not updates:
            return self.buscar_transacao_por_id(transacao_id)

        parametros.append(transacao_id)
        query = f"UPDATE transacoes SET {', '.join(updates)} WHERE id = ?"

        with self._conectar() as conn:
            cursor = conn.execute(query, tuple(parametros))
            if cursor.rowcount == 0:
                return None

        return self.buscar_transacao_por_id(transacao_id)

    def excluir_transacao(self, transacao_id: int) -> bool:
        """Remove uma transação pelo ID."""
        with self._conectar() as conn:
            cursor = conn.execute(
                "DELETE FROM transacoes WHERE id = ?",
                (transacao_id,),
            )
            return cursor.rowcount > 0

    def excluir_ultima_transacao(self) -> dict[str, Any] | None:
        """Remove e retorna a transação mais recente, ou None se estiver vazio."""
        with self._conectar() as conn:
            row = conn.execute(
                """
                SELECT id, data, contexto, categoria, tipo, valor, descricao
                FROM transacoes
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
            if row is None:
                return None
            ultimo = dict(row)
            conn.execute("DELETE FROM transacoes WHERE id = ?", (ultimo["id"],))
            return ultimo

    def limpar_transacoes(self) -> int:
        """Remove todas as transações e retorna a quantidade apagada."""
        with self._conectar() as conn:
            cursor = conn.execute("DELETE FROM transacoes")
            return cursor.rowcount

    def resumo_despesas_por_categoria(
        self, contexto: str | None = None
    ) -> list[tuple[str, float]]:
        """Retorna o total de despesas ('Saída') agrupado por categoria."""
        parametros: list[Any] = ["Saída"]
        query = (
            "SELECT categoria, ROUND(SUM(valor), 2) AS total "
            "FROM transacoes "
            "WHERE tipo = ?"
        )

        if contexto is not None and contexto.strip():
            query += " AND contexto = ?"
            parametros.append(normalizar_contexto(contexto))

        query += " GROUP BY categoria ORDER BY total DESC, categoria ASC"

        with self._conectar() as conn:
            rows = conn.execute(query, tuple(parametros)).fetchall()

        return [(str(row["categoria"]), round(float(row["total"]), 2)) for row in rows]

    def resumo_geral(self, contexto: str | None = None) -> dict[str, float | int]:
        """Retorna totais de entradas, saídas, saldo e quantidade de registros."""
        parametros: list[Any] = []
        query = (
            "SELECT "
            "  COALESCE(SUM(CASE WHEN tipo = 'Entrada' THEN valor ELSE 0 END), 0) AS entradas, "
            "  COALESCE(SUM(CASE WHEN tipo = 'Saída' THEN valor ELSE 0 END), 0) AS saidas, "
            "  COUNT(*) AS quantidade "
            "FROM transacoes"
        )

        if contexto is not None and contexto.strip():
            query += " WHERE contexto = ?"
            parametros.append(normalizar_contexto(contexto))

        with self._conectar() as conn:
            row = conn.execute(query, tuple(parametros)).fetchone()

        entradas = round(float(row["entradas"]), 2)
        saidas = round(float(row["saidas"]), 2)
        saldo = round(entradas - saidas, 2)
        return {
            "total_entradas": entradas,
            "total_saidas": saidas,
            "saldo": saldo,
            "quantidade": int(row["quantidade"]),
        }
