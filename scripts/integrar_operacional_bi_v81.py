
# -*- coding: utf-8 -*-
"""Integra a analise operacional ao HAIZE BI."""

from pathlib import Path

repo = Path(__file__).resolve().parents[1]

main = repo / "backend" / "main.py"
painel = repo / "frontend" / "src" / "HaizeBI.jsx"

m = main.read_text(encoding="utf-8")
f = painel.read_text(encoding="utf-8")


def trocar(texto, antes, depois):
    if texto.count(antes) != 1:
        raise RuntimeError(
            "Ponto de integracao divergente: " + antes
        )

    return texto.replace(antes, depois, 1)


if "import bi_operacional_v81" in m:
    raise SystemExit("BI operacional ja integrado.")

m = trocar(
    m,
    "from bi_v81 import router as bi_router",
    "from bi_v81 import router as bi_router\n"
    "import bi_operacional_v81",
)

m = trocar(
    m,
    "        '/bi/manutencoes',",
    "        '/bi/manutencoes',\n"
    "        '/bi/operacional',",
)

f = trocar(
    f,
    "import './HaizeBI.css'",
    "import HaizeBIOperacional from './HaizeBIOperacional'\n"
    "import './HaizeBI.css'",
)

f = trocar(
    f,
    "      </>}\n    </div>\n  )\n}",
    "      </>}\n\n"
    "      <HaizeBIOperacional apiUrl={apiUrl} token={token} />\n"
    "    </div>\n  )\n}",
)

compile(m, str(main), "exec")

main.write_text(m, encoding="utf-8")
painel.write_text(f, encoding="utf-8")

print("HAIZE BI OPERACIONAL INTEGRADO")
print("Acesso exclusivo da Controladoria.")
print("Nenhuma alteracao no banco oficial.")
