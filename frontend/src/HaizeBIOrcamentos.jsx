
import { useEffect, useState } from 'react'

import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts'

const MESES = [
  'Janeiro', 'Fevereiro', 'Março',
  'Abril', 'Maio', 'Junho',
  'Julho', 'Agosto', 'Setembro',
  'Outubro', 'Novembro', 'Dezembro',
]

const ANOS = Array.from(
  { length: 101 },
  (_, i) => 2000 + i
)

const moeda = v => v == null
  ? 'Sem dados'
  : (v / 100).toLocaleString('pt-BR', {
      style: 'currency',
      currency: 'BRL',
    })

const percentual = v => v == null
  ? '—'
  : v.toLocaleString('pt-BR', {
      minimumFractionDigits: 1,
      maximumFractionDigits: 2,
    }) + '%'

const campoMoeda = v => v == null
  ? ''
  : (v / 100).toFixed(2).replace('.', ',')

function converterCentavos(valor) {
  const texto = String(valor).trim()

  if (!texto) return null

  if (!/^\d{1,10}([,.]\d{1,2})?$/.test(texto)) {
    throw new Error(
      'Informe valores positivos ou zero, com até duas casas decimais e sem separador de milhares.'
    )
  }

  const [inteiro, decimal = ''] = texto
    .replace(',', '.')
    .split('.')

  const centavos =
    Number(inteiro) * 100
    + Number(decimal.padEnd(2, '0'))

  if (
    !Number.isSafeInteger(centavos)
    || centavos > 100000000000
  ) {
    throw new Error('Valor orçamentário acima do limite.')
  }

  return centavos
}

function dataHora(valor) {
  if (!valor) return '—'

  const texto = /(?:Z|[+-]\d{2}:\d{2})$/.test(valor)
    ? valor
    : valor + 'Z'

  const data = new Date(texto)

  if (Number.isNaN(data.getTime())) return '—'

  return data.toLocaleString('pt-BR', {
    timeZone: 'America/Sao_Paulo',
  })
}

async function consultar(
  apiUrl, token, rota, opcoes = {}
) {
  const resposta = await fetch(
    `${apiUrl.replace(/\/$/, '')}/bi/${rota}`,
    {
      ...opcoes,
      cache: 'no-store',
      headers: {
        Authorization: `Bearer ${token}`,
        ...(opcoes.headers || {}),
      },
    }
  )

  const dados = await resposta.json().catch(() => null)

  if (!resposta.ok) {
    throw new Error(
      typeof dados?.detail === 'string'
        ? dados.detail
        : `Consulta indisponível (HTTP ${resposta.status}).`
    )
  }

  if (!dados) {
    throw new Error('Resposta inválida do servidor.')
  }

  return dados
}

function Indicador({
  titulo, valor, legenda, tom = 'azul',
}) {
  return (
    <article className={`bi-kpi bi-tom-${tom}`}>
      <span>{titulo}</span>
      <strong>{valor}</strong>
      <small>{legenda}</small>
    </article>
  )
}

function Situacao({ linha }) {
  const situacoes = {
    sem_orcamento: [
      'neutro', 'Sem orçamento',
    ],
    sem_lancamentos: [
      'neutro', 'Sem lançamentos',
    ],
    acima: [
      'negativo', 'Acima do previsto',
    ],
    atencao: [
      'aviso', 'Atenção',
    ],
    abaixo_observado: [
      'azul', 'Abaixo do previsto*',
    ],
  }

  const [tom, rotulo] = situacoes[linha.situacao]
    || ['neutro', 'Sem informação']

  return (
    <span
      className="bi-orcamento-status"
      data-tom={tom}
    >
      {rotulo}
    </span>
  )
}

function Resumo({ indicadores: i, anual = false }) {
  const saldo = i.saldo_observado_centavos

  return (
    <div className="bi-kpis bi-orcamento-kpis">
      <Indicador
        titulo={anual ? 'Orçamento anual' : 'Orçamento mensal'}
        valor={
          i.orcado_centavos == null
            ? 'Não cadastrado'
            : moeda(i.orcado_centavos)
        }
        legenda="Total dos valores cadastrados"
        tom={i.orcado_centavos == null ? 'neutro' : 'azul'}
      />

      <Indicador
        titulo="Despesas classificadas"
        valor={moeda(i.realizado_centavos)}
        legenda="Total observado nas planilhas"
      />

      <Indicador
        titulo="Orçado comparável"
        valor={moeda(i.orcado_comparavel_centavos)}
        legenda="Categorias e meses com dados de ambos os lados"
      />

      <Indicador
        titulo="Realizado comparável"
        valor={moeda(i.realizado_comparavel_centavos)}
        legenda="Mesmo conjunto do orçado comparável"
      />

      <Indicador
        titulo="Saldo observado"
        valor={moeda(saldo)}
        legenda="Não representa economia confirmada"
        tom={
          saldo == null ? 'neutro'
            : saldo < 0 ? 'negativo' : 'azul'
        }
      />

      <Indicador
        titulo="Consumo observado"
        valor={percentual(i.consumo_percentual)}
        legenda="Sobre o orçamento comparável"
        tom={
          i.consumo_percentual == null
            ? 'neutro'
            : i.consumo_percentual > 100
              ? 'negativo'
              : i.consumo_percentual >= 90
                ? 'aviso' : 'azul'
        }
      />
    </div>
  )
}

function Historico({
  apiUrl, token, condominio, ano, mes,
}) {
  const [pagina, setPagina] = useState(1)
  const [resposta, setResposta] = useState(null)

  useEffect(() => {
    const controller = new AbortController()

    const params = new URLSearchParams({
      condominio,
      ano: String(ano),
      mes: String(mes),
      pagina: String(pagina),
    })

    consultar(
      apiUrl,
      token,
      `orcamentos/historico?${params}`,
      { signal: controller.signal }
    ).then(dados => {
      if (!controller.signal.aborted) {
        setResposta({ pagina, dados })
      }
    }).catch(e => {
      if (!controller.signal.aborted) {
        setResposta({ pagina, erro: e.message })
      }
    })

    return () => controller.abort()
  }, [apiUrl, token, condominio, ano, mes, pagina])

  const atual = resposta?.pagina === pagina
    ? resposta : null

  if (!atual) {
    return <p role="status">Consultando histórico...</p>
  }

  if (atual.erro) {
    return <p className="bi-error">{atual.erro}</p>
  }

  const dados = atual.dados
  const paginas = Math.max(1, Math.ceil(dados.total / 50))

  return (
    <div className="bi-orcamento-historico">
      <p className="bi-muted">
        {dados.total} revisões registradas.
      </p>

      {!dados.itens.length && (
        <p>Nenhuma revisão registrada neste mês.</p>
      )}

      {dados.itens.map(r => (
        <details key={r.revisao}>
          <summary>
            <strong>Revisão {r.revisao}</strong>
            {' — '}{dataHora(r.criado_em)}
            {' — '}{r.autor}
          </summary>

          <div className="bi-orcamento-historico-valores">
            {Object.entries(r.valores).map(([chave, valor]) => (
              <div key={chave}>
                <span>{r.nomes[chave] || chave}</span>
                <strong>{moeda(valor)}</strong>
              </div>
            ))}

            {!Object.keys(r.valores).length && (
              <p>Revisão sem valores cadastrados.</p>
            )}
          </div>
        </details>
      ))}

      {paginas > 1 && (
        <div className="bi-actions">
          <button
            type="button"
            className="bi-secondary"
            disabled={pagina <= 1}
            onClick={() => setPagina(v => v - 1)}
          >
            Anterior
          </button>

          <span>Página {pagina} de {paginas}</span>

          <button
            type="button"
            className="bi-secondary"
            disabled={pagina >= paginas}
            onClick={() => setPagina(v => v + 1)}
          >
            Próxima
          </button>
        </div>
      )}
    </div>
  )
}

function Editor({
  apiUrl,
  token,
  dados,
  orcamento,
  mesAtual,
  salvando,
  gravar,
}) {
  const [valores, setValores] = useState(() =>
    Object.fromEntries(
      mesAtual.categorias.map(c => [
        c.chave, campoMoeda(c.orcado_centavos),
      ])
    )
  )

  const [replicacao, setReplicacao] = useState('mes')
  const [erro, setErro] = useState('')
  const [historico, setHistorico] = useState(false)

  let total = 0
  let campos = 0
  let invalido = false

  for (const valor of Object.values(valores)) {
    try {
      const centavos = converterCentavos(valor)

      if (centavos != null) {
        total += centavos
        campos += 1
      }
    } catch {
      invalido = true
    }
  }

  async function salvar(e) {
    e.preventDefault()
    setErro('')

    try {
      const preenchidos = {}

      for (const [chave, valor] of Object.entries(valores)) {
        const centavos = converterCentavos(valor)

        if (centavos != null) {
          preenchidos[chave] = centavos
        }
      }

      const destinos = orcamento.meses.filter(m => {
        if (replicacao === 'ano') return true

        if (replicacao === 'restantes') {
          return m.mes >= mesAtual.mes
        }

        return m.mes === mesAtual.mes
      })

      const removendo = destinos.some(m =>
        m.categorias.some(c =>
          c.orcado_centavos != null
          && !Object.hasOwn(preenchidos, c.chave)
        )
      )

      if (destinos.length > 1 || removendo) {
        const confirmado = window.confirm(
          `Salvar os valores em ${destinos.length} mês(es)? `
          + 'Os orçamentos existentes dos meses selecionados '
          + 'serão substituídos pelos valores preenchidos. '
          + 'Campos vazios removerão a previsão da categoria. '
          + 'As revisões anteriores serão preservadas.'
        )

        if (!confirmado) return
      }

      await gravar({
        condominio: orcamento.condominio,
        ano: orcamento.ano,
        versao_base: dados.versao_base,

        meses: destinos.map(m => ({
          mes: m.mes,
          revisao_esperada: m.revisao,
          valores: preenchidos,
        })),
      })

    } catch (e) {
      setErro(e.message)
    }
  }

  return (
    <section className="bi-panel">
      <div className="bi-section-top">
        <div>
          <h3>
            Planejamento de {MESES[mesAtual.mes - 1]}
          </h3>

          <p className="bi-muted">
            {orcamento.nome_condominio}
            {' • '}{orcamento.ano}
          </p>

          <p data-orcamento-revisao>
            {mesAtual.revisao
              ? `Revisão ${mesAtual.revisao}`
              : 'Orçamento ainda não cadastrado'}
          </p>

          {mesAtual.atualizado_em && (
            <p className="bi-muted">
              Última revisão:
              {' '}{dataHora(mesAtual.atualizado_em)}
              {' • '}{mesAtual.atualizado_por}
            </p>
          )}
        </div>
      </div>

      <p className="bi-muted">
        Campo vazio significa ausência de orçamento.
        Informe zero quando a previsão aprovada for
        realmente de R$ 0,00.
      </p>

      <form onSubmit={salvar}>
        <div className="bi-table-wrap">
          <table className="bi-orcamento-editor">
            <thead>
              <tr>
                <th>Categoria</th>
                <th>Valor previsto (R$)</th>
                <th>Despesa classificada</th>
                <th>Situação registrada</th>
              </tr>
            </thead>

            <tbody>
              {mesAtual.categorias.map(c => (
                <tr key={c.chave}>
                  <td><strong>{c.nome}</strong></td>

                  <td>
                    <input
                      type="text"
                      inputMode="decimal"
                      maxLength={13}
                      data-categoria={c.chave}
                      aria-label={`Orçamento: ${c.nome}`}
                      placeholder="Não cadastrado"
                      value={valores[c.chave] ?? ''}
                      disabled={salvando}
                      onChange={e => setValores(v => ({
                        ...v,
                        [c.chave]: e.target.value,
                      }))}
                    />
                  </td>

                  <td className="bi-money">
                    {moeda(c.realizado_centavos)}
                  </td>

                  <td>
                    <Situacao linha={c} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="bi-orcamento-total">
          <div>
            <span>Total previsto no preenchimento</span>

            <strong>
              {invalido
                ? 'Verifique os valores'
                : campos ? moeda(total) : 'Não cadastrado'}
            </strong>

            <small>{campos} categorias preenchidas</small>
          </div>

          <div className="bi-orcamento-salvar">
            <label>
              Aplicar orçamento em
              <select
                aria-label="Replicar orçamento"
                value={replicacao}
                disabled={salvando}
                onChange={e => setReplicacao(e.target.value)}
              >
                <option value="mes">
                  Somente este mês
                </option>

                <option value="restantes">
                  Este mês e os seguintes
                </option>

                <option value="ano">
                  Todos os 12 meses do ano
                </option>
              </select>
            </label>

            <button
              type="submit"
              className="bi-primary"
              disabled={salvando || invalido}
            >
              {salvando ? 'Salvando...' : 'Salvar orçamento'}
            </button>
          </div>
        </div>

        {erro && (
          <p className="bi-error" role="alert">{erro}</p>
        )}
      </form>

      <div className="bi-orcamento-historico-area">
        <button
          type="button"
          className="bi-secondary"
          aria-expanded={historico}
          onClick={() => setHistorico(v => !v)}
        >
          {historico
            ? 'Ocultar histórico'
            : 'Histórico de revisões'}
        </button>

        {historico && (
          <Historico
            apiUrl={apiUrl}
            token={token}
            condominio={orcamento.condominio}
            ano={orcamento.ano}
            mes={mesAtual.mes}
          />
        )}
      </div>
    </section>
  )
}

export default function HaizeBIOrcamentos({
  apiUrl, token,
}) {
  const hoje = new Intl.DateTimeFormat('pt-BR', {
    timeZone: 'America/Sao_Paulo',
    year: 'numeric',
    month: 'numeric',
  }).formatToParts(new Date())

  const partes = Object.fromEntries(
    hoje.map(p => [p.type, p.value])
  )

  const [condominio, setCondominio] = useState('')
  const [ano, setAno] = useState(Number(partes.year))
  const [mes, setMes] = useState(Number(partes.month))
  const [visao, setVisao] = useState('mensal')
  const [atualizacao, setAtualizacao] = useState(0)
  const [resposta, setResposta] = useState(null)
  const [salvando, setSalvando] = useState(false)
  const [mensagem, setMensagem] = useState('')

  const chave = `${condominio}:${ano}:${atualizacao}`

  useEffect(() => {
    const controller = new AbortController()

    const params = new URLSearchParams({
      ano: String(ano),
    })

    if (condominio) {
      params.set('condominio', condominio)
    }

    consultar(
      apiUrl,
      token,
      `orcamentos?${params}`,
      { signal: controller.signal }
    ).then(dados => {
      if (!controller.signal.aborted) {
        setResposta({ chave, dados })
      }
    }).catch(e => {
      if (!controller.signal.aborted) {
        setResposta({ chave, erro: e.message })
      }
    })

    return () => controller.abort()
  }, [
    apiUrl, token, chave, condominio, ano,
  ])

  const atual = resposta?.chave === chave
    ? resposta : null

  const dados = atual?.dados
  const orcamento = dados?.orcamento

  const condominios = dados?.condominios
    || resposta?.dados?.condominios
    || []

  const mesAtual = orcamento?.meses.find(
    m => m.mes === mes
  )

  async function gravar(corpo) {
    setSalvando(true)
    setMensagem('')

    try {
      const r = await consultar(
        apiUrl,
        token,
        'orcamentos',
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify(corpo),
        }
      )

      setMensagem(
        r.meses_alterados
          ? `Orçamento salvo. ${r.meses_alterados} mês(es) atualizado(s).`
          : 'Nenhuma alteração necessária.'
      )

      setAtualizacao(v => v + 1)

    } finally {
      setSalvando(false)
    }
  }

  const anual = visao === 'anual'

  const indicadores = anual
    ? orcamento?.indicadores
    : mesAtual?.indicadores

  const grafico = orcamento
    ? anual
      ? orcamento.meses.map(m => ({
          nome: MESES[m.mes - 1].slice(0, 3),
          orcado: m.indicadores.orcado_comparavel_centavos,
          realizado: m.indicadores.realizado_comparavel_centavos,
        }))
      : mesAtual.categorias
        .filter(c =>
          c.orcado_centavos != null
          && c.realizado_centavos != null
        )
        .map(c => ({
          nome: c.nome,
          orcado: c.orcado_centavos,
          realizado: c.realizado_centavos,
        }))
    : []

  return (
    <div className="bi-orcamentos">
      <section className="bi-panel">
        <div className="bi-section-top">
          <div>
            <h3>Controle orçamentário</h3>

            <p className="bi-muted">
              Planejamento financeiro, acompanhamento
              mensal e consolidação anual.
            </p>
          </div>

          <button
            type="button"
            className="bi-secondary"
            disabled={salvando}
            onClick={() => {
              setMensagem('')
              setAtualizacao(v => v + 1)
            }}
          >
            Atualizar orçamento
          </button>
        </div>

        <div className="bi-filters">
          <label>
            Condomínio
            <select
              aria-label="Condomínio do orçamento"
              value={condominio}
              disabled={salvando}
              onChange={e => {
                setCondominio(e.target.value)
                setMensagem('')
              }}
            >
              <option value="">Selecione um condomínio</option>

              {condominios.map(c => (
                <option key={c.chave} value={c.chave}>
                  {c.nome}
                </option>
              ))}
            </select>
          </label>

          <label>
            Ano
            <select
              aria-label="Ano do orçamento"
              value={ano}
              disabled={salvando}
              onChange={e => {
                setAno(Number(e.target.value))
                setMensagem('')
              }}
            >
              {ANOS.map(a => (
                <option key={a} value={a}>{a}</option>
              ))}
            </select>
          </label>

          <label>
            Visualização
            <select
              aria-label="Visualização do orçamento"
              value={visao}
              disabled={salvando}
              onChange={e => setVisao(e.target.value)}
            >
              <option value="mensal">Mensal</option>
              <option value="anual">Anual</option>
            </select>
          </label>

          <label>
            Mês de planejamento
            <select
              aria-label="Mês do orçamento"
              value={mes}
              disabled={salvando}
              onChange={e => {
                setMes(Number(e.target.value))
                setMensagem('')
              }}
            >
              {MESES.map((m, i) => (
                <option key={m} value={i + 1}>
                  {m}
                </option>
              ))}
            </select>
          </label>
        </div>

        {mensagem && (
          <p role="status" className="bi-orcamento-sucesso">
            {mensagem}
          </p>
        )}

        {!atual && (
          <p role="status">Consultando orçamentos...</p>
        )}

        {atual?.erro && (
          <p role="alert" className="bi-error">
            {atual.erro}
          </p>
        )}

        {dados && !orcamento && (
          <p className="bi-muted">
            Selecione um condomínio para cadastrar
            ou consultar seu orçamento.
          </p>
        )}
      </section>

      {orcamento && <>
        <section className="bi-panel bi-orcamento-aviso">
          <strong>Comparação financeira parcial</strong>

          <p>
            Realizado corresponde às despesas classificadas
            das planilhas. O fechamento contábil não está
            confirmado. Compras e pagamentos do aplicativo
            não são somados novamente.
          </p>

          <small>
            Referência da base: {dados.referencia}
            {' • '}
            {anual
              ? orcamento.indicadores.registros_nao_classificados
              : mesAtual.registros_nao_classificados}
            {' registros sem classificação no período.'}
          </small>
        </section>

        <section className="bi-panel">
          <h3>
            {anual
              ? `Resumo anual — ${ano}`
              : `Resumo financeiro — ${MESES[mes - 1]}`}
          </h3>

          <Resumo
            indicadores={indicadores}
            anual={anual}
          />

          <div className="bi-orcamento-cobertura">
            <span>
              <strong data-meses-orcados>
                {orcamento.indicadores.meses_com_orcamento}
              </strong>
              {' de 12 meses com orçamento cadastrado'}
            </span>

            <span>
              {indicadores.despesas_sem_orcamento}
              {' combinações de mês e categoria com despesas sem orçamento'}
            </span>

            <span>
              {indicadores.orcados_sem_lancamentos}
              {' combinações com orçamento e sem lançamentos'}
            </span>
          </div>
        </section>

        <section className="bi-panel">
          <h3>Orçado × realizado comparável</h3>

          {grafico.some(r => r.orcado != null) ? (
            <div className="bi-chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={grafico}>
                  <CartesianGrid
                    vertical={false}
                    strokeDasharray="3 3"
                  />

                  <XAxis
                    dataKey="nome"
                    interval={0}
                    angle={anual ? 0 : -25}
                    textAnchor={anual ? 'middle' : 'end'}
                    height={anual ? 30 : 85}
                    tick={{ fontSize: 10 }}
                  />

                  <YAxis
                    width={70}
                    tickFormatter={v =>
                      (v / 100).toLocaleString('pt-BR', {
                        notation: 'compact',
                      })}
                  />

                  <Tooltip formatter={v => moeda(v)} />
                  <Legend />

                  <Bar
                    dataKey="orcado"
                    name="Orçado comparável"
                    fill="#3978c5"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive={false}
                  />

                  <Bar
                    dataKey="realizado"
                    name="Realizado comparável"
                    fill="#0f9488"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="bi-muted">
              Ainda não existem valores comparáveis
              suficientes para o gráfico.
            </p>
          )}

          <p className="bi-muted">
            O gráfico inclui somente as categorias e meses
            que possuem orçamento e despesas registradas.
          </p>
        </section>

        <section className="bi-panel">
          <h3>
            {anual
              ? 'Acompanhamento mês a mês'
              : 'Acompanhamento por categoria'}
          </h3>

          <div className="bi-table-wrap">
            <table className="bi-orcamento-comparacao">
              <thead>
                <tr>
                  <th>{anual ? 'Mês' : 'Categoria'}</th>
                  <th>Orçado total</th>
                  <th>Realizado classificado</th>
                  <th>Orçado comparável</th>
                  <th>Realizado comparável</th>
                  <th>Saldo observado</th>
                  <th>Consumo comparável</th>
                  {!anual && <th>Situação</th>}
                </tr>
              </thead>

              <tbody>
                {(anual
                  ? orcamento.meses
                  : mesAtual.categorias
                ).map(r => {
                  const i = anual ? r.indicadores : r

                  const saldo = i.saldo_observado_centavos

                  return (
                    <tr key={anual ? r.mes : r.chave}>
                      <td>
                        {anual ? (
                          <button
                            type="button"
                            className="bi-secondary"
                            disabled={salvando}
                            onClick={() => {
                              setMes(r.mes)
                              setVisao('mensal')
                            }}
                          >
                            {MESES[r.mes - 1]}
                          </button>
                        ) : (
                          <strong>{r.nome}</strong>
                        )}
                      </td>

                      <td className="bi-money">
                        {i.orcado_centavos == null
                          ? 'Não cadastrado'
                          : moeda(i.orcado_centavos)}
                      </td>

                      <td className="bi-money">
                        {moeda(i.realizado_centavos)}
                      </td>

                      <td className="bi-money">
                        {moeda(
                          anual
                            ? i.orcado_comparavel_centavos
                            : saldo == null
                              ? null : i.orcado_centavos
                        )}
                      </td>

                      <td className="bi-money">
                        {moeda(
                          anual
                            ? i.realizado_comparavel_centavos
                            : saldo == null
                              ? null : i.realizado_centavos
                        )}
                      </td>

                      <td
                        className="bi-money bi-orcamento-saldo"
                        data-tom={
                          saldo == null
                            ? 'neutro'
                            : saldo < 0
                              ? 'negativo' : 'azul'
                        }
                      >
                        {moeda(saldo)}
                      </td>

                      <td>
                        {percentual(i.consumo_percentual)}
                      </td>

                      {!anual && (
                        <td><Situacao linha={r} /></td>
                      )}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <p className="bi-muted">
            * Abaixo do previsto significa somente que
            as despesas observadas estão abaixo do orçamento.
            Não comprova economia ou fechamento do período.
          </p>
        </section>

        {!anual && (
          <Editor
            key={[
              condominio,
              ano,
              mes,
              mesAtual.revisao,
              dados.versao_base,
              atualizacao,
            ].join(':')}
            apiUrl={apiUrl}
            token={token}
            dados={dados}
            orcamento={orcamento}
            mesAtual={mesAtual}
            salvando={salvando}
            gravar={gravar}
          />
        )}
      </>}
    </div>
  )
}
