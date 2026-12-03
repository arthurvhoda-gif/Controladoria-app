
# -*- coding: utf-8 -*-
"""Sincronizacao independente HAIZE BI V81."""

import argparse
import getpass
import importlib.util
import os
import sys

from datetime import datetime
from pathlib import Path

import certifi

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

REPO = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(REPO / "backend"))

# Nenhuma importacao pode reutilizar DATABASE_URL
# de outro aplicativo ou rotina.
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from bi_v81 import criar_snapshot

from bi_sincronizacao_v81 import (
    HOST,
    BANCO,
    ROLE,
    publicar_snapshot,
    validar_publicacao,
    verificar_ambiente,
)

from bi_permissoes_v81 import auditar_permissoes

ORIGEM = (
    Path.home()
    / "Music"
    / "Sistema_Rateio"
    / "CONDOMÍNIOS"
)

PRIVADO = (
    Path(os.environ["LOCALAPPDATA"])
    / "HaizeBIV81"
)

PREFIXO = b"HAIZE-BI-NEON-V81:"


def exigir(ok, codigo):
    if not ok:
        raise RuntimeError(codigo)


def carregar_modulo(nome, arquivo):
    spec = importlib.util.spec_from_file_location(
        nome, arquivo
    )

    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)

    return modulo


def protecao_windows():
    return carregar_modulo(
        "_haize_bi_dpapi",
        REPO / "sincronizador"
        / "intelligence_agendado_v80.py",
    )


def preparar_pasta():
    exigir(
        os.name == "nt",
        "WINDOWS_OBRIGATORIO"
    )

    PRIVADO.mkdir(
        parents=True,
        exist_ok=True
    )

    pasta = PRIVADO.resolve(strict=True)
    origem = ORIGEM.resolve(strict=True)

    exigir(
        not PRIVADO.is_symlink()
        and not pasta.is_relative_to(REPO)
        and not pasta.is_relative_to(origem)
        and not origem.is_relative_to(pasta),
        "PASTA_PRIVADA_INVALIDA"
    )

    return pasta


def arquivo_credencial():
    return (
        preparar_pasta()
        / "neon-bi-v81.dpapi"
    )


def registrar(mensagem):
    pasta = preparar_pasta()

    linha = (
        datetime.now().astimezone().isoformat()
        + " | "
        + mensagem
    )

    print(linha, flush=True)

    with (
        pasta / "sincronizacao.log"
    ).open("a", encoding="utf-8") as f:
        f.write(linha + "\n")


def extrair_snapshot():
    extrator = carregar_modulo(
        "_extrator_bi_producao",
        REPO / "sincronizador"
        / "intelligence_executor_v80.py",
    )

    dados = extrator.extrair_local_com_cobertura(
        ORIGEM.resolve(strict=True)
    )

    snapshot = criar_snapshot(*dados)

    validar_publicacao(snapshot)

    return snapshot


def conectar(senha):
    exigir(
        ROLE == "haize_bi_v81_sync"
        and BANCO == "neondb"
        and HOST == (
            "ep-curly-art-acr8jc4w"
            ".sa-east-1.aws.neon.tech"
        ),
        "DESTINO_OFICIAL_DIVERGENTE"
    )

    url = URL.create(
        "postgresql+psycopg2",
        username=ROLE,
        password=senha,
        host=HOST,
        port=5432,
        database=BANCO,
        query={
            "sslmode": "verify-full",
            "sslrootcert": certifi.where(),
            "connect_timeout": "15",
        },
    )

    return create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
    )


def validar_conexao(engine):
    with Session(engine) as db:
        verificar_ambiente(
            db, ensaio=False
        )

        auditar_permissoes(
            db.connection()
        )

        db.rollback()


def configurar():
    senha = getpass.getpass(
        "Senha exclusiva do sincronizador BI: "
    )

    exigir(
        len(senha) >= 24,
        "CREDENCIAL_INVALIDA"
    )

    engine = conectar(senha)

    try:
        validar_conexao(engine)

        protecao = protecao_windows()

        protegido = protecao.dpapi(
            PREFIXO + senha.encode("utf-8"),
            True,
        )

        arquivo = arquivo_credencial()

        exigir(
            not arquivo.is_symlink(),
            "CREDENCIAL_INVALIDA"
        )

        protecao.atomico(
            arquivo, protegido
        )

        registrar(
            "CREDENCIAL_BI_CONFIGURADA_TLS_OK"
        )

    finally:
        engine.dispose()
        del senha


def recuperar_senha():
    arquivo = arquivo_credencial()

    exigir(
        arquivo.is_file()
        and not arquivo.is_symlink()
        and 0 < arquivo.stat().st_size <= 65536,
        "CREDENCIAL_BI_INDISPONIVEL"
    )

    dados = protecao_windows().dpapi(
        arquivo.read_bytes(),
        False,
    )

    exigir(
        dados.startswith(PREFIXO),
        "CREDENCIAL_DE_OUTRO_AMBIENTE"
    )

    return dados[len(PREFIXO):].decode("utf-8")


def previa():
    snapshot = extrair_snapshot()
    dados = snapshot["dados"]

    registrar("PREVIA_LOCAL_VALIDADA")

    print(
        "Condominios:",
        len(dados["condominios"])
    )

    print(
        "Lancamentos:",
        len(dados["despesas"])
    )

    print(
        "Manutencoes:",
        len(dados["manutencoes"])
    )

    print(
        "Total centavos:",
        sum(
            r["valor_centavos"]
            for r in dados["despesas"]
        )
    )

    print("SEM CONEXAO COM NEON")


def sincronizar():
    snapshot = extrair_snapshot()

    senha = recuperar_senha()
    engine = conectar(senha)

    del senha

    try:
        with Session(engine) as db:
            # A auditoria ocorre na mesma transacao
            # utilizada para publicar o snapshot.
            verificar_ambiente(
                db, ensaio=False
            )

            auditar_permissoes(
                db.connection()
            )

            resultado = publicar_snapshot(
                db, snapshot
            )

            db.commit()

        registrar(
            "SINCRONIZACAO_CONFIRMADA"
        )

        print(resultado)

    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser()

    grupo = parser.add_mutually_exclusive_group(
        required=True
    )

    grupo.add_argument(
        "--previa",
        action="store_true"
    )

    grupo.add_argument(
        "--configurar",
        action="store_true"
    )

    grupo.add_argument(
        "--sincronizar",
        action="store_true"
    )

    args = parser.parse_args()

    try:
        if args.previa:
            previa()

        elif args.configurar:
            configurar()

        elif args.sincronizar:
            sincronizar()

        return 0

    except Exception as erro:
        codigo = str(erro)

        # Nao registrar DSN, senha, descricao de
        # despesas ou mensagens SQL detalhadas.
        mensagem = (
            "SINCRONIZACAO_BLOQUEADA | "
            + type(erro).__name__
        )

        if (
            len(codigo) <= 100
            and codigo.isascii()
            and codigo.replace("_", "").isalnum()
            and codigo.upper() == codigo
        ):
            mensagem += " | " + codigo

        try:
            registrar(mensagem)
        except Exception:
            print(mensagem)

        return 1


if __name__ == "__main__":
    sys.exit(main())
