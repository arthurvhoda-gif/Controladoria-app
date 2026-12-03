
# -*- coding: utf-8 -*-
"""Corrige a verificacao TLS do Neon no HAIZE BI V81."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

sincronizacao = (
    REPO / "backend" / "bi_sincronizacao_v81.py"
)

migracao = (
    REPO / "scripts" / "migrar_producao_bi_v81.py"
)

s = sincronizacao.read_text(encoding="utf-8")
m = migracao.read_text(encoding="utf-8")


def trocar(texto, antes, depois):
    if texto.count(antes) != 1:
        raise RuntimeError(
            "PONTO_DE_CORRECAO_DIVERGENTE"
        )

    return texto.replace(antes, depois, 1)


s = trocar(
    s,
    '''    ssl = db.execute(text(
        "SELECT ssl FROM pg_stat_ssl "
        "WHERE pid = pg_backend_pid()"
    )).scalar_one_or_none()

    exigir(ssl is True, "BI_CONEXAO_SEM_TLS")''',
    '''    # O Neon termina TLS no proxy.
    # Verifica a conexao efetiva do cliente PostgreSQL.
    driver = db.connection().connection.driver_connection

    parametros = driver.get_dsn_parameters()

    exigir(
        parametros.get("sslmode") == "verify-full"
        and bool(parametros.get("sslrootcert")),
        "BI_DRIVER_TLS_NAO_VERIFICADO",
    )

    exigir(
        driver.info.ssl_in_use is True,
        "BI_CONEXAO_SEM_TLS",
    )'''
)

m = trocar(
    m,
    '''            exigir(
                escalar(conn, """
                    SELECT ssl
                    FROM pg_stat_ssl
                    WHERE pid = pg_backend_pid()
                """) is True,
                "TLS_NAO_CONFIRMADO"
            )''',
    '''            # Valida TLS diretamente no driver psycopg2.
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
            )'''
)

# Valida ambos os arquivos antes de gravar.
compile(s, str(sincronizacao), "exec")
compile(m, str(migracao), "exec")

sincronizacao.write_text(s, encoding="utf-8")
migracao.write_text(m, encoding="utf-8")

print("CORRECAO TLS BI V81: APLICADA")
print("Migracao oficial: corrigida")
print("Sincronizador definitivo: corrigido")
print("Verificacao verify-full: preservada")
print("Nenhuma conexao ou escrita no Neon")
