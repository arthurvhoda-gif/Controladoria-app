
# -*- coding: utf-8 -*-
"""HAIZE BI V81 - ensaio integrado em navegador real."""

import importlib.util
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import ZipFile
from xml.etree import ElementTree as ET

from playwright.sync_api import sync_playwright, expect

REPO = Path(__file__).resolve().parents[1]

SENHA = secrets.token_hex(24)

PERFIS = {
    "Controladoria": "gestor@teste.invalid",
    "Solicitante": "solicitante@teste.invalid",
    "Financeiro": "financeiro@teste.invalid",
    "Checklist": "zelador@teste.invalid",
}


def porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def exigir(ok, codigo):
    if not ok:
        raise RuntimeError(codigo)


def moeda(centavos):
    a, b = divmod(abs(centavos), 100)

    return (
        ("-" if centavos < 0 else "")
        + "R$ "
        + f"{a:,}".replace(",", ".")
        + f",{b:02d}"
    )


def esperar(url, processo):
    for _ in range(150):
        if processo.poll() is not None:
            raise RuntimeError(
                "Servidor local encerrou: "
                + str(processo.returncode)
            )

        try:
            with urlopen(url, timeout=1) as r:
                if r.status == 200:
                    return
        except OSError:
            pass

        time.sleep(0.3)

    raise RuntimeError("Servidor local indisponivel.")


def encerrar(processo):
    if processo is None:
        return

    if processo.poll() is None:
        processo.terminate()

        try:
            processo.wait(timeout=8)
        except subprocess.TimeoutExpired:
            processo.kill()
            processo.wait(timeout=8)


def configurar_ambiente(pasta, api, site):
    os.environ.update({
        "DATABASE_URL":
            "sqlite:///" + (
                pasta / "bi_ensaio.sqlite3"
            ).as_posix(),
        "AUTH_SECRET_KEY": secrets.token_hex(48),
        "ENABLE_CHECKLIST_EMAILS": "false",
        "PUSH_AUTO_QUEUE_ENABLED": "false",
        "PUSH_AUTO_DISPATCH_ENABLED": "false",
        "PUSH_TESTS_ENABLED": "false",
        "HAIZE_STORAGE_MODE": "local",
        "HAIZE_STORAGE_URL": "",
        "HAIZE_STORAGE_SECRET": "",
        "GAS_WEB_APP_URL": "",
        "HAIZE_SECRET": "",
        "RESEND_API_KEY": "",
        "AUTOMATION_SECRET": "",
        "INITIAL_ADMIN_EMAIL": "",
        "INITIAL_ADMIN_PASSWORD": "",
        "FRONTEND_ORIGINS": site,
        "FRONTEND_PUBLIC_URL": site,
        "VITE_API_URL": api,
        "VITE_HAIZE_DEMO_V73": "1",
        "PYTHONPATH": str(REPO / "backend"),
        "PYTHONDONTWRITEBYTECODE": "1",
    })


def preparar_banco():
    sys.path.insert(0, str(REPO / "backend"))
    sys.path.insert(0, str(REPO / "sincronizador"))

    from database import engine, SessionLocal
    import models
    import auth_utils

    import bi_orcamentos_v814

    from bi_v81 import (
        BIBase,
        BIVersao,
        criar_snapshot,
    )

    from bi_sincronizacao_v81 import (
        validar_publicacao,
    )

    exigir(
        engine.dialect.name == "sqlite",
        "BANCO_NAO_ISOLADO",
    )

    spec = importlib.util.spec_from_file_location(
        "_extrator_bi_navegador",
        REPO / "sincronizador"
        / "intelligence_executor_v80.py",
    )

    extrator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(extrator)

    origem = (
        Path.home()
        / "Music"
        / "Sistema_Rateio"
        / "CONDOMÍNIOS"
    ).resolve(strict=True)

    r, a, n, sem, man, c = (
        extrator.extrair_local_com_cobertura(origem)
    )

    snapshot = criar_snapshot(r, a, n, sem, man, c)
    dados = validar_publicacao(snapshot)

    models.Base.metadata.create_all(engine)
    BIBase.metadata.create_all(engine)

    with SessionLocal() as db:
        for perfil, email in PERFIS.items():
            db.add(models.Usuario(
                nome="Ensaio " + perfil,
                email=email,
                senha=auth_utils.hash_password(SENHA),
                perfil=perfil,
            ))

        # FORNECEDORES_FICTICIOS_V813

        from datetime import date, datetime, timezone
        from uuid import uuid4

        db.add(models.Condominio(
            id=901,
            nome="Condominio Demonstracao",
        ))

        db.flush()

        hoje = date.today()

        for sid, fornecedor, aprovado, realizado, pago in (
            (901, "Fornecedor Alfa Ensaio", 1000, 800, 70000),
            (902, "Fornecedor Beta Ensaio", 1500, 1600, 120000),
        ):
            db.add(models.Solicitacao(
                id=sid,
                numero=f"DEMO-{sid}",
                condominio="Condominio Demonstracao",
                condominio_id=901,
                categoria="Manutencao",
                fornecedor=fornecedor,
                descricao="Compra ficticia para homologacao",
                solicitante="Ensaio",
                status="Finalizada",
                valor_aprovado=aprovado,
                valor_realizado=realizado,
                data=hoje.isoformat(),
            ))

            db.flush()

            db.add(models.FinanceiroLancamento(
                id=sid,
                solicitacao_id=sid,
                tipo="pagamento",
                valor_centavos=pago,
                data_pagamento=hoje,
                chave_operacao=str(uuid4()),
                autor_nome="Ensaio",
                observacao="Pagamento ficticio",
                criado_em=datetime.now(timezone.utc),
            ))

        db.add(BIVersao(
            sha256=snapshot["sha256"],
            referencia=dados["referencia"],
            dados=dados,
        ))

        db.commit()

    engine.dispose()

    return dados


def login(pagina, perfil, site):
    pagina.goto(site, wait_until="domcontentloaded")

    expect(
        pagina.locator(".login-screen")
    ).to_be_visible()

    pagina.locator("#login-email").fill(
        PERFIS[perfil]
    )

    pagina.locator("#login-senha").fill(SENHA)

    pagina.get_by_role(
        "button",
        name="Entrar na Plataforma",
    ).click()

    expect(
        pagina.locator(".login-screen")
    ).to_have_count(0)


def kpi(pagina, titulo):
    return pagina.locator(".bi-kpi").filter(
        has=pagina.get_by_text(titulo, exact=True)
    ).locator("strong")


def contexto_seguro(browser, api, site, mobile=False):
    contexto = browser.new_context(
        viewport=(
            {"width": 390, "height": 844}
            if mobile else
            {"width": 1440, "height": 900}
        ),
        is_mobile=mobile,
        has_touch=mobile,
        locale="pt-BR",
        timezone_id="America/Sao_Paulo",
        service_workers="block",
        accept_downloads=True,
    )

    externos = []

    permitidos = {
        urlsplit(api).netloc,
        urlsplit(site).netloc,
    }

    def proteger(route):
        url = urlsplit(route.request.url)

        if (
            url.scheme in ("http", "https")
            and url.netloc not in permitidos
        ):
            externos.append(url.netloc)
            route.abort()
        else:
            route.continue_()

    contexto.route("**/*", proteger)

    return contexto, externos


def abrir_bi(pagina):
    pagina.locator(".sidebar-nav").get_by_role(
        "button", name="HAIZE BI", exact=True
    ).click()

    expect(
        pagina.get_by_role(
            "heading", name="HAIZE BI", exact=True
        )
    ).to_be_visible()

    expect(
        kpi(pagina, "Despesas classificadas")
    ).to_be_visible(timeout=30000)


def abrir_area(pagina, nome):
    botao = pagina.locator(".bi-navegacao").get_by_role(
        "button", name=nome, exact=True
    )

    botao.click()

    expect(botao).to_have_attribute(
        "aria-pressed", "true"
    )


def conferir_excel(arquivo, quantidade, total):
    ns = {
        "x": (
            "http://schemas.openxmlformats.org/"
            "spreadsheetml/2006/main"
        ),
    }

    from decimal import Decimal

    with ZipFile(arquivo) as z:
        wb = ET.fromstring(
            z.read("xl/workbook.xml")
        )

        nomes = [
            a.attrib["name"]
            for a in wb.findall(".//x:sheet", ns)
        ]

        exigir(
            nomes == [
                "Resumo",
                "Evolução mensal",
                "Condomínios",
                "Categorias",
                "Lançamentos",
            ],
            "ABAS_EXCEL_DIVERGENTES",
        )

        extrato = ET.fromstring(
            z.read("xl/worksheets/sheet5.xml")
        )

        linhas = extrato.findall(
            ".//x:sheetData/x:row", ns
        )

        exigir(
            len(linhas) == quantidade + 1,
            "EXCEL_CONTAGEM_DIVERGENTE",
        )

        soma = Decimal("0")

        for linha in linhas[1:]:
            for celula in linha.findall("x:c", ns):
                if celula.attrib.get("r", "").startswith("F"):
                    valor = celula.find("x:v", ns)
                    exigir(
                        valor is not None,
                        "EXCEL_VALOR_AUSENTE",
                    )
                    soma += Decimal(valor.text)

                exigir(
                    celula.find("x:f", ns) is None,
                    "EXCEL_FORMULA_INESPERADA",
                )

        exigir(
            int(soma * 100) == total,
            "EXCEL_TOTAL_DIVERGENTE",
        )


def testar_desktop(browser, api, site, dados, pasta):
    registros = dados["despesas"]
    total = sum(r["valor_centavos"] for r in registros)

    contexto, externos = contexto_seguro(
        browser, api, site
    )

    with contexto:
        pagina = contexto.new_page()
        pagina.set_default_timeout(25000)

        erros = []

        pagina.on(
            "pageerror",
            lambda e: erros.append(str(e)),
        )

        login(pagina, "Controladoria", site)
        abrir_bi(pagina)

        expect(
            kpi(pagina, "Despesas classificadas")
        ).to_have_text(moeda(total))

        expect(
            kpi(pagina, "Lançamentos")
        ).to_have_text(
            f"{len(registros):,}".replace(",", ".")
        )

        expect(
            kpi(pagina, "Condomínios com dados")
        ).to_have_text(
            str(len({
                r["condominio"] for r in registros
            }))
        )

        print(
            "OK 1/8: Login, menu e indicadores reais.",
            flush=True,
        )

        expect(
            pagina.locator(
                ".bi-chart .recharts-line"
            ).first
        ).to_be_visible()

        expect(
            pagina.locator(
                ".bi-ranking"
            ).first.locator("button")
        ).to_have_count(
            min(5, len(dados["condominios"]))
        )

        primeiro_ranking = pagina.locator(
            ".bi-columns .bi-panel"
        ).first

        primeiro_ranking.get_by_role(
            "button", name="Ver todos", exact=True
        ).click()

        expect(
            primeiro_ranking.locator(
                ".bi-ranking button"
            )
        ).to_have_count(len(dados["condominios"]))

        primeiro_ranking.get_by_role(
            "button", name="Mostrar menos",
            exact=True
        ).click()

        expect(
            primeiro_ranking.locator(
                ".bi-ranking button"
            )
        ).to_have_count(5)

        print(
            "OK 2/8: Graficos e ranking renderizados.",
            flush=True,
        )

        max_living = [
            r for r in registros
            if r["condominio"] == "max living"
        ]

        total_max = sum(
            r["valor_centavos"] for r in max_living
        )

        pagina.get_by_label(
            "Condomínio", exact=True
        ).select_option("max living")

        pagina.get_by_role(
            "button", name="Aplicar filtros"
        ).click()

        expect(
            kpi(pagina, "Despesas classificadas")
        ).to_have_text(moeda(total_max))

        expect(
            kpi(pagina, "Lançamentos")
        ).to_have_text(str(len(max_living)))

        print(
            "OK 3/8: Filtro de condominio conciliado.",
            flush=True,
        )

        abrir_area(pagina, "Despesas")

        expect(
            pagina.get_by_role(
                "heading",
                name="Detalhamento dos lançamentos",
            )
        ).to_be_visible()

        pagina.get_by_role(
            "button", name="Próxima", exact=True
        ).click()

        expect(
            pagina.get_by_text(
                "Página 2 de 3", exact=True
            )
        ).to_be_visible()

        pagina.get_by_role(
            "button", name="Anterior", exact=True
        ).click()

        expect(
            pagina.get_by_text(
                "Página 1 de 3", exact=True
            )
        ).to_be_visible()

        print(
            "OK 4/8: Paginacao real dos lancamentos.",
            flush=True,
        )

        abrir_area(pagina, "Visão geral")

        expect(
            kpi(pagina, "Despesas classificadas")
        ).to_have_text(moeda(total_max))

        pagina.get_by_label(
            "Competência inicial"
        ).fill("2099-01")

        pagina.get_by_label(
            "Competência final"
        ).fill("2099-12")

        pagina.get_by_role(
            "button", name="Aplicar filtros"
        ).click()

        expect(
            kpi(pagina, "Despesas classificadas")
        ).to_have_text("Sem dados")

        pagina.get_by_role(
            "button", name="Últimos 12 meses"
        ).click()

        expect(
            kpi(pagina, "Despesas classificadas")
        ).to_have_text(moeda(total))

        print(
            "OK 5/8: Periodo vazio e restauracao dos filtros.",
            flush=True,
        )

        with pagina.expect_download(
            timeout=60000
        ) as download:
            pagina.get_by_role(
                "button", name="Exportar Excel"
            ).click()

        arquivo = pasta / "bi_ensaio.xlsx"

        download.value.save_as(arquivo)

        conferir_excel(
            arquivo,
            len(registros),
            total,
        )

        arquivo.unlink()

        print(
            "OK 6/8: Excel real, cinco abas e total conciliado.",
            flush=True,
        )

        abrir_area(pagina, "Despesas")

        busca = pagina.get_by_label(
            "Pesquisar lançamentos", exact=True
        )

        busca.fill("Max Living")

        extrato = pagina.locator(".bi-panel").filter(
            has=pagina.get_by_role(
                "heading",
                name="Detalhamento dos lançamentos",
                exact=True,
            )
        )

        expect(
            extrato.locator("tbody tr")
        ).to_have_count(50)

        pagina.get_by_label(
            "Ordenar lançamentos"
        ).select_option("valor-desc")

        maior = max(
            r["valor_centavos"]
            for r in registros
            if r["condominio"] == "max living"
        )

        expect(
            extrato.locator("tbody tr")
            .first.locator(".bi-money")
        ).to_have_text(moeda(maior))

        pagina.get_by_role(
            "button",
            name="Próxima",
            exact=True,
        ).click()

        expect(
            extrato.locator(".bi-pagination span")
        ).to_contain_text("Página 2")

        busca.fill("ZZZZ_SEM_RESULTADO_813")

        expect(
            extrato.locator("tbody")
        ).to_contain_text(
            "Nenhum lançamento encontrado."
        )

        pagina.get_by_role(
            "button",
            name="Limpar pesquisa",
            exact=True,
        ).click()

        expect(
            extrato.locator("tbody tr")
        ).to_have_count(50)

        print(
            "OK V81.3: Pesquisa, ordenacao e paginacao.",
            flush=True,
        )

        abrir_area(pagina, "Manutenções")

        expect(
            pagina.get_by_role(
                "heading",
                name="Agenda de manutenções",
            )
        ).to_be_visible()

        agenda = pagina.locator(
            ".bi-panel"
        ).filter(
            has=pagina.get_by_role(
                "heading",
                name="Agenda de manutenções",
            )
        )

        expect(
            agenda.locator("tbody tr")
        ).to_have_count(len(dados["manutencoes"]))

        linhas = pagina.locator(".bi-agenda-linha")

        expect(linhas).to_have_count(
            len(dados["manutencoes"])
        )

        classe = linhas.first.get_attribute("class")
        tipo = classe.split("bi-prazo-")[-1].strip()

        cartao = pagina.locator(
            f"button.bi-agenda-card.bi-prazo-{tipo}"
        )

        quantidade = int(
            cartao.locator("strong").inner_text()
        )

        cartao.click()

        expect(cartao).to_have_attribute(
            "aria-pressed", "true"
        )

        expect(linhas).to_have_count(quantidade)

        expect(
            pagina.locator(
                f".bi-agenda-linha.bi-prazo-{tipo}"
            )
        ).to_have_count(quantidade)

        pagina.get_by_label(
            "Pesquisar manutenções"
        ).fill("ZZZZ_SEM_RESULTADO_813")

        expect(linhas).to_have_count(0)

        pagina.get_by_role(
            "button", name="Mostrar todas",
            exact=True,
        ).click()

        expect(linhas).to_have_count(
            len(dados["manutencoes"])
        )

        pagina.get_by_label(
            "Ordenar manutenções"
        ).select_option("distante")

        print(
            "OK V81.3: Agenda, status, busca e limpeza.",
            flush=True,
        )

        abrir_area(
            pagina, "Compras e pagamentos"
        )

        expect(
            kpi(
                pagina,
                "Pagamento líquido operacional"
            )
        ).to_be_visible()

        expect(
            kpi(pagina, "Pagamento líquido operacional")
        ).to_have_text(moeda(190000))

        expect(
            kpi(
                pagina,
                "Diferença entre aprovado e realizado"
            )
        ).to_have_text(moeda(10000))

        fornecedor = pagina.locator(".bi-panel").filter(
            has=pagina.get_by_role(
                "heading",
                name="Análise operacional por fornecedor",
                exact=True,
            )
        )

        expect(
            fornecedor.locator("tbody tr")
        ).to_have_count(2)

        fornecedor.get_by_label(
            "Ordenar: Análise operacional por fornecedor"
        ).select_option("aprovado")

        expect(
            fornecedor.locator("tbody tr")
            .first.locator("td").first
        ).to_have_text("Fornecedor Beta Ensaio")

        fornecedor.get_by_label(
            "Pesquisar: Análise operacional por fornecedor"
        ).fill("alfa")

        expect(
            fornecedor.locator("tbody tr")
        ).to_have_count(1)

        expect(
            fornecedor.locator("tbody")
        ).to_contain_text("Fornecedor Alfa Ensaio")

        print(
            "OK V81.3: Compras, pagamentos e fornecedores.",
            flush=True,
        )

        economia = pagina.locator(".bi-economia")

        expect(economia).to_be_visible()

        expect(
            economia.locator(
                '[data-indicador="liquida"] strong'
            )
        ).to_have_text(moeda(10000))

        expect(
            economia.locator(
                '[data-indicador="bruta"] strong'
            )
        ).to_have_text(moeda(20000))

        expect(
            economia.locator(
                '[data-indicador="excesso"] strong'
            )
        ).to_have_text(moeda(10000))

        expect(
            economia.locator(
                '[data-indicador="aprovado"] strong'
            )
        ).to_have_text(moeda(250000))

        expect(
            economia.locator(
                '[data-indicador="realizado"] strong'
            )
        ).to_have_text(moeda(240000))

        expect(
            economia.locator(
                '[data-indicador="liquida"] small'
            )
        ).to_contain_text("4,00%")

        economia.get_by_label(
            "Agrupar resultados das compras"
        ).select_option("fornecedor")

        alfa = economia.locator("tbody tr").filter(
            has_text="Fornecedor Alfa Ensaio"
        )

        beta = economia.locator("tbody tr").filter(
            has_text="Fornecedor Beta Ensaio"
        )

        expect(alfa).to_have_count(1)
        expect(beta).to_have_count(1)

        expect(
            alfa.locator("td").nth(6)
        ).to_have_attribute("data-tom", "positivo")

        expect(
            beta.locator("td").nth(6)
        ).to_have_attribute("data-tom", "negativo")

        economia.get_by_label(
            "Pesquisar resultados das compras"
        ).fill("beta")

        expect(
            economia.locator("tbody tr")
        ).to_have_count(1)

        expect(
            economia.locator("tbody")
        ).to_contain_text("Fornecedor Beta Ensaio")

        economia.get_by_role(
            "button", name="Limpar", exact=True
        ).click()

        expect(
            economia.get_by_label(
                "Agrupar resultados das compras"
            )
        ).to_have_value("condominio")

        print(
            "OK V81.4: Economia, percentual, cores e agrupamentos.",
            flush=True,
        )

        abrir_area(pagina, "Controle orçamentário")

        referencia = dados["despesas"][0]

        pagina.get_by_label(
            "Ano do orçamento", exact=True
        ).select_option(
            referencia["competencia"][:4]
        )

        pagina.get_by_label(
            "Condomínio do orçamento", exact=True
        ).select_option(
            referencia["condominio"]
        )

        pagina.get_by_label(
            "Mês do orçamento", exact=True
        ).select_option(
            str(int(referencia["competencia"][5:7]))
        )

        revisao = pagina.locator(
            "[data-orcamento-revisao]"
        )

        expect(revisao).to_have_text(
            "Orçamento ainda não cadastrado"
        )

        campo = pagina.locator(
            ".bi-orcamento-editor input"
        ).first

        expect(campo).to_be_visible()

        campo.fill("1000,00")

        pagina.get_by_role(
            "button",
            name="Salvar orçamento",
            exact=True,
        ).click()

        expect(revisao).to_have_text(
            "Revisão 1"
        )

        expect(campo).to_have_value(
            "1000,00"
        )

        expect(
            pagina.locator("[data-meses-orcados]")
        ).to_have_text("1")

        pagina.get_by_label(
            "Replicar orçamento"
        ).select_option("ano")

        pagina.once(
            "dialog",
            lambda dialog: dialog.accept(),
        )

        pagina.get_by_role(
            "button",
            name="Salvar orçamento",
            exact=True,
        ).click()

        expect(
            pagina.locator("[data-meses-orcados]")
        ).to_have_text("12")

        pagina.get_by_label(
            "Visualização do orçamento"
        ).select_option("anual")

        expect(
            pagina.locator(
                ".bi-orcamento-comparacao tbody tr"
            )
        ).to_have_count(12)

        pagina.get_by_label(
            "Visualização do orçamento"
        ).select_option("mensal")

        expect(campo).to_have_value(
            "1000,00"
        )

        campo.fill("1250,00")

        pagina.get_by_role(
            "button",
            name="Salvar orçamento",
            exact=True,
        ).click()

        expect(revisao).to_have_text(
            "Revisão 2"
        )

        pagina.get_by_role(
            "button",
            name="Histórico de revisões",
            exact=True,
        ).click()

        historico_orcamento = pagina.locator(
            ".bi-orcamento-historico"
        )

        expect(
            historico_orcamento.locator("details")
        ).to_have_count(2)

        expect(
            historico_orcamento.locator("summary").first
        ).to_contain_text("Revisão 2")

        print(
            "OK V81.4: Cadastro, replicacao, visao anual e historico.",
            flush=True,
        )

        abrir_area(pagina, "Compras e pagamentos")



        expect(
            kpi(pagina, "Despesas classificadas")
        ).to_have_count(0)

        expect(
            pagina.locator(".bi-error")
        ).to_have_count(0)

        abrir_area(pagina, "Visão geral")

        expect(
            kpi(pagina, "Despesas classificadas")
        ).to_have_text(moeda(total))

        qualidade = pagina.locator(
            "details.bi-quality"
        )

        expect(
            qualidade.locator("summary")
        ).to_be_visible()

        exigir(
            qualidade.get_attribute("open") is None,
            "QUALIDADE_DEVERIA_INICIAR_RECOLHIDA"
        )

        qualidade.locator("summary").click()

        expect(
            kpi(pagina, "Sem classificação")
        ).to_be_visible()

        qualidade.locator("summary").click()

        print(
            "OK INTERFACE: Navegacao e detalhes expansivos.",
            flush=True,
        )

        exigir(not erros, "ERRO_JAVASCRIPT")

        exigir(
            not externos,
            "REQUISICAO_EXTERNA_BLOQUEADA",
        )

        print(
            "OK 7/8: Agenda e isolamento de rede.",
            flush=True,
        )

        for perfil in (
            "Solicitante", "Financeiro", "Checklist"
        ):
            pagina.get_by_role(
                "button", name="Encerrar Sessão"
            ).click()

            login(pagina, perfil, site)

            expect(
                pagina.locator(".sidebar-nav")
                .get_by_role(
                    "button", name="HAIZE BI",
                    exact=True,
                )
            ).to_have_count(0)

            expect(
                pagina.locator(".haize-bi")
            ).to_have_count(0)

        exigir(not erros, "ERRO_JAVASCRIPT_PERFIL")

        exigir(
            not externos,
            "REDE_EXTERNA_PERFIL",
        )

        print(
            "OK 8/8: BI oculto dos perfis nao autorizados.",
            flush=True,
        )


def testar_mobile(browser, api, site, dados):
    contexto, externos = contexto_seguro(
        browser, api, site, mobile=True
    )

    with contexto:
        pagina = contexto.new_page()
        pagina.set_default_timeout(25000)

        erros = []

        pagina.on(
            "pageerror",
            lambda e: erros.append(str(e)),
        )

        login(pagina, "Controladoria", site)

        pagina.get_by_role(
            "button",
            name="Abrir menu de navegação",
        ).click()

        abrir_bi(pagina)

        expect(
            kpi(pagina, "Despesas classificadas")
        ).to_have_text(
            moeda(sum(
                r["valor_centavos"]
                for r in dados["despesas"]
            ))
        )

        largura = pagina.evaluate("""
            () => ({
                visivel: document.documentElement.clientWidth,
                conteudo: document.documentElement.scrollWidth
            })
        """)

        exigir(
            largura["conteudo"]
            <= largura["visivel"] + 2,
            "MOBILE_OVERFLOW:" + str(largura),
        )

        exigir(not erros, "MOBILE_JAVASCRIPT")
        exigir(not externos, "MOBILE_REDE_EXTERNA")

        print(
            "OK MOBILE: Menu, indicadores e layout 390px.",
            flush=True,
        )


def main():
    with tempfile.TemporaryDirectory(
        prefix="HAIZE_BI_NAVEGADOR_"
    ) as tmp:

        pasta = Path(tmp).resolve()

        porta_api = porta_livre()
        porta_web = porta_livre()

        while porta_web == porta_api:
            porta_web = porta_livre()

        api = f"http://127.0.0.1:{porta_api}"
        site = f"http://127.0.0.1:{porta_web}"

        configurar_ambiente(pasta, api, site)

        dados = preparar_banco()

        node = shutil.which("node")

        exigir(node is not None, "NODE_INDISPONIVEL")

        vite = (
            REPO / "frontend" / "node_modules"
            / "vite" / "bin" / "vite.js"
        )

        exigir(vite.is_file(), "VITE_INDISPONIVEL")

        backend = frontend = None

        try:
            with (
                (pasta / "backend.log").open(
                    "w", encoding="utf-8"
                ) as log_api,
                (pasta / "frontend.log").open(
                    "w", encoding="utf-8"
                ) as log_web
            ):
                backend = subprocess.Popen(
                    [
                        sys.executable,
                        "-B", "-m", "uvicorn",
                        "main:app",
                        "--host", "127.0.0.1",
                        "--port", str(porta_api),
                        "--lifespan", "off",
                    ],
                    cwd=pasta,
                    env=dict(os.environ),
                    stdout=log_api,
                    stderr=subprocess.STDOUT,
                )

                esperar(
                    api + "/status", backend
                )

                frontend = subprocess.Popen(
                    [
                        node, str(vite),
                        "--host", "127.0.0.1",
                        "--port", str(porta_web),
                        "--strictPort",
                    ],
                    cwd=REPO / "frontend",
                    env=dict(os.environ),
                    stdout=log_web,
                    stderr=subprocess.STDOUT,
                )

                esperar(site, frontend)

                with sync_playwright() as p:
                    browser = p.chromium.launch(
                        headless="--previa" not in sys.argv
                    )

                    try:
                        testar_desktop(
                            browser, api, site,
                            dados, pasta,
                        )

                        testar_mobile(
                            browser, api, site,
                            dados,
                        )

                        if "--previa" in sys.argv:
                            contexto, externos = contexto_seguro(
                                browser, api, site
                            )

                            with contexto:
                                pagina = contexto.new_page()

                                login(
                                    pagina, "Controladoria", site
                                )

                                abrir_bi(pagina)

                                print()
                                print("PREVIA VISUAL V81.4 ABERTA")
                                print("Ambiente local e isolado.")
                                print("Explore as cinco areas.")
                                print("Nenhuma alteracao na producao.")
                                print()

                                import threading

                                finalizar = threading.Event()

                                def aguardar_encerramento():
                                    try:
                                        input(
                                            "Pressione ENTER para fechar a previa: "
                                        )
                                    except EOFError:
                                        pass
                                    finally:
                                        finalizar.set()

                                threading.Thread(
                                    target=aguardar_encerramento,
                                    daemon=True,
                                ).start()

                                while not finalizar.is_set():
                                    if pagina.is_closed():
                                        break

                                    try:
                                        pagina.wait_for_timeout(100)
                                    except Exception as e:
                                        if (
                                            pagina.is_closed()
                                            or "Target page, context or browser has been closed" in str(e)
                                        ):
                                            break
                                        raise

                                exigir(
                                    not externos,
                                    "REDE_EXTERNA_PREVIA"
                                )

                    finally:
                        browser.close()

        finally:
            encerrar(frontend)
            encerrar(backend)

    print("\nHOMOLOGACAO VISUAL BI V81: 8/8 OK")
    print("MOBILE: APROVADO")
    print("SERVIDORES LOCAIS ENCERRADOS")
    print("SEM NEON - SEM ENVIO - SEM ALTERAR PLANILHAS")


if __name__ == "__main__":
    main()
