
# -*- coding: utf-8 -*-

import json
import hashlib
import os

from pathlib import Path
from collections import defaultdict, Counter
from html import escape
from datetime import date
from decimal import Decimal


RAIZ = (
    Path.home()
    / "Documents"
    / "HAIZE_INTELLIGENCE_V80_PRIVADA"
)

ORIGEM = RAIZ / "PRODUCAO_INTEGRADA"
DESTINO = RAIZ / "PREVIAS_RELATORIO_V81"


def e(valor):
    return escape(str(valor), quote=True)


def moeda(centavos):
    if centavos is None:
        return "Não informado"

    valor = Decimal(str(centavos)) / 100
    texto = f"{valor:,.2f}"

    return "R$ " + texto.replace(
        ",", "_"
    ).replace(".", ",").replace("_", ".")


def data_br(valor):
    if not valor:
        return "Não informada"

    try:
        if len(valor) == 7:
            ano, mes = valor.split("-")
            return f"{mes}/{ano}"

        return date.fromisoformat(
            valor
        ).strftime("%d/%m/%Y")

    except (ValueError, TypeError):
        return str(valor)


def carregar_ciclo():
    candidatos = []

    for pasta in ORIGEM.glob("ciclo_*"):
        arquivo = pasta / "CICLO_INTEGRADO.json"
        integridade = pasta / "INTEGRIDADE_SHA256.txt"
        memoria = pasta / "MEMORIA_INVESTIGACOES.json"
        email = pasta / "PARECER_INTEGRADO_EMAIL.eml"

        if not all(
            ar.is_file() and not ar.is_symlink()
            for ar in (
                arquivo, integridade, memoria, email
            )
        ):
            continue

        raw = arquivo.read_bytes()

        if hashlib.sha256(raw).hexdigest() != (
            integridade.read_text(
                encoding="utf-8"
            ).strip()
        ):
            continue

        doc = json.loads(raw)

        if (
            doc["estado"] != "PRODUCAO_INTEGRADA_AUDITADA"
            or doc["execucao"] != pasta.name[6:]
        ):
            continue

        candidatos.append((
            doc["central"]["data_referencia"],
            email.stat().st_mtime_ns,
            pasta,
            doc
        ))

    if not candidatos:
        raise RuntimeError(
            "Nenhum ciclo semanal completo encontrado."
        )

    _, _, pasta, doc = max(
        candidatos,
        key=lambda item: (item[0], item[1])
    )

    mem = json.loads(
        (pasta / "MEMORIA_INVESTIGACOES.json")
        .read_text(encoding="utf-8")
    )

    return pasta, doc, mem


TEMAS = {
    "agenda": "Manutenções programadas",
    "historico": "Aumento de despesas",
    "recorrencia": "Despesas recorrentes",
    "solicitacao": "Compras e pagamentos",
    "operacional": "Serviços e vistorias",
    "concentracao": "Concentração de fornecedores",
    "demanda": "Compras compartilhadas"
}

FATOS = {
    "prazo_registrado_vencido":
        "Prazo registrado vencido",

    "prazo_em_30_dias":
        "Vencimento nos próximos 30 dias",

    "sem_proxima_data":
        "Próxima manutenção sem data definida",

    "datas_inconsistentes":
        "Datas inconsistentes",

    "identificacao_ambigua":
        "Atividade com identificação ambígua",

    "pago_acima_do_aprovado":
        "Pagamento acima do valor aprovado",

    "pago_acima_do_realizado":
        "Pagamento acima do valor realizado",

    "realizado_acima_do_aprovado":
        "Valor realizado acima do aprovado"
}

NATUREZAS = {
    "impacto_adicional_historico_simulado":
        "Diferença histórica exploratória",

    "impacto_adicional_historico":
        "Diferença histórica observada",

    "gasto_observado_nao_adicional":
        "Gasto recorrente observado",

    "maior_diferenca_da_solicitacao_nao_somavel":
        "Maior diferença da solicitação",

    "diferenca_orcamentaria_aproximada":
        "Diferença orçamentária aproximada",

    "volume_realizado_aproximado":
        "Volume realizado aproximado"
}


def traduzir_fato(texto):
    return "; ".join(
        FATOS.get(
            parte.strip(),
            parte.strip().replace("_", " ")
        )
        for parte in texto.split(";")
    )


def descricao(d):
    r = d["referencias"]
    tipo = d["chave"].split(":")[0]

    if tipo == "agenda":
        return (
            str(r.get("nome") or "Atividade sem nome")
            + " — vencimento: "
            + data_br(r.get("proxima"))
        )

    if tipo == "historico":
        return str(
            r.get("categoria") or "Categoria não informada"
        )

    if tipo == "recorrencia":
        partes = d["chave"].split(":", 3)
        return (
            partes[-1]
            if len(partes) == 4
            else "Manutenção recorrente"
        )

    if tipo == "solicitacao":
        return (
            "Solicitação nº "
            + str(r.get("solicitacao_id"))
        )

    if tipo == "operacional":
        return (
            str(r.get("tipo", "Registro"))
            + " nº "
            + str(r.get("id", ""))
            + (
                f" — {r['dias_atraso']} dias de atraso"
                if r.get("dias_atraso")
                else ""
            )
        )

    partes = d["chave"].split(":", 2)
    return partes[-1]


def gerar(doc, mem):
    central = doc["central"]
    carteira = doc["carteira"]
    cobertura = doc["cobertura_financeira"]
    app = doc["auditoria_app"]

    decisoes = central["decisoes"]

    assert len(decisoes) == carteira["total_casos"]
    assert sum(
        d["prioridade"] == 1
        for d in decisoes
    ) == carteira["total_p1"]

    html = []

    def add(texto):
        html.append(texto)

    def titulo(texto):
        add(
            '<h2 style="color:#17365d;font-size:21px;'
            'margin:30px 0 15px;padding-bottom:10px;'
            'border-bottom:2px solid #e2e8f0">'
            + e(texto) + "</h2>"
        )

    def paragrafo(texto):
        add(
            '<p style="font-size:14px;line-height:1.65;'
            'margin:10px 0;color:#475569">'
            + e(texto) + "</p>"
        )

    def tabela(cabecalhos, linhas):
        add(
            '<table width="100%" cellpadding="9" '
            'cellspacing="0" style="border-collapse:collapse;'
            'font-size:13px;line-height:1.5">'
        )

        add("<tr>")

        for c in cabecalhos:
            add(
                '<th align="left" style="background:#edf2f7;'
                'color:#17365d;border-bottom:1px solid #ccd7e4">'
                + e(c) + "</th>"
            )

        add("</tr>")

        for linha in linhas:
            add("<tr>")

            for valor in linha:
                add(
                    '<td valign="top" style="color:#334155;'
                    'border-bottom:1px solid #e2e8f0">'
                    + e(valor) + "</td>"
                )

            add("</tr>")

        add("</table>")

    def indicador(nome, valor, cor="#17365d"):
        add(
            '<td width="50%" style="padding:15px;'
            'border:1px solid #e2e8f0;'
            'background:#f8fafc">'
            '<div style="font-size:12px;color:#64748b">'
            + e(nome)
            + '</div><div style="font-size:26px;'
            'font-weight:bold;color:'
            + cor + '">' + e(valor)
            + "</div></td>"
        )

    add(
        '<!DOCTYPE html><html lang="pt-BR"><head>'
        '<meta charset="UTF-8">'
        '<meta name="viewport" '
        'content="width=device-width,initial-scale=1">'
        '<title>HAIZE Intelligence</title></head>'
        '<body style="margin:0;background:#eef2f6;'
        'font-family:Arial,sans-serif;color:#172b46">'
        '<table width="100%" cellspacing="0" cellpadding="12">'
        '<tr><td align="center">'
        '<table width="100%" cellspacing="0" cellpadding="0" '
        'style="max-width:800px;background:white">'
        '<tr><td style="background:#10233e;color:white;'
        'padding:30px">'
    )

    add(
        '<div style="letter-spacing:2px;font-size:12px;'
        'color:#a8c4e8">HAIZE INTELLIGENCE</div>'
        '<h1 style="font-size:27px;margin:14px 0">'
        'Relatório de Controladoria</h1>'
    )

    add(
        '<p style="font-size:14px;color:#dbeafe">'
        + e(data_br(central["data_referencia"]))
        + " | Relatório semanal</p>"
        '<div style="font-size:11px;color:#a8c4e8">'
        'CONFIDENCIAL — USO INTERNO</div>'
        '</td></tr><tr><td style="padding:24px">'
    )

    # 1. RESUMO EXECUTIVO

    titulo("01. Resumo executivo")

    novos = sum(
        x["contagem"].get("novo", 0)
        for x in mem["origens"].values()
    )

    add(
        '<table width="100%" cellspacing="8" '
        'cellpadding="0"><tr>'
    )

    indicador(
        "Sinais para investigação",
        carteira["total_casos"]
    )

    indicador(
        "Prioridade alta",
        carteira["total_p1"],
        "#b91c1c"
    )

    add("</tr><tr>")

    indicador(
        "Condomínios nas planilhas",
        len(doc["nomes_locais"])
    )

    indicador("Novos sinais", novos)

    add("</tr></table>")

    paragrafo(
        "Os sinais são pontos que precisam de verificação. "
        "Não representam irregularidades ou prejuízos comprovados."
    )

    # 2. PLANO DE ACAO

    titulo("02. O que precisa de atenção")

    grupos = defaultdict(list)

    for d in decisoes:
        if d["prioridade"] == 1:
            tipo = d["chave"].split(":")[0]
            grupos[tipo].append(d)

    for tipo, casos in sorted(
        grupos.items(),
        key=lambda item: (-len(item[1]), item[0])
    ):
        add(
            '<div style="border-left:4px solid #b91c1c;'
            'background:#f8fafc;padding:14px;'
            'margin:12px 0">'
            '<strong>' + e(TEMAS[tipo])
            + " — " + e(len(casos))
            + " ocorrências prioritárias</strong>"
        )

        for acao in dict.fromkeys(
            d["acao"] for d in casos
        ):
            paragrafo(acao)

        add("</div>")

    if not grupos:
        paragrafo(
            "Nenhuma ocorrência classificada como P1 neste ciclo."
        )

    # 3. ANALISE FINANCEIRA

    titulo("03. Análise financeira")

    c = cobertura["totais"]["classificado"]
    nc = cobertura["totais"]["nao_classificado"]

    total = c["registros"] + nc["registros"]

    percentual = (
        100 * c["registros"] / total
        if total else 0
    )

    paragrafo(
        f"{percentual:.1f}% dos registros estão classificados."
        .replace(".", ",")
    )

    add(
        '<table width="100%" cellspacing="0" '
        'style="height:15px"><tr>'
        f'<td width="{percentual:.3f}%" '
        'bgcolor="#2563eb"></td>'
        f'<td width="{100-percentual:.3f}%" '
        'bgcolor="#d97706"></td>'
        '</tr></table>'
    )

    tabela(
        ["Classificação", "Registros", "Valores brutos"],
        [
            [
                "Classificados",
                c["registros"],
                moeda(c["positivos_centavos"])
            ],
            [
                "Não classificados",
                nc["registros"],
                moeda(nc["positivos_centavos"])
            ]
        ]
    )

    paragrafo(
        "Valores positivos brutos das planilhas, "
        "sem fechamento financeiro confirmado."
    )

    for sinal in cobertura["sinais"]:
        atual = sinal[
            "positivos_nao_classificados_centavos"
        ]

        base = sinal["mediana_tres_meses_centavos"]

        add(
            '<h3 style="color:#b45309">'
            'Movimentação atípica — '
            + e(data_br(sinal["mes"]))
            + "</h3>"
        )

        tabela(
            ["Indicador", "Valor"],
            [
                ["Movimentação observada", moeda(atual)],
                ["Mediana dos três meses anteriores", moeda(base)]
            ]
        )

        concentracoes = [
            x for x in cobertura["concentracoes"]
            if x["mes"] == sinal["mes"]
        ]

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

            paragrafo(
                "Maior concentração: "
                + nome + " — "
                + moeda(
                    maior[
                        "positivos_nao_classificados_centavos"
                    ]
                )
                + ". Verificar origem e classificação."
            )

    paragrafo(
        f"{len(cobertura['candidatos_duplicidade'])} "
        "grupos candidatos a duplicidade. "
        "Nenhuma duplicidade confirmada automaticamente."
    )

    # 4. ANALISE POR CONDOMINIO

    titulo("04. Diagnóstico por condomínio")

    por_condominio = defaultdict(list)

    for d in decisoes:
        por_condominio[
            (d["origem"], d["condominio_id"])
        ].append(d)

    renderizadas = []

    for origem, cadastro in (
        ("planilhas", doc["nomes_locais"]),
        ("app", doc["nomes_app"])
    ):
        add(
            '<h3 style="color:#64748b;font-size:14px">'
            + (
                "BASE HISTÓRICA — PLANILHAS"
                if origem == "planilhas"
                else "REGISTROS DO APLICATIVO"
            )
            + "</h3>"
        )

        entradas = list(cadastro.items())

        if (origem, None) in por_condominio:
            entradas.append(
                (None, "Análise compartilhada")
            )

        entradas.sort(
            key=lambda x: (
                -sum(
                    d["prioridade"] == 1
                    for d in por_condominio.get(
                        (
                            origem,
                            int(x[0]) if x[0] else None
                        ),
                        []
                    )
                ),
                str(x[1])
            )
        )

        for cid, nome in entradas:
            chave = (
                origem,
                int(cid) if cid is not None else None
            )

            casos = por_condominio.get(chave, [])
            contagem = Counter(
                d["prioridade"] for d in casos
            )

            add(
                '<div style="border:1px solid #dce4ee;'
                'padding:16px;margin:15px 0">'
                '<h3 style="margin:0;color:#17365d">'
                + e(nome) + "</h3>"
            )

            paragrafo(
                f"{len(casos)} sinais | "
                f"{contagem[1]} prioridade alta | "
                f"{contagem[2]} média | "
                f"{contagem[3]} acompanhamento"
            )

            if not casos:
                paragrafo(
                    "Nenhum sinal identificado nos registros "
                    "analisados. Não confirma ausência de problemas."
                )

            agrupados = defaultdict(list)

            for d in casos:
                agrupados[
                    (
                        d["prioridade"],
                        d["chave"].split(":")[0],
                        d["fato"],
                        d["acao"]
                    )
                ].append(d)

            for chave_grupo, itens in sorted(
                agrupados.items()
            ):
                prioridade, tipo, fato, acao = chave_grupo

                cor = {
                    1: "#b91c1c",
                    2: "#b45309",
                    3: "#475569"
                }[prioridade]

                add(
                    '<p style="font-size:14px;'
                    'font-weight:bold;color:' + cor + '">'
                    + e(
                        f"P{prioridade} — {TEMAS[tipo]}"
                    )
                    + "</p>"
                )

                paragrafo(
                    traduzir_fato(fato)
                )

                linhas = []

                for d in itens:
                    renderizadas.append(d["chave"])

                    valor = d["valor_centavos"]

                    detalhes = descricao(d)

                    if valor is not None:
                        detalhes += (
                            " | "
                            + NATUREZAS.get(
                                d["natureza_valor"],
                                "Valor de referência"
                            )
                            + ": "
                            + moeda(valor)
                        )

                    linhas.append([detalhes])

                tabela(["Itens identificados"], linhas)

                paragrafo("Ação: " + acao)

                limites = dict.fromkeys(
                    limite
                    for d in itens
                    for limite in
                    d["hipoteses_nao_comprovadas"]
                )

                for limite in limites:
                    paragrafo(
                        "Observação: " + limite
                    )

            add("</div>")

    assert Counter(renderizadas) == Counter(
        d["chave"] for d in decisoes
    ), "FALHA: investigações omitidas ou repetidas"

    # 5. EVOLUCAO

    titulo("05. Evolução das investigações")

    estados = [
        ("novo", "Novos"),
        ("alterado", "Alterados"),
        ("persistente", "Persistentes"),
        ("reaparecido", "Reaparecidos"),
        ("nao_observado", "Não observados")
    ]

    linhas = []

    for chave, nome in estados:
        linhas.append([
            nome,
            mem["origens"]["planilhas"]
            ["contagem"].get(chave, 0),
            mem["origens"]["app_producao"]
            ["contagem"].get(chave, 0)
        ])

    tabela(
        ["Situação", "Planilhas", "Aplicativo"],
        linhas
    )

    paragrafo(
        "Alterado não significa agravado. "
        "Não observado não significa resolvido."
    )

    # 6. QUALIDADE E CONCLUSAO

    titulo("06. Qualidade dos dados e conclusão")

    tabela(
        ["Condomínio", "Último mês classificado"],
        [
            [
                cobertura["nomes"][
                    str(x["condominio_id"])
                ],
                data_br(
                    x["ultimo_mes_classificado_positivo"]
                )
            ]
            for x in cobertura["cobertura"]
        ]
    )

    faltantes = sum(
        x["competencia_anterior_sem_positivo_classificado"]
        for x in cobertura["cobertura"]
    )

    paragrafo(
        f"{faltantes} de {len(cobertura['cobertura'])} "
        "condomínios sem valores positivos classificados "
        "no mês anterior."
    )

    tabela(
        ["Monitoramento do aplicativo", "Quantidade"],
        [
            ["Condomínios", len(doc["nomes_app"])],
            ["Solicitações", app["solicitacoes"]],
            ["Lançamentos financeiros", app["lancamentos"]],
            ["Serviços", app["servicos"]],
            ["Vistorias", app["vistorias"]],
            [
                "Valor líquido registrado",
                moeda(app["pago_liquido_centavos"])
            ]
        ]
    )

    add(
        '<div style="background:#edf2f7;'
        'padding:18px;margin-top:20px">'
        '<strong>Conclusão executiva</strong>'
    )

    paragrafo(
        f"Priorizar a verificação dos "
        f"{carteira['total_p1']} sinais de prioridade alta, "
        "conciliar as movimentações atípicas e "
        "regularizar as bases financeiras incompletas."
    )

    paragrafo(
        "Economia efetivamente comprovada: "
        "não determinada por este ciclo."
    )

    add("</div>")

    paragrafo(
        "Não somar valores de naturezas diferentes nem "
        "somar os valores das planilhas aos pagamentos do app. "
        "As fontes históricas permanecem sem fechamento confirmado."
    )

    add(
        '</td></tr>'
        '<tr><td align="center" style="background:#10233e;'
        'padding:20px;color:#cbd5e1;font-size:11px">'
        'HAIZE INTELLIGENCE | INTELIGÊNCIA DE CUSTOS'
        '<br>Prévia privada — sem envio de e-mail'
        '<br>Ciclo: '
        + e(doc["execucao"])
        + '</td></tr></table></td></tr></table>'
        '</body></html>'
    )

    return "\n".join(html), len(renderizadas)


def main():
    pasta, doc, mem = carregar_ciclo()

    html, quantidade = gerar(doc, mem)

    DESTINO.mkdir(parents=True, exist_ok=True)

    arquivo = DESTINO / (
        "RELATORIO_EXECUTIVO_"
        + doc["central"]["data_referencia"]
        + ".html"
    )

    arquivo.write_text(html, encoding="utf-8")

    print()
    print("PREVIA EXECUTIVA GERADA")
    print("Referencia:", doc["central"]["data_referencia"])
    print("Ciclo:", pasta.name)
    print("Investigacoes preservadas:", quantidade)
    print("OK: Integridade do ciclo conferida")
    print("OK: Nenhuma investigacao omitida")
    print("OK: Valores originais preservados")
    print("OK: Nenhum acesso ao banco")
    print("OK: Nenhum email enviado")
    print("OK: Agendamento intacto")
    print()
    print("Arquivo:", arquivo)

    os.startfile(str(arquivo))


if __name__ == "__main__":
    main()
