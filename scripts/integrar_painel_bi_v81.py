
# -*- coding: utf-8 -*-
"""Integra o painel BI sem substituir os modulos existentes."""

from pathlib import Path

repo = Path(__file__).resolve().parents[1]


def trocar(texto, antes, depois):
    if texto.count(antes) != 1:
        raise RuntimeError(
            "Ponto de integracao divergente: " + antes[:80]
        )
    return texto.replace(antes, depois, 1)


api = repo / "backend" / "bi_v81.py"
main = repo / "backend" / "main.py"
app = repo / "frontend" / "src" / "App.jsx"
vite = repo / "frontend" / "vite.config.js"

a = api.read_text(encoding="utf-8")
m = main.read_text(encoding="utf-8")
f = app.read_text(encoding="utf-8")
v = vite.read_text(encoding="utf-8")

if "const HaizeBI = lazy(" in f:
    raise SystemExit("Painel ja integrado.")

a = trocar(
    a,
    """def carregar_ultima(db):
    registro = (
        db.query(BIVersao)
        .order_by(BIVersao.id.desc())
        .first()
    )""",
    """def carregar_ultima(db, versao_base=None):
    consulta = db.query(BIVersao)

    if versao_base:
        consulta = consulta.filter_by(sha256=versao_base)

    registro = consulta.order_by(BIVersao.id.desc()).first()"""
)

a = trocar(
    a,
    '        "versao": dados["versao"],\n'
    '        "referencia": dados["referencia"],',
    '        "versao": dados["versao"],\n'
    '        "versao_base": assinatura(dados),\n'
    '        "referencia": dados["referencia"],'
)

a = trocar(
    a,
    '    limite: int = Query(50, ge=1, le=200),\n'
    '    db=Depends(sessao),',
    '    limite: int = Query(50, ge=1, le=200),\n'
    '    versao_base: str | None = Query(None, pattern=r"^[a-f0-9]{64}$"),\n'
    '    db=Depends(sessao),'
)

a = trocar(
    a,
    '        linhas, _, _ = filtrar(\n'
    '            carregar_ultima(db),',
    '        linhas, _, _ = filtrar(\n'
    '            carregar_ultima(db, versao_base),'
)

a = trocar(
    a,
    '''def consultar_manutencoes(
    request: Request,
    condominio: str | None = None,
    db=Depends(sessao),
):
    autorizar(request, db)
    dados = carregar_ultima(db)''',
    '''def consultar_manutencoes(
    request: Request,
    condominio: str | None = None,
    versao_base: str | None = Query(None, pattern=r"^[a-f0-9]{64}$"),
    db=Depends(sessao),
):
    autorizar(request, db)
    dados = carregar_ultima(db, versao_base)'''
)

m = trocar(
    m,
    "        resposta = await call_next(request)\n\n"
    "        tempo_ms = (",
    "        resposta = await call_next(request)\n\n"
    "        if path.startswith('/bi/'):\n"
    "            resposta.headers['Cache-Control'] = 'no-store'\n\n"
    "        tempo_ms = ("
)

f = trocar(
    f,
    "const CentralFinanceira = lazy(() => import('./CentralFinanceira'))",
    "const CentralFinanceira = lazy(() => import('./CentralFinanceira'))\n"
    "const HaizeBI = lazy(() => import('./HaizeBI'))"
)

f = trocar(
    f,
    "      : paginaSolicitada\n",
    "      : paginaSolicitada === 'bi' && usuarioLogado?.perfil !== 'Controladoria'\n"
    "        ? paginaInicialPorPerfil(usuarioLogado?.perfil)\n"
    "        : paginaSolicitada\n"
)

f = trocar(
    f,
    '                  <span className="nav-icon"><IconeHaize nome="analyses" /></span><span>Análises & Rateio</span>\n'
    '                </button>',
    '                  <span className="nav-icon"><IconeHaize nome="analyses" /></span><span>Análises & Rateio</span>\n'
    '                </button>\n'
    '''                <button className={pagina === 'bi' ? 'nav-item active' : 'nav-item'}
                  onClick={() => { setPagina('bi'); setSidebarAberta(false) }}>
                  <span className="nav-icon"><IconeHaize nome="analyses" /></span><span>HAIZE BI</span>
                </button>'''
)

f = trocar(
    f,
    "        {pagina === 'analises' && !ehChecklist && (",
    """        {ehControladoria && pagina === 'bi' && (
          <div className="page">
            <Suspense fallback={<CarregandoModulo />}>
              <HaizeBI key={usuarioLogado.token} apiUrl={API_URL} token={usuarioLogado.token} />
            </Suspense>
          </div>
        )}

        {pagina === 'analises' && !ehChecklist && ("""
)

f = trocar(
    f,
    "'Gestão de Contatos WhatsApp' : pagina.charAt(0)",
    "'Gestão de Contatos WhatsApp' : pagina === 'bi' ? 'HAIZE BI' : pagina.charAt(0)"
)

v = trocar(
    v,
    "          '**/assets/CentralFinanceira-*.css',",
    "          '**/assets/CentralFinanceira-*.css',\n"
    "          '**/assets/HaizeBI-*.js',\n"
    "          '**/assets/HaizeBI-*.css',"
)

compile(a, str(api), "exec")
compile(m, str(main), "exec")

for arquivo, conteudo in [
    (api, a),
    (main, m),
    (app, f),
    (vite, v),
]:
    arquivo.write_text(conteudo, encoding="utf-8")

print("HAIZE BI V81 - INTEGRACAO VISUAL PREPARADA")
print("Consultas vinculadas a mesma versao financeira.")
print("Sem alteracoes no banco de producao.")
