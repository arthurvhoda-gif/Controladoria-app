import HaizeBIOrcamentos from './HaizeBIOrcamentos'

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


function diaManutencao(valor) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(valor || '')) {
    return null
  }

  const data = new Date(`${valor}T00:00:00Z`)

  if (
    Number.isNaN(data.getTime())
    || data.toISOString().slice(0, 10) !== valor
  ) {
    return null
  }

  return data.getTime() / 86400000
}

function hojeManutencao() {
  const partes = new Intl.DateTimeFormat(
    'pt-BR',
    {
      timeZone: 'America/Sao_Paulo',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }
  ).formatToParts(new Date())

  const valores = Object.fromEntries(
    partes.map(p => [p.type, p.value])
  )

  return diaManutencao(
    `${valores.year}-${valores.month}-${valores.day}`
  )
}

function statusManutencao(proxima, hoje) {
  const dia = diaManutencao(proxima)

  if (dia == null || hoje == null) {
    return {
      tipo: 'sem-data',
      rotulo: 'Sem data válida',
      prioridade: 3,
      dias: null,
      detalhe: 'Prazo não informado',
    }
  }

  const dias = dia - hoje

  if (dias < 0) {
    return {
      tipo: 'vencido',
      rotulo: 'Vencido',
      prioridade: 0,
      dias,
      detalhe: Math.abs(dias) === 1
        ? '1 dia de atraso'
        : `${Math.abs(dias)} dias de atraso`,
    }
  }

  if (dias <= 30) {
    return {
      tipo: 'atencao',
      rotulo: 'A vencer',
      prioridade: 1,
      dias,
      detalhe: dias === 0
        ? 'Vence hoje'
        : dias === 1
          ? 'Vence amanhã'
          : `Faltam ${dias} dias`,
    }
  }

  return {
    tipo: 'em-dia',
    rotulo: 'Em dia',
    prioridade: 2,
    dias,
    detalhe: `Faltam ${dias} dias`,
  }
}



function normalizarBusca(valor) {
  return String(valor ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLocaleLowerCase('pt-BR')
    .trim()
}

function correspondeBusca(busca, ...campos) {
  const texto = normalizarBusca(campos.join(' '))

  return normalizarBusca(busca)
    .split(/\s+/)
    .every(termo => texto.includes(termo))
}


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

async function consultarExtratoCompleto(
  apiUrl, token, query, signal
) {
  const itens = []
  const chaves = new Set()
  let total = null
  let pagina = 1

  do {
    const parametros = new URLSearchParams(query)

    parametros.set('pagina', String(pagina))
    parametros.set('limite', '200')

    const lote = await consultar(
      apiUrl, token, 'lancamentos',
      parametros.toString(), signal
    )

    if (
      !Number.isSafeInteger(lote.total)
      || lote.total < 0
      || lote.total > 50000
      || !Array.isArray(lote.itens)
    ) {
      throw new Error('Extrato financeiro inválido.')
    }

    if (total === null) total = lote.total

    if (
      total !== lote.total
      || lote.pagina !== pagina
    ) {
      throw new Error('A base mudou durante a consulta.')
    }

    const esperado = Math.min(
      200, total - itens.length
    )

    if (lote.itens.length !== esperado) {
      throw new Error('Extrato financeiro incompleto.')
    }

    for (const item of lote.itens) {
      const chave = `${item.condominio}:${item.id_origem}`

      if (chaves.has(chave)) {
        throw new Error('Duplicidade na consulta do extrato.')
      }

      chaves.add(chave)
      itens.push(item)
    }

    pagina += 1

  } while (itens.length < total)

  return { total, itens }
}

function tomSinal(valor) {
  if (valor == null || !Number.isFinite(valor)) {
    return 'neutro'
  }

  if (valor < 0) return 'negativo'
  if (valor > 0) return 'azul'
  return 'neutro'
}

function Cartao({
  titulo, valor, descricao, destaque, tom = 'azul',
}) {
  return (
    <article className={`bi-kpi bi-tom-${tom} ${destaque ? 'bi-destaque' : ''}`}>
      <span>{titulo}</span>
      <strong>{valor}</strong>
      <small>{descricao}</small>
    </article>
  )
}

function Ranking({
  itens, titulo, selecionar, bloqueado,
}) {
  const [expandido, setExpandido] = useState(false)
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
        {(expandido ? ordenados : ordenados.slice(0, 5)).map(item => (
          <button
            key={item.chave}
            type="button"
            disabled={bloqueado}
            onClick={() => selecionar(item.chave)}
          >
            <div className="bi-ranking-top">
              <span>{item.nome}</span>
              <strong className={`bi-valor bi-tom-${tomSinal(item.total_centavos)}`}>
                {moeda(item.total_centavos)}
              </strong>
            </div>

            <div className="bi-track" aria-hidden="true">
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

      {ordenados.length > 5 && (
        <button
          type="button"
          className="bi-expandir"
          onClick={() => setExpandido(v => !v)}
        >
          {expandido ? 'Mostrar menos' : 'Ver todos'}
        </button>
      )}
    </section>
  )
}

export default function HaizeBI({ apiUrl, token }) {
  const [aba, setAba] = useState('geral')
  const [filtroPrazo, setFiltroPrazo] = useState('todos')
  const [rascunho, setRascunho] = useState(vazio)
  const [filtros, setFiltros] = useState(vazio)
  const [atualizacao, setAtualizacao] = useState(0)
  const [pagina, setPagina] = useState(1)

  const [buscaLancamentos, setBuscaLancamentos] = useState('')
  const [ordemLancamentos, setOrdemLancamentos] = useState('data-desc')
  const [buscaAgenda, setBuscaAgenda] = useState('')
  const [ordemAgenda, setOrdemAgenda] = useState('urgencia')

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
    if (!versao || aba !== 'despesas') return

    const controller = new AbortController()

    consultarExtratoCompleto(
      apiUrl, token,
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
    queryDetalhes, chaveDetalhes, aba,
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

  const linhasLancamentos = (
    detalhes?.dados?.itens || []
  ).filter(r =>
    correspondeBusca(
      buscaLancamentos,
      r.descricao,
      r.categoria,
      nomes[r.condominio] || r.condominio,
      dataBR(r.data)
    )
  )

  const compararTexto = (a, b) =>
    String(a ?? '').localeCompare(
      String(b ?? ''),
      'pt-BR',
      { sensitivity: 'base', numeric: true }
    )

  if (ordemLancamentos !== 'data-desc') {
    linhasLancamentos.sort((a, b) => {
      switch (ordemLancamentos) {
        case 'data-asc':
          return compararTexto(a.data, b.data)

        case 'valor-desc':
          return b.valor_centavos - a.valor_centavos

        case 'valor-asc':
          return a.valor_centavos - b.valor_centavos

        case 'descricao':
          return compararTexto(a.descricao, b.descricao)

        case 'categoria':
          return compararTexto(a.categoria, b.categoria)

        case 'condominio':
          return compararTexto(
            nomes[a.condominio] || a.condominio,
            nomes[b.condominio] || b.condominio
          )

        default:
          return 0
      }
    })
  }

  const quantidadePaginas = Math.max(
    1,
    Math.ceil(linhasLancamentos.length / 50)
  )

  const lancamentosVisiveis = linhasLancamentos.slice(
    (pagina - 1) * 50,
    pagina * 50
  )

  const hojeAgenda = hojeManutencao()

  const manutencoes = (agenda?.dados?.itens || [])
    .map(a => ({
      ...a,
      status: statusManutencao(a.proxima, hojeAgenda),
    }))
    .sort((a, b) =>
      a.status.prioridade - b.status.prioridade
      || (a.status.dias ?? Infinity)
        - (b.status.dias ?? Infinity)
    )

  const resumoManutencoes = {
    'em-dia': 0,
    'atencao': 0,
    'vencido': 0,
    'sem-data': 0,
  }

  manutencoes.forEach(a => {
    resumoManutencoes[a.status.tipo] += 1
  })

  const manutencoesVisiveis = manutencoes.filter(a =>
    (
      filtroPrazo === 'todos'
      || a.status.tipo === filtroPrazo
    )
    && correspondeBusca(
      buscaAgenda,
      a.nome,
      nomes[a.condominio] || a.condominio,
      a.status.rotulo,
      dataBR(a.proxima)
    )
  )

  if (ordemAgenda !== 'urgencia') {
    manutencoesVisiveis.sort((a, b) => {
      if (ordemAgenda === 'nome') {
        return String(a.nome).localeCompare(
          String(b.nome), 'pt-BR'
        )
      }

      if (ordemAgenda === 'condominio') {
        return String(
          nomes[a.condominio] || a.condominio
        ).localeCompare(
          String(nomes[b.condominio] || b.condominio),
          'pt-BR'
        )
      }

      if (a.status.dias == null) {
        return b.status.dias == null ? 0 : 1
      }

      if (b.status.dias == null) return -1

      return ordemAgenda === 'distante'
        ? b.status.dias - a.status.dias
        : a.status.dias - b.status.dias
    })
  }


  return (
    <div className="haize-bi bi-v811">
      <header className="bi-hero">
        <span>
          CONTROLADORIA
        </span>

        <h2>HAIZE BI</h2>

        <p>
          Inteligência financeira condominial
        </p>

        {painel && (
          <small>
            Base de referência: {dataBR(painel.referencia)}
            {' • '}
            Fechamento contábil não confirmado
          </small>
        )}
      </header>


      <nav
        className="bi-navegacao"
        aria-label="Áreas do HAIZE BI"
      >
        {[
          ['geral', 'Visão geral'],
          ['despesas', 'Despesas'],
          ['operacional', 'Compras e pagamentos'],
          ['manutencoes', 'Manutenções'],
        ].map(([id, nome]) => (
          <button
            key={id}
            type="button"
            className={
              aba === id ? 'bi-nav-ativa' : ''
            }
            aria-pressed={aba === id}
            disabled={exportando}
            onClick={() => setAba(id)}
          >
            {nome}
          </button>
        ))}

        <button
          type="button"
          aria-pressed={aba === 'orcamentos'}
          className="bi-nav-orcamento"
          onClick={() => setAba('orcamentos')}
        >
          Controle orçamentário
        </button>
      </nav>

      {aba === 'orcamentos' ? (
        <HaizeBIOrcamentos
          apiUrl={apiUrl}
          token={token}
        />
      ) : <>


      {aba !== 'operacional' && <>

        {aba !== 'manutencoes' && <>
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
            onClick={() => {
              setBuscaLancamentos('')
              setOrdemLancamentos('data-desc')
              aplicar(vazio)
            }}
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

        </>}

        {aba === 'manutencoes' && <section className="bi-panel">
          <div className="bi-filters">
            <label>
              Condomínio
              <select
                aria-label="Condomínio da agenda"
                value={filtros.condominio || ''}
                disabled={exportando}
                onChange={e => aplicar({
                  ...filtros,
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
          </div>
        </section>}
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

          {aba === 'geral' && <>

        <div className="bi-kpis">
          <Cartao
            titulo="Despesas classificadas"
            tom={tomSinal(total)}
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


        <div className="bi-aviso">
          <strong>Base histórica parcial</strong>
          <span>
            Despesas sem classificação não integram o total.
            A existência de registros não comprova fechamento
            contábil.
          </span>
        </div>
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
                  dot={{ r: 3, fill: '#2563eb' }}
                  activeDot={{ r: 6 }}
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
                <strong className={`bi-valor bi-tom-${tomSinal(m.total_centavos)}`}>
                  {moeda(m.total_centavos)}
                </strong>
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

        <details className="bi-panel bi-quality">
          <summary>Qualidade e cobertura dos dados</summary>

          <div className="bi-kpis">
            <Cartao
              titulo="Sem classificação"
              tom={painel.qualidade.nao_classificados > 0
                ? 'aviso' : 'neutro'}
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
              tom={painel.qualidade.grupos_candidatos_duplicidade > 0
                ? 'aviso' : 'neutro'}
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
        </details>

          </>}

          {aba === 'despesas' && <>

        <div className="bi-aviso">
          <strong>Base histórica parcial</strong>
          <span>
            Despesas sem classificação não integram o total.
            A existência de registros não comprova fechamento
            contábil.
          </span>
        </div>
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
            <div className="bi-lista-toolbar">
              <label className="bi-busca">
                Pesquisar lançamentos
                <input
                  type="search"
                  aria-label="Pesquisar lançamentos"
                  placeholder="Descrição, categoria ou condomínio..."
                  value={buscaLancamentos}
                  onChange={e => {
                    setBuscaLancamentos(e.target.value)
                    setPagina(1)
                  }}
                />
              </label>

              <label>
                Ordenar por
                <select
                  aria-label="Ordenar lançamentos"
                  value={ordemLancamentos}
                  onChange={e => {
                    setOrdemLancamentos(e.target.value)
                    setPagina(1)
                  }}
                >
                  <option value="data-desc">Mais recentes</option>
                  <option value="data-asc">Mais antigos</option>
                  <option value="valor-desc">Maior valor</option>
                  <option value="valor-asc">Menor valor</option>
                  <option value="descricao">Descrição A–Z</option>
                  <option value="condominio">Condomínio A–Z</option>
                  <option value="categoria">Categoria A–Z</option>
                </select>
              </label>

              <button
                type="button"
                className="bi-secondary"
                onClick={() => {
                  setBuscaLancamentos('')
                  setOrdemLancamentos('data-desc')
                  setPagina(1)
                }}
              >
                Limpar pesquisa
              </button>
            </div>

            <p className="bi-lista-contagem" aria-live="polite">
              {numero(linhasLancamentos.length)}
              {' de '}
              {numero(detalhes.dados.total)}
              {' lançamentos encontrados'}
            </p>

            <p className="bi-muted">
              A pesquisa afeta somente esta lista.
              Indicadores e Excel consideram o recorte financeiro completo.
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
                  {lancamentosVisiveis.map(r => (
                    <tr key={`${r.condominio}:${r.id_origem}`}>
                      <td>{dataBR(r.data)}</td>
                      <td>
                        {nomes[r.condominio] || r.condominio}
                      </td>
                      <td>{r.descricao}</td>
                      <td>
                        <span className="bi-categoria">
                          {r.categoria}
                        </span>
                      </td>
                      <td className={`bi-money bi-valor bi-tom-${tomSinal(r.valor_centavos)}`}>
                        {moeda(r.valor_centavos)}
                      </td>
                    </tr>
                  ))}

                  {!lancamentosVisiveis.length && (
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
              tom={
                diferenca == null || diferenca === 0
                  ? 'neutro'
                  : diferenca > 0
                    ? 'negativo'
                    : 'positivo'
              }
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
                    fill="#3978c5"
                    radius={[0, 4, 4, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>
        )}

        <details className="bi-panel bi-quality">
          <summary>Qualidade e cobertura dos dados</summary>

          <div className="bi-kpis">
            <Cartao
              titulo="Sem classificação"
              tom={painel.qualidade.nao_classificados > 0
                ? 'aviso' : 'neutro'}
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
              tom={painel.qualidade.grupos_candidatos_duplicidade > 0
                ? 'aviso' : 'neutro'}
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
        </details>

          </>}

          {aba === 'manutencoes' && <>
        <section className="bi-panel bi-agenda">
          <h3>Agenda de manutenções</h3>

          <p className="bi-muted">
            Datas registradas nas planilhas,
            filtradas por condomínio.
            Independentes do período financeiro.
          </p>

          {agenda?.dados && (
            <div className="bi-agenda-resumo">
              {[
                ['em-dia', 'Em dia'],
                ['atencao', 'A vencer em até 30 dias'],
                ['vencido', 'Vencidas'],
                ['sem-data', 'Sem data válida'],
              ].map(([tipo, titulo]) => (
                <button
                  key={tipo}
                  type="button"
                  aria-pressed={filtroPrazo === tipo}
                  className={
                    `bi-agenda-card bi-prazo-${tipo} ${
                      filtroPrazo === tipo
                        ? 'bi-agenda-selecionado'
                        : ''
                    }`
                  }
                  onClick={() => setFiltroPrazo(
                    atual => atual === tipo
                      ? 'todos' : tipo
                  )}
                >
                  <span>{titulo}</span>
                  <strong>
                    {resumoManutencoes[tipo]}
                  </strong>
                  <small>
                    {filtroPrazo === tipo
                      ? 'Filtro ativo'
                      : 'Clique para filtrar'}
                  </small>
                </button>
              ))}
            </div>
          )}

          {agenda?.dados && (
            <>
            <div className="bi-lista-toolbar">
              <label className="bi-busca">
                Pesquisar manutenções
                <input
                  type="search"
                  aria-label="Pesquisar manutenções"
                  placeholder="Manutenção ou condomínio..."
                  value={buscaAgenda}
                  onChange={e => setBuscaAgenda(e.target.value)}
                />
              </label>

              <label>
                Ordenar por
                <select
                  aria-label="Ordenar manutenções"
                  value={ordemAgenda}
                  onChange={e => setOrdemAgenda(e.target.value)}
                >
                  <option value="urgencia">Urgência</option>
                  <option value="proximo">Vencimento mais próximo</option>
                  <option value="distante">Vencimento mais distante</option>
                  <option value="nome">Manutenção A–Z</option>
                  <option value="condominio">Condomínio A–Z</option>
                </select>
              </label>
            </div>

            <div className="bi-agenda-barra">
              <span aria-live="polite">
                Exibindo {manutencoesVisiveis.length}
                {' de '}{manutencoes.length}
                {' manutenções'}
              </span>

              <button
                type="button"
                className="bi-secondary"
                disabled={
                  filtroPrazo === 'todos'
                  && !buscaAgenda
                  && ordemAgenda === 'urgencia'
                }
                onClick={() => {
                  setFiltroPrazo('todos')
                  setBuscaAgenda('')
                  setOrdemAgenda('urgencia')
                }}
              >
                Mostrar todas
              </button>
            </div>
            </>
          )}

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
                    <th>Vencimento</th>
                    <th>Situação</th>
                  </tr>
                </thead>

                <tbody>
                  {manutencoesVisiveis.map(a => (
                    <tr
                      key={`${a.condominio}:${a.linha}`}
                      className={
                        `bi-agenda-linha bi-prazo-${a.status.tipo}`
                      }
                    >
                      <td>
                        {nomes[a.condominio] || a.condominio}
                      </td>
                      <td>{a.nome}</td>
                      <td>
                        {a.periodicidade || 'Não informada'}
                      </td>
                      <td>{dataBR(a.ultima)}</td>
                      <td className="bi-agenda-data">
                        {dataBR(a.proxima)}
                      </td>

                      <td>
                        <div className="bi-agenda-situacao">
                          <span
                            className={
                              `bi-status-prazo bi-prazo-${a.status.tipo}`
                            }
                          >
                            {a.status.rotulo}
                          </span>

                          <small>
                            {a.status.detalhe}
                          </small>
                        </div>
                      </td>
                    </tr>
                  ))}

                  {!manutencoesVisiveis.length && (
                    <tr>
                      <td
                        colSpan={6}
                        className="bi-agenda-vazia"
                      >
                        {manutencoes.length
                          ? 'Nenhuma manutenção corresponde aos filtros.'
                          : 'Nenhuma manutenção registrada.'}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </section>

          </>}
        <footer className="bi-muted">
          HAIZE BI V81 • Fonte: planilhas financeiras.
          Os valores históricos não são somados
          automaticamente aos pagamentos registrados
          no aplicativo.
        </footer>

        </>}
      </>}

      {aba === 'operacional' && (
        <HaizeBIOperacional
          apiUrl={apiUrl}
          token={token}
        />
      )}
      </>}

    </div>
  )
}
