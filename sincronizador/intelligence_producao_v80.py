# -*- coding: utf-8 -*-
"""HAIZE Intelligence V80 - analise integrada de producao.
Leitura das fontes reais, auditoria e parecer privado.
Sem envio de e-mails e sem escrita no banco do aplicativo.
"""

import sys
import argparse
import json
import uuid
import shutil
import getpass
import tempfile
import hashlib
import importlib.util

from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

import certifi

REPO = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(REPO / "backend"))

from intelligence_fonte_app_v80 import carregar_app_v80
from intelligence_fonte_app_v80 import ROLE
from intelligence_central_v80 import executar_central_v80
from intelligence_previa_definitiva_v80 import gerar_previa
from intelligence_auditoria_app_v80 import auditar_app_v80
from intelligence_auditoria_v80 import auditar_carteira_v80
from intelligence_prescritiva_v80 import priorizar_v80

HOST = "ep-curly-art-acr8jc4w.sa-east-1.aws.neon.tech"
BANCO = "neondb"

ORIGEM = (
    Path.home()
    / "Music"
    / "Sistema_Rateio"
    / "CONDOMÍNIOS"
)

DESTINO = (
    Path.home()
    / "Documents"
    / "HAIZE_INTELLIGENCE_V80_PRIVADA"
    / "PRODUCAO_INTEGRADA"
)

def exigir(condicao, codigo):
    if not condicao:
        raise RuntimeError(codigo)

def serializar(objeto):
    return json.dumps(
        objeto,
        ensure_ascii=False,
        allow_nan=False,
        indent=2,
        sort_keys=True
    ).encode("utf-8")

def carregar_extrator():
    arquivo = (
        REPO
        / "sincronizador"
        / "intelligence_executor_v80.py"
    )

    spec = importlib.util.spec_from_file_location(
        "_extrator_planilhas_producao",
        arquivo
    )

    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)

    return modulo

def extrair_app(senha):
    exigir(
        ROLE == "haize_intelligence_v80_ro",
        "ROLE_INCORRETO"
    )

    dsn = (
        "postgresql://"
        + ROLE
        + ":"
        + quote(senha, safe="")
        + "@"
        + HOST
        + "/"
        + BANCO
    )

    try:
        return carregar_app_v80(
            dsn=dsn,
            host=HOST,
            banco=BANCO,
            ca=certifi.where()
        )
    finally:
        del dsn

def protecao_windows():
    spec = importlib.util.spec_from_file_location(
        "_protecao_windows_v80",
        REPO / "sincronizador" / "intelligence_agendado_v80.py"
    )

    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)

    return modulo


PREFIXO_CREDENCIAL = (
    b"HAIZE-INTELLIGENCE-NEON-PRODUCAO-V80:"
)


def configurar_credencial():
    protecao = protecao_windows()

    arquivo = protecao.arquivo_credencial().with_name(
        "neon-producao.dpapi"
    )

    senha = getpass.getpass(
        "Senha exclusiva da Intelligence: "
    )

    try:
        snapshot = extrair_app(senha)

        exigir(
            snapshot["data_referencia"] == date.today().isoformat(),
            "REFERENCIA_INCORRETA"
        )

        dados = (
            PREFIXO_CREDENCIAL
            + senha.encode("utf-8")
        )

        protecao.atomico(
            arquivo,
            protecao.dpapi(dados, True)
        )

    finally:
        del senha

    print("CREDENCIAL DE PRODUCAO PROTEGIDA POR DPAPI")
    print("CONEXAO SOMENTE LEITURA VALIDADA")

    return 0


def senha_automatica():
    protecao = protecao_windows()

    arquivo = protecao.arquivo_credencial().with_name(
        "neon-producao.dpapi"
    )

    exigir(
        arquivo.is_file()
        and not arquivo.is_symlink()
        and 0 < arquivo.stat().st_size <= 65536,
        "CREDENCIAL_PRODUCAO_INDISPONIVEL"
    )

    dados = protecao.dpapi(
        arquivo.read_bytes(),
        False
    )

    exigir(
        dados.startswith(PREFIXO_CREDENCIAL),
        "CREDENCIAL_DE_OUTRO_AMBIENTE"
    )

    return dados[len(PREFIXO_CREDENCIAL):].decode("utf-8")


def publicar(resultado):
    destino = DESTINO.resolve()
    origem = ORIGEM.resolve()

    exigir(
        not destino.is_relative_to(REPO)
        and not destino.is_relative_to(origem)
        and not origem.is_relative_to(destino),
        "PASTA_PRIVADA_INVALIDA"
    )

    destino.mkdir(parents=True, exist_ok=True)

    execucao = uuid.uuid4().hex
    resultado["execucao"] = execucao

    temporario = Path(tempfile.mkdtemp(
        prefix=".integrada-",
        dir=destino
    ))

    final = destino / ("ciclo_" + execucao)

    try:
        conteudo = serializar(resultado)

        (
            temporario / "CICLO_INTEGRADO.json"
        ).write_bytes(conteudo)

        digest = hashlib.sha256(conteudo).hexdigest()

        (
            temporario / "INTEGRIDADE_SHA256.txt"
        ).write_text(
            digest + "\n",
            encoding="utf-8"
        )

        central = resultado["central"]
        carteira = resultado["carteira"]

        linhas = [
            "HAIZE INTELLIGENCE V8.0",
            "PARECER INTEGRADO DE PRODUCAO",
            "CONFIDENCIAL - SEM ENVIO",
            "",
            "Referencia: " + central["data_referencia"],
            "Competencia: " + central["competencia"],
            "",
            "FONTES",
        ]

        for nome, estado in central["fontes"].items():
            linhas.append(f"{nome}: {estado}")

        linhas.extend([
            "",
            "PRIORIDADES EXECUTIVAS",
            "",
        ])

        decisoes = {
            d["chave"]: d
            for d in central["decisoes"]
        }

        for grupo in carteira["executivo"]:
            origem_grupo = grupo["origem"]

            cadastro = (
                resultado["nomes_locais"]
                if origem_grupo == "planilhas"
                else resultado["nomes_app"]
            )

            nome = cadastro.get(
                grupo["condominio_id"],
                "Sem vinculo / multiconominio"
            )

            linhas.append(
                f"P{grupo['prioridade']} | "
                f"{origem_grupo} | {nome} | "
                f"{grupo['tema']}"
            )

            for chave in grupo["chaves"]:
                d = decisoes[chave]

                linhas.append("Fato: " + d["fato"])
                linhas.append("Acao: " + d["acao"])

                if d["valor_centavos"] is not None:
                    linhas.append(
                        "Valor em centavos: "
                        + str(d["valor_centavos"])
                    )

                    linhas.append(
                        "Natureza: "
                        + d["natureza_valor"]
                    )

                for limite in d[
                    "hipoteses_nao_comprovadas"
                ]:
                    linhas.append("Limite: " + limite)

                linhas.append("")

        linhas.extend([
            "LIMITES DA ANALISE",
            "Historico exploratorio, sem fechamento confirmado.",
            "Sem vinculos presumidos entre cadastros.",
            "Nenhuma economia comprovada automaticamente.",
            "Fila integral e evidencias no JSON.",
            "Nenhum envio de e-mail realizado.",
        ])

        (
            temporario / "PARECER_EXECUTIVO.txt"
        ).write_text(
            "\n".join(linhas),
            encoding="utf-8"
        )

        temporario.rename(final)

    except BaseException:
        shutil.rmtree(
            temporario,
            ignore_errors=True
        )
        raise

    return final

def main():
    parser = argparse.ArgumentParser()

    grupo = parser.add_mutually_exclusive_group()

    grupo.add_argument(
        "--configurar",
        action="store_true"
    )

    grupo.add_argument(
        "--automatico",
        action="store_true"
    )

    args = parser.parse_args()

    etapa = "inicializacao"

    try:
        print("\nHAIZE INTELLIGENCE V80 - PRODUCAO\n")

        if args.configurar:
            etapa = "configuracao_credencial"
            return configurar_credencial()

        hoje = date.today()

        etapa = "planilhas"

        extrator = carregar_extrator()

        (
            registros,
            agenda,
            nomes,
            sem_aba,
            manifesto,
            cobertura
        ) = extrator.extrair_local_com_cobertura(
            ORIGEM.resolve(strict=True)
        )

        print("OK 1/8: Planilhas reais extraidas.")
        print("Condominios locais:", len(nomes))
        print("Lancamentos validados:", len(registros))
        print("Linhas de agenda:", len(agenda))

        etapa = "auditoria_local"

        previa = gerar_previa(
            registros=registros,
            agenda=agenda,
            nomes=nomes,
            sem_aba=sem_aba,
            manifesto=manifesto,
            cobertura=cobertura,
            hoje=hoje
        )

        exigir(
            previa["estado"] == "PREVIA_LOCAL_AUDITADA",
            "BASE_HISTORICA_INSUFICIENTE"
        )

        competencia = previa["selecao"]["competencia"]

        print("OK 2/8: Auditoria local aprovada.")
        print("Competencia selecionada:", competencia)

        etapa = "fonte_app"

        senha = (
            senha_automatica()
            if args.automatico
            else getpass.getpass(
                "Senha exclusiva da Intelligence: "
            )
        )

        try:
            snapshot = extrair_app(senha)
        finally:
            del senha

        exigir(
            snapshot["data_referencia"] == hoje.isoformat(),
            "DATA_DAS_FONTES_DIVERGENTE"
        )

        exigir(
            not any(
                "ficticio" in n.casefold()
                or "fictício" in n.casefold()
                for n in snapshot["condominios"].values()
            ),
            "CADASTRO_FICTICIO"
        )

        print("OK 3/8: Snapshot real do app validado.")

        print("Condominios no app:",
              len(snapshot["condominios"]))

        for chave in (
            "solicitacoes",
            "lancamentos",
            "servicos",
            "participantes",
            "itens",
            "execucoes"
        ):
            print(chave + ":", len(snapshot[chave]))

        etapa = "motor_integrado"

        ag = (
            None
            if len(sem_aba) == len(nomes)
            else agenda
        )

        central = executar_central_v80(
            data_referencia=hoje.isoformat(),
            competencia=competencia,
            historico=registros,
            agenda=ag,
            nomes_locais=nomes,
            simulacao=True,
            snapshot_app=snapshot,
            vinculos={}
        )

        central["lancamentos_validados"] = len(registros)

        if sem_aba and ag is not None:
            central["fontes"]["agenda"] = (
                "parcial_sem_aba_em_alguns_condominios"
            )

        print("OK 4/8: Motor integrado executado.")

        etapa = "consistencia_local"

        local = previa["central"]

        resultados_locais = {
            k: v
            for k, v in central["resultados"].items()
            if k not in (
                "financeiro",
                "operacional",
                "compras"
            )
        }

        exigir(
            resultados_locais == local["resultados"],
            "RESULTADOS_LOCAIS_DIVERGENTES"
        )

        exigir(
            [
                d for d in central["decisoes"]
                if d["origem"] == "planilhas"
            ] == local["decisoes"],
            "DECISOES_LOCAIS_DIVERGENTES"
        )

        exigir(
            not central["contextos"],
            "VINCULO_NAO_AUTORIZADO"
        )

        print("OK 5/8: Analise local preservada.")

        etapa = "auditoria_app"

        carteira = priorizar_v80(central)

        auditoria_app = auditar_app_v80(
            snapshot,
            central,
            carteira
        )

        exigir(
            auditoria_app["estado"]
            == "APROVADO_ESCOPO_SNAPSHOT_APP",
            "AUDITORIA_APP_REPROVADA"
        )

        print("OK 6/8: Auditoria do app aprovada.")

        etapa = "auditoria_carteira"

        exigir(
            auditar_carteira_v80(
                central,
                carteira
            ) is True,
            "CARTEIRA_REPROVADA"
        )

        exigir(
            previa["auditoria"]["decisoes"]
            + auditoria_app["decisoes"]
            == carteira["total_casos"]
            == len(central["decisoes"]),
            "COBERTURA_DAS_DECISOES"
        )

        exigir(
            central["economia_comprovada_centavos"]
            is None,
            "ECONOMIA_NAO_COMPROVADA"
        )

        print("OK 7/8: Carteira integral auditada.")

        etapa = "publicacao_privada"

        resultado = {
            "versao": "8.0-producao-integrada-1",
            "estado": "PRODUCAO_INTEGRADA_AUDITADA",
            "gerado_em": datetime.now().astimezone().isoformat(),
            "central": central,
            "carteira": carteira,
            "auditoria_local": previa["auditoria"],
            "auditoria_app": auditoria_app,
            "nomes_locais": nomes,
            "nomes_app": snapshot["condominios"],
            "manifesto": manifesto,
            "cobertura_financeira": cobertura,
            "selecao_competencia": previa["selecao"],
            "snapshot_app": snapshot,
            "sha256_snapshot_app": hashlib.sha256(
                serializar(snapshot)
            ).hexdigest(),
            "envio_autorizado": False,
        }

        destino = publicar(resultado)

        print("OK 8/8: Parecer privado publicado.")

        print("\nRESUMO DA ANALISE")

        for chave, estado in central["fontes"].items():
            print(chave + ":", estado)

        print(
            "Casos das planilhas:",
            previa["auditoria"]["decisoes"]
        )

        print(
            "Casos do app:",
            auditoria_app["decisoes"]
        )

        print(
            "Total de candidatos:",
            carteira["total_casos"]
        )

        print(
            "Prioridade P1:",
            carteira["total_p1"]
        )

        print("Pasta privada:", destino)

        print("\n======================================")
        print("PRODUCAO INTEGRADA AUDITADA")
        print("8/8 VALIDACOES CONCLUIDAS")
        print("SEM ENVIO DE EMAIL")
        print("BANCO DO APP NAO ALTERADO")
        print("======================================")

        return 0

    except Exception as erro:
        print("\nANALISE INTERROMPIDA")
        print("Etapa:", etapa)
        print("Tipo:", type(erro).__name__)

        codigo = str(erro)

        if (
            len(codigo) <= 100
            and codigo.isascii()
            and codigo.replace("_", "").isalnum()
            and codigo.upper() == codigo
        ):
            print("Codigo:", codigo)

        return 1

if __name__ == "__main__":
    sys.exit(main())