# -*- coding: utf-8 -*-
"""Ciencia dispensada nao equivale a confirmacao real."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from whatsapp_validade import avaliar_vigencia
from whatsapp_historico import avaliar_historico


class CienciaExpressV80(unittest.TestCase):

    def test_dispensa_nao_invalida_designacao(self):
        r = avaliar_vigencia(
            "designacao_fiscal",
            "Aguardando ciência",
            papel="fiscalizador",
            status_participante="Recebido",
            ciencia_dispensada=True,
        )
        self.assertEqual(r["situacao"], "coerente")

    def test_confirmacao_manual_mantem_regra_original(self):
        r = avaliar_vigencia(
            "designacao_fiscal",
            "Aguardando ciência",
            papel="fiscalizador",
            status_participante="Recebido",
        )
        self.assertEqual(r["situacao"], "possivelmente_desatualizado")

    def test_dispensa_nao_prova_acao_ou_entrega(self):
        eventos = [
            {"id": 1, "servico_id": 1, "acao": "criado", "autor_id": 1},
            {"id": 2, "servico_id": 1, "acao": "ciencia_automatica", "autor_id": 1},
        ]
        r = avaliar_historico(
            tipo="designacao_fiscal",
            evento_origem_id=1,
            destinatario_id=2,
            servico_id=1,
            eventos=eventos,
        )
        self.assertEqual(r["situacao"], "nao_comprovado")

    def test_dispensa_nao_resolve_fiscalizacao(self):
        r = avaliar_vigencia(
            "pronto_fiscalizacao",
            "Aguardando fiscalização",
            papel="fiscalizador",
            status_participante="Recebido",
            ciencia_dispensada=True,
        )
        self.assertEqual(r["situacao"], "coerente")

    def test_tarefa_encerrada_nao_fica_pendente(self):
        r = avaliar_vigencia(
            "designacao_fiscal",
            "Concluído",
            papel="fiscalizador",
            status_participante="Recebido",
            ciencia_dispensada=True,
        )
        self.assertEqual(r["situacao"], "possivelmente_desatualizado")


if __name__ == "__main__":
    unittest.main()
