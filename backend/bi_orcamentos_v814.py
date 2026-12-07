
# -*- coding: utf-8 -*-
"""HAIZE BI V81.4 - Controle orcamentario auditavel."""

from collections import defaultdict
from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import (
    Column, Integer, String, DateTime, JSON,
    UniqueConstraint, CheckConstraint, func, and_,
)
from sqlalchemy.exc import IntegrityError

from bi_v81 import (
    BIBase,
    router,
    sessao,
    autorizar,
    carregar_ultima,
    assinatura,
)


# ==================================================
# ARMAZENAMENTO COM HISTORICO DE REVISOES
# ==================================================

class BIOrcamentoRevisao(BIBase):
    __tablename__ = "bi_orcamentos_revisoes_v814"

    id = Column(Integer, primary_key=True)

    condominio = Column(String(250), nullable=False)
    competencia = Column(String(7), nullable=False)
    revisao = Column(Integer, nullable=False)

    valores = Column(JSON, nullable=False)
    nomes = Column(JSON, nullable=False)

    autor_id = Column(Integer, nullable=False)
    autor_nome = Column(String(250), nullable=False)

    criado_em = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint(
            "condominio",
            "competencia",
            "revisao",
            name="uq_bi_orcamento_revisao_v814",
        ),
        CheckConstraint(
            "revisao > 0",
            name="ck_bi_orcamento_revisao_v814",
        ),
    )


Centavos = Annotated[
    int,
    Field(strict=True, ge=0, le=100_000_000_000)
]


class OrcamentoMes(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mes: int = Field(strict=True, ge=1, le=12)

    revisao_esperada: int = Field(
        strict=True, ge=0
    )

    valores: dict[str, Centavos] = Field(
        max_length=200
    )


class SalvarOrcamentos(BaseModel):
    model_config = ConfigDict(extra="forbid")

    condominio: str = Field(
        min_length=1, max_length=250
    )

    ano: int = Field(strict=True, ge=2000, le=2100)

    versao_base: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    meses: list[OrcamentoMes] = Field(
        min_length=1, max_length=12
    )


# ==================================================
# CATALOGOS DA BASE HISTORICA
# ==================================================

def catalogos(dados):
    condominios = {
        c["chave"]: c["nome"]
        for c in dados["condominios"]
    }

    categorias = {}

    for r in dados["despesas"]:
        categorias.setdefault(
            r["categoria_chave"],
            r["categoria"],
        )

    return condominios, categorias


def validar_condominio(condominios, condominio):
    if condominio not in condominios:
        raise HTTPException(
            422,
            detail="Condomínio inválido.",
        )


def ultimas_revisoes(db, condominio, ano):
    T = BIOrcamentoRevisao

    ultimas = (
        db.query(
            T.competencia.label("competencia"),
            func.max(T.revisao).label("revisao"),
        )
        .filter(
            T.condominio == condominio,
            T.competencia >= f"{ano:04d}-01",
            T.competencia <= f"{ano:04d}-12",
        )
        .group_by(T.competencia)
        .subquery()
    )

    registros = (
        db.query(T)
        .join(
            ultimas,
            and_(
                T.competencia == ultimas.c.competencia,
                T.revisao == ultimas.c.revisao,
            )
        )
        .filter(T.condominio == condominio)
        .all()
    )

    return {
        r.competencia: r for r in registros
    }


# ==================================================
# CALCULO DO ORCADO X REALIZADO
# ==================================================

def percentual(realizado, orcado):
    if (
        realizado is None
        or orcado is None
        or orcado <= 0
    ):
        return None

    return round(realizado * 100 / orcado, 2)


def soma_presente(valores):
    presentes = [
        v for v in valores if v is not None
    ]

    return sum(presentes) if presentes else None


def resumir(linhas):
    comparaveis = [
        r for r in linhas
        if r["orcado_centavos"] is not None
        and r["realizado_centavos"] is not None
    ]

    orcado_comparavel = soma_presente(
        r["orcado_centavos"]
        for r in comparaveis
    )

    realizado_comparavel = soma_presente(
        r["realizado_centavos"]
        for r in comparaveis
    )

    saldo = (
        orcado_comparavel - realizado_comparavel
        if comparaveis else None
    )

    return {
        "orcado_centavos": soma_presente(
            r["orcado_centavos"] for r in linhas
        ),

        "realizado_centavos": soma_presente(
            r["realizado_centavos"] for r in linhas
        ),

        "orcado_comparavel_centavos":
            orcado_comparavel,

        "realizado_comparavel_centavos":
            realizado_comparavel,

        "saldo_observado_centavos": saldo,

        "consumo_percentual": percentual(
            realizado_comparavel,
            orcado_comparavel,
        ),

        "comparaveis": len(comparaveis),

        "despesas_sem_orcamento": sum(
            r["orcado_centavos"] is None
            and r["realizado_centavos"] is not None
            for r in linhas
        ),

        "orcados_sem_lancamentos": sum(
            r["orcado_centavos"] is not None
            and r["realizado_centavos"] is None
            for r in linhas
        ),
    }


def calcular_orcamentos(
    dados, condominio, ano, revisoes
):
    condominios, categorias = catalogos(dados)

    validar_condominio(
        condominios, condominio
    )

    # Preserva nomes de categorias anteriormente
    # orcadas, mesmo se desaparecerem da base atual.

    for registro in revisoes.values():
        for chave, nome in registro.nomes.items():
            categorias.setdefault(chave, nome)

    despesas = defaultdict(
        lambda: defaultdict(list)
    )

    for r in dados["despesas"]:
        if (
            r["condominio"] == condominio
            and r["competencia"].startswith(
                f"{ano:04d}-"
            )
        ):
            despesas[r["competencia"]][
                r["categoria_chave"]
            ].append(r["valor_centavos"])

    pendencias = defaultdict(int)

    for r in dados["cobertura_mensal"]:
        if (
            r["condominio"] == condominio
            and r["mes"].startswith(f"{ano:04d}-")
            and r["classificacao"] == "nao_classificado"
        ):
            pendencias[r["mes"]] += r["registros"]

    meses = []
    linhas_anuais = []

    for mes in range(1, 13):
        competencia = f"{ano:04d}-{mes:02d}"

        registro = revisoes.get(competencia)

        valores = (
            registro.valores if registro else {}
        )

        linhas = []

        for chave, nome in sorted(
            categorias.items(),
            key=lambda x: x[1].casefold(),
        ):
            orcado = valores.get(chave)

            lancamentos = despesas[
                competencia
            ].get(chave, [])

            realizado = (
                sum(lancamentos)
                if lancamentos else None
            )

            saldo = (
                orcado - realizado
                if orcado is not None
                and realizado is not None
                else None
            )

            if orcado is None:
                situacao = "sem_orcamento"

            elif realizado is None:
                situacao = "sem_lancamentos"

            elif realizado > orcado:
                situacao = "acima"

            elif (
                orcado > 0
                and realizado * 100 >= orcado * 90
            ):
                situacao = "atencao"

            else:
                situacao = "abaixo_observado"

            linhas.append({
                "chave": chave,
                "nome": nome,
                "orcado_centavos": orcado,
                "realizado_centavos": realizado,
                "saldo_observado_centavos": saldo,
                "consumo_percentual": percentual(
                    realizado, orcado
                ),
                "lancamentos": len(lancamentos),
                "situacao": situacao,
            })

        linhas_anuais.extend(linhas)

        meses.append({
            "mes": mes,
            "competencia": competencia,

            "revisao": (
                registro.revisao if registro else 0
            ),

            "possui_orcamento": bool(valores),

            "categorias": linhas,
            "indicadores": resumir(linhas),

            "registros_nao_classificados":
                pendencias[competencia],

            "atualizado_em": (
                registro.criado_em.isoformat()
                if registro else None
            ),

            "atualizado_por": (
                registro.autor_nome
                if registro else None
            ),
        })

    resumo = resumir(linhas_anuais)

    resumo["meses_com_orcamento"] = sum(
        m["possui_orcamento"] for m in meses
    )

    resumo["meses_com_despesas"] = sum(
        m["indicadores"]["realizado_centavos"]
        is not None
        for m in meses
    )

    resumo["registros_nao_classificados"] = sum(
        pendencias.values()
    )

    return {
        "condominio": condominio,
        "nome_condominio": condominios[condominio],
        "ano": ano,
        "meses": meses,
        "indicadores": resumo,

        "fechamento_confirmado": False,

        "criterios": {
            "origem_realizado":
                "despesas_classificadas_planilhas",

            "compras_operacionais_somadas": False,

            "saldo_representa":
                "somente_categorias_e_meses_comparaveis",

            "ausencia_de_lancamentos_e_zero": False,
        },
    }


# ==================================================
# CONSULTA DOS ORCAMENTOS
# ==================================================

@router.get("/orcamentos")
def consultar_orcamentos(
    request: Request,
    ano: int = Query(..., ge=2000, le=2100),
    condominio: str | None = Query(
        None, max_length=250
    ),
    db=Depends(sessao),
):
    autorizar(request, db)

    dados = carregar_ultima(db)

    condominios, categorias = catalogos(dados)

    resposta = {
        "referencia": dados["referencia"],
        "versao_base": assinatura(dados),

        "condominios": [
            {"chave": chave, "nome": nome}
            for chave, nome in sorted(
                condominios.items(),
                key=lambda x: x[1].casefold(),
            )
        ],

        "categorias": [
            {"chave": chave, "nome": nome}
            for chave, nome in sorted(
                categorias.items(),
                key=lambda x: x[1].casefold(),
            )
        ],

        "orcamento": None,
    }

    if condominio is not None:
        validar_condominio(
            condominios, condominio
        )

        revisoes = ultimas_revisoes(
            db, condominio, ano
        )

        resposta["orcamento"] = calcular_orcamentos(
            dados,
            condominio,
            ano,
            revisoes,
        )

    return resposta


# ==================================================
# CADASTRO, EDICAO E REPLICACAO ATOMICA
# ==================================================

@router.post("/orcamentos")
def salvar_orcamentos(
    request: Request,
    corpo: SalvarOrcamentos,
    db=Depends(sessao),
):
    autorizar(request, db)

    dados = carregar_ultima(db)

    if assinatura(dados) != corpo.versao_base:
        raise HTTPException(
            409,
            detail=(
                "A base financeira foi atualizada. "
                "Recarregue antes de salvar."
            ),
        )

    condominios, categorias = catalogos(dados)

    validar_condominio(
        condominios, corpo.condominio
    )

    revisoes = ultimas_revisoes(
        db, corpo.condominio, corpo.ano
    )

    for anterior in revisoes.values():
        for chave, nome in anterior.nomes.items():
            categorias.setdefault(chave, nome)

    meses_recebidos = [
        item.mes for item in corpo.meses
    ]

    if len(set(meses_recebidos)) != len(meses_recebidos):
        raise HTTPException(
            422, detail="Meses repetidos."
        )

    # Valida todo o lote antes de gravar.

    alteracoes = []

    for item in corpo.meses:
        competencia = (
            f"{corpo.ano:04d}-{item.mes:02d}"
        )

        atual = revisoes.get(competencia)

        revisao_atual = (
            atual.revisao if atual else 0
        )

        if item.revisao_esperada != revisao_atual:
            raise HTTPException(
                409,
                detail=(
                    f"Orçamento de {competencia} "
                    "alterado. Recarregue os dados."
                ),
            )

        if any(
            chave not in categorias
            for chave in item.valores
        ):
            raise HTTPException(
                422,
                detail="Categoria orçamentária inválida.",
            )

        if (
            atual is not None
            and atual.valores == item.valores
        ):
            continue

        if atual is None and not item.valores:
            continue

        alteracoes.append(
            BIOrcamentoRevisao(
                condominio=corpo.condominio,
                competencia=competencia,
                revisao=revisao_atual + 1,
                valores=dict(item.valores),

                nomes={
                    chave: categorias[chave]
                    for chave in item.valores
                },

                autor_id=request.state.auth_user_id,

                autor_nome=(
                    request.state.auth_user_name
                    or "Controladoria"
                ),
            )
        )

    try:
        db.add_all(alteracoes)
        db.commit()

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            409,
            detail=(
                "Conflito entre alterações. "
                "Nenhum orçamento do lote foi salvo."
            ),
        ) from None

    return {
        "ok": True,
        "meses_alterados": len(alteracoes),
    }


# ==================================================
# HISTORICO DE ALTERACOES
# ==================================================

@router.get("/orcamentos/historico")
def historico_orcamentos(
    request: Request,
    condominio: str = Query(
        ..., min_length=1, max_length=250
    ),
    ano: int = Query(..., ge=2000, le=2100),
    mes: int = Query(..., ge=1, le=12),
    pagina: int = Query(1, ge=1, le=10000),
    db=Depends(sessao),
):
    autorizar(request, db)

    T = BIOrcamentoRevisao

    consulta = db.query(T).filter(
        T.condominio == condominio,
        T.competencia == f"{ano:04d}-{mes:02d}",
    )

    total = consulta.count()

    registros = (
        consulta
        .order_by(T.revisao.desc())
        .offset((pagina - 1) * 50)
        .limit(50)
        .all()
    )

    return {
        "total": total,
        "pagina": pagina,
        "itens": [
            {
                "revisao": r.revisao,
                "competencia": r.competencia,
                "autor": r.autor_nome,
                "criado_em": r.criado_em.isoformat(),
                "valores": r.valores,
                "nomes": r.nomes,
            }
            for r in registros
        ],
    }
