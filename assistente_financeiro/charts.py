"""Módulo de geração de gráficos de despesas por categoria usando Matplotlib."""

from __future__ import annotations

from pathlib import Path

import matplotlib

# Backend headless para funcionar em servidores, bots e testes sem interface gráfica.
matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402

from assistente_financeiro.database import FinanceDatabase, normalizar_contexto  # noqa: E402

DEFAULT_CHART_PATH = "relatorio_despesas.png"
TIPOS_GRAFICO_VALIDOS = ("barras", "pizza")

_PALETA_CORES = [
    "#2563EB",
    "#0D9488",
    "#F59E0B",
    "#EF4444",
    "#8B5CF6",
    "#EC4899",
    "#10B981",
    "#6366F1",
    "#F97316",
    "#64748B",
]


def formatar_moeda_brl(valor: float) -> str:
    """Formata um número float no padrão monetário brasileiro (ex.: R$ 1.234,56)."""
    formatado = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatado}"


def gerar_grafico_despesas(
    db: FinanceDatabase,
    caminho_saida: str | Path = DEFAULT_CHART_PATH,
    tipo_grafico: str = "barras",
    contexto: str | None = None,
    titulo: str | None = None,
) -> Path | None:
    """Consulta despesas no banco e gera um gráfico por categoria em arquivo PNG.

    Por padrão gera um gráfico de barras horizontais ('barras'), otimizado para
    leitura em telas de celular no Telegram. Também suporta 'pizza'.

    Retorna o Path da imagem salva, ou None caso não existam despesas cadastradas.
    """
    tipo = tipo_grafico.strip().lower()
    if tipo not in TIPOS_GRAFICO_VALIDOS:
        raise ValueError(
            f"Tipo de gráfico inválido: {tipo_grafico!r}. Use 'barras' ou 'pizza'."
        )

    contexto_norm = normalizar_contexto(contexto)
    dados = db.resumo_despesas_por_categoria(contexto=contexto_norm)
    if not dados:
        return None

    categorias = [item[0] for item in dados]
    valores = [item[1] for item in dados]
    total = sum(valores)

    destino = Path(caminho_saida)
    if str(destino.parent) not in ("", "."):
        destino.parent.mkdir(parents=True, exist_ok=True)

    titulo_base = titulo or "Despesas por Categoria"
    if contexto_norm and not titulo:
        titulo_base = f"Despesas por Categoria — {contexto_norm}"

    cores = [_PALETA_CORES[i % len(_PALETA_CORES)] for i in range(len(categorias))]

    fig = None
    try:
        if tipo == "barras":
            altura = max(4.2, 0.75 * len(categorias) + 1.8)
            fig, ax = plt.subplots(figsize=(9, altura))

            barras = ax.barh(categorias, valores, color=cores, height=0.6)
            ax.invert_yaxis()  # Maior despesa no topo

            maior_valor = max(valores) if valores else 1.0
            ax.set_xlim(0, maior_valor * 1.38)
            ax.xaxis.grid(True, linestyle="--", alpha=0.4)
            ax.set_axisbelow(True)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)

            for barra, valor in zip(barras, valores):
                percentual = (valor / total) * 100 if total > 0 else 0.0
                rotulo = f" {formatar_moeda_brl(valor)} ({percentual:.1f}%)"
                ax.text(
                    barra.get_width(),
                    barra.get_y() + barra.get_height() / 2,
                    rotulo,
                    va="center",
                    ha="left",
                    fontsize=9.5,
                    fontweight="bold",
                    color="#1E293B",
                )

            ax.set_xlabel(f"Valor (R$) — Total de despesas: {formatar_moeda_brl(total)}")
            ax.set_title(titulo_base, fontsize=13, fontweight="bold", pad=14)
        else:
            fig, ax = plt.subplots(figsize=(8.5, 5.5))
            wedges, _, _ = ax.pie(
                valores,
                colors=cores,
                autopct="%1.1f%%",
                startangle=140,
                pctdistance=0.78,
                textprops={"color": "#FFFFFF", "fontweight": "bold", "fontsize": 9},
            )
            ax.axis("equal")

            legendas = [
                f"{cat}: {formatar_moeda_brl(val)}"
                for cat, val in zip(categorias, valores)
            ]
            ax.legend(
                wedges,
                legendas,
                title=f"Total: {formatar_moeda_brl(total)}",
                loc="center left",
                bbox_to_anchor=(1.0, 0.5),
                frameon=False,
            )
            ax.set_title(titulo_base, fontsize=13, fontweight="bold", pad=14)

        fig.tight_layout()
        fig.savefig(destino, dpi=150, bbox_inches="tight")
        return destino
    finally:
        if fig is not None:
            plt.close(fig)
