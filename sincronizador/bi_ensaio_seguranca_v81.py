
# -*- coding: utf-8 -*-
"""Ensaio integrado de publicacao e autorizacao do BI."""

import importlib.util
import os
import secrets
import sys
import tempfile

from copy import deepcopy
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(REPO / "backend"))

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from bi_v81 import (
    BIBase,
    BIVersao,
    criar_snapshot,
    assinatura,
)

from bi_sincronizacao_v81 import (
    validar_publicacao,
    publicar_snapshot,
    verificar_transicao,
)


def exigir(ok, codigo):
    if not ok:
        raise RuntimeError(codigo)


def bloqueado(funcao, codigo):
    try:
        funcao()
    except ValueError as erro:
        exigir(str(erro) == codigo, "ERRO_INESPERADO")
        return

    raise RuntimeError("PROTECAO_FALHOU:" + codigo)


def main():
    pasta = (
        Path.home()
        / "Music"
        / "Sistema_Rateio"
        / "CONDOMÍNIOS"
    ).resolve(strict=True)

    spec = importlib.util.spec_from_file_location(
        "_extrator_bi_seguranca",
        REPO / "sincronizador"
        / "intelligence_executor_v80.py",
    )

    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)

    r, a, n, sem, man, c = (
        modulo.extrair_local_com_cobertura(pasta)
    )

    snapshot = criar_snapshot(r, a, n, sem, man, c)
    dados = validar_publicacao(snapshot)

    print("OK 1/9: Cobertura e valores reconciliados.")

    engine = create_engine("sqlite:///:memory:")
    BIBase.metadata.create_all(engine)

    with Session(engine) as db:
        primeira = publicar_snapshot(
            db, snapshot, ensaio=True
        )

        db.commit()

        exigir(
            primeira["estado"] == "NOVA_VERSAO"
            and db.query(BIVersao).count() == 1,
            "PRIMEIRA_PUBLICACAO",
        )

        print("OK 2/9: Primeira publicacao isolada.")

        segunda = publicar_snapshot(
            db, snapshot, ensaio=True
        )

        exigir(
            segunda["estado"] == "SEM_ALTERACOES"
            and db.query(BIVersao).count() == 1,
            "REPUBLICACAO",
        )

        print("OK 3/9: Repeticao sem duplicidade.")

        bloqueado(
            lambda: publicar_snapshot(db, snapshot),
            "BI_POSTGRESQL_OBRIGATORIO",
        )

        print("OK 4/9: Destino incorreto bloqueado.")

        incompleto = deepcopy(dados)
        incompleto["despesas"].pop()

        bloqueado(
            lambda: verificar_transicao(
                dados, incompleto
            ),
            "BI_AUSENCIAS_EXIGEM_CONCILIACAO",
        )

        print("OK 5/9: Desaparecimento bloqueado.")

        antigo = deepcopy(dados)
        antigo["referencia"] = "2000-01-01"

        bloqueado(
            lambda: verificar_transicao(
                dados, antigo
            ),
            "BI_BASE_ANTIGA",
        )

        print("OK 6/9: Base antiga bloqueada.")

        alterado = deepcopy(snapshot)

        alterado["dados"]["despesas"][0][
            "valor_centavos"
        ] += 100

        # Recalcula a assinatura para testar tambem
        # a conciliacao financeira independente.
        alterado["sha256"] = assinatura(
            alterado["dados"]
        )

        bloqueado(
            lambda: validar_publicacao(alterado),
            "BI_COBERTURA_FINANCEIRA_DIVERGENTE",
        )

        print("OK 7/9: Inconsistencia financeira bloqueada.")

    engine.dispose()

    with tempfile.TemporaryDirectory(
        prefix="HAIZE_BI_V81_"
    ) as tmp:
        destino = Path(tmp)

        os.environ["DATABASE_URL"] = (
            "sqlite:///"
            + (destino / "ensaio.sqlite3").as_posix()
        )

        os.environ["AUTH_SECRET_KEY"] = (
            secrets.token_hex(48)
        )

        os.environ["ENABLE_CHECKLIST_EMAILS"] = "false"
        os.environ["PUSH_AUTO_QUEUE_ENABLED"] = "false"
        os.environ["PUSH_AUTO_DISPATCH_ENABLED"] = "false"
        os.environ["PUSH_TESTS_ENABLED"] = "false"

        anterior = Path.cwd()
        os.chdir(destino)

        try:
            from fastapi.testclient import TestClient

            import auth_utils
            import models

            from database import engine, SessionLocal
            from main import app

            BIBase.metadata.create_all(engine)

            tokens = {}

            with SessionLocal() as db:
                for perfil in (
                    "Controladoria",
                    "Solicitante",
                    "Financeiro",
                    "Checklist",
                ):
                    usuario = models.Usuario(
                        nome="Ensaio " + perfil,
                        email=perfil.lower() + "@teste.invalid",
                        senha=auth_utils.hash_password(
                            secrets.token_hex(24)
                        ),
                        perfil=perfil,
                    )

                    db.add(usuario)
                    db.flush()

                    tokens[perfil] = (
                        auth_utils.create_token(usuario)
                    )

                # Carga exclusiva no banco descartavel.
                db.add(BIVersao(
                    sha256=snapshot["sha256"],
                    referencia=dados["referencia"],
                    dados=dados,
                ))

                db.commit()

            cliente = TestClient(app)

            rotas = [
                "/bi/painel",
                "/bi/lancamentos",
                "/bi/manutencoes",
            ]

            for rota in rotas:
                exigir(
                    cliente.get(rota).status_code == 401,
                    "BI_ACESSO_ANONIMO",
                )

                for perfil in (
                    "Solicitante",
                    "Financeiro",
                    "Checklist",
                ):
                    resposta = cliente.get(
                        rota,
                        headers={
                            "Authorization":
                            "Bearer " + tokens[perfil]
                        },
                    )

                    exigir(
                        resposta.status_code == 403,
                        "BI_ACESSO_INDEVIDO",
                    )

            print("OK 8/9: Perfis nao autorizados bloqueados.")

            headers = {
                "Authorization":
                "Bearer " + tokens["Controladoria"]
            }

            respostas = [
                cliente.get(rota, headers=headers)
                for rota in rotas
            ]

            exigir(
                all(x.status_code == 200 for x in respostas),
                "BI_CONTROLADORIA",
            )

            exigir(
                respostas[0].json()["indicadores"][
                    "total_centavos"
                ] == sum(x.valor_centavos for x in r),
                "BI_API_TOTAL",
            )

            exigir(
                respostas[1].json()["total"] == len(r),
                "BI_API_LANCAMENTOS",
            )

            exigir(
                len(respostas[2].json()["itens"]) == len(a),
                "BI_API_MANUTENCOES",
            )

            exigir(
                cliente.post(
                    "/bi/painel", headers=headers
                ).status_code == 403,
                "BI_ESCRITA_HTTP",
            )

            print("OK 9/9: API real e Controladoria validadas.")

            cliente.close()
            engine.dispose()

        finally:
            os.chdir(anterior)

    print("\nHOMOLOGACAO SEGURANCA BI V81: 9/9 OK")
    print("SEM NEON - SEM EMAIL - SEM ALTERAR PLANILHAS")


if __name__ == "__main__":
    main()
