
# -*- coding: utf-8 -*-
"""HAIZE BI V81 - Migracao e permissoes minimas."""

from sqlalchemy import text

ROLE = "haize_bi_v81_sync"
TABELA = "public.bi_versoes_v81"
SEQUENCIA = "public.bi_versoes_v81_id_seq"


def exigir(ok, codigo):
    if not ok:
        raise RuntimeError(codigo)


def escalar(conn, sql, **params):
    return conn.execute(
        text(sql), params
    ).scalar_one()


def auditar_permissoes(conn):
    exigir(
        escalar(
            conn,
            "SELECT current_user"
        ) == ROLE,
        "ROLE_INCORRETO"
    )

    exigir(
        escalar(
            conn,
            "SELECT session_user"
        ) == ROLE,
        "SESSAO_INCORRETA"
    )

    atributos = conn.execute(text("""
        SELECT
            rolcanlogin,
            rolsuper,
            rolcreatedb,
            rolcreaterole,
            rolinherit,
            rolreplication,
            rolbypassrls
        FROM pg_roles
        WHERE rolname = current_user
    """)).mappings().one()

    exigir(
        atributos["rolcanlogin"]
        and not any(
            atributos[k]
            for k in (
                "rolsuper",
                "rolcreatedb",
                "rolcreaterole",
                "rolinherit",
                "rolreplication",
                "rolbypassrls",
            )
        ),
        "ATRIBUTOS_ROLE_INSEGUROS"
    )

    exigir(
        escalar(conn, """
            SELECT count(*)
            FROM pg_auth_members m
            JOIN pg_roles r
              ON r.oid = m.member
            WHERE r.rolname = current_user
        """) == 0,
        "ROLE_COM_MEMBRESIA"
    )

    for permissao in (
        "SELECT",
        "INSERT",
    ):
        exigir(
            escalar(conn, """
                SELECT has_table_privilege(
                    current_user,
                    :tabela,
                    :permissao
                )
            """,
                tabela=TABELA,
                permissao=permissao,
            ),
            "PERMISSAO_BI_AUSENTE"
        )

    for permissao in (
        "UPDATE",
        "DELETE",
        "TRUNCATE",
        "REFERENCES",
        "TRIGGER",
    ):
        exigir(
            not escalar(conn, """
                SELECT has_table_privilege(
                    current_user,
                    :tabela,
                    :permissao
                )
            """,
                tabela=TABELA,
                permissao=permissao,
            ),
            "PERMISSAO_BI_EXCESSIVA"
        )

    exigir(
        not escalar(conn, """
            SELECT has_any_column_privilege(
                current_user,
                :tabela,
                'UPDATE, REFERENCES'
            )
        """, tabela=TABELA),
        "PERMISSAO_COLUNA_EXCESSIVA"
    )

    exigir(
        escalar(conn, """
            SELECT has_sequence_privilege(
                current_user,
                :seq,
                'USAGE'
            )
        """, seq=SEQUENCIA),
        "SEQUENCIA_INDISPONIVEL"
    )

    exigir(
        not escalar(conn, """
            SELECT has_sequence_privilege(
                current_user,
                :seq,
                'UPDATE'
            )
        """, seq=SEQUENCIA),
        "SEQUENCIA_MODIFICAVEL"
    )

    tabelas_expostas = escalar(conn, """
        SELECT count(*)
        FROM pg_class c
        JOIN pg_namespace n
          ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r','p','v','m','f')
          AND n.nspname NOT IN (
              'pg_catalog',
              'information_schema',
              'pg_toast'
          )
          AND n.nspname NOT LIKE 'pg_temp_%'
          AND n.nspname NOT LIKE 'pg_toast_temp_%'
          AND c.oid <> to_regclass(:tabela)
          AND (
              has_table_privilege(
                  current_user,
                  c.oid,
                  'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER'
              )
              OR has_any_column_privilege(
                  current_user,
                  c.oid,
                  'SELECT,INSERT,UPDATE,REFERENCES'
              )
          )
    """, tabela=TABELA)

    exigir(
        tabelas_expostas == 0,
        "OUTRAS_TABELAS_EXPOSTAS"
    )

    outras_sequencias = escalar(conn, """
        SELECT count(*)
        FROM pg_class c
        JOIN pg_namespace n
          ON n.oid = c.relnamespace
        WHERE c.relkind = 'S'
          AND n.nspname NOT IN (
              'pg_catalog',
              'information_schema',
              'pg_toast'
          )
          AND c.oid <> to_regclass(:seq)
          AND has_sequence_privilege(
              current_user,
              c.oid,
              'SELECT,USAGE,UPDATE'
          )
    """, seq=SEQUENCIA)

    exigir(
        outras_sequencias == 0,
        "OUTRAS_SEQUENCIAS_EXPOSTAS"
    )

    exigir(
        escalar(conn, """
            SELECT count(*)
            FROM pg_namespace
            WHERE nspname NOT LIKE 'pg_%'
              AND nspname <> 'information_schema'
              AND has_schema_privilege(
                  current_user,
                  oid,
                  'CREATE'
              )
        """) == 0,
        "CRIACAO_EM_SCHEMA_PERMITIDA"
    )

    exigir(
        not escalar(conn, """
            SELECT has_database_privilege(
                current_user,
                current_database(),
                'CREATE'
            )
        """),
        "CRIACAO_SCHEMA_PERMITIDA"
    )

    exigir(
        escalar(conn, """
            SELECT count(*)
            FROM pg_proc p
            JOIN pg_namespace n
              ON n.oid = p.pronamespace
            WHERE p.prosecdef
              AND n.nspname NOT IN (
                  'pg_catalog',
                  'information_schema'
              )
              AND has_schema_privilege(
                  current_user, n.oid, 'USAGE'
              )
              AND has_function_privilege(
                  current_user, p.oid, 'EXECUTE'
              )
        """) == 0,
        "FUNCAO_PRIVILEGIADA_EXPOSTA"
    )

    return True


def criar_estrutura(conn, senha):
    from bi_v81 import BIBase

    exigir(
        conn.dialect.name == "postgresql",
        "POSTGRESQL_OBRIGATORIO"
    )

    exigir(
        isinstance(senha, str)
        and len(senha) >= 24,
        "SENHA_INSUFICIENTE"
    )

    exigir(
        escalar(conn, """
            SELECT count(*)
            FROM pg_roles
            WHERE rolname = :role
        """, role=ROLE) == 0,
        "ROLE_JA_EXISTENTE"
    )

    exigir(
        escalar(conn, """
            SELECT to_regclass(:tabela)
            IS NULL
        """, tabela=TABELA),
        "TABELA_JA_EXISTENTE"
    )

    conn.execute(text(
        "SET LOCAL search_path TO public"
    ))

    BIBase.metadata.create_all(
        bind=conn
    )

    exigir(
        escalar(conn, """
            SELECT pg_get_serial_sequence(
                :tabela, 'id'
            )
        """, tabela=TABELA) == SEQUENCIA,
        "SEQUENCIA_INESPERADA"
    )

    conn.execute(text("""
        CREATE ROLE haize_bi_v81_sync
        LOGIN
        NOSUPERUSER
        NOCREATEDB
        NOCREATEROLE
        NOINHERIT
        NOREPLICATION
        PASSWORD :senha
    """), {"senha": senha})

    conn.execute(text("""
        GRANT USAGE ON SCHEMA public
        TO haize_bi_v81_sync
    """))

    conn.execute(text("""
        GRANT SELECT, INSERT
        ON TABLE public.bi_versoes_v81
        TO haize_bi_v81_sync
    """))

    conn.execute(text("""
        GRANT USAGE
        ON SEQUENCE public.bi_versoes_v81_id_seq
        TO haize_bi_v81_sync
    """))

    exigir(
        escalar(conn, """
            SELECT count(*)
            FROM public.bi_versoes_v81
        """) == 0,
        "TABELA_NAO_VAZIA"
    )
