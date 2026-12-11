
"""HAIZE Express V8.4-E — Diagnostico seguro de latencia.

Instrumentacao opcional de consultas SQLAlchemy.

Nao executa consultas proprias, nao altera o banco
e nao registra SQL, parametros, tokens ou dados pessoais.

Ativacao explicita:
    HAIZE_DIAGNOSTICO_LATENCIA_V84E=true

Este modulo precisa ser integrado ao middleware em etapa
posterior, apos os testes automatizados.
"""

import logging
import os
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import Lock
from time import perf_counter

from sqlalchemy import event


ATIVACAO = "HAIZE_DIAGNOSTICO_LATENCIA_V84E"
LIMITE_LENTO_MS = 800.0

# Rotas fixas, sem identificadores pessoais.
ROTAS_MONITORADAS = frozenset({
    "/usuarios/me",
    "/solicitacoes",
    "/servicos",
    "/servicos/notificacoes",
    "/servicos/alertas-prazos",
    "/servicos/painel",
    "/checklists/alertas",
    "/express/inicializacao",
    "/bi/painel",
    "/bi/extrato",
    "/bi/lancamentos",
    "/bi/manutencoes",
    "/bi/operacional",
    "/bi/orcamentos",
    "/bi/orcamentos/historico",
})

LOGGER = logging.getLogger("uvicorn.error")


@dataclass
class Medicao:
    metodo: str
    rota: str
    inicio: float = field(default_factory=perf_counter)
    consultas_sql: int = 0
    tempo_sql_ms: float = 0.0
    conexoes_reutilizadas_ou_novas: int = 0
    conexoes_fisicas_novas: int = 0
    bloqueio: Lock = field(default_factory=Lock)


_ATUAL = ContextVar("haize_v84e_medicao", default=None)


def habilitado():
    """Opt-in explicito: desligado por padrao."""
    return (
        os.getenv(ATIVACAO, "").strip().lower() == "true"
    )


def iniciar(metodo, rota):
    """Inicia medicao apenas para GETs das rotas permitidas."""
    if not habilitado():
        return None

    if metodo != "GET" or rota not in ROTAS_MONITORADAS:
        return None

    medicao = Medicao(metodo=metodo, rota=rota)
    return _ATUAL.set(medicao)


def _sql_inicio(
    conn, cursor, statement, parameters,
    context, executemany
):
    """Marca o inicio da execucao pelo driver."""
    medicao = _ATUAL.get()
    if medicao is None:
        return

    context._haize_v84e_medicao = medicao
    context._haize_v84e_inicio = perf_counter()


def _contabilizar_sql(context):
    """Contabiliza uma execucao concluida ou com erro."""
    if context is None:
        return

    medicao = getattr(
        context, "_haize_v84e_medicao", None
    )
    inicio = getattr(
        context, "_haize_v84e_inicio", None
    )

    if medicao is None or inicio is None:
        return

    # Impede contabilizacao duplicada.
    context._haize_v84e_medicao = None
    context._haize_v84e_inicio = None

    tempo_ms = max(
        0.0, (perf_counter() - inicio) * 1000
    )

    with medicao.bloqueio:
        medicao.consultas_sql += 1
        medicao.tempo_sql_ms += tempo_ms


def _sql_fim(
    conn, cursor, statement, parameters,
    context, executemany
):
    _contabilizar_sql(context)


def _sql_erro(exception_context):
    """Conta tentativas com falha sem registrar o erro ou SQL."""
    _contabilizar_sql(
        exception_context.execution_context
    )


def _checkout(dbapi_connection, connection_record, proxy):
    """Conta aquisicoes de conexao no pool."""
    medicao = _ATUAL.get()
    if medicao is None:
        return

    with medicao.bloqueio:
        medicao.conexoes_reutilizadas_ou_novas += 1


def _nova_conexao(dbapi_connection, connection_record):
    """Conta criacoes de conexao fisica."""
    medicao = _ATUAL.get()
    if medicao is None:
        return

    with medicao.bloqueio:
        medicao.conexoes_fisicas_novas += 1


def instalar(engine):
    """Registra eventos uma unica vez no engine existente."""
    if not habilitado():
        return False

    if event.contains(
        engine, "before_cursor_execute", _sql_inicio
    ):
        return True

    event.listen(
        engine, "before_cursor_execute", _sql_inicio
    )
    event.listen(
        engine, "after_cursor_execute", _sql_fim
    )
    event.listen(
        engine, "handle_error", _sql_erro
    )
    event.listen(engine, "checkout", _checkout)
    event.listen(engine, "connect", _nova_conexao)

    return True


def finalizar(token, status_http):
    """Finaliza a medicao e registra somente rotas lentas."""
    if token is None:
        return None

    try:
        medicao = _ATUAL.get()
        if medicao is None:
            return None

        total_ms = max(
            0.0,
            (perf_counter() - medicao.inicio) * 1000
        )

        with medicao.bloqueio:
            quantidade_sql = medicao.consultas_sql
            sql_ms = medicao.tempo_sql_ms
            checkouts = (
                medicao.conexoes_reutilizadas_ou_novas
            )
            novas = medicao.conexoes_fisicas_novas

        # Nao corresponde exclusivamente a processamento:
        # inclui espera no pool, rede nao contabilizada,
        # autenticacao, serializacao e agendamento.
        restante_ms = max(0.0, total_ms - sql_ms)

        resultado = {
            "metodo": medicao.metodo,
            "rota": medicao.rota,
            "status": int(status_http),
            "total_ms": round(total_ms, 2),
            "sql_ms": round(sql_ms, 2),
            "restante_ms": round(restante_ms, 2),
            "consultas_sql": quantidade_sql,
            "pool_checkouts": checkouts,
            "conexoes_novas": novas,
        }

        if total_ms >= LIMITE_LENTO_MS:
            LOGGER.info(
                "EXPRESS_LATENCY_V84E "
                "metodo=%s rota=%s status=%d "
                "total_ms=%.1f sql_ms=%.1f "
                "restante_ms=%.1f consultas_sql=%d "
                "pool_checkouts=%d conexoes_novas=%d",
                medicao.metodo,
                medicao.rota,
                int(status_http),
                total_ms,
                sql_ms,
                restante_ms,
                quantidade_sql,
                checkouts,
                novas,
            )

        return resultado

    finally:
        _ATUAL.reset(token)
