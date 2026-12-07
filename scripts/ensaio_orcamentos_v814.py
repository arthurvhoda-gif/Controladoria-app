
# -*- coding: utf-8 -*-
"""Homologacao de orcamentos em banco isolado."""

import os
import sys
import secrets
import tempfile

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(REPO / "backend"))


def main():
    with tempfile.TemporaryDirectory(
        prefix="HAIZE_ORCAMENTOS_TESTE_"
    ) as tmp:

        pasta = Path(tmp).resolve()

        os.environ.update({
            "DATABASE_URL": "sqlite:///" + (
                pasta / "orcamentos.sqlite3"
            ).as_posix(),

            "AUTH_SECRET_KEY": secrets.token_hex(48),

            "ENABLE_CHECKLIST_EMAILS": "false",
            "PUSH_AUTO_QUEUE_ENABLED": "false",
            "PUSH_AUTO_DISPATCH_ENABLED": "false",
            "PUSH_TESTS_ENABLED": "false",

            "HAIZE_STORAGE_MODE": "local",
            "HAIZE_STORAGE_URL": "",
            "HAIZE_STORAGE_SECRET": "",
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
    from fastapi.testclient import TestClient

    from database import engine, SessionLocal

    import models
    import auth_utils

    from main import app

    from bi_v81 import (
        BIBase,
        BIVersao,
        VERSAO,
        assinatura,
    )

    from bi_orcamentos_v814 import BIOrcamentoRevisao

    assert engine.dialect.name == "sqlite"

    BIBase.metadata.create_all(engine)

    def despesa(i, condo, cat, nome, data, valor):
        return {
            "id_origem": str(i),
            "condominio": condo,
            "categoria_chave": cat,
            "categoria": nome,
            "data": data,
            "competencia": data[:7],
            "descricao": "Despesa ficticia",
            "valor_centavos": valor,
        }

    dados = {
        "versao": VERSAO,
        "referencia": "2026-12-07",
        "origem": "planilhas_financeiras",
        "fechamento_confirmado": False,

        "condominios": [
            {"chave": "alfa", "nome": "Alfa"},
            {"chave": "beta", "nome": "Beta"},
        ],

        "despesas": [
            despesa(
                1, "alfa", "energia",
                "Energia", "2026-01-10", 80000
            ),
            despesa(
                2, "alfa", "manutencao",
                "Manutencao", "2026-01-15", 120000
            ),
            despesa(
                3, "alfa", "agua",
                "Agua", "2026-02-10", 30000
            ),
            despesa(
                4, "beta", "energia",
                "Energia", "2026-01-10", 90000
            ),
        ],

        "manutencoes": [],

        "cobertura_mensal": [
            {
                "condominio": "alfa",
                "mes": "2026-01",
                "classificacao": "nao_classificado",
                "registros": 3,
            }
        ],

        "duplicidades_candidatas": [],
        "datas_invalidas": 0,
        "datas_futuras": 0,
    }

    versao = assinatura(dados)

    tokens = {}

    with SessionLocal() as db:
        for perfil in (
            "Controladoria",
            "Solicitante",
            "Financeiro",
            "Checklist",
        ):
            u = models.Usuario(
                nome="Ensaio " + perfil,

                email=(
                    perfil.lower() + "@teste.invalid"
                ),

                senha=auth_utils.hash_password(
                    secrets.token_hex(24)
                ),

                perfil=perfil,
            )

            db.add(u)
            db.flush()

            tokens[perfil] = auth_utils.create_token(u)

        db.add(BIVersao(
            sha256=versao,
            referencia=dados["referencia"],
            dados=dados,
        ))

        db.commit()

    cliente = TestClient(app)

    def headers(perfil="Controladoria"):
        return {
            "Authorization": f"Bearer {tokens[perfil]}"
        }

    rota = "/bi/orcamentos"

    def consultar(condominio="alfa"):
        r = cliente.get(
            rota,
            params={
                "condominio": condominio,
                "ano": 2026,
            },
            headers=headers(),
        )

        assert r.status_code == 200, r.text

        return r.json()["orcamento"]

    def salvar(
        meses,
        condominio="alfa",
        perfil="Controladoria",
        base=versao,
    ):
        return cliente.post(
            rota,

            headers=headers(perfil),

            json={
                "condominio": condominio,
                "ano": 2026,
                "versao_base": base,
                "meses": meses,
            },
        )

    def mes(numero, revisao, valores):
        return {
            "mes": numero,
            "revisao_esperada": revisao,
            "valores": valores,
        }

    # 1. Ausencia de orcamento nao representa zero.

    inicial = consultar()

    assert len(inicial["meses"]) == 12

    assert (
        inicial["indicadores"]["orcado_centavos"]
        is None
    )

    assert (
        inicial["indicadores"]["realizado_centavos"]
        == 230000
    )

    assert inicial["fechamento_confirmado"] is False

    print("OK 1/12: Ausencia de orcamento e base parcial.")

    # 2. Cadastro mensal.

    valores = {
        "energia": 100000,
        "manutencao": 100000,
        "agua": 50000,
    }

    r = salvar([mes(1, 0, valores)])

    assert r.status_code == 200, r.text
    assert r.json()["meses_alterados"] == 1

    janeiro = consultar()["meses"][0]

    assert janeiro["revisao"] == 1
    assert janeiro["possui_orcamento"]

    print("OK 2/12: Cadastro de orcamento mensal.")

    # 3. Comparacao por categoria.

    categorias = {
        x["chave"]: x
        for x in janeiro["categorias"]
    }

    assert categorias["energia"][
        "saldo_observado_centavos"
    ] == 20000

    assert categorias["manutencao"][
        "saldo_observado_centavos"
    ] == -20000

    assert categorias["manutencao"][
        "situacao"
    ] == "acima"

    print("OK 3/12: Saldos positivos e negativos.")

    # 4. Ausencia de despesas nao gera falsa economia.

    assert categorias["agua"][
        "realizado_centavos"
    ] is None

    assert categorias["agua"][
        "saldo_observado_centavos"
    ] is None

    indicadores = janeiro["indicadores"]

    assert indicadores["orcado_centavos"] == 250000

    assert indicadores[
        "orcado_comparavel_centavos"
    ] == 200000

    assert indicadores[
        "realizado_comparavel_centavos"
    ] == 200000

    assert indicadores[
        "saldo_observado_centavos"
    ] == 0

    assert indicadores["consumo_percentual"] == 100

    print("OK 4/12: Comparacao com cobertura equivalente.")

    # 5. Replicacao para outros meses.

    r = salvar([
        mes(2, 0, valores),
        mes(3, 0, valores),
    ])

    assert r.status_code == 200, r.text
    assert r.json()["meses_alterados"] == 2

    anual = consultar()["indicadores"]

    assert anual["meses_com_orcamento"] == 3
    assert anual["orcado_centavos"] == 750000

    print("OK 5/12: Replicacao e total anual.")

    # 6. Edicao e historico.

    r = salvar([
        mes(1, 1, {
            **valores, "energia": 110000
        })
    ])

    assert r.status_code == 200, r.text

    janeiro = consultar()["meses"][0]

    assert janeiro["revisao"] == 2

    r = cliente.get(
        rota + "/historico",
        params={
            "condominio": "alfa",
            "ano": 2026,
            "mes": 1,
        },
        headers=headers(),
    )

    assert r.status_code == 200, r.text

    h = r.json()

    assert h["total"] == 2

    assert h["itens"][0]["revisao"] == 2

    assert h["itens"][1]["valores"][
        "energia"
    ] == 100000

    assert h["itens"][0]["autor"] == (
        "Ensaio Controladoria"
    )

    print("OK 6/12: Historico e autoria preservados.")

    # 7. Conflitos nao podem sobrescrever orcamentos.

    r = salvar([mes(1, 1, valores)])

    assert r.status_code == 409, r.text

    assert consultar()["meses"][0]["revisao"] == 2

    print("OK 7/12: Revisao desatualizada bloqueada.")

    # 8. Lote com conflito nao salva parcialmente.

    r = salvar([
        mes(4, 0, valores),
        mes(1, 0, valores),
    ])

    assert r.status_code == 409, r.text

    assert consultar()["meses"][3]["revisao"] == 0

    print("OK 8/12: Lote atomico sem gravacao parcial.")

    # 9. Dados invalidos e base desatualizada.

    for invalido in (
        {"energia": -1},
        {"energia": 100.50},
        {"energia": "100"},
        {"energia": True},
        {"categoria_inexistente": 1000},
    ):
        r = salvar([mes(4, 0, invalido)])
        assert r.status_code == 422, r.text

    r = salvar(
        [mes(4, 0, valores)],
        base="0" * 64,
    )

    assert r.status_code == 409, r.text

    print("OK 9/12: Validacao de valores e versao.")

    # 10. Zero explicito e diferente de ausencia.

    r = salvar([
        mes(1, 2, {
            "energia": 0,
            "manutencao": 100000,
        })
    ])

    assert r.status_code == 200, r.text

    janeiro = consultar()["meses"][0]

    energia = next(
        c for c in janeiro["categorias"]
        if c["chave"] == "energia"
    )

    assert energia["orcado_centavos"] == 0
    assert energia["situacao"] == "acima"
    assert energia["consumo_percentual"] is None

    print("OK 10/12: Orcamento zero sem divisao invalida.")

    # 11. Isolamento entre condominios.

    beta = consultar("beta")

    assert beta["indicadores"]["orcado_centavos"] is None

    assert beta["indicadores"][
        "realizado_centavos"
    ] == 90000

    assert consultar()["meses"][0][
        "registros_nao_classificados"
    ] == 3

    print("OK 11/12: Isolamento e qualidade dos dados.")

    # 12. Seguranca das rotas.

    assert cliente.get(
        rota, params={"ano": 2026}
    ).status_code == 401

    for perfil in (
        "Solicitante", "Financeiro", "Checklist"
    ):
        r = cliente.get(
            rota,
            params={
                "condominio": "alfa",
                "ano": 2026,
            },
            headers=headers(perfil),
        )

        assert r.status_code == 403

        r = salvar(
            [mes(4, 0, valores)],
            perfil=perfil,
        )

        assert r.status_code == 403

        r = cliente.get(
            rota + "/historico",
            params={
                "condominio": "alfa",
                "ano": 2026,
                "mes": 1,
            },
            headers=headers(perfil),
        )

        assert r.status_code == 403

    with SessionLocal() as db:
        assert db.query(
            BIOrcamentoRevisao
        ).count() == 5

    print("OK 12/12: Acesso restrito e gravacoes conciliadas.")

    cliente.close()
    engine.dispose()

    print()
    print("ORCAMENTOS V81.4: 12/12 APROVADOS")
    print("SEM NEON - SEM EMAIL - DADOS FICTICIOS")


if __name__ == "__main__":
    main()
