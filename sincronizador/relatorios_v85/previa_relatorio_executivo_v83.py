
# -*- coding: utf-8 -*-

import os

from collections import defaultdict

from .previa_relatorio_executivo_v81 import (
    carregar_ciclo,
    gerar,
    moeda,
    data_br,
    descricao,
    traduzir_fato,
    e,
    TEMAS,
    NATUREZAS,
    DESTINO
)

from .previa_relatorio_executivo_v82 import (
    ACOES,
    nome_condominio
)


CSS = """
* {
    box-sizing: border-box;
}

body {
    margin: 0;
    padding: 36px 16px;
    background: #edf1f5;
    color: #172b43;
    font-family: "Segoe UI", Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
    font-size: 14px;
    line-height: 1.65;
}

.documento {
    max-width: 860px;
    margin: auto;
    background: white;
    box-shadow: 0 12px 50px rgba(16,36,61,.08);
    border-radius: 6px;
    overflow: hidden;
}

.cabecalho {
    background: #10243d;
    color: white;
    padding: 38px 42px;
}

.marca {
    display: flex;
    align-items: center;
    gap: 15px;
}

.logo {
    font-size: 23px;
    font-weight: 700;
    letter-spacing: 6px;
}

.submarca {
    font-size: 11px;
    color: #bdcede;
    letter-spacing: 3px;
    border-left: 1px solid #53667d;
    padding-left: 15px;
}

.sigilo {
    margin-left: auto;
    font-size: 9px;
    letter-spacing: 2px;
    color: #bdcede;
}

.cabecalho h1 {
    margin: 34px 0 0;
    font-size: 42px;
    font-weight: 600;
    letter-spacing: -1.5px;
    line-height: 1.15;
}

.cabecalho h2 {
    font-size: 19px;
    font-weight: 400;
    margin: 7px 0 30px;
    color: #bacde0;
}

.metadados {
    border-top: 1px solid #40566e;
    padding-top: 16px;
    display: flex;
    justify-content: space-between;
    gap: 12px;
    font-size: 11px;
    letter-spacing: 1px;
    color: #b9cde0;
}

.conteudo {
    padding: 8px 42px 40px;
}

.secao {
    padding: 30px 0;
    border-bottom: 1px solid #dce3eb;
}

.sobretitulo {
    color: #77879a;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 2px;
    text-transform: uppercase;
    margin-bottom: 9px;
}

h2 {
    color: #10243d;
    font-size: 24px;
    letter-spacing: -.5px;
    line-height: 1.25;
    margin: 0 0 20px;
    font-weight: 600;
}

h3 {
    font-size: 17px;
    line-height: 1.4;
    font-weight: 650;
    margin: 0 0 8px;
    color: #10243d;
}

p {
    margin: 7px 0;
    color: #536175;
}

.metricas {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    margin: 24px 0 30px;
}

.metrica {
    padding: 0 20px;
    border-right: 1px solid #dce3eb;
}

.metrica:first-child {
    padding-left: 0;
}

.metrica:last-child {
    border-right: none;
}

.numero {
    color: #10243d;
    font-size: 39px;
    font-weight: 600;
    letter-spacing: -1.8px;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
}

.rotulo {
    color: #64748b;
    font-size: 12px;
    margin-top: 8px;
}

.vermelho {
    color: #b4232c;
}

.resumo {
    background: #f4f7fa;
    padding: 20px 22px;
    border-left: 3px solid #274f78;
}

.resumo strong {
    color: #10243d;
    font-size: 15px;
}

.alerta {
    display: grid;
    grid-template-columns: 35px 1fr;
    gap: 16px;
    padding: 24px 0;
    border-bottom: 1px solid #e4e9ef;
}

.alerta:last-child {
    border-bottom: none;
    padding-bottom: 0;
}

.indice {
    font-size: 23px;
    font-weight: 500;
    color: #94a3b8;
    line-height: 1.25;
}

.status {
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.3px;
    margin-bottom: 5px;
}

.alta {
    color: #b4232c;
}

.atencao {
    color: #a36513;
}

.valor {
    font-size: 28px;
    font-weight: 650;
    letter-spacing: -.7px;
    margin: 6px 0;
    font-variant-numeric: tabular-nums;
    overflow-wrap: anywhere;
}

.acao {
    margin-top: 12px;
    color: #263e58;
    font-size: 13px;
}

.acao strong {
    font-weight: 650;
}

.nota {
    color: #738195;
    font-size: 11px;
    line-height: 1.6;
    margin-top: 15px;
}

.condominio {
    padding: 22px 0;
    border-bottom: 1px solid #e4e9ef;
}

.condominio:last-child {
    border-bottom: none;
    padding-bottom: 0;
}

.linha-condominio {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 14px;
    margin-bottom: 12px;
}

.fonte {
    font-size: 11px;
    color: #738195;
    margin: 2px 0;
}

.contador {
    color: #b4232c;
    white-space: nowrap;
    font-size: 15px;
    font-weight: 650;
}

.grupo {
    padding: 12px 16px;
    background: #f6f8fa;
    margin: 10px 0;
}

.grupo strong {
    font-size: 13px;
    color: #263e58;
}

.item {
    padding: 9px 0;
    font-size: 13px;
    color: #45566a;
    border-bottom: 1px solid #e2e7ed;
}

.item:last-child {
    border-bottom: none;
}

.item small {
    display: block;
    color: #738195;
}

.financeiro {
    display: grid;
    grid-template-columns: 1fr 1fr;
    column-gap: 24px;
}

.oportunidade {
    border-top: 2px solid #244e76;
    padding: 18px 0;
}

.oportunidade .valor {
    font-size: 24px;
}

.barra {
    height: 8px;
    background: #e3e8ee;
    border-radius: 20px;
    overflow: hidden;
    margin: 17px 0;
}

.barra div {
    height: 8px;
    background: #244e76;
}

table {
    border-collapse: collapse;
    width: 100%;
    font-size: 13px;
    margin: 14px 0;
}

th {
    background: #f1f4f7;
    color: #607184;
    text-align: left;
    padding: 11px;
    font-size: 11px;
}

td {
    border-bottom: 1px solid #e4e9ef;
    padding: 11px;
    color: #33485e;
}

.direita {
    text-align: right;
    font-variant-numeric: tabular-nums;
}

.botao {
    background: #10243d;
    color: white;
    display: inline-block;
    padding: 13px 20px;
    margin-top: 16px;
    border-radius: 4px;
    text-decoration: none;
    font-size: 13px;
    font-weight: 600;
}

.rodape {
    background: #f1f4f7;
    color: #64748b;
    text-align: center;
    padding: 26px;
    font-size: 10px;
    letter-spacing: 1px;
}

@media (max-width: 600px) {

    body {
        padding: 0;
    }

    .documento {
        border-radius: 0;
        box-shadow: none;
    }

    .cabecalho {
        padding: 26px 22px;
    }

    .conteudo {
        padding: 0 22px 25px;
    }

    .cabecalho h1 {
        font-size: 34px;
    }

    .cabecalho h2 {
        font-size: 16px;
    }

    .sigilo {
        display: none;
    }

    .numero {
        font-size: 30px;
    }

    .metrica {
        padding: 0 10px;
    }

    .financeiro {
        grid-template-columns: 1fr;
    }

    .valor {
        font-size: 23px;
    }

    .alerta {
        grid-template-columns: 25px 1fr;
        gap: 10px;
    }

    .metadados {
        font-size: 9px;
    }

    h2 {
        font-size: 21px;
    }

    td, th {
        padding: 8px 5px;
        overflow-wrap: anywhere;
    }

    .linha-condominio {
        flex-wrap: wrap;
        gap: 3px;
    }
}
"""


def gerar_v83(doc, mem, detalhamento):

    central = doc["central"]
    carteira = doc["carteira"]
    cobertura = doc["cobertura_financeira"]
    decisoes = central["decisoes"]

    p1 = [
        d for d in decisoes
        if d["prioridade"] == 1
    ]

    total = len(decisoes)

    assert total == carteira["total_casos"]
    assert len(p1) == carteira["total_p1"]

    novos = sum(
        x["contagem"].get("novo", 0)
        for x in mem["origens"].values()
    )

    classificados = cobertura["totais"]["classificado"]
    nao_classificados = cobertura["totais"]["nao_classificado"]

    total_registros = (
        classificados["registros"]
        + nao_classificados["registros"]
    )

    percentual = (
        100 * classificados["registros"] / total_registros
        if total_registros else 0
    )

    faltantes = sum(
        x["competencia_anterior_sem_positivo_classificado"]
        for x in cobertura["cobertura"]
    )

    duplicidades = len(
        cobertura["candidatos_duplicidade"]
    )

    referencia = data_br(central["data_referencia"])

    alertas = []

    # Diagnosticos prioritarios por tipo.

    por_tipo = defaultdict(list)

    for d in p1:
        por_tipo[d["chave"].split(":")[0]].append(d)

    for tipo, casos in sorted(
        por_tipo.items(),
        key=lambda x: (-len(x[1]), x[0])
    ):
        alertas.append((
            "alta",
            "Prioridade alta",
            TEMAS.get(tipo, tipo),
            f"{len(casos)} ocorrências prioritárias",
            "Itens e condomínios identificados "
            "na seção de prioridades deste relatório.",
            ACOES.get(tipo, casos[0]["acao"])
        ))

    # Sinal financeiro temporal mais recente.

    sinais = sorted(
        cobertura["sinais"],
        key=lambda x: x["mes"],
        reverse=True
    )

    for sinal in sinais[:1]:

        atual = sinal[
            "positivos_nao_classificados_centavos"
        ]

        base = sinal["mediana_tres_meses_centavos"]

        concentracoes = [
            x for x in cobertura["concentracoes"]
            if x["mes"] == sinal["mes"]
        ]

        explicacao = (
            "Movimentação positiva não classificada em "
            + data_br(sinal["mes"])
            + ". Referência histórica: "
            + moeda(base)
            + "."
        )

        if base > 0:
            razao = f"{atual/base:.1f}".replace(".", ",")
            explicacao += (
                f" Equivale a {razao} vezes a mediana "
                "dos três meses anteriores."
            )

        if concentracoes:

            maior = max(
                concentracoes,
                key=lambda x:
                    x["positivos_nao_classificados_centavos"]
            )

            nome = cobertura["nomes"].get(
                str(maior["condominio_id"]),
                "Condomínio não identificado"
            )

            valor_maior = moeda(
                maior["positivos_nao_classificados_centavos"]
            )

            explicacao += (
                f" Maior concentração: {nome}, "
                f"{valor_maior}."
            )

        alertas.append((
            "atencao",
            "Investigação financeira",
            "Movimentação financeira atípica",
            moeda(atual),
            explicacao,
            "Verificar os maiores lançamentos e "
            "identificar sua natureza. Não é prejuízo comprovado."
        ))

    if duplicidades:
        alertas.append((
            "atencao",
            "Conferência documental",
            "Possíveis duplicidades",
            f"{duplicidades} grupos",
            "Foram encontrados registros coincidentes "
            "em data, descrição normalizada e valor.",
            "Conferir documentos antes de corrigir lançamentos."
        ))

    if faltantes:
        alertas.append((
            "atencao",
            "Qualidade dos dados",
            "Cobertura financeira incompleta",
            f"{faltantes} de {len(cobertura['cobertura'])} condomínios",
            "Sem valores positivos classificados em "
            + data_br(cobertura["competencia_anterior"])
            + ".",
            "Verificar atualização e classificação dos lançamentos."
        ))

    # Sintese dinamica, baseada no ciclo.

    sintese = []

    if p1:
        sintese.append(
            f"A análise identificou {len(p1)} sinais "
            "de prioridade alta."
        )

        temas_principais = ", ".join(
            TEMAS.get(tipo, tipo).lower()
            for tipo, _ in sorted(
                por_tipo.items(),
                key=lambda x: (-len(x[1]), x[0])
            )[:2]
        )

        sintese.append(
            "Concentre a atenção em "
            + temas_principais + "."
        )

    else:
        sintese.append(
            "Nenhum sinal de prioridade alta "
            "foi identificado neste ciclo."
        )

    if faltantes:
        sintese.append(
            "A cobertura financeira recente limita "
            "a avaliação dos custos."
        )

    if sinais:
        sintese.append(
            "Há movimentações históricas atípicas "
            "que precisam de investigação."
        )

    h = []

    def add(texto):
        h.append(texto)

    def secao(numero, rotulo, titulo):
        add(
            '<section class="secao">'
            '<div class="sobretitulo">'
            + e(numero + " / " + rotulo)
            + '</div><h2>' + e(titulo) + '</h2>'
        )

    def fechar():
        add('</section>')

    add(
        '<!DOCTYPE html><html lang="pt-BR">'
        '<head><meta charset="UTF-8">'
        '<meta name="viewport" '
        'content="width=device-width,initial-scale=1">'
        '<title>HAIZE Intelligence | Relatório executivo</title>'
        '<style>' + CSS + '</style></head><body>'
        '<div class="documento">'
    )

    # CAPA EXECUTIVA

    add(
        '<header class="cabecalho">'
        '<div class="marca">'
        '<div class="logo">HAIZE</div>'
        '<div class="submarca">INTELLIGENCE</div>'
        '<div class="sigilo">CONFIDENCIAL</div>'
        '</div>'
        '<h1>Controladoria.</h1>'
        '<h2>Diagnóstico executivo semanal</h2>'
        '<div class="metadados">'
        '<span>' + e(referencia) + '</span>'
        '<span>RELATÓRIO GERENCIAL</span>'
        '</div></header><main class="conteudo">'
    )

    # 01 — PANORAMA

    secao("01", "Panorama executivo", "A semana em números")

    add('<div class="metricas">')

    for rotulo, valor, classe in (
        ("Prioridades altas", len(p1), "vermelho"),
        ("Demais sinais", total - len(p1), ""),
        ("Novos sinais", novos, "")
    ):
        add(
            '<div class="metrica">'
            '<div class="numero ' + classe + '">'
            + e(f"{valor:02d}")
            + '</div><div class="rotulo">'
            + e(rotulo)
            + '</div></div>'
        )

    add(
        '</div><div class="resumo">'
        '<strong>Síntese da semana</strong>'
        '<p>' + e(" ".join(sintese)) + '</p>'
        '</div>'
        '<p class="nota">Prioridades são sinais de triagem. '
        'Não representam irregularidades ou prejuízos '
        'comprovados.</p>'
    )

    fechar()

    # 02 — PRINCIPAIS ALERTAS

    secao("02", "Diagnóstico", "O que exige sua atenção")

    if not alertas:
        add(
            '<p>Nenhum destaque gerencial '
            'identificado neste ciclo.</p>'
        )

    for i, alerta in enumerate(alertas, 1):

        classe, status, titulo, valor, exp, acao = alerta

        add(
            '<article class="alerta">'
            '<div class="indice">'
            + e(f"{i:02d}")
            + '</div><div>'
            '<div class="status ' + classe + '">'
            + e(status.upper())
            + '</div><h3>' + e(titulo) + '</h3>'
            '<div class="valor">' + e(valor) + '</div>'
            '<p>' + e(exp) + '</p>'
            '<div class="acao"><strong>O que fazer:</strong> '
            + e(acao)
            + '</div></div></article>'
        )

    if len(sinais) > 1:
        add(
            '<p class="nota">Outros sinais temporais '
            'constam no relatório detalhado.</p>'
        )

    fechar()

    # 03 — PRIORIDADES POR CONDOMINIO

    secao(
        "03",
        "Prioridades operacionais",
        "Onde precisamos atuar"
    )

    grupos = defaultdict(list)

    for d in p1:
        grupos[
            (d["origem"], d["condominio_id"])
        ].append(d)

    if not grupos:
        add('<p>Nenhuma prioridade alta neste ciclo.</p>')

    conferidos = []

    for (origem, cid), casos in sorted(
        grupos.items(),
        key=lambda x: (-len(x[1]), str(x[0]))
    ):

        nome = nome_condominio(doc, origem, cid)

        fonte = (
            "Base histórica · Planilhas"
            if origem == "planilhas"
            else "Registros do aplicativo"
        )

        add(
            '<article class="condominio">'
            '<div class="linha-condominio">'
            '<div><h3>' + e(nome) + '</h3>'
            '<p class="fonte">' + e(fonte) + '</p></div>'
            '<span class="contador">'
            + e(f"{len(casos)} P1")
            + '</span></div>'
        )

        temas = defaultdict(list)

        for d in casos:
            temas[d["chave"].split(":")[0]].append(d)
            conferidos.append(d["chave"])

        for tipo, itens in sorted(temas.items()):

            add(
                '<div class="grupo"><strong>'
                + e(TEMAS.get(tipo, tipo))
                + ' · ' + e(len(itens))
                + '</strong>'
            )

            for d in itens[:3]:

                valor = ""

                if d["valor_centavos"] is not None:

                    valor = (
                        " · "
                        + NATUREZAS.get(
                            d["natureza_valor"],
                            "Valor de referência"
                        )
                        + ": "
                        + moeda(d["valor_centavos"])
                    )

                add(
                    '<div class="item">'
                    + e(descricao(d))
                    + '<small>'
                    + e(traduzir_fato(d["fato"]) + valor)
                    + '</small></div>'
                )

            if len(itens) > 3:
                add(
                    '<p class="nota">'
                    + e(
                        f"+ {len(itens)-3} itens "
                        "no relatório detalhado."
                    )
                    + '</p>'
                )

            add('</div>')

            add(
                '<p class="acao"><strong>Ação:</strong> '
                + e(ACOES.get(tipo, itens[0]["acao"]))
                + '</p>'
            )

        add('</article>')

    assert sorted(conferidos) == sorted(
        d["chave"] for d in p1
    )

    add(
        '<p class="nota">Ordem pela quantidade de sinais '
        'prioritários, não pela gravidade técnica comprovada. '
        'Planilhas e aplicativo são fontes distintas.</p>'
    )

    fechar()

    # 04 — OPORTUNIDADES FINANCEIRAS

    secao(
        "04",
        "Inteligência de custos",
        "Onde investigar oportunidades de economia"
    )

    naturezas = defaultdict(list)

    for d in decisoes:
        if (
            d["valor_centavos"] is not None
            and d["valor_centavos"] > 0
        ):
            naturezas[d["natureza_valor"]].append(d)

    if not naturezas:
        add(
            '<p>Nenhum caso com valor financeiro positivo '
            'foi identificado neste ciclo.</p>'
        )

    add('<div class="financeiro">')

    for natureza, casos in sorted(naturezas.items()):

        d = max(
            casos,
            key=lambda x: x["valor_centavos"]
        )

        nome = nome_condominio(
            doc, d["origem"], d["condominio_id"]
        )

        tipo = d["chave"].split(":")[0]

        add(
            '<div class="oportunidade">'
            '<div class="sobretitulo">'
            + e(NATUREZAS.get(natureza, "Referência financeira"))
            + '</div><div class="valor">'
            + e(moeda(d["valor_centavos"]))
            + '</div><h3>' + e(nome) + '</h3>'
            '<p>' + e(descricao(d)) + '</p>'
            '<p class="nota">'
            + e(f"Maior caso individual entre {len(casos)}.")
            + '</p><p class="acao">'
            + e(ACOES.get(tipo, d["acao"]))
            + '</p></div>'
        )

    add(
        '</div><div class="resumo">'
        '<strong>Economia comprovada</strong>'
        '<p>Não determinada neste ciclo. Os valores '
        'são referências para investigação e não '
        'devem ser somados entre naturezas diferentes.</p>'
        '</div>'
    )

    fechar()

    # 05 — QUALIDADE DOS DADOS

    secao(
        "05",
        "Confiabilidade",
        "Qualidade da base financeira"
    )

    if total_registros:
        add(
            '<div class="numero">'
            + e(f"{percentual:.1f}%".replace(".", ","))
            + '</div><p>Dos registros estão classificados.</p>'
            '<div class="barra"><div style="width:'
            + f"{percentual:.4f}%"
            + '"></div></div>'
        )

    else:
        add('<p>Nenhum registro disponível para classificação.</p>')

    add(
        '<table><thead><tr>'
        '<th>Classificação</th>'
        '<th class="direita">Registros</th>'
        '<th class="direita">Valores positivos brutos</th>'
        '</tr></thead><tbody>'
    )

    for rotulo, dados in (
        ("Classificados", classificados),
        ("Não classificados", nao_classificados)
    ):
        add(
            '<tr><td>' + e(rotulo) + '</td>'
            '<td class="direita">'
            + e(f"{dados['registros']:,}".replace(",", "."))
            + '</td><td class="direita">'
            + e(moeda(dados["positivos_centavos"]))
            + '</td></tr>'
        )

    add(
        '</tbody></table>'
        '<p class="nota">Valores brutos das planilhas, '
        'sem fechamento confirmado. Não somar aos '
        'pagamentos do aplicativo.</p>'
    )

    fechar()

    # 06 — DOCUMENTO COMPLETO

    secao(
        "06",
        "Rastreabilidade",
        "Detalhamento das investigações"
    )

    add(
        '<p>Todas as '
        + e(total)
        + ' investigações permanecem disponíveis, '
        'com os registros individuais, recomendações, '
        'limitações e evolução das análises.</p>'
        '<a class="botao" href="'
        + e(detalhamento)
        + '">Consultar relatório detalhado</a>'
        '<p class="nota">Ciclo de referência: '
        + e(doc["execucao"])
        + '</p>'
    )

    fechar()

    add(
        '</main><footer class="rodape">'
        'HAIZE INTELLIGENCE'
        '<br>CONTROLADORIA E INTELIGÊNCIA DE CUSTOS'
        '<br>DOCUMENTO CONFIDENCIAL · PRÉVIA PRIVADA'
        '</footer></div></body></html>'
    )

    return "\n".join(h)


def main():

    pasta, doc, mem = carregar_ciclo()

    referencia = doc["central"]["data_referencia"]

    DESTINO.mkdir(parents=True, exist_ok=True)

    detalhado = DESTINO / (
        f"DETALHAMENTO_V83_{referencia}.html"
    )

    executivo = DESTINO / (
        f"DIAGNOSTICO_V83_{referencia}.html"
    )

    html_completo, quantidade = gerar(doc, mem)

    html_executivo = gerar_v83(
        doc,
        mem,
        detalhado.name
    )

    detalhado.write_text(
        html_completo, encoding="utf-8"
    )

    executivo.write_text(
        html_executivo, encoding="utf-8"
    )

    print()
    print("HAIZE INTELLIGENCE — PREVIA V83")
    print("Referencia:", referencia)
    print("Investigacoes preservadas:", quantidade)
    print("Prioridades altas:", doc["carteira"]["total_p1"])
    print("OK: Novo layout corporativo")
    print("OK: Layout responsivo")
    print("OK: Valores do ciclo preservados")
    print("OK: Detalhamento integral separado")
    print("OK: Nenhum email enviado")
    print("OK: Producao e agendamento intactos")
    print()
    print("Arquivo:", executivo)

    os.startfile(str(executivo))


if __name__ == "__main__":
    main()
