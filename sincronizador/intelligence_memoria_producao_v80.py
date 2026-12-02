# -*- coding: utf-8 -*-
"""Memoria privada integrada de producao. Sem envio."""

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
import sys

from collections import Counter
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))

from intelligence_memoria_v80 import _preparar
from intelligence_memoria_v80 import _json, _hash, _utc
from intelligence_auditoria_app_v80 import auditar_app_v80
from intelligence_auditoria_v80 import auditar_carteira_v80
from intelligence_prescritiva_v80 import priorizar_v80
from intelligence_agendamento_v80 import atomico

RAIZ = (
    Path.home()
    / "Documents"
    / "HAIZE_INTELLIGENCE_V80_PRIVADA"
    / "PRODUCAO_INTEGRADA"
).resolve()

APP_ID = 0x4841493D

ESTADOS = (
    "novo",
    "persistente",
    "alterado",
    "reaparecido",
    "nao_observado"
)

def exigir(ok, codigo):
    if not ok:
        raise ValueError(codigo)

def serializar(objeto):
    return json.dumps(
        objeto,
        ensure_ascii=False,
        allow_nan=False,
        indent=2,
        sort_keys=True
    ).encode("utf-8")

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def carregar(run):
    exigir(
        re.fullmatch(r"[0-9a-f]{32}", run),
        "MEM_ID"
    )

    pasta = RAIZ / ("ciclo_" + run)

    exigir(
        pasta.is_dir()
        and not pasta.is_symlink()
        and pasta.resolve() == pasta,
        "MEM_PASTA"
    )

    arquivo = pasta / "CICLO_INTEGRADO.json"
    integridade = pasta / "INTEGRIDADE_SHA256.txt"

    for ar in (arquivo, integridade):
        exigir(
            ar.is_file()
            and not ar.is_symlink(),
            "MEM_ARQUIVO"
        )

    exigir(
        0 < arquivo.stat().st_size <= 100000000,
        "MEM_TAMANHO"
    )

    raw = arquivo.read_bytes()

    exigir(
        sha(raw) == integridade.read_text(
            encoding="utf-8"
        ).strip(),
        "MEM_INTEGRIDADE"
    )

    doc = json.loads(raw)

    exigir(
        doc["execucao"] == run
        and doc["versao"] == "8.0-producao-integrada-1"
        and doc["estado"] == "PRODUCAO_INTEGRADA_AUDITADA"
        and doc["envio_autorizado"] is False,
        "MEM_CICLO"
    )

    return pasta, raw, doc

def preparar(doc):

    central = doc["central"]
    carteira = doc["carteira"]
    snapshot = doc["snapshot_app"]

    snapshot["condominios"] = {
        int(k): v
        for k, v in snapshot["condominios"].items()
    }

    exigir(
        sha(serializar(snapshot))
        == doc["sha256_snapshot_app"],
        "MEM_SNAPSHOT_INTEGRIDADE"
    )

    exigir(
        snapshot["data_referencia"]
        == central["data_referencia"],
        "MEM_REFERENCIA"
    )

    exigir(
        {
            int(k): v
            for k, v in doc["nomes_app"].items()
        } == snapshot["condominios"],
        "MEM_CADASTRO_APP"
    )

    exigir(
        not any(
            "ficticio" in n.casefold()
            or "fictício" in n.casefold()
            for n in snapshot["condominios"].values()
        ),
        "MEM_CADASTRO_FICTICIO"
    )

    exigir(
        auditar_app_v80(
            snapshot, central, carteira
        ) == doc["auditoria_app"],
        "MEM_AUDITORIA_APP"
    )

    exigir(
        auditar_carteira_v80(
            central, carteira
        ) is True,
        "MEM_CARTEIRA"
    )

    exigir(
        priorizar_v80(central) == carteira,
        "MEM_PRIORIZACAO"
    )

    exigir(
        not central["contextos"]
        and central["economia_comprovada_centavos"] is None,
        "MEM_ESCOPO"
    )

    local = dict(central)

    local["fontes"] = dict(central["fontes"])

    for fonte in ("financeiro", "operacional", "compras"):
        local["fontes"][fonte] = "indisponivel"

    local["resultados"] = {
        k: v for k, v in central["resultados"].items()
        if k not in ("financeiro", "operacional", "compras")
    }

    local["decisoes"] = [
        d for d in central["decisoes"]
        if d["origem"] == "planilhas"
    ]

    local.update(doc["manifesto"])

    local.update(
        execucao=doc["execucao"],
        utc=_utc(doc["gerado_em"]),
        nomes_locais=doc["nomes_locais"]
    )

    _, run, utc, scope_local, casos_locais = _preparar(
        serializar(local)
    )

    exigir(
        doc["auditoria_local"]["estado"]
        == "APROVADO_ESCOPO_LOCAL_SIMULADO"
        and doc["auditoria_local"]["decisoes"]
        == len(casos_locais),
        "MEM_AUDITORIA_LOCAL"
    )

    evidencias = {}

    def incluir(chave, evidencia):
        exigir(
            chave not in evidencias,
            "MEM_EVIDENCIA_DUPLICADA"
        )
        evidencias[chave] = evidencia

    r = central["resultados"]

    for x in r["financeiro"]["casos"]:
        incluir(
            f"solicitacao:{x['solicitacao_id']}", x
        )

    for x in r["compras"]["concentracoes"]:
        incluir(
            f"concentracao:{x['condominio_id']}:{x['categoria']}", x
        )

    for x in r["compras"]["demandas"]:
        incluir(
            f"demanda:{x['categoria']}:{x['descricao_chave']}", x
        )

    for x in r["operacional"]["casos"]:
        incluir(
            f"operacional:{x['tipo']}:{x['id']}", x
        )

    casos_app = {}

    for d in central["decisoes"]:

        if d["origem"] != "app":
            continue

        k = d["chave"]

        exigir(
            k in evidencias
            and k not in casos_app,
            "MEM_EVIDENCIA_APP"
        )

        corpo = _json({
            "decisao": d,
            "evidencia": evidencias[k]
        })

        casos_app[k] = (_hash(corpo), corpo)

    exigir(
        len(casos_app) == doc["auditoria_app"]["decisoes"]
        and len(casos_app) + len(casos_locais)
        == carteira["total_casos"],
        "MEM_COBERTURA"
    )

    escopos = {
        "planilhas": (
            _hash(_json([
                scope_local,
                central["fontes"]["agenda"],
                sorted(doc["manifesto"]["sem_aba_prazos"])
            ])),
            casos_locais
        ),
        "app_producao": (
            _hash(_json([
                "producao:br-billowing-brook-accvsgti",
                doc["nomes_app"]
            ])),
            casos_app
        )
    }

    return run, utc, escopos

def registrar(db, raw, doc):

    run, utc, escopos = preparar(doc)

    dia = doc["central"]["data_referencia"]
    digest = sha(raw)

    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("BEGIN IMMEDIATE")

    try:

        aid = db.execute(
            "PRAGMA application_id"
        ).fetchone()[0]

        ver = db.execute(
            "PRAGMA user_version"
        ).fetchone()[0]

        objetos = {
            x[0] for x in db.execute(
                "SELECT name FROM sqlite_master "
                "WHERE name NOT LIKE 'sqlite_%'"
            )
        }

        if aid == ver == 0 and not objetos:

            db.execute(
                "CREATE TABLE runs("
                "run TEXT PRIMARY KEY,"
                "utc TEXT NOT NULL,"
                "dia TEXT NOT NULL,"
                "sha TEXT NOT NULL,"
                "resumo TEXT NOT NULL)"
            )

            db.execute(
                "CREATE TABLE fontes("
                "run TEXT REFERENCES runs(run),"
                "origem TEXT,"
                "escopo TEXT NOT NULL,"
                "PRIMARY KEY(run,origem))"
            )

            db.execute(
                "CREATE TABLE casos("
                "run TEXT,"
                "origem TEXT,"
                "chave TEXT,"
                "sha TEXT NOT NULL,"
                "corpo TEXT NOT NULL,"
                "PRIMARY KEY(run,origem,chave),"
                "FOREIGN KEY(run,origem) "
                "REFERENCES fontes(run,origem))"
            )

            db.execute(
                f"PRAGMA application_id={APP_ID}"
            )

            db.execute("PRAGMA user_version=1")

        else:
            exigir(
                aid == APP_ID
                and ver == 1
                and objetos == {
                    "runs", "fontes", "casos"
                },
                "MEM_BANCO_INCOMPATIVEL"
            )

        anterior = db.execute(
            "SELECT sha,resumo FROM runs WHERE run=?",
            (run,)
        ).fetchone()

        if anterior:

            exigir(
                anterior[0] == digest,
                "MEM_CICLO_ALTERADO"
            )

            resultado = json.loads(anterior[1])

            db.commit()

            resultado["reprocessamento"] = True

            return resultado

        resultado = {
            "versao": "8.0-memoria-producao-1",
            "execucao": run,
            "referencia": dia,
            "sha256_ciclo": digest,
            "reprocessamento": False,
            "origens": {},
            "economia_comprovada_centavos": None
        }

        for origem, (scope, casos) in escopos.items():

            prev = db.execute(
                "SELECT r.run,r.utc,r.dia "
                "FROM runs r JOIN fontes f ON f.run=r.run "
                "WHERE f.origem=? AND f.escopo=? "
                "ORDER BY r.utc DESC LIMIT 1",
                (origem, scope)
            ).fetchone()

            exigir(
                not prev
                or (utc > prev[1] and dia >= prev[2]),
                "MEM_ORDEM_CRONOLOGICA"
            )

            ultimos = {}

            for k, h, corpo, rid in db.execute(
                "SELECT c.chave,c.sha,c.corpo,c.run "
                "FROM casos c "
                "JOIN fontes f ON f.run=c.run "
                "AND f.origem=c.origem "
                "JOIN runs r ON r.run=c.run "
                "WHERE f.origem=? AND f.escopo=? "
                "ORDER BY r.utc DESC",
                (origem, scope)
            ):

                exigir(
                    _hash(corpo) == h,
                    "MEM_HISTORICO_ALTERADO"
                )

                if k not in ultimos:
                    ultimos[k] = (h, rid)

            eventos = []

            for k, (h, corpo) in sorted(casos.items()):

                old = ultimos.get(k)

                if old is None:
                    estado = "novo"
                elif old[1] != prev[0]:
                    estado = "reaparecido"
                elif old[0] == h:
                    estado = "persistente"
                else:
                    estado = "alterado"

                eventos.append({
                    "chave": k,
                    "estado": estado
                })

            for k, (_, rid) in ultimos.items():

                if prev and rid == prev[0] and k not in casos:

                    eventos.append({
                        "chave": k,
                        "estado": "nao_observado"
                    })

            contagem = Counter(
                e["estado"] for e in eventos
            )

            resultado["origens"][origem] = {
                "escopo": scope,
                "execucao_anterior": prev[0] if prev else None,
                "casos_atual": len(casos),
                "contagem": {
                    k: contagem[k]
                    for k in ESTADOS
                },
                "eventos": eventos
            }

        db.execute(
            "INSERT INTO runs VALUES(?,?,?,?,?)",
            (run, utc, dia, digest, _json(resultado))
        )

        for origem, (scope, casos) in escopos.items():

            db.execute(
                "INSERT INTO fontes VALUES(?,?,?)",
                (run, origem, scope)
            )

            db.executemany(
                "INSERT INTO casos VALUES(?,?,?,?,?)",
                (
                    (run, origem, k, h, corpo)
                    for k, (h, corpo) in sorted(casos.items())
                )
            )

        db.commit()

        return resultado

    except BaseException:
        db.rollback()
        raise

def processar(run):

    pasta, raw, doc = carregar(run)

    banco = RAIZ / "MEMORIA_PRODUCAO_V80.sqlite3"

    exigir(
        not banco.is_symlink(),
        "MEM_BANCO_SIMBOLICO"
    )

    db = sqlite3.connect(banco, timeout=30)

    try:

        resultado = registrar(db, raw, doc)

        repeticao = registrar(db, raw, doc)

        exigir(
            repeticao["reprocessamento"] is True
            and repeticao["origens"]
            == resultado["origens"],
            "MEM_REPROCESSAMENTO"
        )

        exigir(
            db.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0] == "ok",
            "MEM_SQLITE_INTEGRIDADE"
        )

    finally:
        db.close()

    arquivo = pasta / "MEMORIA_INVESTIGACOES.json"

    persistir = dict(resultado)
    persistir["reprocessamento"] = False

    atomico(
        arquivo,
        serializar(persistir)
    )

    print("MEMORIA INTEGRADA REGISTRADA")
    print("REAUDITORIA DO APP APROVADA")
    print("INTEGRIDADE SQLITE APROVADA")
    print("REPROCESSAMENTO SEM DUPLICIDADE")

    for origem, dados in resultado["origens"].items():

        print("\nFonte:", origem)

        for k, v in dados["contagem"].items():
            print(k + ":", v)

    print("\nSEM ENVIO DE EMAIL")

def executar_automatico():

    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            str(REPO / "sincronizador" /
                "intelligence_producao_v80.py"),
            "--automatico"
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=900
    )

    print(proc.stdout)

    exigir(
        proc.returncode == 0,
        "MEM_EXECUTOR_FALHOU"
    )

    ids = re.findall(
        r"ciclo_([0-9a-f]{32})",
        proc.stdout
    )

    exigir(
        len(ids) == 1,
        "MEM_EXECUCAO_AMBIGUA"
    )

    return ids[0]

def main():

    p = argparse.ArgumentParser()

    g = p.add_mutually_exclusive_group(required=True)

    g.add_argument("--ciclo")
    g.add_argument("--automatico", action="store_true")

    args = p.parse_args()

    try:

        run = (
            executar_automatico()
            if args.automatico
            else args.ciclo
        )

        processar(run)

        return 0

    except Exception as erro:

        print("MEMORIA BLOQUEADA:", type(erro).__name__)

        codigo = str(erro)

        if re.fullmatch(r"[A-Z0-9_]{1,100}", codigo):
            print("Codigo:", codigo)

        return 1

if __name__ == "__main__":
    sys.exit(main())