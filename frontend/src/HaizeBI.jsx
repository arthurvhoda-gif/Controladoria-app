
import { useEffect, useRef, useState } from 'react'
import {
  ResponsiveContainer, LineChart, Line,
  BarChart, Bar, XAxis, YAxis,
  CartesianGrid, Tooltip,
} from 'recharts'
import { carregarAdaptadorXlsx } from './exportarXlsxSeguro'
import HaizeBIOperacional from './HaizeBIOperacional'
import './HaizeBI.css'

const vazio = {
  inicio: '',
  fim: '',
  condominio: '',
  categoria: '',
}

const moeda = v => v == null
  ? 'Sem dados'
  : (v / 100).toLocaleString('pt-BR', {
      style: 'currency',
      currency: 'BRL',
    })

const numero = v => Number(v).toLocaleString('pt-BR')

const compacto = v => (v / 100).toLocaleString('pt-BR', {
  notation: 'compact',
  maximumFractionDigits: 1,
})

const dataBR = v => /^\d{4}-\d{2}-\d{2}$/.test(v || '')
  ? v.split('-').reverse().join('/')
  : v || 'Não informada'

const mesBR = v => v
  ? v.slice(5, 7) + '/' + v.slice(0, 4)
  : '—'

function parametros(obj) {
  const p = new URLSearchParams()

  Object.entries(obj).forEach(([k, v]) => {
    if (v !== '' && v != null) {
      p.set(k, String(v))
    }
  })

  return p.toString()
}

async function consultar(
  apiUrl, token, rota, query, signal
) {
  const res = await fetch(
    `${apiUrl}/bi/${rota}?${query}`,
    {
      headers: {
        Authorization: `Bearer ${token}`,
      },
      signal,
      cache: 'no-store',
    }
  )

  if (!res.ok) {
    if (res.status === 401) {
      throw new Error('Sessão expirada. Entre novamente.')
    }

    if (res.status === 403) {
      throw new Error('Acesso restrito à Controladoria.')
    }

    if (res.status === 404) {
      throw new Error(
        'Base financeira ainda não sincronizada ou versão indisponível.'
      )
    }

    throw new Error(
      `Não foi possível consultar o BI (HTTP ${res.status}).`
    )
  }

  return res.json()
}

function Cartao({
  titulo, valor, descricao, destaque,
}) {
  return (
    <article className={`bi-kpi ${destaque ? 'bi-destaque' : ''}`}>
      <span>{titulo}</span>
      <strong>{valor}</strong>
      <small>{descricao}</small>
    </article>
  )
}

function Ranking({
  itens, titulo, selecionar, bloqueado,
}) {
  const ordenados = [...itens].sort(
    (a, b) => (b.total_centavos ?? -Infinity)
      - (a.total_centavos ?? -Infinity)
  )

  const maximo = Math.max(
    1,
    ...ordenados.map(x =>
      Math.abs(x.total_centavos || 0)
    )
  )

  return (
    <section className="bi-panel">
      <h3>{titulo}</h3>

      <p className="bi-muted">
        Selecione um item para detalhar os gastos.
      </p>

      {!ordenados.length && (
        <p>Sem dados no período.</p>
      )}

      <div className="bi-ranking">
        {ordenados.map(item => (
          <button
            key={item.chave}
            type="button"
            disabled={bloqueado}
            onClick={() => selecionar(item.chave)}
          >
            <div className="bi-ranking-top">
              <span>{item.nome}</span>
              <strong>{moeda(item.total_centavos)}</strong>
            </div>

            <div className="bi-track">
              <div
                className={
                  item.total_centavos < 0
                    ? 'bi-negativo' : ''
                }
                style={{
                  width: `${
                    Math.abs(item.total_centavos || 0)
                      / maximo * 100
                  }%`,
                }}
              />
            </div>

            <small>
              {numero(item.lancamentos)} lançamentos
            </small>
          </button>
        ))}
      </div>
    </section>
  )
}

export default function HaizeBI({ apiUrl, token }) {
  const [rascunho, setRascunho] = useState(vazio)
  const [filtros, setFiltros] = useState(vazio)
  const [atualizacao, setAtualizacao] = useState(0)
  const [pagina, setPagina] = useState(1)

  const [consultaPainel, setConsultaPainel] = useState(null)
  const [consultaDetalhes, setConsultaDetalhes] = useState(null)
  const [consultaAgenda, setConsultaAgenda] = useState(null)

  const [exportando, setExportando] = useState(false)
  const [erroExportacao, setErroExportacao] = useState('')
  const exportacaoRef = useRef(null)

  const query = parametros(filtros)
  const chave = `${atualizacao}:${query}`

  const resultado = consultaPainel?.chave === chave
    ? consultaPainel
    : null

  const painel = resultado?.dados
  const erro = resultado?.erro
  const versao = painel?.versao_base || ''

  const opcoes = painel?.opcoes
    || consultaPainel?.dados?.opcoes
    || { condominios: [], categorias: [] }

  const queryDetalhes = parametros({
    ...(painel?.filtros || {}),
    pagina,
    limite: 50,
    versao_base: versao,
  })

  const chaveDetalhes = `${chave}:${queryDetalhes}`

  const detalhes = consultaDetalhes?.chave === chaveDetalhes
    ? consultaDetalhes
    : null

  const queryAgenda = parametros({
    condominio: painel?.filtros?.condominio,
    versao_base: versao,
  })

  const chaveAgenda = `${chave}:${queryAgenda}`

  const agenda = consultaAgenda?.chave === chaveAgenda
    ? consultaAgenda
    : null

  useEffect(() => {
    const controller = new AbortController()

    consultar(
      apiUrl, token, 'painel',
      query, controller.signal
    ).then(dados => {
      if (!controller.signal.aborted) {
        setConsultaPainel({ chave, dados })
      }
    }).catch(e => {
      if (!controller.signal.aborted) {
        setConsultaPainel({
          chave,
          erro: e.message,
        })
      }
    })

    return () => controller.abort()
  }, [apiUrl, token, query, chave])

  useEffect(() => {
    if (!versao) return

    const controller = new AbortController()

    consultar(
      apiUrl, token, 'lancamentos',
      queryDetalhes, controller.signal
    ).then(dados => {
      if (!controller.signal.aborted) {
        setConsultaDetalhes({
          chave: chaveDetalhes,
          dados,
        })
      }
    }).catch(e => {
      if (!controller.signal.aborted) {
        setConsultaDetalhes({
          chave: chaveDetalhes,
          erro: e.message,
        })
      }
    })

    return () => controller.abort()
  }, [
    apiUrl, token, versao,
    queryDetalhes, chaveDetalhes,
  ])

  useEffect(() => {
    if (!versao) return

    const controller = new AbortController()

    consultar(
      apiUrl, token, 'manutencoes',
      queryAgenda, controller.signal
    ).then(dados => {
      if (!controller.signal.aborted) {
        setConsultaAgenda({
          chave: chaveAgenda,
          dados,
        })
      }
    }).catch(e => {
      if (!controller.signal.aborted) {
        setConsultaAgenda({
          chave: chaveAgenda,
          erro: e.message,
        })
      }
    })

    return () => controller.abort()
  }, [
    apiUrl, token, versao,
    queryAgenda, chaveAgenda,
  ])

  useEffect(() => () => {
    exportacaoRef.current?.abort()
  }, [])

  function aplicar(novos) {
    if (exportando) return

    if (
      novos.inicio && novos.fim
      && novos.inicio > novos.fim
    ) {
      setErroExportacao(
        'A competência inicial deve anteceder a final.'
      )
      return
    }

    setRascunho(novos)
    setFiltros(novos)
    setPagina(1)
    setErroExportacao('')
    setAtualizacao(v => v + 1)
  }

  function selecionar(campo, valor) {
    aplicar({
      ...painel.filtros,
      [campo]: valor || '',
    })
  }

  async function exportar() {
    if (!painel || exportando) return

    const controller = new AbortController()
    exportacaoRef.current = controller

    setExportando(true)
    setErroExportacao('')

    try {
      const registros = []
      let esperado = null
      let p = 1

      do {
        const dados = await consultar(
          apiUrl,
          token,
          'lancamentos',
          parametros({
            ...painel.filtros,
            versao_base: versao,
            pagina: p,
            limite: 200,
          }),
          controller.signal
        )

        if (esperado === null) {
          esperado = dados.total
        }

        if (
          dados.total !== esperado
          || esperado > 50000
          || dados.pagina !== p
          || (
            !dados.itens.length
            && registros.length < esperado
          )
        ) {
          throw new Error(
            'Inconsistência nos dados da exportação.'
          )
        }

        registros.push(...dados.itens)
        p += 1

      } while (registros.length < esperado)

      const totalExportado = registros.reduce(
        (s, r) => s + r.valor_centavos, 0
      )

      const ids = new Set(
        registros.map(r =>
          `${r.condominio}:${r.id_origem}`
        )
      )

      if (
        registros.length !== esperado
        || ids.size !== esperado
        || esperado !== painel.indicadores.lancamentos
        || totalExportado
          !== (painel.indicadores.total_centavos ?? 0)
      ) {
        throw new Error(
          'Os lançamentos exportados divergem do painel.'
        )
      }

      const XLSX = await carregarAdaptadorXlsx()

      if (controller.signal.aborted) return

      const wb = XLSX.utils.book_new()

      const nomes = Object.fromEntries(
        painel.opcoes.condominios.map(
          c => [c.chave, c.nome]
        )
      )

      const resumo = XLSX.utils.aoa_to_sheet([
        ['HAIZE BI - Despesas classificadas'],
        ['Origem', 'Planilhas financeiras'],
        ['Referência', painel.referencia],
        ['Início', painel.filtros.inicio],
        ['Fim', painel.filtros.fim],
        [
          'Condomínio',
          nomes[painel.filtros.condominio] || 'Todos',
        ],
        [
          'Categoria',
          painel.opcoes.categorias.find(
            c => c.chave === painel.filtros.categoria
          )?.nome || 'Todas',
        ],
        ['Lançamentos', esperado],
        [
          'Valor classificado (R$)',
          painel.indicadores.total_centavos == null
            ? null
            : {
                v: painel.indicadores.total_centavos / 100,
                z: '"R$" #,##0.00',
              },
        ],
        [
          'Pendências sem classificação',
          painel.qualidade.nao_classificados,
        ],
        ['Fechamento contábil', 'Não confirmado'],
        ['Versão da base', versao],
        [
          'Observação',
          'Não somar aos pagamentos do aplicativo.',
        ],
      ])

      resumo['!cols'] = [
        { wch: 35 }, { wch: 72 },
      ]

      const extrato = XLSX.utils.aoa_to_sheet([
        [
          'Condomínio',
          'Competência',
          'Data',
          'Descrição',
          'Categoria',
          'Valor (R$)',
          'ID de origem',
        ],
        ...registros.map(r => [
          nomes[r.condominio] || r.condominio,
          r.competencia,
          r.data,
          r.descricao,
          r.categoria,
          {
            v: r.valor_centavos / 100,
            z: '"R$" #,##0.00',
          },
          r.id_origem,
        ]),
      ])

      extrato['!cols'] = [
        { wch: 32 },
        { wch: 15 },
        { wch: 15 },
        { wch: 70 },
        { wch: 30 },
        { wch: 20 },
        { wch: 30 },
      ]

      const mensal = XLSX.utils.aoa_to_sheet([
        ['Competência', 'Lançamentos', 'Valor (R$)'],
        ...painel.mensal.map(m => [
          m.competencia,
          m.lancamentos,
          m.total_centavos == null
            ? null
            : m.total_centavos / 100,
        ]),
      ])

      mensal['!cols'] = [
        { wch: 18 },
        { wch: 18 },
        { wch: 22 },
      ]

      const condominios = XLSX.utils.aoa_to_sheet([
        ['Condomínio', 'Lançamentos', 'Valor (R$)'],
        ...painel.por_condominio.map(c => [
          c.nome,
          c.lancamentos,
          c.total_centavos == null
            ? null
            : c.total_centavos / 100,
        ]),
      ])

      condominios['!cols'] = [
        { wch: 38 },
        { wch: 18 },
        { wch: 22 },
      ]

      const porCategoria = XLSX.utils.aoa_to_sheet([
        ['Categoria', 'Lançamentos', 'Valor (R$)'],
        ...painel.por_categoria.map(c => [
          c.nome,
          c.lancamentos,
          c.total_centavos == null
            ? null
            : c.total_centavos / 100,
        ]),
      ])

      porCategoria['!cols'] = [
        { wch: 38 },
        { wch: 18 },
        { wch: 22 },
      ]

      XLSX.utils.book_append_sheet(
        wb, resumo, 'Resumo'
      )

      XLSX.utils.book_append_sheet(
        wb, mensal, 'Evolução mensal'
      )

      XLSX.utils.book_append_sheet(
        wb, condominios, 'Condomínios'
      )

      XLSX.utils.book_append_sheet(
        wb, porCategoria, 'Categorias'
      )

      XLSX.utils.book_append_sheet(
        wb, extrato, 'Lançamentos'
      )

      if (!controller.signal.aborted) {
        await XLSX.writeFile(
          wb,
          `HAIZE_BI_${painel.filtros.inicio}_${painel.filtros.fim}.xlsx`
        )
      }

    } catch (e) {
      if (!controller.signal.aborted) {
        setErroExportacao(e.message)
      }

    } finally {
      if (!controller.signal.aborted) {
        setExportando(false)
      }

      if (exportacaoRef.current === controller) {
        exportacaoRef.current = null
      }
    }
  }

  const nomes = Object.fromEntries(
    opcoes.condominios.map(
      c => [c.chave, c.nome]
    )
  )

  const total = painel?.indicadores.total_centavos
  const anterior = painel?.periodo_anterior.total_centavos

  const diferenca = total != null && anterior != null
    ? total - anterior
    : null

  const variacao = diferenca != null && anterior > 0
    ? diferenca / anterior * 100
    : null

  const categorias = painel
    ? [...painel.por_categoria].sort(
        (a, b) => b.total_centavos - a.total_centavos
      )
    : []

  const quantidadePaginas = Math.max(
    1,
    Math.ceil((detalhes?.dados?.total || 0) / 50)
  )

  return (
    <div className="haize-bi">
      <header className="bi-hero">
        <span>
          CONTROLADORIA • BUSINESS INTELLIGENCE
        </span>

        <h2>HAIZE BI</h2>

        <p>
          Visão financeira e comparativa dos condomínios.
        </p>

        {painel && (
          <small>
            Base de referência: {dataBR(painel.referencia)}
            {' • '}
            Fechamento contábil não confirmado
          </small>
        )}
      </header>

      <section className="bi-panel">
        <div className="bi-section-top">
          <div>
            <h3>Filtros financeiros</h3>
            <p className="bi-muted">
              Análise por competência mensal.
            </p>
          </div>

          <div className="bi-actions">
            <button
              type="button"
              className="bi-secondary"
              disabled={exportando}
              onClick={() => aplicar(filtros)}
            >
              Atualizar dados
            </button>

            <button
              type="button"
              className="bi-primary"
              disabled={!painel || exportando}
              onClick={exportar}
            >
              {exportando
                ? 'Gerando Excel...'
                : 'Exportar Excel'}
            </button>
          </div>
        </div>

        <form
          className="bi-filters"
          onSubmit={e => {
            e.preventDefault()
            aplicar(rascunho)
          }}
        >
          <label>
            Condomínio
            <select
              aria-label="Condomínio"
              value={rascunho.condominio || ''}
              onChange={e => setRascunho({
                ...rascunho,
                condominio: e.target.value,
              })}
            >
              <option value="">
                Todos os condomínios
              </option>

              {opcoes.condominios.map(c => (
                <option key={c.chave} value={c.chave}>
                  {c.nome}
                </option>
              ))}
            </select>
          </label>

          <label>
            Categoria
            <select
              aria-label="Categoria"
              value={rascunho.categoria || ''}
              onChange={e => setRascunho({
                ...rascunho,
                categoria: e.target.value,
              })}
            >
              <option value="">
                Todas as categorias
              </option>

              {opcoes.categorias.map(c => (
                <option key={c.chave} value={c.chave}>
                  {c.nome}
                </option>
              ))}
            </select>
          </label>

          <label>
            Competência inicial
            <input
              type="month"
              min="2000-01"
              max="2100-12"
              value={rascunho.inicio || ''}
              onChange={e => setRascunho({
                ...rascunho,
                inicio: e.target.value,
              })}
            />
          </label>

          <label>
            Competência final
            <input
              type="month"
              min={rascunho.inicio || '2000-01'}
              max="2100-12"
              value={rascunho.fim || ''}
              onChange={e => setRascunho({
                ...rascunho,
                fim: e.target.value,
              })}
            />
          </label>

          <button
            type="submit"
            className="bi-primary"
            disabled={exportando}
          >
            Aplicar filtros
          </button>

          <button
            type="button"
            className="bi-secondary"
            disabled={exportando}
            onClick={() => aplicar(vazio)}
          >
            Últimos 12 meses
          </button>
        </form>

        {painel && (
          <p className="bi-muted">
            Período exibido: {mesBR(painel.filtros.inicio)}
            {' a '}
            {mesBR(painel.filtros.fim)}
          </p>
        )}

        {erroExportacao && (
          <p role="alert" className="bi-error">
            {erroExportacao}
          </p>
        )}
      </section>

      {!resultado && (
        <section className="bi-panel" role="status">
          Consultando indicadores financeiros...
        </section>
      )}

      {erro && (
        <section className="bi-panel bi-error" role="alert">
          {erro}
        </section>
      )}

      {painel && <>
        <div className="bi-kpis">
          <Cartao
            titulo="Despesas classificadas"
            valor={moeda(total)}
            descricao="Saldo das linhas classificadas"
            destaque
          />

          <Cartao
            titulo="Lançamentos"
            valor={numero(painel.indicadores.lancamentos)}
            descricao="No período selecionado"
          />

          <Cartao
            titulo="Condomínios com dados"
            valor={numero(
              painel.por_condominio.filter(
                c => c.lancamentos > 0
              ).length
            )}
            descricao="Com lançamentos no filtro"
          />

          <Cartao
            titulo="Média mensal observada"
            valor={moeda(
              painel.qualidade.meses_com_dados
                ? total / painel.qualidade.meses_com_dados
                : null
            )}
            descricao="Somente meses com registros"
          />
        </div>

        <section className="bi-panel">
          <h3>Comparativo entre períodos</h3>

          <div className="bi-kpis bi-comparacao">
            <Cartao
              titulo="Período anterior"
              valor={moeda(anterior)}
              descricao={
                `${mesBR(painel.periodo_anterior.inicio)} a ${
                  mesBR(painel.periodo_anterior.fim)
                }`
              }
            />

            <Cartao
              titulo="Período atual"
              valor={moeda(total)}
              descricao={
                `${mesBR(painel.filtros.inicio)} a ${
                  mesBR(painel.filtros.fim)
                }`
              }
            />

            <Cartao
              titulo="Variação nominal"
              valor={moeda(diferenca)}
              descricao={
                variacao == null
                  ? 'Sem referência percentual válida'
                  : `${variacao.toFixed(1)}% em relação ao período anterior`
              }
            />
          </div>

          <p className="bi-muted">
            Variações observadas não comprovam economia.
            A cobertura dos períodos pode ser diferente.
          </p>
        </section>

        <section className="bi-panel">
          <h3>Evolução mensal das despesas</h3>

          <p className="bi-muted">
            Intervalos sem lançamentos representam
            ausência de dados, não despesa zero.
          </p>

          <div className="bi-chart">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={painel.mensal}>
                <CartesianGrid
                  strokeDasharray="3 3"
                  vertical={false}
                />

                <XAxis
                  dataKey="competencia"
                  tickFormatter={mesBR}
                />

                <YAxis
                  tickFormatter={compacto}
                  width={64}
                />

                <Tooltip
                  labelFormatter={mesBR}
                  formatter={v => [
                    moeda(v), 'Classificado',
                  ]}
                />

                <Line
                  type="linear"
                  dataKey="total_centavos"
                  stroke="#2563eb"
                  strokeWidth={3}
                  dot
                  connectNulls={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>

          <div className="bi-months">
            {painel.mensal.map(m => (
              <button
                type="button"
                key={m.competencia}
                disabled={exportando}
                onClick={() => aplicar({
                  ...painel.filtros,
                  inicio: m.competencia,
                  fim: m.competencia,
                })}
              >
                <small>{mesBR(m.competencia)}</small>
                <strong>{moeda(m.total_centavos)}</strong>
              </button>
            ))}
          </div>
        </section>

        <div className="bi-columns">
          <Ranking
            itens={painel.por_condominio}
            titulo="Comparativo por condomínio"
            bloqueado={exportando}
            selecionar={v => selecionar('condominio', v)}
          />

          <Ranking
            itens={categorias}
            titulo="Despesas por categoria"
            bloqueado={exportando}
            selecionar={v => selecionar('categoria', v)}
          />
        </div>

        {categorias.length > 0 && (
          <section className="bi-panel">
            <h3>Distribuição financeira por categoria</h3>

            <div style={{
              height: Math.max(
                260, categorias.length * 34 + 40
              ),
            }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={categorias}
                  layout="vertical"
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    horizontal={false}
                  />

                  <XAxis
                    type="number"
                    tickFormatter={compacto}
                  />

                  <YAxis
                    type="category"
                    dataKey="nome"
                    width={130}
                    tick={{ fontSize: 11 }}
                  />

                  <Tooltip formatter={v => [
                    moeda(v), 'Classificado',
                  ]} />

                  <Bar
                    dataKey="total_centavos"
                    fill="#315f9b"
                    radius={[0, 4, 4, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>
        )}

        <section className="bi-panel bi-quality">
          <h3>Qualidade e cobertura dos dados</h3>

          <div className="bi-kpis">
            <Cartao
              titulo="Sem classificação"
              valor={numero(
                painel.qualidade.nao_classificados
              )}
              descricao="Linhas pendentes no recorte"
            />

            <Cartao
              titulo="Valores positivos pendentes"
              valor={moeda(
                painel.qualidade.nao_classificados_positivos_centavos
              )}
              descricao="Não somados ao total classificado"
            />

            <Cartao
              titulo="Possíveis duplicidades"
              valor={numero(
                painel.qualidade.grupos_candidatos_duplicidade
              )}
              descricao="Grupos a conferir"
            />

            <Cartao
              titulo="Cobertura observada"
              valor={
                `${painel.qualidade.meses_com_dados}/${
                  painel.qualidade.meses_consultados
                }`
              }
              descricao="Meses com registros"
            />
          </div>

          <p className="bi-muted">
            Pendências e duplicidades consideram
            condomínio e período, mas não categoria.
            A existência de registros não comprova
            fechamento mensal.
          </p>

          <p className="bi-muted">
            Base completa:
            {' '}
            {painel.qualidade.datas_invalidas_base}
            {' '}datas inválidas e
            {' '}
            {painel.qualidade.datas_futuras_base}
            {' '}datas futuras.
          </p>
        </section>

        <section className="bi-panel">
          <h3>Detalhamento dos lançamentos</h3>

          {!detalhes && (
            <p role="status">
              Consultando lançamentos...
            </p>
          )}

          {detalhes?.erro && (
            <p role="alert" className="bi-error">
              {detalhes.erro}
            </p>
          )}

          {detalhes?.dados && <>
            <p className="bi-muted">
              {numero(detalhes.dados.total)}
              {' '}lançamentos no filtro.
            </p>

            <div className="bi-table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Data</th>
                    <th>Condomínio</th>
                    <th>Descrição</th>
                    <th>Categoria</th>
                    <th>Valor</th>
                  </tr>
                </thead>

                <tbody>
                  {detalhes.dados.itens.map(r => (
                    <tr key={`${r.condominio}:${r.id_origem}`}>
                      <td>{dataBR(r.data)}</td>
                      <td>
                        {nomes[r.condominio] || r.condominio}
                      </td>
                      <td>{r.descricao}</td>
                      <td>{r.categoria}</td>
                      <td className="bi-money">
                        {moeda(r.valor_centavos)}
                      </td>
                    </tr>
                  ))}

                  {!detalhes.dados.itens.length && (
                    <tr>
                      <td colSpan={5}>
                        Nenhum lançamento encontrado.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <div className="bi-pagination">
              <button
                type="button"
                className="bi-secondary"
                disabled={pagina <= 1}
                onClick={() => setPagina(
                  v => Math.max(1, v - 1)
                )}
              >
                Anterior
              </button>

              <span>
                Página {pagina} de {quantidadePaginas}
              </span>

              <button
                type="button"
                className="bi-secondary"
                disabled={pagina >= quantidadePaginas}
                onClick={() => setPagina(v => v + 1)}
              >
                Próxima
              </button>
            </div>
          </>}
        </section>

        <section className="bi-panel">
          <h3>Agenda de manutenções</h3>

          <p className="bi-muted">
            Datas registradas nas planilhas,
            filtradas por condomínio.
            Independentes do período financeiro.
          </p>

          {!agenda && (
            <p role="status">
              Consultando agenda...
            </p>
          )}

          {agenda?.erro && (
            <p role="alert" className="bi-error">
              {agenda.erro}
            </p>
          )}

          {agenda?.dados && (
            <div className="bi-table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Condomínio</th>
                    <th>Manutenção</th>
                    <th>Periodicidade</th>
                    <th>Última</th>
                    <th>Próxima</th>
                  </tr>
                </thead>

                <tbody>
                  {agenda.dados.itens.map(a => (
                    <tr key={`${a.condominio}:${a.linha}`}>
                      <td>
                        {nomes[a.condominio] || a.condominio}
                      </td>
                      <td>{a.nome}</td>
                      <td>
                        {a.periodicidade || 'Não informada'}
                      </td>
                      <td>{dataBR(a.ultima)}</td>
                      <td>{dataBR(a.proxima)}</td>
                    </tr>
                  ))}

                  {!agenda.dados.itens.length && (
                    <tr>
                      <td colSpan={5}>
                        Nenhuma manutenção registrada.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <footer className="bi-muted">
          HAIZE BI V81 • Fonte: planilhas financeiras.
          Os valores históricos não são somados
          automaticamente aos pagamentos registrados
          no aplicativo.
        </footer>
      </>}

      <HaizeBIOperacional apiUrl={apiUrl} token={token} />
    </div>
  )
}
