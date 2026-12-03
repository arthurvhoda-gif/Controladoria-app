
# -*- coding: utf-8 -*-
"""Integra exclusivamente as rotas de leitura do BI."""

from pathlib import Path

repo = Path(__file__).resolve().parents[1]
arquivo = repo / "backend" / "main.py"

original = arquivo.read_text(encoding="utf-8")

alteracoes = [
    (
        "from financeiro_api import router as financeiro_router",
        "from financeiro_api import router as financeiro_router\n"
        "from bi_v81 import router as bi_router",
    ),
    (
        "app.include_router(financeiro_router)",
        "app.include_router(financeiro_router)\n"
        "app.include_router(bi_router)",
    ),
    (
        "    financeiro = perfil == 'Financeiro'",
        "    financeiro = perfil == 'Financeiro'\n"
        "    if method == 'GET' and path in (\n"
        "        '/bi/painel',\n"
        "        '/bi/lancamentos',\n"
        "        '/bi/manutencoes',\n"
        "    ):\n"
        "        return gestor",
    ),
]

if "app.include_router(bi_router)" in original:
    raise SystemExit("BI ja integrado. Nenhuma alteracao.")

novo = original

for antes, depois in alteracoes:
    if novo.count(antes) != 1:
        raise SystemExit(
            "Integracao bloqueada: ponto de insercao divergente."
        )

    novo = novo.replace(antes, depois, 1)

compile(novo, str(arquivo), "exec")

arquivo.write_text(novo, encoding="utf-8")

print("HAIZE BI V81 - ROTAS INTEGRADAS")
print("Acesso exclusivo da Controladoria.")
print("Nenhuma migracao ou escrita no Neon.")
