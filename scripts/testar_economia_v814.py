
# -*- coding: utf-8 -*-
"""Testes unitarios da economia de compras, sem banco."""

from pathlib import Path
from types import SimpleNamespace
import ast

arquivo = (
    Path(__file__).resolve().parents[1]
    / "backend/bi_operacional_v81.py"
)

arvore = ast.parse(
    arquivo.read_text(encoding="utf-8")
)

nomes = {
    "novo_grupo",
    "finalizar_grupo",
    "somar_solicitacao",
}

funcoes = ast.Module(
    body=[
        n for n in arvore.body
        if isinstance(n, ast.FunctionDef)
        and n.name in nomes
    ],
    type_ignores=[],
)

assert len(funcoes.body) == len(nomes)

from decimal import Decimal, ROUND_HALF_UP


def moeda_centavos(valor):
    if valor is None:
        return None

    d = Decimal(str(valor))

    if not d.is_finite() or d < 0:
        return None

    return int(
        (d * 100).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP,
        )
    )


ambiente = {
    "moeda_centavos": moeda_centavos,
    "STATUS_APROVADOS": {
        "Aprovada",
        "Em execução",
        "Finalizada",
    },
}

exec(
    compile(funcoes, str(arquivo), "exec"),
    ambiente,
)

novo = ambiente["novo_grupo"]
somar = ambiente["somar_solicitacao"]
finalizar = ambiente["finalizar_grupo"]


def compra(aprovado, realizado, status="Finalizada"):
    return SimpleNamespace(
        status=status,
        valor_aprovado=aprovado,
        valor_realizado=realizado,
    )


g = novo()

somar(g, compra(1000, 800))
somar(g, compra(1500, 1600))
somar(g, compra(500, 500))

r = finalizar(g)

assert r["economia_bruta_centavos"] == 20000
print("OK 1/8: Economia bruta")

assert r["excesso_centavos"] == 10000
print("OK 2/8: Gastos acima do aprovado")

assert r["economia_liquida_centavos"] == 10000
print("OK 3/8: Economia liquida")

assert r["economia_percentual"] == 3.33
print("OK 4/8: Percentual conciliado")

assert r["compras_com_economia"] == 1
assert r["compras_com_excesso"] == 1
assert r["compras_sem_variacao"] == 1
assert r["comparaveis"] == 3
print("OK 5/8: Classificacao das compras")

somar(g, compra(5000, 0, "Aprovada"))
somar(g, compra(4000, 0, "Em execução"))

assert finalizar(g)["economia_liquida_centavos"] == 10000
print("OK 6/8: Compras abertas nao geram economia")

somar(g, compra(5000, 0))
somar(g, compra(0, 1000))
somar(g, compra(None, 1000))
somar(g, compra(5000, None))

r = finalizar(g)

assert r["finalizadas_nao_comparaveis"] == 4
assert r["comparaveis"] == 3
assert r["economia_liquida_centavos"] == 10000
print("OK 7/8: Valores ausentes e zerados excluidos")

g = novo()

assert finalizar(g)["economia_liquida_centavos"] is None
assert finalizar(g)["economia_percentual"] is None

somar(g, compra(1000, 1200))

assert finalizar(g)["economia_liquida_centavos"] == -20000
assert finalizar(g)["economia_percentual"] == -20

print("OK 8/8: Ausencia de dados e economia negativa")
print()
print("MOTOR DE ECONOMIA V81.4: 8/8 APROVADO")
