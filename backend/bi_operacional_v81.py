
# -*- coding: utf-8 -*-
"""HAIZE BI V81 - Analise independente das operacoes do app."""

from collections import defaultdict
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Query, Request, Depends

import models

from bi_v81 import (
    router,
    sessao,
    autorizar,
    mes_numero,
    mes_texto,
)

from custos_importacao_v77 import chave_nome
from financeiro_api import valor_herdado_centavos


FUSO = ZoneInfo("America/Sao_Paulo")

STATUS_APROVADOS = {
    "Aprovada",
    "Em execução",
    "Finalizada",
}

LIMITE = 50000


def moeda_centavos(valor):
    if valor is None:
        return None

    return valor_herdado_centavos(valor)


def competencia(valor):
    try:
        if isinstance(valor, datetime):
            if valor.tzinfo is None:
                valor = valor.replace(tzinfo=timezone.utc)

            return valor.astimezone(FUSO).strftime("%Y-%m")

        if isinstance(valor, date):
            return valor.strftime("%Y-%m")

        if isinstance(valor, str):
            return date.fromisoformat(valor[:10]).strftime("%Y-%m")

    except (ValueError, TypeError, OverflowError):
        pass

    return None


def periodo(inicio, fim):
    hoje = datetime.now(FUSO).date()

    ultimo = mes_numero(
        fim or hoje.strftime("%Y-%m")
    )

    primeiro = (
        mes_numero(inicio)
        if inicio else ultimo - 11
    )

    if not 0 <= ultimo - primeiro < 120:
        raise ValueError("Periodo invalido.")

    return mes_texto(primeiro), mes_texto(ultimo)


def novo_grupo():
    return {
        "solicitacoes": 0,
        "aprovadas": 0,
        "finalizadas": 0,
        "aprovado_centavos": 0,
        "realizado_centavos": 0,
        "diferenca_centavos": 0,
        "comparaveis": 0,
        "aprovado_comparavel_centavos": 0,
        "realizado_comparavel_centavos": 0,
        "economia_bruta_centavos": 0,
        "excesso_centavos": 0,
        "compras_com_economia": 0,
        "compras_com_excesso": 0,
        "compras_sem_variacao": 0,
        "finalizadas_nao_comparaveis": 0,
        "pagamentos_centavos": 0,
        "estornos_centavos": 0,
        "pagamentos": 0,
        "estornos": 0,
        "valores_indefinidos": 0,
    }


def finalizar_grupo(grupo):
    aprovado = grupo["aprovado_comparavel_centavos"]

    economia_liquida = (
        grupo["economia_bruta_centavos"]
        - grupo["excesso_centavos"]
    )

    return {
        **grupo,
        "economia_liquida_centavos": (
            economia_liquida
            if grupo["comparaveis"]
            else None
        ),
        "economia_percentual": (
            round(economia_liquida * 100 / aprovado, 2)
            if aprovado > 0
            else None
        ),
        "pago_liquido_centavos": (
            grupo["pagamentos_centavos"]
            - grupo["estornos_centavos"]
        ),
    }


def somar_solicitacao(grupo, sol):
    grupo["solicitacoes"] += 1

    aprovado = moeda_centavos(sol.valor_aprovado)
    realizado = moeda_centavos(sol.valor_realizado)

    if sol.status in STATUS_APROVADOS:
        grupo["aprovadas"] += 1

        if aprovado is None:
            grupo["valores_indefinidos"] += 1
        else:
            grupo["aprovado_centavos"] += aprovado

    if sol.status == "Finalizada":
        grupo["finalizadas"] += 1

        if realizado is None:
            grupo["valores_indefinidos"] += 1
        else:
            grupo["realizado_centavos"] += realizado

        if (
            aprovado is not None
            and realizado is not None
            and aprovado > 0
            and realizado > 0
        ):
            grupo["comparaveis"] += 1

            grupo["aprovado_comparavel_centavos"] += aprovado
            grupo["realizado_comparavel_centavos"] += realizado

            diferenca = aprovado - realizado

            grupo["diferenca_centavos"] += diferenca

            if diferenca > 0:
                grupo["economia_bruta_centavos"] += diferenca
                grupo["compras_com_economia"] += 1

            elif diferenca < 0:
                grupo["excesso_centavos"] += abs(diferenca)
                grupo["compras_com_excesso"] += 1

            else:
                grupo["compras_sem_variacao"] += 1

        else:
            grupo["finalizadas_nao_comparaveis"] += 1


def somar_financeiro(grupo, lan):
    if lan.tipo == "pagamento":
        grupo["pagamentos"] += 1
        grupo["pagamentos_centavos"] += lan.valor_centavos

    elif lan.tipo == "estorno":
        grupo["estornos"] += 1
        grupo["estornos_centavos"] += lan.valor_centavos

    else:
        raise ValueError("Tipo financeiro desconhecido.")


def consultar_operacional(
    db,
    inicio=None,
    fim=None,
    condominio_id=None,
    categoria=None,
    fornecedor=None,
):
    inicio, fim = periodo(inicio, fim)

    cadastro = dict(
        db.query(
            models.Condominio.id,
            models.Condominio.nome,
        ).all()
    )

    S = models.Solicitacao
    F = models.FinanceiroLancamento

    # Uma consulta para obter solicitacoes e o livro financeiro.
    # Evita contar uma solicitacao varias vezes por ter pagamentos.
    consulta = db.query(
        S.id.label("sol_id"),
        S.condominio_id,
        S.categoria,
        S.fornecedor,
        S.status,
        S.data,
        S.valor_aprovado,
        S.valor_realizado,
        F.id.label("lan_id"),
        F.tipo,
        F.valor_centavos,
        F.data_pagamento,
        F.estorno_de_id,
        F.criado_em,
    ).outerjoin(
        F, F.solicitacao_id == S.id
    )

    if condominio_id == 0:
        consulta = consulta.filter(
            S.condominio_id.is_(None)
        )

    elif condominio_id is not None:
        if condominio_id not in cadastro:
            raise ValueError("Condominio invalido.")

        consulta = consulta.filter(
            S.condominio_id == condominio_id
        )

    linhas = consulta.order_by(
        S.id, F.id
    ).limit(LIMITE + 1).all()

    if len(linhas) > LIMITE:
        raise HTTPException(
            409,
            detail="Recorte operacional excede o limite seguro.",
        )

    totais = novo_grupo()

    por_condominio = defaultdict(novo_grupo)
    por_categoria = defaultdict(novo_grupo)
    por_fornecedor = defaultdict(novo_grupo)
    por_mes = defaultdict(novo_grupo)

    categorias = {}
    fornecedores = {}

    solicitacoes_vistas = set()
    lancamentos = {}

    sem_data_solicitacao = 0
    sem_data_financeira = 0

    for linha in linhas:
        if linha.lan_id is not None:
            if linha.lan_id in lancamentos:
                raise ValueError("Lancamento repetido.")

            if (
                type(linha.valor_centavos) is not int
                or linha.valor_centavos <= 0
                or linha.tipo not in ("pagamento", "estorno")
            ):
                raise ValueError("Lancamento financeiro invalido.")

            lancamentos[linha.lan_id] = linha

    estornados = set()

    for lan in lancamentos.values():
        if lan.tipo == "pagamento":
            if lan.estorno_de_id is not None:
                raise ValueError("Pagamento inconsistente.")

            continue

        original = lancamentos.get(lan.estorno_de_id)

        if (
            original is None
            or original.tipo != "pagamento"
            or original.sol_id != lan.sol_id
            or original.valor_centavos != lan.valor_centavos
            or original.lan_id in estornados
        ):
            raise ValueError("Estorno inconsistente.")

        estornados.add(original.lan_id)

    for linha in linhas:
        cid = linha.condominio_id or 0

        cat_nome = linha.categoria or "Sem categoria"
        forn_nome = linha.fornecedor or "Sem fornecedor"

        cat = chave_nome(cat_nome)
        forn = chave_nome(forn_nome)

        categorias.setdefault(cat, cat_nome)
        fornecedores.setdefault(forn, forn_nome)

        if categoria and cat != categoria:
            continue

        if fornecedor and forn != fornecedor:
            continue

        grupos = [
            totais,
            por_condominio[cid],
            por_categoria[cat],
            por_fornecedor[forn],
        ]

        if linha.sol_id not in solicitacoes_vistas:
            solicitacoes_vistas.add(linha.sol_id)

            mes_sol = competencia(linha.data)

            if mes_sol is None:
                sem_data_solicitacao += 1

            elif inicio <= mes_sol <= fim:
                for grupo in grupos:
                    somar_solicitacao(grupo, linha)

                somar_solicitacao(
                    por_mes[mes_sol], linha
                )

        if linha.lan_id is None:
            continue

        # Pagamentos: data de pagamento informada.
        # Estornos: data de registro do estorno.
        mes_fin = competencia(
            linha.data_pagamento
            if linha.tipo == "pagamento"
            else linha.criado_em
        )

        if mes_fin is None:
            sem_data_financeira += 1
            continue

        if inicio <= mes_fin <= fim:
            for grupo in grupos:
                somar_financeiro(grupo, linha)

            somar_financeiro(
                por_mes[mes_fin], linha
            )

    def ativos(grupo):
        return bool(
            grupo["solicitacoes"]
            or grupo["pagamentos"]
            or grupo["estornos"]
        )

    def lista(grupos, nomes):
        return [
            {
                "chave": chave,
                "nome": nomes.get(
                    chave, "Sem vínculo"
                ),
                **finalizar_grupo(grupo),
            }
            for chave, grupo in grupos.items()
            if ativos(grupo)
        ]

    meses = []

    acumulado = 0
    comparaveis_acumulados = 0

    for n in range(
        mes_numero(inicio),
        mes_numero(fim) + 1,
    ):
        mes = mes_texto(n)
        grupo = por_mes.get(mes, novo_grupo())

        acumulado += grupo["diferenca_centavos"]
        comparaveis_acumulados += grupo["comparaveis"]

        meses.append({
            "competencia": mes,
            **finalizar_grupo(grupo),
            "economia_acumulada_centavos": (
                acumulado
                if comparaveis_acumulados
                else None
            ),
        })

    return {
        "origem": "aplicativo_haize",
        "filtros": {
            "inicio": inicio,
            "fim": fim,
            "condominio_id": condominio_id,
            "categoria": categoria,
            "fornecedor": fornecedor,
        },
        "indicadores": finalizar_grupo(totais),
        "mensal": meses,
        "por_condominio": lista(
            por_condominio, cadastro
        ),
        "por_categoria": lista(
            por_categoria, categorias
        ),
        "por_fornecedor": lista(
            por_fornecedor, fornecedores
        ),
        "qualidade": {
            "solicitacoes_sem_data":
                sem_data_solicitacao,
            "lancamentos_sem_data":
                sem_data_financeira,
        },
        "opcoes": {
            "condominios": [
                {"id": i, "nome": nome}
                for i, nome in sorted(
                    cadastro.items(),
                    key=lambda x: x[1],
                )
            ] + [
                {"id": 0, "nome": "Sem vínculo cadastral"}
            ],
            "categorias": [
                {"chave": k, "nome": v}
                for k, v in sorted(categorias.items())
            ],
            "fornecedores": [
                {"chave": k, "nome": v}
                for k, v in sorted(fornecedores.items())
            ],
        },
        "criterios": {
            "solicitacoes": "data de criacao e status atual",
            "pagamentos": "data informada do pagamento",
            "estornos": "data de registro do estorno",
            "historico_somado": False,
        },
    }


@router.get("/operacional")
def rota_operacional(
    request: Request,
    inicio: str | None = None,
    fim: str | None = None,
    condominio_id: int | None = Query(None, ge=0),
    categoria: str | None = Query(None, max_length=250),
    fornecedor: str | None = Query(None, max_length=250),
    db=Depends(sessao),
):
    autorizar(request, db)

    try:
        return consultar_operacional(
            db,
            inicio,
            fim,
            condominio_id,
            categoria,
            fornecedor,
        )

    except ValueError:
        raise HTTPException(
            422,
            detail="Recorte ou dados operacionais inconsistentes.",
        ) from None
