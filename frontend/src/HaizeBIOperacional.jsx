
import { useEffect, useState } from 'react'
import HaizeBIEconomia from './HaizeBIEconomia'
import {
  ResponsiveContainer, BarChart, Bar,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend,
} from 'recharts'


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


const inicial = {
  inicio: '',
  fim: '',
  condominio_id: '',
  categoria: '',
  fornecedor: '',
}

const moeda = v => v == null
  ? 'Sem dados'
  : (v / 100).toLocaleString('pt-BR', {
      style: 'currency',
      currency: 'BRL',
    })

const mes = v => v.slice(5, 7) + '/' + v.slice(0, 4)

function Cartao({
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

function Tabela({ titulo, itens, selecionar }) {
  const [expandido, setExpandido] = useState(false)
  const [busca, setBusca] = useState('')
  const [ordem, setOrdem] = useState('pagamentos')

  const ordenados = itens.filter(r =>
    correspondeBusca(busca, r.nome)
  ).sort((a, b) => {
    switch (ordem) {
      case 'nome':
        return String(a.nome).localeCompare(
          String(b.nome), 'pt-BR'
        )

      case 'solicitacoes':
        return b.solicitacoes - a.solicitacoes

      case 'aprovado':
        return b.aprovado_centavos - a.aprovado_centavos

      case 'realizado':
        return b.realizado_centavos - a.realizado_centavos

      case 'liquido':
        return b.pago_liquido_centavos - a.pago_liquido_centavos

      default:
        return b.pagamentos_centavos - a.pagamentos_centavos
    }
  })

  return (
    <section className="bi-panel">
      <h3>{titulo}</h3>

      <div className="bi-lista-toolbar">
        <label className="bi-busca">
          Pesquisar
          <input
            type="search"
            aria-label={`Pesquisar: ${titulo}`}
            placeholder="Digite um nome..."
            value={busca}
            onChange={e => {
              setBusca(e.target.value)
              setExpandido(false)
            }}
          />
        </label>

        <label>
          Ordenar por
          <select
            aria-label={`Ordenar: ${titulo}`}
            value={ordem}
            onChange={e => {
              setOrdem(e.target.value)
              setExpandido(false)
            }}
          >
            <option value="pagamentos">Maior pagamento</option>
            <option value="liquido">Maior pagamento líquido</option>
            <option value="aprovado">Maior valor aprovado</option>
            <option value="realizado">Maior valor realizado</option>
            <option value="solicitacoes">Mais solicitações</option>
            <option value="nome">Nome A–Z</option>
          </select>
        </label>

        <button
          type="button"
          className="bi-secondary"
          onClick={() => {
            setBusca('')
            setOrdem('pagamentos')
            setExpandido(false)
          }}
        >
          Limpar
        </button>
      </div>

      <p className="bi-lista-contagem" aria-live="polite">
        {ordenados.length} de {itens.length} registros
      </p>

      <div className="bi-table-wrap">
        <table>
          <thead>
            <tr>
              <th>Nome</th>
              <th>Solicitações</th>
              <th>Aprovado</th>
              <th>Realizado</th>
              <th>Pagamentos</th>
              <th>Estornos</th>
              <th>Pago líquido</th>
            </tr>
          </thead>

          <tbody>
            {(expandido ? ordenados : ordenados.slice(0, 8)).map(r => (
              <tr key={r.chave}>
                <td>
                  <button
                    className="bi-secondary"
                    type="button"
                    onClick={() => selecionar(r.chave)}
                  >
                    {r.nome}
                  </button>
                </td>
                <td>{r.solicitacoes}</td>
                <td className="bi-money">
                  {moeda(r.aprovado_centavos)}
                </td>
                <td className="bi-money">
                  {moeda(r.realizado_centavos)}
                </td>
                <td className="bi-money">
                  {moeda(r.pagamentos_centavos)}
                </td>
                <td className={`bi-money bi-tom-${
                  r.estornos_centavos > 0 ? 'aviso' : 'neutro'
                }`}>
                  {moeda(r.estornos_centavos)}
                </td>
                <td className={`bi-money bi-tom-${
                  r.pago_liquido_centavos < 0
                    ? 'negativo'
                    : r.pago_liquido_centavos > 0
                      ? 'azul' : 'neutro'
                }`}>
                  {moeda(r.pago_liquido_centavos)}
                </td>
              </tr>
            ))}

            {!ordenados.length && (
              <tr>
                <td colSpan={7}>
                  {itens.length
                    ? 'Nenhum resultado para a pesquisa.'
                    : 'Nenhuma operação no recorte.'}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {ordenados.length > 8 && (
        <button
          type="button"
          className="bi-expandir"
          aria-expanded={expandido}
          onClick={() => setExpandido(v => !v)}
        >
          {expandido
            ? 'Mostrar menos'
            : `Ver todos (${ordenados.length})`}
        </button>
      )}
    </section>
  )
}

export default function HaizeBIOperacional({
  apiUrl, token,
}) {
  const [rascunho, setRascunho] = useState(inicial)
  const [filtros, setFiltros] = useState(inicial)
  const [atualizacao, setAtualizacao] = useState(0)
  const [resposta, setResposta] = useState(null)
  const [erroFiltro, setErroFiltro] = useState('')

  const parametros = new URLSearchParams()

  Object.entries(filtros).forEach(([k, v]) => {
    if (v !== '' && v != null) {
      parametros.set(k, String(v))
    }
  })

  const query = parametros.toString()
  const chave = `${atualizacao}:${query}`

  const atual = resposta?.chave === chave
    ? resposta
    : null

  const dados = atual?.dados
  const i = dados?.indicadores

  const opcoes = dados?.opcoes
    || resposta?.dados?.opcoes
    || {
      condominios: [],
      categorias: [],
      fornecedores: [],
    }

  useEffect(() => {
    const controller = new AbortController()

    fetch(`${apiUrl}/bi/operacional?${query}`, {
      headers: {
        Authorization: `Bearer ${token}`,
      },
      cache: 'no-store',
      signal: controller.signal,
    }).then(async res => {
      if (!res.ok) {
        throw new Error(
          `Consulta operacional indisponível (HTTP ${res.status}).`
        )
      }

      return res.json()
    }).then(dados => {
      if (!controller.signal.aborted) {
        setResposta({ chave, dados })
      }
    }).catch(e => {
      if (!controller.signal.aborted) {
        setResposta({ chave, erro: e.message })
      }
    })

    return () => controller.abort()
  }, [apiUrl, token, chave, query])

  function aplicar(novos) {
    if (
      novos.inicio && novos.fim
      && novos.inicio > novos.fim
    ) {
      setErroFiltro(
        'A competência inicial deve anteceder a final.'
      )
      return
    }

    setErroFiltro('')
    setRascunho(novos)
    setFiltros(novos)
    setAtualizacao(v => v + 1)
  }

  function selecionar(campo, valor) {
    aplicar({
      ...dados.filtros,
      [campo]: valor,
    })
  }

  function atualizar(campo, valor) {
    setRascunho(anterior => ({
      ...anterior,
      [campo]: valor,
      ...(campo === 'condominio_id'
        ? { categoria: '', fornecedor: '' }
        : {}),
    }))
  }

  return (
    <section
      className="haize-bi bi-operacional"
      aria-label="Visão financeira operacional"
    >
      <header className="bi-hero">
        <span>HAIZE BI • FONTE OPERACIONAL</span>
        <h2>Compras e pagamentos do aplicativo</h2>
        <p>
          Acompanhe solicitações, desembolsos,
          estornos e fornecedores.
        </p>
        <small>
          Dados independentes do histórico das planilhas.
        </small>
      </header>

      <section className="bi-panel">
        <h3>Filtros operacionais</h3>

        <form
          className="bi-filters"
          onSubmit={e => {
            e.preventDefault()
            aplicar(rascunho)
          }}
        >
          <label>
            Condomínio operacional
            <select
              aria-label="Condomínio operacional"
              value={rascunho.condominio_id ?? ''}
              onChange={e => atualizar(
                'condominio_id', e.target.value
              )}
            >
              <option value="">Todos</option>

              {opcoes.condominios.map(c => (
                <option key={c.id} value={c.id}>
                  {c.nome}
                </option>
              ))}
            </select>
          </label>

          <label>
            Categoria operacional
            <select
              aria-label="Categoria operacional"
              value={rascunho.categoria || ''}
              onChange={e => atualizar(
                'categoria', e.target.value
              )}
            >
              <option value="">Todas</option>

              {opcoes.categorias.map(c => (
                <option key={c.chave} value={c.chave}>
                  {c.nome}
                </option>
              ))}
            </select>
          </label>

          <label>
            Fornecedor
            <select
              aria-label="Fornecedor operacional"
              value={rascunho.fornecedor || ''}
              onChange={e => atualizar(
                'fornecedor', e.target.value
              )}
            >
              <option value="">Todos</option>

              {opcoes.fornecedores.map(f => (
                <option key={f.chave} value={f.chave}>
                  {f.nome}
                </option>
              ))}
            </select>
          </label>

          <label>
            Início operacional
            <input
              type="month"
              min="2000-01"
              max="2100-12"
              value={rascunho.inicio || ''}
              onChange={e => atualizar(
                'inicio', e.target.value
              )}
            />
          </label>

          <label>
            Fim operacional
            <input
              type="month"
              min="2000-01"
              max="2100-12"
              value={rascunho.fim || ''}
              onChange={e => atualizar(
                'fim', e.target.value
              )}
            />
          </label>

          <button type="submit" className="bi-primary">
            Aplicar filtros
          </button>

          <button
            type="button"
            className="bi-secondary"
            onClick={() => aplicar(inicial)}
          >
            Limpar filtros
          </button>
        </form>

        {erroFiltro && (
          <p role="alert" className="bi-error">
            {erroFiltro}
          </p>
        )}
      </section>

      {!atual && (
        <section className="bi-panel" role="status">
          Consultando operações do aplicativo...
        </section>
      )}

      {atual?.erro && (
        <section className="bi-panel bi-error" role="alert">
          {atual.erro}
        </section>
      )}

      {dados && <>
        <p className="bi-muted">
          Período operacional:
          {' '}{mes(dados.filtros.inicio)}
          {' a '}{mes(dados.filtros.fim)}
        </p>

        <div className="bi-kpis">
          <Cartao
            titulo="Aprovado no aplicativo"
            valor={moeda(i.aprovadas ? i.aprovado_centavos : null)}
            legenda={`${i.aprovadas} solicitações aprovadas ou posteriores`}
          />

          <Cartao
            titulo="Realizado no aplicativo"
            valor={moeda(i.finalizadas ? i.realizado_centavos : null)}
            legenda={`${i.finalizadas} solicitações finalizadas`}
          />

          <Cartao
            titulo="Pagamentos registrados"
            valor={moeda(i.pagamentos_centavos)}
            legenda={`${i.pagamentos} pagamentos no período`}
          />

          <Cartao
            titulo="Estornos registrados"
            tom={i.estornos_centavos > 0
              ? 'aviso' : 'neutro'}
            valor={moeda(i.estornos_centavos)}
            legenda={`${i.estornos} estornos no período`}
          />

          <Cartao
            titulo="Pagamento líquido operacional"
            valor={moeda(i.pago_liquido_centavos)}
            legenda="Pagamentos menos estornos registrados"
          />

          <Cartao
            titulo="Diferença entre aprovado e realizado"
            tom={
              !i.comparaveis || i.diferenca_centavos === 0
                ? 'neutro'
                : i.diferenca_centavos > 0
                  ? 'positivo'
                  : 'negativo'
            }
            valor={moeda(i.comparaveis
              ? i.diferenca_centavos
              : null)}
            legenda={`${i.comparaveis} compras finalizadas comparáveis`}
          />
        </div>

        <HaizeBIEconomia dados={dados} />

        <section className="bi-panel">
          <h3>Evolução dos desembolsos operacionais</h3>

          <div className="bi-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={dados.mensal}>
                <CartesianGrid
                  strokeDasharray="3 3"
                  vertical={false}
                />

                <XAxis
                  dataKey="competencia"
                  tickFormatter={mes}
                />

                <YAxis
                  tickFormatter={v => (v / 100).toLocaleString(
                    'pt-BR', {
                      notation: 'compact',
                    }
                  )}
                  width={65}
                />

                <Tooltip
                  labelFormatter={mes}
                  formatter={v => moeda(v)}
                />

                <Legend />

                <Bar
                  dataKey="pagamentos_centavos"
                  name="Pagamentos"
                  fill="#0f9488"
                  radius={[5, 5, 0, 0]}
                  isAnimationActive={false}
                />

                <Bar
                  dataKey="estornos_centavos"
                  name="Estornos"
                  fill="#d49a32"
                  radius={[5, 5, 0, 0]}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <Tabela
          titulo="Análise operacional por fornecedor"
          itens={dados.por_fornecedor}
          selecionar={v => selecionar('fornecedor', v)}
        />

        <Tabela
          titulo="Análise operacional por condomínio"
          itens={dados.por_condominio}
          selecionar={v => selecionar('condominio_id', v)}
        />

        <Tabela
          titulo="Análise operacional por categoria"
          itens={dados.por_categoria}
          selecionar={v => selecionar('categoria', v)}
        />

        <section className="bi-panel bi-quality">
          <h3>Critérios dos indicadores operacionais</h3>

          <p className="bi-muted">
            Solicitações são agrupadas pela data de criação
            e pelos valores e status atuais.
            Não representam o histórico de aprovações por data.
          </p>

          <p className="bi-muted">
            Pagamentos utilizam a data informada do pagamento.
            Estornos utilizam a data em que foram registrados.
            Um estorno contábil não comprova devolução bancária.
          </p>

          <p className="bi-muted">
            Solicitações sem data válida:
            {' '}{dados.qualidade.solicitacoes_sem_data}.
            Lançamentos financeiros sem data válida:
            {' '}{dados.qualidade.lancamentos_sem_data}.
            Campos monetários indefinidos:
            {' '}{i.valores_indefinidos}.
          </p>

          <p className="bi-muted">
            Nenhum valor desta seção foi somado às despesas
            históricas das planilhas.
          </p>
        </section>
      </>}
    </section>
  )
}
