
# -*- coding: utf-8 -*-

import os

from collections import Counter, defaultdict

from .previa_relatorio_executivo_v81 import (
    carregar_ciclo, gerar, moeda, data_br,
    descricao, traduzir_fato, e,
    NATUREZAS, DESTINO
)

from .previa_relatorio_executivo_v82 import (
    ACOES, nome_condominio
)

from .previa_relatorio_executivo_v83 import gerar_v83


CSS = """
.fin-painel {
    margin: 22px 0;
}

.fin-titulo {
    font-size: 20px;
    font-weight: 650;
    color: #10243d;
    margin: 32px 0 14px;
}

.fin-comparacao {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 20px;
    margin: 18px 0;
}

.fin-metrica {
    padding: 14px 0;
    border-top: 2px solid #244e76;
    min-width: 0;
}

.fin-metrica small {
    color: #64748b;
    font-size: 12px;
}

.fin-numero {
    font-size: 25px;
    color: #10243d;
    font-weight: 650;
    letter-spacing: -.7px;
    overflow-wrap: anywhere;
}

.fin-vermelho {
    color: #b4232c;
}

.fin-linha {
    padding: 22px 0;
    border-bottom: 1px solid #dce3eb;
}

.fin-grafico {
    padding: 18px;
    background: #f5f7fa;
    margin: 16px 0;
}

.fin-barra-fundo {
    height: 14px;
    background: #e2e8f0;
    border-radius: 3px;
    overflow: hidden;
    margin: 5px 0 12px;
}

.fin-barra {
    height: 14px;
    background: #7891ab;
}

.fin-barra.recente {
    background: #b4232c;
}

.fin-acao {
    padding: 14px 16px;
    background: #f1f4f7;
    color: #263e58;
    margin: 16px 0;
    border-left: 3px solid #244e76;
    line-height: 1.6;
}

.fin-acao strong {
    color: #10243d;
}

.fin-nota {
    font-size: 12px;
    color: #64748b;
    line-height: 1.6;
}

.fin-tabela {
    width: 100%;
    border-collapse: collapse;
    margin: 14px 0;
    font-size: 13px;
}

.fin-tabela th {
    padding: 10px;
    background: #f1f4f7;
    color: #607184;
    text-align: left;
}

.fin-tabela td {
    padding: 10px;
    border-bottom: 1px solid #e4e9ef;
    vertical-align: top;
    overflow-wrap: anywhere;
}

@media(max-width: 600px) {

    .fin-numero {
        font-size: 20px;
    }

    .fin-comparacao {
        gap: 12px;
    }

    .fin-tabela {
        font-size: 11px;
    }

    .fin-tabela td,
    .fin-tabela th {
        padding: 7px 4px;
    }
}
"""


def percentual(valor):
    return f"{valor:.1f}%".replace(".", ",")


def dinheiro_sinal(valor):
    sinal = "+" if valor > 0 else "-" if valor < 0 else ""
    return sinal + moeda(abs(valor))


def tabela(cabecalhos, linhas):

    h = ['<table class="fin-tabela"><thead><tr>']

    for c in cabecalhos:
        h.append("<th>" + e(c) + "</th>")

    h.append("</tr></thead><tbody>")

    for linha in linhas:

        h.append("<tr>")

        for item in linha:
            h.append("<td>" + e(item) + "</td>")

        h.append("</tr>")

    h.append("</tbody></table>")

    return "".join(h)


def acao(texto):

    return (
        '<div class="fin-acao">'
        '<strong>O que fazer</strong><br>'
        + e(texto)
        + '</div>'
    )


def metrica(rotulo, valor, alerta=False):

    classe = (
        "fin-numero fin-vermelho"
        if alerta else "fin-numero"
    )

    return (
        '<div class="fin-metrica"><small>'
        + e(rotulo)
        + '</small><div class="' + classe + '">'
        + e(valor)
        + '</div></div>'
    )


def barra(valor, maior, recente=False):

    largura = 100 * valor / maior if maior else 0

    classe = (
        "fin-barra recente"
        if recente else "fin-barra"
    )

    return (
        '<div class="fin-barra-fundo">'
        '<div class="' + classe + '" style="width:'
        + f"{min(100, max(0, largura)):.4f}%"
        + '"></div></div>'
    )


def grafico(caso):

    meses = caso["competencias"]
    totais = caso["totais_mensais_centavos"]
    maior = max(totais.values(), default=0)

    h = [
        '<div class="fin-grafico">'
        '<strong>Evolução mensal dos valores positivos</strong>'
        '<p class="fin-nota">Azul: período de referência. '
        'Vermelho: período recente.</p>'
    ]

    for i, mes in enumerate(meses):

        valor = totais[mes]

        h.append(
            '<div style="font-size:12px;color:#334155">'
            '<strong>' + e(data_br(mes)) + '</strong>'
            ' &nbsp; ' + e(moeda(valor))
            + '</div>'
        )

        h.append(
            barra(valor, maior, recente=i >= 3)
        )

    h.append("</div>")

    return "".join(h)


def investigar_historico(doc, caso, completo=False):

    nome = nome_condominio(
        doc, "planilhas", caso["condominio_id"]
    )

    meses = caso["competencias"]
    totais = caso["totais_mensais_centavos"]

    base = 3 * totais[caso["mes_referencia"]]
    recente = sum(totais[m] for m in meses[3:])
    impacto = caso["impacto_centavos"]

    if recente - base != impacto:
        raise ValueError("Diferenca historica divergente")

    decomposicao = caso["decomposicao"]

    if sum(
        x["contribuicao_centavos"]
        for x in decomposicao
    ) != impacto:
        raise ValueError("Decomposicao divergente")

    variacao = (
        percentual(100 * impacto / base)
        if base > 0 else "Sem base comparável"
    )

    h = [
        '<div class="fin-linha">',
        '<div style="font-size:11px;color:#64748b;'
        'letter-spacing:1px">INVESTIGAÇÃO FINANCEIRA</div>',

        '<h3>' + e(nome) + '</h3>',

        '<p>' + e(caso["categoria"].capitalize()) + '</p>',

        '<p class="fin-nota">Período recente: '
        + e(data_br(meses[3]))
        + ' a ' + e(data_br(meses[-1]))
        + '</p>',

        '<div class="fin-comparacao">',

        metrica(
            "Referência para 3 meses",
            moeda(base)
        ),

        metrica(
            "Valor observado nos 3 meses",
            moeda(recente)
        ),

        metrica(
            "Diferença observada",
            dinheiro_sinal(impacto),
            True
        ),

        metrica(
            "Variação frente à referência",
            variacao,
            True
        ),

        '</div>',
        grafico(caso)
    ]

    positivas = sorted(
        (
            x for x in decomposicao
            if x["contribuicao_centavos"] > 0
        ),
        key=lambda x: -x["contribuicao_centavos"]
    )

    exibidas = (
        decomposicao if completo else positivas[:3]
    )

    h.append(
        '<strong>O que mais contribuiu para o aumento</strong>'
    )

    linhas = [
        [
            x["descricao_normalizada"].capitalize(),
            moeda(x["base_trimestral_centavos"]),
            moeda(x["recente_centavos"]),
            dinheiro_sinal(x["contribuicao_centavos"])
        ]
        for x in exibidas
    ]

    h.append(
        tabela(
            ["Despesa", "Referência", "Recente", "Diferença"],
            linhas
        )
    )

    h.append(
        '<p class="fin-nota">Contribuições positivas: '
        + e(moeda(caso["contribuicoes_positivas_centavos"]))
        + '. Compensações: '
        + e(dinheiro_sinal(caso["compensacoes_centavos"]))
        + '. Diferença líquida: '
        + e(dinheiro_sinal(impacto))
        + '.</p>'
    )

    if positivas:

        principal = positivas[0]

        efeitos = [
            (
                principal["efeito_frequencia_centavos"],
                "Maior frequência de registros"
            ),
            (
                principal["efeito_valor_medio_centavos"],
                "Variação no valor médio por registro"
            ),
            (
                principal["efeito_sem_referencia_centavos"],
                "Descrição ausente no mês de referência"
            )
        ]

        maior_efeito, rotulo = max(
            efeitos,
            key=lambda x: x[0]
        )

        if maior_efeito > 0:

            h.append(
                '<p><strong>Principal sinal contábil:</strong> '
                + e(rotulo)
                + ' em '
                + e(principal["descricao_normalizada"])
                + '.</p>'
            )

        h.append(
            acao(
                "Começar pela despesa "
                + principal["descricao_normalizada"]
                + ". Conferir notas fiscais, frequência, "
                "contratos e escopo dos serviços antes "
                "de negociar ou propor alterações."
            )
        )

    h.append(
        '<p class="fin-nota">A referência trimestral equivale '
        'a três vezes a mediana mensal dos três primeiros '
        'meses analisados. Não representa o total efetivo '
        'do trimestre anterior. Frequência de registros '
        'não equivale à quantidade de produtos ou serviços. '
        'Aumento observado não é economia recuperável.</p>'
        '</div>'
    )

    return "".join(h)


def painel_financeiro(doc, detalhado=False):

    central = doc["central"]
    resultados = central["resultados"]
    cobertura = doc["cobertura_financeira"]
    decisoes = central["decisoes"]

    historicos = sorted(
        resultados.get("historico", {}).get("casos", []),
        key=lambda x: (
            -x["impacto_centavos"],
            x["condominio_id"],
            x["categoria"]
        )
    )

    financeiros = [
        d for d in decisoes
        if d["chave"].startswith("solicitacao:")
    ]

    recorrencias = [
        d for d in decisoes
        if d["chave"].startswith("recorrencia:")
    ]

    fornecedores = [
        d for d in decisoes
        if d["chave"].split(":")[0]
        in ("concentracao", "demanda")
    ]

    duplicidades = cobertura["candidatos_duplicidade"]

    classificados = cobertura["totais"]["classificado"]
    nc = cobertura["totais"]["nao_classificado"]

    total_registros = (
        classificados["registros"] + nc["registros"]
    )

    h = ['<div class="fin-painel">']

    h.append(
        '<div class="fin-comparacao">'
        + metrica(
            "Aumentos históricos investigados",
            len(historicos)
        )
        + metrica(
            "Solicitações com sinais financeiros",
            len(financeiros)
        )
        + metrica(
            "Possíveis grupos de duplicidade",
            len(duplicidades)
        )
        + metrica(
            "Economia comprovada",
            "Não determinada"
        )
        + '</div>'
    )

    if total_registros:

        cobertura_pct = (
            100 * classificados["registros"]
            / total_registros
        )

        h.append(
            '<div class="fin-acao">'
            '<strong>Confiabilidade da análise</strong><br>'
            + e(percentual(cobertura_pct))
            + ' dos registros estão classificados. '
            'O histórico permanece sem fechamento confirmado.'
            '</div>'
        )

    # 1. RESUMO DOS AUMENTOS HISTORICOS

    h.append(
        '<h3 class="fin-titulo">'
        'Onde investigar aumentos de custos'
        '</h3>'
        '<p>Ordem pela maior diferença histórica individual, '
        'sem estimativa automática de economia.</p>'
    )

    if historicos:

        ranking = []

        for caso in (
            historicos if detalhado else historicos[:5]
        ):

            nome = nome_condominio(
                doc,
                "planilhas",
                caso["condominio_id"]
            )

            ranking.append([
                nome,
                caso["categoria"].capitalize(),
                dinheiro_sinal(caso["impacto_centavos"])
            ])

        h.append(
            tabela(
                ["Condomínio", "Categoria", "Diferença"],
                ranking
            )
        )

    else:

        h.append(
            '<p>Nenhuma categoria atendeu aos critérios '
            'de aumento histórico neste ciclo.</p>'
        )

    for caso in (
        historicos if detalhado else historicos[:5]
    ):

        h.append(
            investigar_historico(
                doc,
                caso,
                completo=detalhado
            )
        )

    if not detalhado and len(historicos) > 5:

        h.append(
            '<p class="fin-nota">Outras '
            + e(len(historicos) - 5)
            + ' investigações no detalhamento completo.</p>'
        )

    # 2. COMPRAS E PAGAMENTOS

    h.append(
        '<h3 class="fin-titulo">'
        'Divergências em compras e pagamentos'
        '</h3>'
    )

    conciliacoes = {
        x["solicitacao_id"]: x
        for x in resultados.get("financeiro", {}).get("casos", [])
    }

    financeiros.sort(
        key=lambda d: (
            d["prioridade"],
            -(d["valor_centavos"] or 0),
            d["chave"]
        )
    )

    if not financeiros:

        h.append(
            '<p>Nenhum sinal desta natureza foi identificado. '
            'A conclusão depende dos registros disponíveis.</p>'
        )

    for d in (
        financeiros if detalhado else financeiros[:5]
    ):

        sid = d["referencias"]["solicitacao_id"]

        nome = nome_condominio(
            doc,
            d["origem"],
            d["condominio_id"]
        )

        c = conciliacoes.get(sid, {})

        h.append(
            '<div class="fin-linha">'
            '<h3>' + e(nome) + '</h3>'
            '<p>Solicitação nº ' + e(sid) + '</p>'
            '<p>' + e(traduzir_fato(d["fato"])) + '</p>'
        )

        if c:

            h.append(
                tabela(
                    ["Valor", "Registro"],
                    [
                        [
                            "Aprovado",
                            moeda(
                                c.get("aprovado_centavos_aproximado")
                            )
                        ],
                        [
                            "Realizado",
                            moeda(
                                c.get("realizado_centavos_aproximado")
                            )
                        ],
                        [
                            "Pago líquido",
                            moeda(
                                c.get("pago_liquido_centavos")
                            )
                        ]
                    ]
                )
            )

        h.append(
            metrica(
                NATUREZAS.get(
                    d["natureza_valor"],
                    "Diferença sinalizada"
                ),
                moeda(d["valor_centavos"]),
                d["prioridade"] == 1
            )
        )

        h.append(acao(d["acao"]))
        h.append('</div>')

    if not detalhado and len(financeiros) > 5:

        h.append(
            '<p class="fin-nota">Outras '
            + e(len(financeiros) - 5)
            + ' solicitações no detalhamento completo.</p>'
        )

    # 3. FORNECEDORES E RECORRENCIAS

    h.append(
        '<h3 class="fin-titulo">'
        'Possibilidades de negociação e revisão'
        '</h3>'
    )

    if not fornecedores and not recorrencias:

        h.append(
            '<p>Nenhum candidato identificado '
            'nessas categorias neste ciclo.</p>'
        )

    for rotulo, casos in (
        (
            "Fornecedores e compras compartilhadas",
            fornecedores
        ),
        (
            "Manutenções recorrentes",
            recorrencias
        )
    ):

        if not casos:
            continue

        h.append('<h3>' + e(rotulo) + '</h3>')

        por_natureza = defaultdict(list)

        for d in casos:
            por_natureza[d["natureza_valor"]].append(d)

        for natureza, grupo in sorted(
            por_natureza.items(),
            key=lambda x: str(x[0])
        ):

            grupo.sort(
                key=lambda d: (
                    -(d["valor_centavos"] or 0),
                    d["chave"]
                )
            )

            linhas = []

            for d in (
                grupo if detalhado else grupo[:5]
            ):

                nome = nome_condominio(
                    doc,
                    d["origem"],
                    d["condominio_id"]
                )

                tipo = d["chave"].split(":")[0]

                linhas.append([
                    nome,
                    descricao(d),
                    moeda(d["valor_centavos"]),
                    ACOES.get(tipo, d["acao"])
                ])

            h.append(
                tabela(
                    [
                        "Condomínio",
                        "Despesa / categoria",
                        NATUREZAS.get(
                            natureza,
                            "Valor observado"
                        ),
                        "Ação"
                    ],
                    linhas
                )
            )

            if not detalhado and len(grupo) > 5:

                h.append(
                    '<p class="fin-nota">Outros '
                    + e(len(grupo) - 5)
                    + ' casos no detalhamento completo.</p>'
                )

    # 4. MOVIMENTACOES NAO CLASSIFICADAS

    h.append(
        '<h3 class="fin-titulo">'
        'Movimentações financeiras atípicas'
        '</h3>'
    )

    sinais = sorted(
        cobertura["sinais"],
        key=lambda x: x["mes"],
        reverse=True
    )

    if not sinais:

        h.append(
            '<p>Nenhum sinal temporal identificado '
            'pela regra de triagem atual.</p>'
        )

    for sinal in (
        sinais if detalhado else sinais[:1]
    ):

        atual = sinal["positivos_nao_classificados_centavos"]
        base = sinal["mediana_tres_meses_centavos"]

        h.append(
            '<h3>' + e(data_br(sinal["mes"])) + '</h3>'
            '<div class="fin-comparacao">'
            + metrica(
                "Movimentação observada",
                moeda(atual)
            )
            + metrica(
                "Mediana dos 3 meses anteriores",
                moeda(base)
            )
            + '</div>'
        )

        concentracoes = sorted(
            (
                x for x in cobertura["concentracoes"]
                if x["mes"] == sinal["mes"]
            ),
            key=lambda x:
                -x["positivos_nao_classificados_centavos"]
        )

        for x in (
            concentracoes if detalhado else concentracoes[:3]
        ):

            nome = cobertura["nomes"].get(
                str(x["condominio_id"]),
                "Condomínio não identificado"
            )

            valor = x["positivos_nao_classificados_centavos"]

            participacao = (
                100 * valor / atual if atual else 0
            )

            h.append(
                '<div class="fin-linha">'
                '<strong>' + e(nome) + '</strong>'
                '<div class="fin-numero">'
                + e(moeda(valor))
                + '</div><p>'
                + e(percentual(participacao))
                + ' do sinal financeiro deste mês.</p>'
            )

            h.append(
                barra(valor, atual)
            )

            linhas = [
                [
                    f"Linha {r['linha']}",
                    moeda(r["valor_centavos"])
                ]
                for r in x["maiores_linhas"]
            ]

            if linhas:

                h.append(
                    tabela(
                        ["Referência na planilha", "Valor"],
                        linhas
                    )
                )

            h.append('</div>')

        h.append(
            acao(
                "Conferir a natureza dos maiores lançamentos "
                "e verificar se são despesas, transferências "
                "ou outras movimentações."
            )
        )

    h.append(
        '<p class="fin-nota">Valores não classificados não '
        'representam necessariamente despesas. Não somar '
        'esses valores aos impactos históricos ou aos '
        'pagamentos do aplicativo.</p>'
    )

    # 5. POSSIVEIS DUPLICIDADES

    h.append(
        '<h3 class="fin-titulo">'
        'Possíveis lançamentos duplicados'
        '</h3>'
    )

    if duplicidades:

        contagem = Counter(
            x["condominio_id"] for x in duplicidades
        )

        h.append(
            tabela(
                ["Condomínio", "Grupos candidatos"],
                [
                    [
                        cobertura["nomes"].get(
                            str(cid),
                            "Condomínio não identificado"
                        ),
                        qtd
                    ]
                    for cid, qtd in contagem.most_common()
                ]
            )
        )

        if detalhado:

            h.append(
                tabela(
                    [
                        "Condomínio",
                        "Data",
                        "Valor por registro",
                        "Linhas"
                    ],
                    [
                        [
                            cobertura["nomes"].get(
                                str(x["condominio_id"]),
                                "Condomínio não identificado"
                            ),
                            data_br(x["data"]),
                            moeda(x["valor_centavos"]),
                            ", ".join(map(str, x["linhas"]))
                        ]
                        for x in duplicidades
                    ]
                )
            )

        h.append(
            acao(
                "Comparar os registros coincidentes "
                "com notas fiscais e comprovantes. "
                "Não excluir lançamentos sem confirmação."
            )
        )

    else:

        h.append(
            '<p>Nenhum grupo candidato identificado '
            'pela regra de comparação atual.</p>'
        )

    h.append(
        '<div class="fin-acao">'
        '<strong>Conclusão financeira</strong><br>'
        'Os valores representam sinais para investigação. '
        'Nenhuma economia foi comprovada automaticamente. '
        'Não somar valores de naturezas diferentes.'
        '</div></div>'
    )

    return "".join(h)


def gerar_v84(doc, mem, detalhamento):

    html = gerar_v83(doc, mem, detalhamento)

    inicio03 = (
        '<section class="secao"><div class="sobretitulo">'
        '03 / Prioridades operacionais'
    )

    inicio04 = (
        '<section class="secao"><div class="sobretitulo">'
        '04 / Inteligência de custos'
    )

    inicio05 = (
        '<section class="secao"><div class="sobretitulo">'
        '05 / Confiabilidade'
    )

    a = html.index(inicio03)
    b = html.index(inicio04)
    c = html.index(inicio05)

    if not a < b < c:
        raise ValueError("Estrutura V83 divergente")

    operacional = html[a:b].replace(
        "03 / Prioridades operacionais",
        "04 / Prioridades operacionais",
        1
    )

    financeiro = (
        '<section class="secao">'
        '<div class="sobretitulo">'
        '03 / INTELIGÊNCIA DE CUSTOS</div>'
        '<h2>Oportunidades financeiras</h2>'
        + painel_financeiro(doc)
        + '</section>'
    )

    html = (
        html[:a]
        + financeiro
        + operacional
        + html[c:]
    )

    return html.replace(
        "</style>",
        CSS + "</style>",
        1
    )


def main():

    pasta, doc, mem = carregar_ciclo()

    referencia = doc["central"]["data_referencia"]

    DESTINO.mkdir(parents=True, exist_ok=True)

    detalhado = DESTINO / (
        f"DETALHAMENTO_V84_{referencia}.html"
    )

    executivo = DESTINO / (
        f"DIAGNOSTICO_V84_{referencia}.html"
    )

    completo, quantidade = gerar(doc, mem)

    extra = (
        '<div style="max-width:800px;margin:24px auto;'
        'background:white;padding:24px;'
        'font-family:Arial,sans-serif;color:#10243d">'
        '<h2>Análise financeira complementar</h2>'
        + painel_financeiro(doc, detalhado=True)
        + '</div>'
    )

    completo = completo.replace(
        "</head>",
        "<style>" + CSS + "</style></head>",
        1
    )

    completo = completo.replace(
        "</body></html>",
        extra + "</body></html>",
        1
    )

    html_executivo = gerar_v84(
        doc,
        mem,
        detalhado.name
    )

    detalhado.write_text(
        completo,
        encoding="utf-8"
    )

    executivo.write_text(
        html_executivo,
        encoding="utf-8"
    )

    print()
    print("HAIZE INTELLIGENCE - PREVIA V84")
    print("Referencia:", referencia)
    print("Investigacoes preservadas:", quantidade)
    print("OK: Analise financeira ampliada")
    print("OK: Comparacoes historicas conciliadas")
    print("OK: Detalhamento financeiro complementar")
    print("OK: Nenhum email enviado")
    print("OK: Producao e agendamento intactos")
    print()
    print("Arquivo:", executivo)

    os.startfile(str(executivo))


if __name__ == "__main__":
    main()
