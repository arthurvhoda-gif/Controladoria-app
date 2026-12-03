
# -*- coding: utf-8 -*-
"""Homologacao operacional BI - banco descartavel."""

import os
import secrets
import sys
import tempfile

from datetime import date, datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(REPO / "backend"))


def main():
    with tempfile.TemporaryDirectory(
        prefix="HAIZE_BI_OPERACIONAL_"
    ) as tmp:

        pasta = Path(tmp).resolve()

        os.environ.update({
            "DATABASE_URL":
                "sqlite:///" + (
                    pasta / "bi_operacional.sqlite3"
                ).as_posix(),
            "AUTH_SECRET_KEY": secrets.token_hex(48),
            "ENABLE_CHECKLIST_EMAILS": "false",
            "PUSH_AUTO_QUEUE_ENABLED": "false",
            "PUSH_AUTO_DISPATCH_ENABLED": "false",
            "PUSH_TESTS_ENABLED": "false",
            "HAIZE_STORAGE_MODE": "local",
            "HAIZE_STORAGE_URL": "",
            "GAS_WEB_APP_URL": "",
            "HAIZE_SECRET": "",
            "RESEND_API_KEY": "",
            "AUTOMATION_SECRET": "",
        })

        anterior = Path.cwd()
        os.chdir(pasta)

        try:
            executar()
        finally:
            os.chdir(anterior)


def executar():
    import models
    import auth_utils

    from database import engine, SessionLocal
    from main import app

    assert engine.dialect.name == "sqlite"

    tokens = {}

    with SessionLocal() as db:
        for perfil in (
            "Controladoria",
            "Solicitante",
            "Financeiro",
            "Checklist",
        ):
            u = models.Usuario(
                nome=perfil,
                email=perfil.lower() + "@teste.invalid",
                senha=auth_utils.hash_password(
                    secrets.token_hex(24)
                ),
                perfil=perfil,
            )

            db.add(u)
            db.flush()

            tokens[perfil] = auth_utils.create_token(u)

        db.add_all([
            models.Condominio(
                id=1, nome="Condominio Alfa"
            ),
            models.Condominio(
                id=2, nome="Condominio Beta"
            ),
        ])

        db.flush()

        def sol(
            i, cid, fornecedor, status,
            aprovado, realizado, data_sol,
        ):
            db.add(models.Solicitacao(
                id=i,
                numero=f"TESTE-{i}",
                condominio=(
                    "Condominio Alfa"
                    if cid == 1
                    else "Condominio Beta"
                ),
                condominio_id=cid,
                categoria="Manutencao",
                fornecedor=fornecedor,
                descricao="Ensaio ficticio",
                solicitante="Ensaio",
                status=status,
                valor_aprovado=aprovado,
                valor_realizado=realizado,
                data=data_sol,
            ))

        sol(
            1, 1, "Fornecedor A", "Finalizada",
            1000, 800, "2026-08-01"
        )

        sol(
            2, 1, "Fornecedor B", "Aprovada",
            500, 0, "2026-08-02"
        )

        sol(
            3, 1, "Fornecedor A", "Aprovação pendente",
            999, 0, "2026-08-03"
        )

        sol(
            4, 1, "Fornecedor A", "Finalizada",
            200, 180, "2026-07-15"
        )

        sol(
            5, 2, "Fornecedor C", "Finalizada",
            100, 100, "2026-08-04"
        )

        db.flush()

        def lan(
            i, sid, tipo, valor,
            data_pagamento=None, estorno=None,
        ):
            db.add(models.FinanceiroLancamento(
                id=i,
                solicitacao_id=sid,
                tipo=tipo,
                valor_centavos=valor,
                data_pagamento=data_pagamento,
                estorno_de_id=estorno,
                chave_operacao=str(uuid4()),
                autor_nome="Ensaio",
                observacao="",
                criado_em=datetime(
                    2026, 8, 15, 15,
                    tzinfo=timezone.utc,
                ),
            ))

        lan(
            1, 1, "pagamento", 60000,
            date(2026, 8, 10)
        )

        lan(
            2, 4, "pagamento", 20000,
            date(2026, 7, 20)
        )

        lan(
            3, 4, "pagamento", 10000,
            date(2026, 8, 10)
        )

        lan(
            4, 4, "estorno", 20000,
            estorno=2
        )

        lan(
            5, 5, "pagamento", 5000,
            date(2026, 8, 10)
        )

        db.commit()

    cliente = TestClient(app)

    rota = "/bi/operacional"

    headers = {
        "Authorization":
            "Bearer " + tokens["Controladoria"]
    }

    filtros = {
        "inicio": "2026-08",
        "fim": "2026-08",
        "condominio_id": 1,
    }

    resposta = cliente.get(
        rota, headers=headers, params=filtros
    )

    assert resposta.status_code == 200, resposta.text

    dados = resposta.json()
    i = dados["indicadores"]

    assert i["solicitacoes"] == 3
    assert i["aprovadas"] == 2
    assert i["finalizadas"] == 1

    print("OK 1/8: Solicitacoes sem duplicidade.")

    assert i["aprovado_centavos"] == 150000
    assert i["realizado_centavos"] == 80000

    print("OK 2/8: Aprovados e realizados conciliados.")

    assert i["comparaveis"] == 1
    assert i["diferenca_centavos"] == 20000

    print("OK 3/8: Comparacao de compras finalizadas.")

    assert i["pagamentos_centavos"] == 70000
    assert i["estornos_centavos"] == 20000
    assert i["pago_liquido_centavos"] == 50000

    print("OK 4/8: Pagamentos e estornos por competencia.")

    resposta = cliente.get(
        rota,
        headers=headers,
        params={
            **filtros,
            "fornecedor": "fornecedor a",
        },
    )

    assert resposta.status_code == 200

    i = resposta.json()["indicadores"]

    assert i["solicitacoes"] == 2
    assert i["aprovado_centavos"] == 100000
    assert i["pago_liquido_centavos"] == 50000

    print("OK 5/8: Filtro de fornecedor conciliado.")

    resposta = cliente.get(
        rota,
        headers=headers,
        params={
            **filtros,
            "condominio_id": 2,
        },
    )

    assert resposta.status_code == 200

    i = resposta.json()["indicadores"]

    assert i["solicitacoes"] == 1
    assert i["pago_liquido_centavos"] == 5000

    print("OK 6/8: Filtro de condominio conciliado.")

    resposta = cliente.get(
        rota,
        headers=headers,
        params={
            "inicio": "2099-01",
            "fim": "2099-12",
        },
    )

    assert resposta.status_code == 200
    assert resposta.json()["indicadores"]["solicitacoes"] == 0
    assert resposta.json()["indicadores"]["pagamentos"] == 0
    assert resposta.json()["criterios"]["historico_somado"] is False

    print("OK 7/8: Periodo vazio e fontes independentes.")

    assert cliente.get(rota).status_code == 401

    for perfil in (
        "Solicitante",
        "Financeiro",
        "Checklist",
    ):
        assert cliente.get(
            rota,
            headers={
                "Authorization":
                    "Bearer " + tokens[perfil]
            },
        ).status_code == 403

    print("OK 8/8: Acesso operacional restrito.")

    cliente.close()
    engine.dispose()

    print("\nHOMOLOGACAO OPERACIONAL BI V81: 8/8 OK")
    print("SEM NEON - SEM EMAIL - DADOS FICTICIOS")


if __name__ == "__main__":
    main()
