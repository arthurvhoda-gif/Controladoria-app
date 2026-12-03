
# -*- coding: utf-8 -*-
"""Homologacao PostgreSQL BI. Exclusivamente local."""

import importlib.util
import os
import secrets
import socket
import subprocess
import sys
import tempfile

from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session
from sqlalchemy.exc import DBAPIError

REPO = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(REPO / "sincronizador"))
sys.path.insert(0, str(REPO / "backend"))

# Impede que os imports reutilizem uma conexao externa.
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["ENABLE_CHECKLIST_EMAILS"] = "false"
os.environ["AUTH_SECRET_KEY"] = secrets.token_hex(48)
os.environ["PUSH_AUTO_QUEUE_ENABLED"] = "false"
os.environ["PUSH_AUTO_DISPATCH_ENABLED"] = "false"
os.environ["HAIZE_STORAGE_MODE"] = "local"
os.environ["HAIZE_STORAGE_URL"] = ""
os.environ["GAS_WEB_APP_URL"] = ""
os.environ["RESEND_API_KEY"] = ""

from bi_v81 import criar_snapshot, carregar_ultima
from bi_permissoes_v81 import (
    criar_estrutura,
    auditar_permissoes,
    ROLE,
)

import bi_sincronizacao_v81 as sincronizacao
import models


def exigir(ok, codigo):
    if not ok:
        raise RuntimeError(codigo)


def porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def executar(args):
    processo = subprocess.run(
        [str(a) for a in args],
        **({"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL} if str(args[0]).lower().endswith("pg_ctl.exe") else {"capture_output": True}),
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )

    if processo.returncode:
        print(processo.stdout)
        print(processo.stderr)
        raise RuntimeError("COMANDO_POSTGRESQL_FALHOU")


def extrair():
    spec = importlib.util.spec_from_file_location(
        "_extrator_bi_pg",
        REPO / "sincronizador"
        / "intelligence_executor_v80.py",
    )

    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)

    pasta = (
        Path.home() / "Music"
        / "Sistema_Rateio"
        / "CONDOMÍNIOS"
    ).resolve(strict=True)

    dados = modulo.extrair_local_com_cobertura(
        pasta
    )

    snapshot = criar_snapshot(*dados)

    sincronizacao.validar_publicacao(
        snapshot
    )

    return snapshot


def criar_conexao(usuario, senha, porta):
    url = URL.create(
        "postgresql+psycopg2",
        username=usuario,
        password=senha,
        host="127.0.0.1",
        port=porta,
        database="postgres",
    )

    return create_engine(
        url,
        hide_parameters=True,
        pool_pre_ping=True,
    )


def rejeitar_sql(engine, comando):
    try:
        with engine.begin() as conn:
            conn.execute(text(comando))

    except DBAPIError as e:
        exigir(
            getattr(e.orig, "pgcode", None) == "42501",
            "ERRO_DIFERENTE_DE_PERMISSAO"
        )
        return

    raise RuntimeError("OPERACAO_PROIBIDA_PERMITIDA")


def testar_publicacao(engine, snapshot, porta):
    # Somente neste processo de teste, troca a verificacao
    # de destino remoto por uma guarda local equivalente.
    # O codigo oficial nao e alterado.
    def guarda_local(db, *, ensaio):
        bind = db.get_bind()

        exigir(
            ensaio is False
            and bind.dialect.name == "postgresql"
            and bind.url.host == "127.0.0.1"
            and bind.url.port == porta
            and bind.url.username == ROLE
            and bind.url.database == "postgres",
            "DESTINO_LOCAL_INVALIDO"
        )

        auditar_permissoes(db.connection())

        db.execute(text(
            "SELECT pg_advisory_xact_lock(8102026)"
        ))

    with patch.object(
        sincronizacao,
        "verificar_ambiente",
        guarda_local,
    ):
        with Session(engine) as db:
            resultado = sincronizacao.publicar_snapshot(
                db, snapshot
            )

            db.commit()

            print(
                "Primeira publicacao local:",
                resultado,
            )

        with Session(engine) as db:
            dados = carregar_ultima(db)

            exigir(
                dados == snapshot["dados"],
                "SNAPSHOT_DIVERGENTE"
            )

        with Session(engine) as db:
            resultado = sincronizacao.publicar_snapshot(
                db, snapshot
            )

            db.commit()

            print(
                "Segunda publicacao local:",
                resultado,
            )

    with engine.connect() as conn:
        exigir(
            conn.execute(text("""
                SELECT count(*)
                FROM public.bi_versoes_v81
            """)).scalar_one() == 1,
            "VERSAO_DUPLICADA"
        )


def main():
    binarios = (
        Path(os.environ["LOCALAPPDATA"])
        / "HAIZE_Backups"
        / "PostgreSQL18_Completo"
        / "pgsql"
        / "bin"
    )

    initdb = binarios / "initdb.exe"
    pg_ctl = binarios / "pg_ctl.exe"

    exigir(
        initdb.is_file()
        and pg_ctl.is_file(),
        "POSTGRESQL_LOCAL_NAO_ENCONTRADO"
    )

    snapshot = extrair()

    print("OK 1/8: Planilhas reais auditadas.")

    with tempfile.TemporaryDirectory(
        prefix="HAIZE_BI_PG_"
    ) as tmp:

        pasta = Path(tmp)

        cluster = pasta / "cluster"
        logfile = pasta / "postgres.log"
        pwfile = pasta / "senha.tmp"

        senha_admin = secrets.token_hex(32)
        senha_sync = secrets.token_hex(32)

        porta = porta_livre()

        owner = sync = None
        iniciado = False

        try:
            pwfile.write_text(
                senha_admin + "\n",
                encoding="ascii"
            )

            executar([
                initdb,
                "-D", cluster,
                "-U", "bi_admin_local",
                "--auth=scram-sha-256",
                "--encoding=UTF8",
                "--no-locale",
                "--pwfile=" + str(pwfile),
            ])

            pwfile.unlink()

            executar([
                pg_ctl,
                "-D", cluster,
                "-l", logfile,
                "-o",
                f"-h 127.0.0.1 -p {porta}",
                "-w",
                "start",
            ])

            iniciado = True

            owner = criar_conexao(
                "bi_admin_local",
                senha_admin,
                porta,
            )

            models.Base.metadata.create_all(owner)

            with owner.begin() as conn:
                antes = set(
                    conn.execute(text("""
                        SELECT tablename
                        FROM pg_tables
                        WHERE schemaname = 'public'
                    """)).scalars()
                )

                criar_estrutura(
                    conn, senha_sync
                )

                depois = set(
                    conn.execute(text("""
                        SELECT tablename
                        FROM pg_tables
                        WHERE schemaname = 'public'
                    """)).scalars()
                )

                exigir(
                    depois - antes
                    == {"bi_versoes_v81"},
                    "ESTRUTURA_LEGADA_ALTERADA"
                )

                exigir(
                    antes.issubset(depois),
                    "TABELA_LEGADA_REMOVIDA"
                )

            print("OK 2/8: Migracao PostgreSQL concluida.")

            sync = criar_conexao(
                ROLE,
                senha_sync,
                porta,
            )

            with sync.connect() as conn:
                auditar_permissoes(conn)

            print("OK 3/8: Permissoes minimas validadas.")

            testar_publicacao(
                sync, snapshot, porta
            )

            print("OK 4/8: Snapshot persistido e conciliado.")
            print("OK 5/8: Reimportacao sem duplicidade.")

            for comando in (
                "SELECT * FROM public.usuarios",
                "SELECT * FROM public.solicitacoes",
                "SELECT * FROM public.financeiro_lancamentos",
                "DELETE FROM public.usuarios",
            ):
                rejeitar_sql(sync, comando)

            print("OK 6/8: Tabelas operacionais protegidas.")

            for comando in (
                "DELETE FROM public.bi_versoes_v81",
                "UPDATE public.bi_versoes_v81 SET referencia='2000-01-01'",
                "TRUNCATE public.bi_versoes_v81",
                "DROP TABLE public.bi_versoes_v81",
                "CREATE TABLE public.bi_proibida (id integer)",
            ):
                rejeitar_sql(sync, comando)

            print("OK 7/8: Alteracoes destrutivas bloqueadas.")

            with sync.connect() as conn:
                exigir(
                    conn.execute(text("""
                        SELECT count(*)
                        FROM public.bi_versoes_v81
                    """)).scalar_one() == 1,
                    "SNAPSHOT_NAO_PRESERVADO"
                )

                auditar_permissoes(conn)

            print("OK 8/8: Dados e permissoes preservados.")

        finally:
            if sync:
                sync.dispose()

            if owner:
                owner.dispose()

            if iniciado:
                executar([
                    pg_ctl,
                    "-D", cluster,
                    "-m", "fast",
                    "-w",
                    "stop",
                ])

    print("\nHOMOLOGACAO POSTGRESQL BI V81: 8/8 OK")
    print("POSTGRESQL REAL LOCAL")
    print("SEM NEON - SEM EMAIL - SEM ALTERAR PLANILHAS")


if __name__ == "__main__":
    main()
