import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import test_servicos as fixture
import auth_utils
import main as api
import bi_v81 as bi

models = fixture.models


class TesteBITurboHTTP(unittest.TestCase):

    def setUp(self):
        self.env = patch.dict(os.environ, {
            "AUTH_SECRET_KEY": "chave-local-teste-turbo-haize-2026",
            "ENABLE_CHECKLIST_EMAILS": "false",
            "AUTOMATION_SECRET": "",
            "GAS_WEB_APP_URL": "",
            "HAIZE_SECRET": "",
        })
        self.env.start()

        engine = fixture.stub.engine

        assert engine.dialect.name == "sqlite"
        assert engine.url.database in (None, "", ":memory:")

        models.Base.metadata.drop_all(engine)
        models.Base.metadata.create_all(engine)

        bi.BIBase.metadata.drop_all(engine)
        bi.BIBase.metadata.create_all(engine)

        self.db = fixture.stub.SessionLocal()

        self.db.add(models.Condominio(
            id=1, nome="Condominio Ficticio"
        ))

        for uid, perfil in enumerate((
            "Controladoria",
            "Solicitante",
            "Financeiro",
            "Checklist",
        ), 1):
            self.db.add(models.Usuario(
                id=uid,
                nome=perfil,
                email=f"teste{uid}@local.test",
                senha="hash-teste",
                perfil=perfil,
                condominio_id=1 if perfil == "Checklist" else None,
            ))

        dados = {
            "versao": bi.VERSAO,
            "referencia": "2026-06-30",
            "origem": "teste_turbo",
            "fechamento_confirmado": False,
            "condominios": [
                {"chave": "a", "nome": "Condominio Ficticio"}
            ],
            "despesas": [
                {
                    "condominio": "a",
                    "id_origem": str(i),
                    "data": "2026-06-15",
                    "competencia": "2026-06",
                    "descricao": f"Despesa ficticia {i}",
                    "categoria": "Energia",
                    "categoria_chave": "energia",
                    "valor_centavos": 1000 + i,
                    "hash": str(i),
                }
                for i in range(2001)
            ],
            "manutencoes": [],
            "sem_aba_manutencoes": [],
            "cobertura_mensal": [],
            "duplicidades_candidatas": [],
            "datas_invalidas": 0,
            "datas_futuras": 0,
            "manifesto": {},
        }

        self.versao = bi.assinatura(dados)

        self.db.add(bi.BIVersao(
            sha256=self.versao,
            referencia=dados["referencia"],
            dados=dados,
        ))

        self.db.commit()

        self.client = TestClient(
            api.app,
            raise_server_exceptions=True,
        )

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.env.stop()

    def auth(self, uid):
        usuario = self.db.get(models.Usuario, uid)

        return {
            "Authorization": "Bearer " +
            auth_utils.create_token(usuario)
        }

    def consultar(self, uid=1, **params):
        return self.client.get(
            "/bi/extrato",
            headers=self.auth(uid),
            params={
                "versao_base": self.versao,
                **params,
            },
        )

    def test_sem_token(self):
        self.assertEqual(
            self.client.get("/bi/extrato").status_code,
            401,
        )

    def test_perfis_bloqueados(self):
        for uid in (2, 3, 4):
            self.assertEqual(
                self.consultar(uid).status_code,
                403,
            )

    def test_extrato_completo(self):
        primeiro = self.consultar(pagina=1)
        segundo = self.consultar(pagina=2)

        self.assertEqual(primeiro.status_code, 200)
        self.assertEqual(segundo.status_code, 200)

        a = primeiro.json()
        b = segundo.json()

        self.assertEqual(a["total"], 2001)
        self.assertEqual(b["total"], 2001)
        self.assertEqual(len(a["itens"]), 2000)
        self.assertEqual(len(b["itens"]), 1)

        itens = a["itens"] + b["itens"]

        self.assertEqual(
            len({r["id_origem"] for r in itens}),
            2001,
        )

        painel = self.client.get(
            "/bi/painel",
            headers=self.auth(1),
        )

        self.assertEqual(painel.status_code, 200)

        self.assertEqual(
            sum(r["valor_centavos"] for r in itens),
            painel.json()["indicadores"]["total_centavos"],
        )

        self.assertEqual(
            primeiro.headers.get("Cache-Control"),
            "no-store",
        )

    def test_versao_inexistente(self):
        self.assertEqual(
            self.consultar(
                versao_base="f" * 64
            ).status_code,
            404,
        )

    def test_pagina_invalida(self):
        self.assertEqual(
            self.consultar(pagina=0).status_code,
            422,
        )

    def test_versao_obrigatoria(self):
        resposta = self.client.get(
            "/bi/extrato",
            headers=self.auth(1),
        )

        self.assertEqual(resposta.status_code, 422)


if __name__ == "__main__":
    unittest.main()