# -*- coding: utf-8 -*-
"""HAIZE Intelligence - parecer semanal integrado de producao."""

import argparse
import hashlib
import json
import sqlite3
import sys
import tempfile

from datetime import date, datetime
from email.message import EmailMessage
from email.policy import SMTP
from email.parser import BytesParser
from email import policy
from pathlib import Path
from contextlib import closing

import intelligence_memoria_producao_v80 as memoria
import intelligence_producao_v80 as producao

from intelligence_agendamento_v80 import atomico
from intelligence_cobertura_ciclo_v80 import linhas_cobertura
from intelligence_parecer_email_v80 import moeda
from intelligence_parecer_email_v80 import DESTINO
from intelligence_email_v80 import senha_app
from intelligence_email_v80 import NaoEnviado, ErroEmail
from intelligence_semanal_real_v80 import executar
from intelligence_semanal_real_v80 import consultar_envio

REPO = memoria.REPO
RAIZ = memoria.RAIZ

RAIZ_ANTIGA = (
    RAIZ.parent / "PREVIAS_DEFINITIVAS"
)

def exigir(ok, codigo):
    if not ok:
        raise ValueError(codigo)

def preparar_transporte():
    """Preserva o transporte homologado e separa o novo formato."""

    origem = REPO / "backend" / "intelligence_envio_real_v80.py"

    destino = (
        REPO / "backend" / "intelligence_envio_producao_v80.py"
    )

    codigo = origem.read_text(encoding="utf-8-sig")

    trocas = {
        "HAIZE INTELLIGENCE | Prévia local ":
            "HAIZE INTELLIGENCE | Parecer integrado ",
        "<haize-v80-local-":
            "<haize-v80-producao-"
    }

    for antigo, novo in trocas.items():

        exigir(
            codigo.count(antigo) == 1,
            "TRANSPORTE_ORIGEM_DIVERGENTE"
        )

        codigo = codigo.replace(antigo, novo, 1)

    compile(codigo, str(destino), "exec")

    dados = codigo.encode("utf-8")

    if destino.exists():
        exigir(
            destino.read_bytes() == dados,
            "TRANSPORTE_ALTERADO"
        )
    else:
        atomico(destino, dados)

def credencial_gmail():

    protecao = producao.protecao_windows()

    p = protecao.arquivo_credencial().with_name(
        "gmail-homologacao.dpapi"
    )

    exigir(
        p.is_file()
        and not p.is_symlink()
        and 0 < p.stat().st_size <= 65536,
        "GMAIL_CREDENCIAL_AUSENTE"
    )

    raw = protecao.dpapi(p.read_bytes(), False)

    prefixo = b"HAIZE-GMAIL-HOMOLOGACAO:"

    exigir(
        raw.startswith(prefixo),
        "GMAIL_CREDENCIAL_INVALIDA"
    )

    return senha_app(
        raw[len(prefixo):].decode("ascii")
    )

def preparar(run, dia):

    from intelligence_envio_producao_v85 import validar_mensagem

    memoria.processar(run)

    pasta, raw, doc = memoria.carregar(run)

    exigir(
        doc["central"]["data_referencia"] == dia.isoformat(),
        "PARECER_DATA_DIVERGENTE"
    )

    memoria.preparar(doc)

    banco = RAIZ / "MEMORIA_PRODUCAO_V80.sqlite3"

    exigir(
        banco.is_file() and not banco.is_symlink(),
        "MEMORIA_AUSENTE"
    )

    with closing(sqlite3.connect(
        banco.as_uri() + "?mode=ro",
        uri=True
    )) as db:

        exigir(
            db.execute("PRAGMA application_id").fetchone()[0]
            == memoria.APP_ID,
            "MEMORIA_BANCO_INCORRETO"
        )

        row = db.execute(
            "SELECT sha,resumo FROM runs WHERE run=?",
            (run,)
        ).fetchone()

        exigir(
            row is not None
            and row[0] == hashlib.sha256(raw).hexdigest(),
            "MEMORIA_DIVERGENTE"
        )

        mem = json.loads(row[1])

    exigir(
        mem == json.loads(
            (pasta / "MEMORIA_INVESTIGACOES.json").read_bytes()
        ),
        "MEMORIA_ARQUIVO_DIVERGENTE"
    )

    central = doc["central"]
    carteira = doc["carteira"]
    aa = doc["auditoria_app"]
    al = doc["auditoria_local"]

    linhas = [
        "HAIZE INTELLIGENCE V8.0",
        "PARECER SEMANAL INTEGRADO DE PRODUÇÃO",
        "CONFIDENCIAL",
        "",
        f"Referência: {dia.isoformat()}",
        f"Competência histórica: {central['competencia']}",
        "",
        "RESUMO EXECUTIVO",
        f"Candidatos à investigação: {carteira['total_casos']}",
        f"Prioridades P1: {carteira['total_p1']}",
        f"Casos das planilhas: {al['decisoes']}",
        f"Casos do aplicativo: {aa['decisoes']}",
        f"Grupos na fila: {len(carteira['fila'])}",
        "",
        "FONTES ANALISADAS"
    ]

    for nome, estado in central["fontes"].items():
        linhas.append(f"{nome}: {estado}")

    linhas.extend([
        "",
        "COBERTURA DO APLICATIVO",
        f"Condomínios: {len(doc['nomes_app'])}",
        f"Solicitações: {aa['solicitacoes']}",
        f"Lançamentos financeiros: {aa['lancamentos']}",
        f"Serviços: {aa['servicos']}",
        f"Vistorias: {aa['vistorias']}",
        f"Valor líquido registrado: {moeda(aa['pago_liquido_centavos'])}",
        "Ausência de registros não comprova ausência de problemas.",
        "",
        "EVOLUÇÃO DAS INVESTIGAÇÕES"
    ])

    for origem, dados in mem["origens"].items():

        linhas.append(origem.upper())

        if dados["execucao_anterior"] is None:
            linhas.append("Sem ciclo anterior comparável.")

        for estado, quantidade in dados["contagem"].items():
            linhas.append(f"{estado}: {quantidade}")

        linhas.append("")

    cobertura = dict(doc["cobertura_financeira"])

    cobertura["nomes"] = {
        int(k): v
        for k, v in cobertura["nomes"].items()
    }

    for linha in linhas_cobertura(cobertura):
        linhas.append(
            linha.replace(
                "COBERTURA_FINANCEIRA.json",
                "CICLO_INTEGRADO.json"
            )
        )

    linhas.extend(["", "PRIORIDADES EXECUTIVAS", ""])

    decisoes = {
        d["chave"]: d
        for d in central["decisoes"]
    }

    for grupo in carteira["executivo"]:

        cadastro = (
            doc["nomes_locais"]
            if grupo["origem"] == "planilhas"
            else doc["nomes_app"]
        )

        nome = cadastro.get(
            str(grupo["condominio_id"]),
            "Sem vínculo / multicondomínio"
        )

        linhas.append(
            f"P{grupo['prioridade']} | "
            f"{nome} | {grupo['tema']} | "
            f"{grupo['origem']}"
        )

        for chave in grupo["chaves"]:

            d = decisoes[chave]

            linhas.append("Fato: " + d["fato"])
            linhas.append("Ação recomendada: " + d["acao"])

            if d["valor_centavos"] is not None:

                linhas.append(
                    "Valor: " + moeda(d["valor_centavos"])
                )

                linhas.append(
                    "Natureza: " + d["natureza_valor"]
                )

            for limite in d["hipoteses_nao_comprovadas"]:
                linhas.append("Limite: " + limite)

            linhas.append("")

    linhas.extend([
        "LIMITES E RASTREABILIDADE",
        "Histórico exploratório, sem fechamento confirmado.",
        "Não somar valores de naturezas diferentes.",
        "Não observado não significa resolvido.",
        "Alterado não comprova agravamento.",
        "Nenhuma economia comprovada automaticamente.",
        "Nenhuma intervenção autorizada automaticamente.",
        "Evidências e fila integral na pasta privada:",
        "ciclo_" + run,
        "Confidencial."
    ])

    msg = EmailMessage(policy=SMTP)

    msg["From"] = "HAIZE Intelligence <" + DESTINO + ">"
    msg["To"] = DESTINO

    msg["Subject"] = (
        "HAIZE INTELLIGENCE | Parecer integrado "
        + dia.isoformat()
    )

    msg["Message-ID"] = (
        "<haize-v80-producao-"
        + dia.isoformat()
        + "-"
        + run
        + "@gmail.com>"
    )

    arquivo = pasta / "PARECER_INTEGRADO_EMAIL.eml"

    # Um ciclo com mensagem legada já materializada mantém os bytes originais.
    # Ciclos novos usam V85. Não substituir relatórios históricos.
    exigir(not arquivo.is_symlink(), "PARECER_ARQUIVO_SIMBOLICO")
    legado = (
        arquivo.is_file()
        and BytesParser(policy=policy.default).parsebytes(
            arquivo.read_bytes()
        ).get_content_type() == "text/plain"
    )
    if legado:
        msg.set_content("\n".join(linhas) + "\n")
        mensagem = msg.as_bytes()
    else:
        from relatorios_v85.montador import montar
        mensagem = montar(msg, doc, mem, dia, run)

    validar_mensagem(dia, run, mensagem)

    exigir(
        not arquivo.is_symlink(),
        "PARECER_ARQUIVO_SIMBOLICO"
    )

    if arquivo.exists():

        exigir(
            arquivo.read_bytes() == mensagem,
            "PARECER_ALTERADO"
        )

    else:
        atomico(arquivo, mensagem)

    return mensagem

def validar_sem_envio(run):

    from intelligence_envio_producao_v85 import (
        enviar_uma_vez_real,
        validar_mensagem
    )

    dia = date.today()
    raw = preparar(run, dia)

    chave = credencial_gmail()
    del chave

    print("OK: Credencial Gmail protegida e disponível.")

    alterada = BytesParser(
        policy=policy.default
    ).parsebytes(raw)

    alterada.replace_header("To", "invalido@example.invalid")

    try:
        validar_mensagem(
            dia, run, alterada.as_bytes(policy=SMTP)
        )
    except ErroEmail:
        print("OK: Destinatario divergente bloqueado.")
    else:
        raise ValueError("DESTINATARIO_NAO_BLOQUEADO")

    with tempfile.TemporaryDirectory(
        dir=RAIZ, prefix=".teste-envio-"
    ) as temp:

        pasta = Path(temp).resolve()

        banco = pasta / "teste.sqlite3"

        chamadas = []

        def simular(d, r, mensagem):
            chamadas.append(r)
            return True

        exigir(
            enviar_uma_vez_real(
                banco, dia, run, raw, simular
            ) == "ACEITO",
            "TESTE_ENVIO"
        )

        exigir(
            enviar_uma_vez_real(
                banco, dia, run, raw, simular
            ) == "JA_ACEITO"
            and len(chamadas) == 1,
            "TESTE_DUPLICIDADE"
        )

        print("OK: Envio simulado sem duplicidade.")

        incerto = pasta / "incerto.sqlite3"

        def falha(d, r, mensagem):
            raise ErroEmail("RESULTADO_INCERTO_SIMULADO")

        try:
            enviar_uma_vez_real(
                incerto, dia, run, raw, falha
            )
        except ErroEmail:
            pass
        else:
            raise ValueError("TESTE_INCERTEZA")

        try:
            enviar_uma_vez_real(
                incerto, dia, run, raw, simular
            )
        except ErroEmail:
            exigir(
                len(chamadas) == 1,
                "TESTE_REENVIO_INDEVIDO"
            )
        else:
            raise ValueError("TESTE_BLOQUEIO_INCERTEZA")

        print("OK: Reenvio apos resultado incerto bloqueado.")

    print("PARECER INTEGRADO VALIDADO")
    print("FILA DE ENVIO SIMULADA APROVADA")
    print("NENHUM EMAIL TRANSMITIDO")
    print("Ciclo:", run)

def conferir_agendamento_anterior(dia):

    exigir(
        RAIZ_ANTIGA.is_dir(),
        "RAIZ_ANTIGA_AUSENTE"
    )

    anterior = consultar_envio(
        RAIZ_ANTIGA / "EMAIL_LOCAL_REAL_V80.sqlite3",
        dia
    )

    exigir(
        anterior is None,
        "ENVIO_LOCAL_JA_REGISTRADO_NESTA_DATA"
    )

def executar_semanal():

    from intelligence_envio_producao_v85 import (
        enviar_uma_vez_real,
        enviar_gmail_real
    )

    dia = date.today()

    if dia.weekday() != 5:
        return "FORA_DO_SABADO", None

    conferir_agendamento_anterior(dia)

    def produzir():
        return memoria.executar_automatico()

    def preparar_ciclo(run):
        return preparar(run, dia)

    def transmitir(d, run, raw):

        exigir(
            date.today() == d,
            "DIA_ALTERADO"
        )

        conferir_agendamento_anterior(d)

        exigir(
            preparar(run, d) == raw,
            "PARECER_DIVERGENTE"
        )

        def enviar(data, ciclo, mensagem):

            try:
                chave = credencial_gmail()
            except Exception:
                raise NaoEnviado(
                    "CREDENCIAL_INDISPONIVEL"
                ) from None

            try:
                return enviar_gmail_real(
                    chave, data, ciclo, mensagem
                )
            finally:
                del chave

        return enviar_uma_vez_real(
            RAIZ / "EMAIL_LOCAL_REAL_V80.sqlite3",
            d,
            run,
            raw,
            enviar
        )

    return executar(
        RAIZ,
        dia,
        produzir,
        preparar_ciclo,
        transmitir
    )

def main():

    p = argparse.ArgumentParser()

    g = p.add_mutually_exclusive_group(required=True)

    g.add_argument("--validar-sem-envio")

    g.add_argument(
        "--executar-semanal",
        action="store_true"
    )

    args = p.parse_args()

    try:

        preparar_transporte()

        from intelligence_envio_producao_v85 import (
            DESTINO as destino_transporte
        )

        exigir(
            DESTINO == destino_transporte,
            "DESTINATARIOS_DIVERGENTES"
        )

        if args.validar_sem_envio:

            validar_sem_envio(args.validar_sem_envio)

        else:

            estado, run = executar_semanal()

            mensagem = (
                "SEMANAL_INTEGRADO_" + estado
                + (" " + run if run else "")
            )

            print(mensagem)

            log = RAIZ / "SEMANAL_INTEGRADO.log"

            exigir(
                not log.is_symlink(),
                "LOG_SIMBOLICO"
            )

            with log.open("a", encoding="utf-8") as f:

                f.write(
                    datetime.now().isoformat()
                    + " " + mensagem + "\n"
                )

        return 0

    except Exception as erro:

        print(
            "SEMANAL INTEGRADO BLOQUEADO:",
            type(erro).__name__
        )

        codigo = str(erro)

        if (
            codigo.isascii()
            and len(codigo) <= 100
            and codigo.replace("_", "").isalnum()
            and codigo.upper() == codigo
        ):
            print("Codigo:", codigo)

        return 1

if __name__ == "__main__":
    sys.exit(main())