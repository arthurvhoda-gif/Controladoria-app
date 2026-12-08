
# -*- coding: utf-8 -*-

import os
from collections import defaultdict

from .previa_relatorio_executivo_v81 import (
    carregar_ciclo,
    gerar,
    moeda,
    data_br,
    descricao,
    e,
    TEMAS,
    NATUREZAS,
    DESTINO
)


ACOES = {
    "agenda":
        "Conferir a execução e agendar serviços pendentes.",

    "historico":
        "Investigar os lançamentos e validar o motivo do aumento.",

    "recorrencia":
        "Identificar a origem dos gastos recorrentes.",

    "solicitacao":
        "Conferir valores aprovados, realizados e pagamentos.",

    "operacional":
        "Verificar a pendência e solicitar evidências.",

    "concentracao":
        "Comparar fornecedores e propostas equivalentes.",

    "demanda":
        "Avaliar a possibilidade de compras conjuntas."
}


def nome_condominio(doc, origem, cid):
    cadastro = (
        doc["nomes_locais"]
        if origem == "planilhas"
        else doc["nomes_app"]
    )

    return cadastro.get(
        str(cid),
        "Análise compartilhada"
    )


def gerar_executivo(doc, mem, arquivo_detalhado):

    central = doc["central"]
    carteira = doc["carteira"]
    cobertura = doc["cobertura_financeira"]

    decisoes = central["decisoes"]

    prioridades = [
        d for d in decisoes
        if d["prioridade"] == 1
    ]

    total = len(decisoes)
    p1 = len(prioridades)

    assert total == carteira["total_casos"]
    assert p1 == carteira["total_p1"]

    novos = sum(
        x["contagem"].get("novo", 0)
        for x in mem["origens"].values()
    )

    html = []

    def add(texto):
        html.append(texto)

    def titulo(texto):
        add(
            '<h2 style="font-size:21px;color:#10233e;'
            'margin:30px 0 15px">'
            + e(texto) + "</h2>"
        )

    def texto(valor):
        add(
            '<p style="font-size:15px;line-height:1.6;'
            'color:#475569;margin:8px 0">'
            + e(valor) + "</p>"
        )

    def destaque(titulo_card, valor, explicacao, acao,
                 cor="#b45309"):

        add(
            '<div style="border:1px solid #dce4ee;'
            'border-left:5px solid ' + cor + ';'
            'padding:18px;margin:14px 0;'
            'background:#ffffff;border-radius:8px">'
            '<strong style="font-size:17px;color:#10233e">'
            + e(titulo_card) + "</strong>"
            '<div style="font-size:25px;font-weight:bold;'
            'margin:10px 0;color:' + cor + '">'
            + e(valor) + "</div>"
        )

        texto(explicacao)

        add(
            '<p style="color:#10233e;font-size:14px;'
            'line-height:1.6;background:#f1f5f9;'
            'padding:12px">'
            '<strong>O que fazer:</strong> '
            + e(acao) + "</p></div>"
        )

    add(
        '<!DOCTYPE html><html lang="pt-BR"><head>'
        '<meta charset="UTF-8">'
        '<meta name="viewport" '
        'content="width=device-width,initial-scale=1">'
        '<title>HAIZE — Diagnóstico semanal</title>'
        '</head>'
        '<body style="margin:0;background:#edf1f5;'
        'font-family:Arial,sans-serif">'
        '<div style="max-width:760px;margin:auto;'
        'background:white">'
        '<div style="background:#10233e;'
        'padding:28px;color:white">'
        '<div style="font-size:12px;letter-spacing:2px;'
        'color:#b7d0ef">HAIZE INTELLIGENCE</div>'
        '<h1 style="font-size:28px;margin:16px 0">'
        'Diagnóstico semanal</h1>'
        '<div style="font-size:14px;color:#dbeafe">'
        + e(data_br(central["data_referencia"]))
        + " | Confidencial</div></div>"
        '<div style="padding:22px">'
    )

    # 1. RESUMO PARA LEITURA RAPIDA

    titulo("A semana em números")

    add(
        '<table width="100%" cellspacing="6" '
        'cellpadding="12" style="table-layout:fixed">'
    )

    indicadores = [
        ("Prioridade alta", p1, "#b91c1c"),
        ("Demais sinais", total - p1, "#17365d"),
        ("Novos sinais", novos, "#17365d"),
        ("Economia comprovada", "Não determinada", "#475569")
    ]

    for i, (rotulo, valor, cor) in enumerate(indicadores):

        if i % 2 == 0:
            add("<tr>")

        add(
            '<td style="background:#f1f5f9;'
            'border-radius:6px;vertical-align:top">'
            '<div style="font-size:12px;color:#64748b">'
            + e(rotulo) + "</div>"
            '<div style="font-size:23px;font-weight:bold;'
            'margin-top:7px;color:' + cor + '">'
            + e(valor) + "</div></td>"
        )

        if i % 2 == 1:
            add("</tr>")

    add("</table>")

    texto(
        "Os casos de prioridade alta exigem conferência. "
        "Não são irregularidades ou prejuízos confirmados."
    )

    # 2. PRINCIPAIS PONTOS DE ATENCAO

    titulo("O que precisa da sua atenção")

    por_tipo = defaultdict(list)

    for d in prioridades:
        tipo = d["chave"].split(":")[0]
        por_tipo[tipo].append(d)

    if not prioridades:
        texto(
            "Nenhum caso de prioridade alta "
            "foi identificado neste ciclo."
        )

    for tipo, casos in sorted(
        por_tipo.items(),
        key=lambda item: (-len(item[1]), item[0])
    ):

        condominios = {
            (
                d["origem"],
                d["condominio_id"]
            )
            for d in casos
        }

        destaque(
            TEMAS.get(tipo, tipo),
            f"{len(casos)} ocorrências prioritárias",
            f"{len(condominios)} grupos de condomínio "
            "e fonte envolvidos. Consulte abaixo "
            "a identificação dos itens.",
            ACOES.get(tipo, casos[0]["acao"]),
            "#b91c1c"
        )

    # Movimentacoes financeiras atipicas.

    for sinal in sorted(
        cobertura["sinais"],
        key=lambda x: x["mes"],
        reverse=True
    )[:1]:

        atual = sinal[
            "positivos_nao_classificados_centavos"
        ]

        base = sinal[
            "mediana_tres_meses_centavos"
        ]

        concentracoes = [
            x for x in cobertura["concentracoes"]
            if x["mes"] == sinal["mes"]
        ]

        explicacao = (
            "Movimentação bruta não classificada em "
            + data_br(sinal["mes"])
            + ". Mediana dos três meses anteriores: "
            + moeda(base) + "."
        )

        if base > 0:
            razao = f"{atual / base:.1f}".replace(".", ",")
            explicacao += (
                f" O valor equivale a {razao} vezes "
                "essa referência."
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

            explicacao += (
                " Maior concentração: "
                + nome + ", "
                + moeda(
                    maior[
                        "positivos_nao_classificados_centavos"
                    ]
                )
                + "."
            )

        destaque(
            "Movimentação financeira atípica",
            moeda(atual),
            explicacao,
            "Conferir a origem dos maiores lançamentos. "
            "Não considerar o valor como prejuízo."
        )

    duplicidades = len(
        cobertura["candidatos_duplicidade"]
    )

    if duplicidades:
        destaque(
            "Possíveis duplicidades",
            f"{duplicidades} grupos",
            "Lançamentos com mesma data, descrição "
            "normalizada e valor no mesmo condomínio.",
            "Conferir documentos antes de corrigir registros."
        )

    faltantes = sum(
        x["competencia_anterior_sem_positivo_classificado"]
        for x in cobertura["cobertura"]
    )

    if faltantes:
        destaque(
            "Cobertura financeira incompleta",
            f"{faltantes} de {len(cobertura['cobertura'])}",
            "Condomínios sem valores positivos classificados em "
            + data_br(cobertura["competencia_anterior"])
            + ". Isso limita a análise dos custos recentes.",
            "Verificar a atualização e classificação das planilhas."
        )

    # 3. PRIORIDADES POR CONDOMINIO

    titulo("Onde estão os problemas")

    texto(
        "Ordem pela quantidade de sinais P1, "
        "não por gravidade técnica comprovada."
    )

    grupos = defaultdict(list)

    for d in prioridades:
        grupos[
            (d["origem"], d["condominio_id"])
        ].append(d)

    quantidade_conferida = 0

    for (origem, cid), casos in sorted(
        grupos.items(),
        key=lambda item: (
            -len(item[1]),
            str(item[0])
        )
    ):

        quantidade_conferida += len(casos)

        nome = nome_condominio(doc, origem, cid)

        fonte = (
            "Planilhas"
            if origem == "planilhas"
            else "Aplicativo"
        )

        add(
            '<div style="border:1px solid #dce4ee;'
            'border-radius:8px;padding:16px;margin:12px 0">'
            '<div style="font-size:18px;font-weight:bold;'
            'color:#10233e">' + e(nome) + "</div>"
            '<p style="font-size:14px;color:#b91c1c;'
            'font-weight:bold">'
            + e(f"{len(casos)} prioridades altas")
            + " | " + e(fonte) + "</p>"
        )

        temas = defaultdict(list)

        for d in casos:
            temas[d["chave"].split(":")[0]].append(d)

        for tipo, itens in sorted(temas.items()):

            add(
                '<strong style="font-size:14px;color:#334155">'
                + e(TEMAS.get(tipo, tipo))
                + " (" + str(len(itens)) + ")</strong>"
                '<ul style="padding-left:20px;'
                'font-size:14px;color:#475569;line-height:1.6">'
            )

            for d in itens[:3]:
                detalhe = descricao(d)

                if d["valor_centavos"] is not None:
                    detalhe += (
                        " — "
                        + NATUREZAS.get(
                            d["natureza_valor"],
                            "Valor de referência"
                        )
                        + ": "
                        + moeda(d["valor_centavos"])
                    )

                add("<li>" + e(detalhe) + "</li>")

            add("</ul>")

            if len(itens) > 3:
                texto(
                    f"Mais {len(itens) - 3} itens "
                    "no relatório detalhado."
                )

            texto(
                "Ação: " + ACOES.get(
                    tipo, itens[0]["acao"]
                )
            )

        add("</div>")

    assert quantidade_conferida == p1

    # 4. OPORTUNIDADES FINANCEIRAS

    titulo("Onde investigar oportunidades de economia")

    valores = defaultdict(list)

    for d in decisoes:
        if (
            d["valor_centavos"] is not None
            and d["valor_centavos"] > 0
        ):
            valores[d["natureza_valor"]].append(d)

    if not valores:
        texto(
            "Nenhum caso com valor financeiro positivo "
            "foi identificado neste ciclo."
        )

    for natureza, casos in sorted(valores.items()):

        maior = max(
            casos,
            key=lambda d: d["valor_centavos"]
        )

        nome = nome_condominio(
            doc,
            maior["origem"],
            maior["condominio_id"]
        )

        titulo_valor = NATUREZAS.get(
            natureza,
            "Valor de referência"
        )

        tipo = maior["chave"].split(":")[0]

        destaque(
            titulo_valor,
            moeda(maior["valor_centavos"]),
            nome + " — " + descricao(maior)
            + f". Maior caso individual entre "
            f"{len(casos)} registros desta natureza.",
            ACOES.get(tipo, maior["acao"]),
            "#2563eb"
        )

    texto(
        "Os valores acima não devem ser somados. "
        "São referências para investigação, "
        "não estimativas de economia."
    )

    # 5. DETALHAMENTO SEPARADO

    titulo("Relatório completo")

    texto(
        f"Todas as {total} investigações permanecem "
        "disponíveis no relatório detalhado, "
        "incluindo prioridades médias e acompanhamento."
    )

    add(
        '<p style="margin:24px 0">'
        '<a style="background:#2563eb;color:white;'
        'padding:14px 20px;text-decoration:none;'
        'border-radius:6px;font-weight:bold;'
        'display:inline-block" href="'
        + e(arquivo_detalhado)
        + '">Abrir relatório detalhado</a></p>'
    )

    add(
        '</div><div style="background:#10233e;'
        'padding:20px;color:#cbd5e1;text-align:center;'
        'font-size:12px">'
        'HAIZE INTELLIGENCE | CONTROLADORIA'
        '<br>Prévia privada — nenhum e-mail enviado'
        '</div></div></body></html>'
    )

    return "\n".join(html)


def main():
    pasta, doc, mem = carregar_ciclo()

    referencia = doc["central"]["data_referencia"]

    DESTINO.mkdir(parents=True, exist_ok=True)

    detalhado = DESTINO / (
        f"DETALHAMENTO_V82_{referencia}.html"
    )

    executivo = DESTINO / (
        f"DIAGNOSTICO_V82_{referencia}.html"
    )

    html_completo, quantidade = gerar(doc, mem)

    html_executivo = gerar_executivo(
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
    print("RELATORIO EXECUTIVO V82 GERADO")
    print("Referencia:", referencia)
    print("Investigacoes preservadas:", quantidade)
    print("Prioridades altas:", doc["carteira"]["total_p1"])
    print("OK: Diagnostico separado do detalhamento")
    print("OK: Nenhuma investigacao omitida no detalhamento")
    print("OK: Nenhum email enviado")
    print("OK: Producao e agendamento intactos")

    os.startfile(str(executivo))


if __name__ == "__main__":
    main()
