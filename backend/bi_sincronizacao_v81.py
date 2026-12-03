
# -*- coding: utf-8 -*-
"""Publicacao versionada e protegida do HAIZE BI V81."""

from collections import defaultdict
from datetime import date

from sqlalchemy import text

from bi_v81 import (
    BIVersao,
    assinatura,
    validar_snapshot,
    exigir,
)

ROLE = "haize_bi_v81_sync"
HOST = "ep-curly-art-acr8jc4w.sa-east-1.aws.neon.tech"
BANCO = "neondb"


def validar_publicacao(snapshot):
    dados = validar_snapshot(snapshot)

    referencia = date.fromisoformat(dados["referencia"])

    exigir(
        referencia <= date.today(),
        "BI_REFERENCIA_FUTURA",
    )

    exigir(
        dados["fechamento_confirmado"] is False,
        "BI_FECHAMENTO_NAO_COMPROVADO",
    )

    nomes = {
        c["chave"]
        for c in dados["condominios"]
    }

    exigir(
        len(nomes) == 10,
        "BI_CADASTRO_INCOMPLETO",
    )

    manifesto = dados["manifesto"]

    exigir(
        len(manifesto["arquivos"]) == len(nomes),
        "BI_MANIFESTO_INCOMPLETO",
    )

    exigir(
        len(dados["despesas"])
        == manifesto["lancamentos_validados"],
        "BI_CONTAGEM_DIVERGENTE",
    )

    exigir(
        0 < len(dados["despesas"]) <= 50000,
        "BI_LIMITE_LANCAMENTOS",
    )

    grupos = defaultdict(
        lambda: {
            "registros": 0,
            "positivos": 0,
            "negativos": 0,
            "zeros": 0,
            "positivos_centavos": 0,
            "negativos_centavos": 0,
            "valor_invalido": 0,
        }
    )

    for r in dados["despesas"]:
        exigir(
            date.fromisoformat(r["data"]) <= referencia,
            "BI_DESPESA_FUTURA",
        )

        g = grupos[
            r["condominio"],
            r["competencia"],
        ]

        v = r["valor_centavos"]

        g["registros"] += 1

        if v > 0:
            g["positivos"] += 1
            g["positivos_centavos"] += v
        elif v < 0:
            g["negativos"] += 1
            g["negativos_centavos"] += v
        else:
            g["zeros"] += 1

    conferidos = set()
    vistos = set()
    pendentes = 0

    for linha in dados["cobertura_mensal"]:
        exigir(
            linha["condominio"] in nomes,
            "BI_COBERTURA_CONDOMINIO",
        )

        status = linha["classificacao"]

        exigir(
            status in (
                "classificado",
                "nao_classificado",
            ),
            "BI_CLASSIFICACAO_INVALIDA",
        )

        chave = (
            linha["condominio"],
            linha["mes"],
            status,
        )

        exigir(
            chave not in vistos,
            "BI_COBERTURA_DUPLICADA",
        )

        vistos.add(chave)

        if status == "nao_classificado":
            pendentes += linha["registros"]
            continue

        chave = chave[:2]

        exigir(
            chave in grupos,
            "BI_COBERTURA_SEM_LANCAMENTOS",
        )

        for campo, valor in grupos[chave].items():
            exigir(
                linha[campo] == valor,
                "BI_COBERTURA_FINANCEIRA_DIVERGENTE",
            )

        conferidos.add(chave)

    exigir(
        conferidos == set(grupos),
        "BI_COBERTURA_INCOMPLETA",
    )

    exigir(
        pendentes
        == manifesto["nao_classificados_excluidos"],
        "BI_PENDENCIAS_DIVERGENTES",
    )

    for item in dados["manutencoes"]:
        exigir(
            item["condominio"] in nomes,
            "BI_MANUTENCAO_CONDOMINIO",
        )

    return dados


def chaves_despesas(dados):
    return {
        (r["condominio"], r["id_origem"])
        for r in dados["despesas"]
    }


def assinatura_conteudo(dados):
    conteudo = dict(dados)
    conteudo.pop("referencia", None)
    return assinatura(conteudo)


def verificar_transicao(anterior, novo):
    exigir(
        novo["referencia"] >= anterior["referencia"],
        "BI_BASE_ANTIGA",
    )

    anteriores = chaves_despesas(anterior)
    atuais = chaves_despesas(novo)

    ausentes = anteriores - atuais

    exigir(
        not ausentes,
        "BI_AUSENCIAS_EXIGEM_CONCILIACAO",
    )

    return {
        "novos": len(atuais - anteriores),
        "preservados": len(atuais & anteriores),
        "ausentes": len(ausentes),
    }


def verificar_ambiente(db, *, ensaio):
    bind = db.get_bind()

    if ensaio:
        exigir(
            bind.dialect.name == "sqlite"
            and bind.url.database == ":memory:",
            "BI_ENSAIO_FORA_DO_SQLITE",
        )
        return

    exigir(
        bind.dialect.name == "postgresql",
        "BI_POSTGRESQL_OBRIGATORIO",
    )

    exigir(
        bind.url.host == HOST
        and bind.url.database == BANCO
        and bind.url.username == ROLE,
        "BI_DESTINO_NAO_AUTORIZADO",
    )

    exigir(
        bind.url.query.get("sslmode") == "verify-full"
        and bool(bind.url.query.get("sslrootcert")),
        "BI_TLS_NAO_VERIFICADO",
    )

    banco, usuario, sessao = db.execute(text(
        "SELECT current_database(), "
        "current_user, session_user"
    )).one()

    exigir(
        banco == BANCO
        and usuario == ROLE
        and sessao == ROLE,
        "BI_IDENTIDADE_INVALIDA",
    )

    # O Neon termina TLS no proxy.
    # Verifica a conexao efetiva do cliente PostgreSQL.
    driver = db.connection().connection.driver_connection

    parametros = driver.get_dsn_parameters()

    exigir(
        parametros.get("sslmode") == "verify-full"
        and bool(parametros.get("sslrootcert")),
        "BI_DRIVER_TLS_NAO_VERIFICADO",
    )

    exigir(
        driver.info.ssl_in_use is True,
        "BI_CONEXAO_SEM_TLS",
    )

    # Serializa publicacoes simultaneas.
    db.execute(text(
        "SELECT pg_advisory_xact_lock(8102026)"
    ))


def publicar_snapshot(db, snapshot, *, ensaio=False):
    dados = validar_publicacao(snapshot)

    verificar_ambiente(db, ensaio=ensaio)

    ultima = (
        db.query(BIVersao)
        .order_by(BIVersao.id.desc())
        .first()
    )

    if ultima is not None:
        anterior = validar_publicacao({
            "sha256": ultima.sha256,
            "dados": ultima.dados,
        })

        transicao = verificar_transicao(
            anterior, dados
        )

        if (
            assinatura_conteudo(anterior)
            == assinatura_conteudo(dados)
        ):
            return {
                "estado": "SEM_ALTERACOES",
                "versao_id": ultima.id,
                **transicao,
            }
    else:
        transicao = {
            "novos": len(dados["despesas"]),
            "preservados": 0,
            "ausentes": 0,
        }

    repetida = (
        db.query(BIVersao)
        .filter_by(sha256=snapshot["sha256"])
        .first()
    )

    exigir(
        repetida is None,
        "BI_REPUBLICACAO_DE_VERSAO_ANTIGA",
    )

    versao = BIVersao(
        sha256=snapshot["sha256"],
        referencia=dados["referencia"],
        dados=dados,
    )

    db.add(versao)
    db.flush()

    return {
        "estado": "NOVA_VERSAO",
        "versao_id": versao.id,
        **transicao,
    }
