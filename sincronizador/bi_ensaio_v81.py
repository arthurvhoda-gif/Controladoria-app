
# -*- coding: utf-8 -*-
"""Homologacao local do HAIZE BI. Sem rede ou gravacao real."""

import importlib.util
import os
import sys

from copy import deepcopy
from pathlib import Path

# Protecao: vale exclusivamente para este processo.
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

REPO = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(REPO / "backend"))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from bi_v81 import (
    BIBase,
    BIVersao,
    criar_snapshot,
    validar_snapshot,
    persistir_ensaio,
    carregar_ultima,
    painel,
    filtrar,
)


def exigir(ok, codigo):
    if not ok:
        raise RuntimeError(codigo)


def main():
    pasta = (
        Path.home()
        / "Music"
        / "Sistema_Rateio"
        / "CONDOMÍNIOS"
    ).resolve(strict=True)

    spec = importlib.util.spec_from_file_location(
        "_bi_extrator_v81",
        REPO / "sincronizador"
        / "intelligence_executor_v80.py",
    )

    extrator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(extrator)

    r, a, n, sem, man, c = (
        extrator.extrair_local_com_cobertura(pasta)
    )

    snapshot = criar_snapshot(r, a, n, sem, man, c)
    dados = validar_snapshot(snapshot)

    exigir(len(dados["condominios"]) == len(n), "CADASTRO")
    exigir(len(dados["despesas"]) == len(r), "DESPESAS")
    exigir(len(dados["manutencoes"]) == len(a), "MANUTENCOES")

    print("OK 1/8: Extracao e integridade do snapshot.")

    engine = create_engine("sqlite:///:memory:")

    BIBase.metadata.create_all(engine)

    with Session(engine) as db:
        versao = persistir_ensaio(db, snapshot)
        versao_id = versao.id
        db.commit()

        exigir(
            db.query(BIVersao).count() == 1,
            "PERSISTENCIA",
        )

        print("OK 2/8: Persistencia isolada.")

        repetido = persistir_ensaio(db, snapshot)

        exigir(
            repetido.id == versao_id
            and db.query(BIVersao).count() == 1,
            "DUPLICIDADE",
        )

        print("OK 3/8: Reimportacao sem duplicidade.")

        base = carregar_ultima(db)

        inicio = min(
            x.competencia.strftime("%Y-%m") for x in r
        )

        fim = max(
            x.competencia.strftime("%Y-%m") for x in r
        )

        resultado = painel(base, inicio, fim)
        total = sum(x.valor_centavos for x in r)

        exigir(
            resultado["indicadores"]["total_centavos"] == total
            and resultado["indicadores"]["lancamentos"] == len(r),
            "TOTAL_DIVERGENTE",
        )

        print("OK 4/8: Total financeiro conciliado.")

        soma_condominios = sum(
            x["total_centavos"] or 0
            for x in resultado["por_condominio"]
        )

        soma_categorias = sum(
            x["total_centavos"] or 0
            for x in resultado["por_categoria"]
        )

        soma_mensal = sum(
            x["total_centavos"] or 0
            for x in resultado["mensal"]
        )

        exigir(
            soma_condominios == soma_categorias
            == soma_mensal == total,
            "AGRUPAMENTOS_DIVERGENTES",
        )

        print("OK 5/8: Agrupamentos conciliados.")

        from custos_importacao_v77 import chave_nome

        for i, nome in n.items():
            chave = chave_nome(nome)

            consulta = painel(
                base, inicio, fim, condominio=chave
            )

            linhas = [
                x for x in r if x.condominio_id == i
            ]

            exigir(
                consulta["indicadores"]["total_centavos"]
                == (sum(x.valor_centavos for x in linhas)
                    if linhas else None)
                and consulta["indicadores"]["lancamentos"]
                == len(linhas),
                "FILTRO_CONDOMINIO",
            )

        for categoria in set(x.categoria_chave for x in r):
            linhas, _, _ = filtrar(
                base, inicio, fim, categoria=categoria
            )

            exigir(
                sum(x["valor_centavos"] for x in linhas)
                == sum(
                    x.valor_centavos for x in r
                    if x.categoria_chave == categoria
                ),
                "FILTRO_CATEGORIA",
            )

        print("OK 6/8: Filtros financeiros conciliados.")

        vazio = painel(base, "2099-01", "2099-12")

        exigir(
            vazio["indicadores"]["total_centavos"] is None
            and not any(
                x["possui_dados"] for x in vazio["mensal"]
            ),
            "AUSENCIA_TRATADA_COMO_ZERO",
        )

        print("OK 7/8: Ausencia de dados preservada.")

        adulterado = deepcopy(snapshot)

        adulterado["dados"]["despesas"][0][
            "valor_centavos"
        ] += 1

        bloqueado = False

        try:
            validar_snapshot(adulterado)
        except ValueError:
            bloqueado = True

        exigir(bloqueado, "ADULTERACAO_NAO_DETECTADA")

        print("OK 8/8: Adulteracao detectada.")

        print("\n=== RESULTADO HAIZE BI V81 ===")
        print("Condominios:", len(n))
        print("Lancamentos:", len(r))
        print("Categorias:", len(resultado["por_categoria"]))
        print("Manutencoes:", len(a))
        print("Total centavos:", total)
        print("Nao classificados na base:",
              man["nao_classificados_excluidos"])
        print("Grupos candidatos na base:",
              len(c["candidatos_duplicidade"]))
        print("Primeira competencia:", inicio)
        print("Ultima competencia:", fim)

        print("\nHOMOLOGACAO BI V81: 8/8 OK")
        print("SEM NEON - SEM EMAIL - SEM ALTERAR PLANILHAS")

    engine.dispose()


if __name__ == "__main__":
    main()
