
# -*- coding: utf-8 -*-
"""Migracao oficial HAIZE BI V81."""

import getpass
import os
import sys

from pathlib import Path

import certifi

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

REPO = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(REPO / "sincronizador"))
sys.path.insert(0, str(REPO / "backend"))

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from bi_permissoes_v81 import criar_estrutura

from bi_producao_v81 import (
    conectar,
    validar_conexao,
)

HOST = (
    "ep-curly-art-acr8jc4w"
    ".sa-east-1.aws.neon.tech"
)

BANCO = "neondb"
ADMIN = "neondb_owner"


def exigir(ok, codigo):
    if not ok:
        raise RuntimeError(codigo)


def escalar(conn, comando):
    return conn.execute(
        text(comando)
    ).scalar_one()


def tabelas(conn):
    return set(
        conn.execute(text("""
            SELECT tablename
            FROM pg_tables
            WHERE schemaname = 'public'
        """)).scalars()
    )


def main():
    print("\nHAIZE BI V81 - MIGRACAO OFICIAL")
    print("Destino:", HOST)
    print("Banco:", BANCO)
    print("Backup: backup-pre-bi-v81-20261203")
    print()

    confirmar = input(
        "Digite MIGRAR BI V81 para autorizar: "
    ).strip()

    exigir(
        confirmar == "MIGRAR BI V81",
        "MIGRACAO_CANCELADA"
    )

    senha_admin = getpass.getpass(
        "Senha existente do neondb_owner: "
    )

    senha_sync = getpass.getpass(
        "Nova senha exclusiva do BI (minimo 24 caracteres): "
    )

    repetir = getpass.getpass(
        "Repita a nova senha do BI: "
    )

    exigir(
        len(senha_sync) >= 24,
        "SENHA_BI_INSUFICIENTE"
    )

    exigir(
        senha_sync == repetir,
        "SENHAS_DIVERGENTES"
    )

    exigir(
        senha_sync != senha_admin,
        "SENHA_BI_DEVE_SER_EXCLUSIVA"
    )

    del repetir

    url = URL.create(
        "postgresql+psycopg2",
        username=ADMIN,
        password=senha_admin,
        host=HOST,
        port=5432,
        database=BANCO,
        query={
            "sslmode": "verify-full",
            "sslrootcert": certifi.where(),
            "connect_timeout": "15",
        },
    )

    del senha_admin

    engine = create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
    )

    confirmada = False
    etapa = "validacao_destino"

    try:
        with engine.begin() as conn:
            conn.execute(text(
                "SET LOCAL lock_timeout = '10s'"
            ))

            conn.execute(text(
                "SET LOCAL statement_timeout = '60s'"
            ))

            exigir(
                escalar(
                    conn,
                    "SELECT current_database()"
                ) == BANCO,
                "BANCO_INCORRETO"
            )

            exigir(
                escalar(
                    conn,
                    "SELECT current_user"
                ) == ADMIN,
                "ADMIN_INCORRETO"
            )

            exigir(
                escalar(
                    conn,
                    "SELECT session_user"
                ) == ADMIN,
                "SESSAO_INCORRETA"
            )

            # Valida TLS diretamente no driver psycopg2.
            driver = conn.connection.driver_connection

            parametros = driver.get_dsn_parameters()

            exigir(
                parametros.get("sslmode") == "verify-full"
                and bool(parametros.get("sslrootcert")),
                "DRIVER_TLS_NAO_VERIFICADO"
            )

            exigir(
                driver.info.ssl_in_use is True,
                "TLS_NAO_CONFIRMADO"
            )

            print(
                "Protocolo TLS:",
                driver.info.ssl_attribute("protocol"),
                flush=True
            )

            print(
                "OK 1/6: Destino oficial e TLS validados.",
                flush=True
            )

            antes = tabelas(conn)

            exigir(
                len(antes) == 28,
                "ESTRUTURA_LEGADA_DIVERGENTE"
            )

            exigir(
                {
                    "usuarios",
                    "condominios",
                    "solicitacoes",
                    "financeiro_lancamentos",
                }.issubset(antes),
                "TABELAS_LEGADAS_AUSENTES"
            )

            print(
                "OK 2/6: Estrutura existente confirmada.",
                flush=True
            )

            etapa = "criacao_estrutura"

            criar_estrutura(
                conn,
                senha_sync,
            )

            print(
                "OK 3/6: Tabela e usuario do BI criados.",
                flush=True
            )

            depois = tabelas(conn)

            exigir(
                depois == antes | {"bi_versoes_v81"},
                "ESTRUTURA_FINAL_DIVERGENTE"
            )

            exigir(
                escalar(conn, """
                    SELECT count(*)
                    FROM public.bi_versoes_v81
                """) == 0,
                "TABELA_BI_NAO_VAZIA"
            )

            print(
                "OK 4/6: 28 tabelas legadas preservadas.",
                flush=True
            )

        confirmada = True

        print(
            "OK 5/6: Transacao confirmada.",
            flush=True
        )

        etapa = "auditoria_permissoes_reais"

        sync = conectar(senha_sync)

        try:
            validar_conexao(sync)
        finally:
            sync.dispose()

        print(
            "OK 6/6: TLS e permissoes reais auditados.",
            flush=True
        )

        print("\nMIGRACAO OFICIAL BI V81: APROVADA")
        print("Tabelas anteriores: 28")
        print("Tabelas atuais: 29")
        print("Usuario BI: haize_bi_v81_sync")
        print("Versoes financeiras importadas: 0")
        print("INTELLIGENCE NAO ALTERADA")

        return 0

    except Exception as erro:
        print("\nMIGRACAO INTERROMPIDA")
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

        original = getattr(erro, "orig", None)

        if original is not None:
            print(
                "SQLSTATE:",
                getattr(original, "pgcode", None)
            )

        if confirmada:
            print("ATENCAO: ESTRUTURA JA CONFIRMADA")
            print("NAO REPITA A MIGRACAO")
            print("SINCRONIZACAO NAO AUTORIZADA")
        else:
            print("TRANSACAO NAO CONFIRMADA")
            print("CONFERIR ESTADO ANTES DE REPETIR")

        return 1

    finally:
        engine.dispose()
        del senha_sync


if __name__ == "__main__":
    sys.exit(main())
