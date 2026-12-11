
# -*- coding: utf-8 -*-
"""HAIZE BI V81 - base analitica independente e consultas."""

from collections import defaultdict
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import Column, Integer, String, DateTime, JSON
from sqlalchemy.orm import declarative_base

from custos_importacao_v77 import chave_nome
from intelligence_cobertura_ciclo_v80 import conferir_cobertura


VERSAO = "haize-bi-v81.1"

BIBase = declarative_base()

router = APIRouter(prefix="/bi", tags=["HAIZE BI"])


class BIVersao(BIBase):
    __tablename__ = "bi_versoes_v81"

    id = Column(Integer, primary_key=True)
    sha256 = Column(String(64), unique=True, nullable=False)
    referencia = Column(String(10), nullable=False)
    criado_em = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    dados = Column(JSON, nullable=False)


def exigir(ok, codigo):
    if not ok:
        raise ValueError(codigo)


def assinatura(dados):
    raw = json.dumps(
        dados,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")

    return sha256(raw).hexdigest()


def criar_snapshot(
    registros, agenda, nomes, sem_aba, manifesto, cobertura
):
    referencia = date.fromisoformat(cobertura["referencia"])

    conferir_cobertura(
        cobertura, manifesto, nomes, registros, referencia
    )

    chaves = {i: chave_nome(n) for i, n in nomes.items()}

    exigir(
        len(set(chaves.values())) == len(nomes),
        "BI_CONDOMINIOS_DUPLICADOS",
    )

    condominios = [
        {
            "chave": chaves[i],
            "nome": nome,
        }
        for i, nome in sorted(nomes.items())
    ]

    despesas = []

    for r in registros:
        despesas.append({
            "condominio": chaves[r.condominio_id],
            "id_origem": r.id_origem,
            "data": r.data_original.isoformat(),
            "competencia": r.competencia.strftime("%Y-%m"),
            "descricao": r.descricao,
            "categoria": r.categoria_original,
            "categoria_chave": r.categoria_chave,
            "valor_centavos": r.valor_centavos,
            "hash": r.hash_conteudo,
        })

    despesas.sort(
        key=lambda x: (
            x["condominio"],
            x["data"],
            x["id_origem"],
        )
    )

    manutencoes = []

    for a in agenda:
        item = dict(a)
        item["condominio"] = chaves[item.pop("condominio_id")]
        manutencoes.append(item)

    mensal = []

    for item in cobertura["mensal"]:
        linha = dict(item)
        linha["condominio"] = chaves[linha.pop("condominio_id")]
        mensal.append(linha)

    duplicidades = []

    for item in cobertura["candidatos_duplicidade"]:
        linha = dict(item)
        linha["condominio"] = chaves[linha.pop("condominio_id")]
        duplicidades.append(linha)

    dados = {
        "versao": VERSAO,
        "referencia": referencia.isoformat(),
        "origem": "planilhas_financeiras",
        "fechamento_confirmado": False,
        "condominios": condominios,
        "despesas": despesas,
        "manutencoes": manutencoes,
        "sem_aba_manutencoes": [
            chaves[i] for i in sem_aba
        ],
        "cobertura_mensal": mensal,
        "duplicidades_candidatas": duplicidades,
        "datas_invalidas": cobertura["datas_invalidas"],
        "datas_futuras": cobertura["datas_futuras"],
        "manifesto": manifesto,
    }

    return {
        "sha256": assinatura(dados),
        "dados": dados,
    }


def validar_snapshot(snapshot):
    dados = snapshot["dados"]

    exigir(
        snapshot["sha256"] == assinatura(dados),
        "BI_INTEGRIDADE_INVALIDA",
    )

    exigir(
        dados["versao"] == VERSAO,
        "BI_VERSAO_INVALIDA",
    )

    condominios = {
        c["chave"] for c in dados["condominios"]
    }

    exigir(
        len(condominios) == len(dados["condominios"]),
        "BI_CADASTRO_DUPLICADO",
    )

    vistos = set()

    for r in dados["despesas"]:
        chave = (r["condominio"], r["id_origem"])

        exigir(
            r["condominio"] in condominios,
            "BI_CONDOMINIO_INVALIDO",
        )

        exigir(
            chave not in vistos,
            "BI_LANCAMENTO_DUPLICADO",
        )

        exigir(
            type(r["valor_centavos"]) is int,
            "BI_VALOR_INVALIDO",
        )

        exigir(
            date.fromisoformat(r["data"]).strftime("%Y-%m")
            == r["competencia"],
            "BI_COMPETENCIA_INVALIDA",
        )

        vistos.add(chave)

    return dados


def persistir_ensaio(db, snapshot):
    """Escrita permitida SOMENTE em SQLite em memoria."""

    bind = db.get_bind()

    exigir(
        bind.dialect.name == "sqlite"
        and bind.url.database == ":memory:",
        "BI_ESCRITA_FORA_DO_ENSAIO_BLOQUEADA",
    )

    dados = validar_snapshot(snapshot)

    existente = (
        db.query(BIVersao)
        .filter_by(sha256=snapshot["sha256"])
        .first()
    )

    if existente:
        return existente

    registro = BIVersao(
        sha256=snapshot["sha256"],
        referencia=dados["referencia"],
        dados=dados,
    )

    db.add(registro)
    db.flush()

    return registro


def carregar_ultima(db, versao_base=None):
    consulta = db.query(BIVersao)

    if versao_base:
        consulta = consulta.filter_by(sha256=versao_base)

    registro = consulta.order_by(BIVersao.id.desc()).first()

    if registro is None:
        raise HTTPException(
            status_code=404,
            detail="Nenhuma base financeira importada.",
        )

    return validar_snapshot({
        "sha256": registro.sha256,
        "dados": registro.dados,
    })


def mes_numero(valor):
    exigir(
        isinstance(valor, str)
        and re.fullmatch(r"\d{4}-\d{2}", valor),
        "BI_MES_INVALIDO",
    )

    d = date.fromisoformat(valor + "-01")

    exigir(
        2000 <= d.year <= 2100,
        "BI_ANO_INVALIDO",
    )

    return d.year * 12 + d.month - 1


def mes_texto(numero):
    return f"{numero // 12:04d}-{numero % 12 + 1:02d}"


def definir_periodo(dados, inicio=None, fim=None):
    meses = [
        mes_numero(r["competencia"])
        for r in dados["despesas"]
    ]

    if fim:
        ultimo = mes_numero(fim)
    elif meses:
        ultimo = max(meses)
    else:
        ultimo = mes_numero(dados["referencia"][:7])

    primeiro = (
        mes_numero(inicio)
        if inicio else ultimo - 11
    )

    exigir(
        0 <= ultimo - primeiro < 120,
        "BI_INTERVALO_INVALIDO",
    )

    return mes_texto(primeiro), mes_texto(ultimo)


def filtrar(
    dados, inicio=None, fim=None,
    condominio=None, categoria=None,
):
    inicio, fim = definir_periodo(dados, inicio, fim)

    linhas = [
        r for r in dados["despesas"]
        if inicio <= r["competencia"] <= fim
        and (
            not condominio
            or r["condominio"] == condominio
        )
        and (
            not categoria
            or r["categoria_chave"] == categoria
        )
    ]

    return linhas, inicio, fim


def indicadores(linhas):
    valores = [r["valor_centavos"] for r in linhas]

    return {
        "lancamentos": len(linhas),
        "total_centavos": sum(valores) if linhas else None,
        "positivos_centavos": sum(v for v in valores if v > 0),
        "negativos_centavos": sum(v for v in valores if v < 0),
    }


def agrupar(linhas, campo):
    grupos = defaultdict(list)

    for r in linhas:
        grupos[r[campo]].append(r)

    return [
        {"chave": k, **indicadores(grupo)}
        for k, grupo in sorted(grupos.items())
    ]


def painel(
    dados, inicio=None, fim=None,
    condominio=None, categoria=None,
):
    linhas, inicio, fim = filtrar(
        dados, inicio, fim, condominio, categoria
    )

    primeiro = mes_numero(inicio)
    ultimo = mes_numero(fim)
    quantidade_meses = ultimo - primeiro + 1

    anterior_inicio = mes_texto(
        primeiro - quantidade_meses
    )

    anterior_fim = mes_texto(primeiro - 1)

    anteriores, _, _ = filtrar(
        dados,
        anterior_inicio,
        anterior_fim,
        condominio,
        categoria,
    )

    grupos_mes = defaultdict(list)
    grupos_condominio = defaultdict(list)

    for registro in linhas:
        grupos_mes[registro["competencia"]].append(registro)
        grupos_condominio[registro["condominio"]].append(registro)

    mensal = []

    for numero in range(primeiro, ultimo + 1):
        mes = mes_texto(numero)

        grupo = grupos_mes.get(mes, [])

        mensal.append({
            "competencia": mes,
            "possui_dados": bool(grupo),
            **indicadores(grupo),
        })

    atual = indicadores(linhas)
    anterior = indicadores(anteriores)

    # Pendencias nao recebem filtro de categoria,
    # pois ainda nao possuem categoria definida.
    pendencias = [
        r for r in dados["cobertura_mensal"]
        if inicio <= r["mes"] <= fim
        and r["classificacao"] == "nao_classificado"
        and (
            not condominio
            or r["condominio"] == condominio
        )
    ]

    suspeitas = [
        r for r in dados["duplicidades_candidatas"]
        if inicio <= r["data"][:7] <= fim
        and (
            not condominio
            or r["condominio"] == condominio
        )
    ]

    categorias = {}

    for r in dados["despesas"]:
        categorias.setdefault(
            r["categoria_chave"], r["categoria"]
        )

    por_condominio = []

    for c in dados["condominios"]:
        if condominio and c["chave"] != condominio:
            continue

        grupo = grupos_condominio.get(
            c["chave"], []
        )

        por_condominio.append({
            **c,
            **indicadores(grupo),
        })

    return {
        "versao": dados["versao"],
        "versao_base": assinatura(dados),
        "referencia": dados["referencia"],
        "origem": dados["origem"],
        "fechamento_confirmado": False,
        "filtros": {
            "inicio": inicio,
            "fim": fim,
            "condominio": condominio,
            "categoria": categoria,
        },
        "indicadores": atual,
        "periodo_anterior": {
            "inicio": anterior_inicio,
            "fim": anterior_fim,
            **anterior,
        },
        "mensal": mensal,
        "por_condominio": por_condominio,
        "por_categoria": [
            {
                **item,
                "nome": categorias[item["chave"]],
            }
            for item in agrupar(linhas, "categoria_chave")
        ],
        "qualidade": {
            "nao_classificados": sum(
                r["registros"] for r in pendencias
            ),
            "nao_classificados_positivos_centavos": sum(
                r["positivos_centavos"] for r in pendencias
            ),
            "grupos_candidatos_duplicidade": len(suspeitas),
            "meses_com_dados": sum(
                r["possui_dados"] for r in mensal
            ),
            "meses_consultados": quantidade_meses,
            "datas_invalidas_base": dados["datas_invalidas"],
            "datas_futuras_base": dados["datas_futuras"],
        },
        "opcoes": {
            "condominios": dados["condominios"],
            "categorias": [
                {"chave": k, "nome": v}
                for k, v in sorted(categorias.items())
            ],
        },
    }


def sessao():
    from database import SessionLocal

    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


def autorizar(request, db):
    if getattr(
        request.state,
        "auth_validado_turbo",
        False,
    ) is True:
        uid = getattr(
            request.state, "auth_user_id", None
        )
        perfil = getattr(
            request.state, "auth_user_role", None
        )

        if (
            type(uid) is not int
            or uid <= 0
            or perfil != "Controladoria"
        ):
            raise HTTPException(
                status_code=403,
                detail="Acesso restrito a Controladoria.",
            )

        return

    from financeiro_api import usuario_financeiro

    usuario_financeiro(
        request, db, so_controladoria=True
    )


@router.get("/painel")
def consultar_painel(
    request: Request,
    inicio: str | None = None,
    fim: str | None = None,
    condominio: str | None = None,
    categoria: str | None = None,
    db=Depends(sessao),
):
    autorizar(request, db)

    try:
        return painel(
            carregar_ultima(db),
            inicio, fim, condominio, categoria,
        )
    except ValueError:
        raise HTTPException(
            422, detail="Consulta financeira invalida."
        ) from None


@router.get("/lancamentos")
def consultar_lancamentos(
    request: Request,
    inicio: str | None = None,
    fim: str | None = None,
    condominio: str | None = None,
    categoria: str | None = None,
    pagina: int = Query(1, ge=1),
    limite: int = Query(50, ge=1, le=200),
    versao_base: str | None = Query(None, pattern=r"^[a-f0-9]{64}$"),
    db=Depends(sessao),
):
    autorizar(request, db)

    try:
        linhas, _, _ = filtrar(
            carregar_ultima(db, versao_base),
            inicio, fim, condominio, categoria,
        )
    except ValueError:
        raise HTTPException(
            422, detail="Filtros invalidos."
        ) from None

    linhas.sort(
        key=lambda r: (r["data"], r["id_origem"]),
        reverse=True,
    )

    posicao = (pagina - 1) * limite

    return {
        "total": len(linhas),
        "pagina": pagina,
        "limite": limite,
        "itens": linhas[posicao:posicao + limite],
    }


@router.get("/extrato")
def consultar_extrato(
    request: Request,
    inicio: str | None = None,
    fim: str | None = None,
    condominio: str | None = None,
    categoria: str | None = None,
    pagina: int = Query(1, ge=1),
    versao_base: str = Query(
        ..., pattern=r"^[a-f0-9]{64}$"
    ),
    db=Depends(sessao),
):
    """Extrato autenticado em lotes de ate 2000 registros."""
    return consultar_lancamentos(
        request,
        inicio=inicio,
        fim=fim,
        condominio=condominio,
        categoria=categoria,
        pagina=pagina,
        limite=2000,
        versao_base=versao_base,
        db=db,
    )


@router.get("/manutencoes")
def consultar_manutencoes(
    request: Request,
    condominio: str | None = None,
    versao_base: str | None = Query(None, pattern=r"^[a-f0-9]{64}$"),
    db=Depends(sessao),
):
    autorizar(request, db)
    dados = carregar_ultima(db, versao_base)

    return {
        "referencia": dados["referencia"],
        "itens": [
            r for r in dados["manutencoes"]
            if not condominio
            or r["condominio"] == condominio
        ],
    }
