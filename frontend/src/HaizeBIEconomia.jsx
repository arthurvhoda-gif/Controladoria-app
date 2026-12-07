import { useState } from 'react'

import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
} from 'recharts'

const moeda = v => v == null
  ? 'Sem dados'
  : (v / 100).toLocaleString('pt-BR', {
      style: 'currency',
      currency: 'BRL',
    })

const percentual = v => v == null
  ? 'Sem dados'
  : v.toLocaleString('pt-BR', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }) + '%'

const numero = v => v == null
  ? 'Sem dados'
  : v.toLocaleString('pt-BR')

const mes = v => v.slice(5, 7) + '/' + v.slice(0, 4)

function tom(valor) {
  if (valor == null || valor === 0) return 'neutro'

  return valor > 0 ? 'positivo' : 'negativo'
}

function Indicador({
  codigo,
  titulo,
  valor,
  legenda,
  cor = 'azul',
}) {
  return (
    <article
      data-indicador={codigo}
      className={`bi-kpi bi-tom-${cor}`}
    >
      <span>{titulo}</span>
      <strong>{valor}</strong>
      <small>{legenda}</small>
    </article>
  )
}

export default function HaizeBIEconomia({ dados }) {
  const [agrupamento, setAgrupamento] = useState('condominio')
  const [busca, setBusca] = useState('')
  const [ordem, setOrdem] = useState('resultado-desc')

  const i = dados.indicadores

  if (!Object.hasOwn(i, 'economia_liquida_centavos')) {
    return (
      <section className="bi-panel">
        <h3>Resultados das compras</h3>
        <p className="bi-muted">
          Indicadores de economia ainda indisponíveis
          nesta versão do servidor.
        </p>
      </section>
    )
  }

  const possuiDados = i.comparaveis > 0
  const resultado = i.economia_liquida_centavos

  const fonte = agrupamento === 'fornecedor'
    ? dados.por_fornecedor
    : agrupamento === 'categoria'
      ? dados.por_categoria
      : dados.por_condominio

  const normalizar = v => String(v ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLocaleLowerCase('pt-BR')
    .trim()

  const linhas = fonte.filter(r =>
    r.finalizadas > 0
    && normalizar(r.nome).includes(normalizar(busca))
  ).sort((a, b) => {
    if (ordem === 'nome') {
      return a.nome.localeCompare(b.nome, 'pt-BR')
    }

    const va = a.economia_liquida_centavos
    const vb = b.economia_liquida_centavos

    if (va == null) return vb == null ? 0 : 1
    if (vb == null) return -1

    return ordem === 'resultado-asc'
      ? va - vb
      : vb - va
  })

  const meses = dados.mensal || []

  return (
    <section className="bi-panel bi-economia">
      <div className="bi-section-top">
        <div>
          <h3>Resultados das compras</h3>
          <p className="bi-muted">
            Acompanhamento dos valores aprovados e realizados
            nas compras finalizadas.
          </p>
        </div>
      </div>

      <div
        className="bi-economia-destaque"
        data-indicador="liquida"
        data-tom={tom(resultado)}
      >
        <span>Economia líquida acumulada frente ao aprovado</span>

        <strong>{moeda(resultado)}</strong>

        <small>
          {possuiDados
            ? `${percentual(i.economia_percentual)} de ${
                resultado > 0
                  ? 'economia líquida'
                  : resultado < 0
                    ? 'variação líquida acima do aprovado'
                    : 'variação líquida'
              }`
            : 'Nenhuma compra finalizada comparável no período'}
        </small>

        <div className="bi-economia-cobertura">
          {numero(i.comparaveis)} de {' '}
          {numero(i.finalizadas)} compras finalizadas comparáveis
        </div>
      </div>

      <div className="bi-kpis bi-economia-kpis">
        <Indicador
          codigo="bruta"
          titulo="Reduções nas compras"
          valor={moeda(
            possuiDados ? i.economia_bruta_centavos : null
          )}
          legenda={`${i.compras_com_economia} compras com economia`}
          cor={i.economia_bruta_centavos > 0
            ? 'positivo' : 'neutro'}
        />

        <Indicador
          codigo="excesso"
          titulo="Gastos acima do aprovado"
          valor={moeda(
            possuiDados ? i.excesso_centavos : null
          )}
          legenda={`${i.compras_com_excesso} compras acima do aprovado`}
          cor={i.excesso_centavos > 0
            ? 'negativo' : 'neutro'}
        />

        <Indicador
          codigo="aprovado"
          titulo="Aprovado comparável"
          valor={moeda(
            possuiDados ? i.aprovado_comparavel_centavos : null
          )}
          legenda="Somente compras comparáveis"
          cor={possuiDados ? 'azul' : 'neutro'}
        />

        <Indicador
          codigo="realizado"
          titulo="Realizado comparável"
          valor={moeda(
            possuiDados ? i.realizado_comparavel_centavos : null
          )}
          legenda="Mesmo conjunto de compras"
          cor={possuiDados ? 'azul' : 'neutro'}
        />

        <Indicador
          codigo="sem-variacao"
          titulo="Compras sem variação"
          valor={numero(i.compras_sem_variacao)}
          legenda="Realizado igual ao aprovado"
          cor="neutro"
        />

        <Indicador
          codigo="nao-comparaveis"
          titulo="Finalizadas não comparáveis"
          valor={numero(i.finalizadas_nao_comparaveis)}
          legenda="Valores ausentes, inválidos ou zerados"
          cor={i.finalizadas_nao_comparaveis > 0
            ? 'aviso' : 'neutro'}
        />
      </div>

      <p className="bi-muted">
        Economia líquida = reduções nas compras menos gastos
        acima do aprovado. O percentual utiliza o total aprovado
        das mesmas compras comparáveis.
      </p>

      {i.finalizadas_nao_comparaveis > 0 && (
        <p className="bi-economia-alerta">
          Existem compras finalizadas excluídas do cálculo.
          O resultado representa somente os valores comparáveis.
        </p>
      )}

      <div className="bi-economia-secao">
        <h3>Evolução mensal da economia acumulada</h3>

        {possuiDados ? (
          <div className="bi-chart">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={meses}
                margin={{ top: 15, right: 20, bottom: 5, left: 0 }}
              >
                <CartesianGrid
                  strokeDasharray="3 3"
                  vertical={false}
                />

                <XAxis
                  dataKey="competencia"
                  tickFormatter={mes}
                />

                <YAxis
                  width={75}
                  tickFormatter={v => (v / 100).toLocaleString(
                    'pt-BR', { notation: 'compact' }
                  )}
                />

                <Tooltip
                  labelFormatter={mes}
                  formatter={v => moeda(v)}
                />

                <ReferenceLine
                  y={0}
                  stroke="#94a3b8"
                  strokeDasharray="4 4"
                />

                <Line
                  type="linear"
                  dataKey="economia_acumulada_centavos"
                  name="Economia líquida acumulada"
                  stroke={resultado < 0 ? '#b91c1c' : '#15803d'}
                  strokeWidth={3}
                  dot={{ r: 3 }}
                  activeDot={{ r: 6 }}
                  connectNulls={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <p className="bi-muted">
            Sem compras comparáveis para exibir a evolução.
          </p>
        )}

        <p className="bi-muted">
          Acumulado dentro do período selecionado,
          agrupado pelo mês de criação das solicitações.
          Não representa o mês de conclusão das compras.
        </p>
      </div>

      <div className="bi-economia-secao">
        <h3>Economia por condomínio, fornecedor ou categoria</h3>

        <div className="bi-lista-toolbar">
          <label>
            Agrupar por
            <select
              aria-label="Agrupar resultados das compras"
              value={agrupamento}
              onChange={e => {
                setAgrupamento(e.target.value)
                setBusca('')
              }}
            >
              <option value="condominio">Condomínio</option>
              <option value="fornecedor">Fornecedor</option>
              <option value="categoria">Categoria</option>
            </select>
          </label>

          <label className="bi-busca">
            Pesquisar
            <input
              type="search"
              aria-label="Pesquisar resultados das compras"
              placeholder="Digite um nome..."
              value={busca}
              onChange={e => setBusca(e.target.value)}
            />
          </label>

          <label>
            Ordenar por
            <select
              aria-label="Ordenar resultados das compras"
              value={ordem}
              onChange={e => setOrdem(e.target.value)}
            >
              <option value="resultado-desc">Maior economia</option>
              <option value="resultado-asc">Menor economia</option>
              <option value="nome">Nome A–Z</option>
            </select>
          </label>

          <button
            type="button"
            className="bi-secondary"
            onClick={() => {
              setAgrupamento('condominio')
              setBusca('')
              setOrdem('resultado-desc')
            }}
          >
            Limpar
          </button>
        </div>

        <p className="bi-lista-contagem" aria-live="polite">
          {linhas.length} resultados encontrados
        </p>

        <div className="bi-table-wrap">
          <table className="bi-economia-tabela">
            <thead>
              <tr>
                <th>Nome</th>
                <th>Comparáveis</th>
                <th>Aprovado</th>
                <th>Realizado</th>
                <th>Reduções</th>
                <th>Excessos</th>
                <th>Economia líquida</th>
                <th>Percentual</th>
              </tr>
            </thead>

            <tbody>
              {linhas.map(r => (
                <tr key={r.chave}>
                  <td>
                    <strong>{r.nome}</strong>

                    {r.finalizadas_nao_comparaveis > 0 && (
                      <small className="bi-economia-pendencia">
                        {r.finalizadas_nao_comparaveis}
                        {' '}não comparáveis
                      </small>
                    )}
                  </td>

                  <td>
                    {r.comparaveis} / {r.finalizadas}
                  </td>

                  <td className="bi-money">
                    {moeda(r.comparaveis
                      ? r.aprovado_comparavel_centavos
                      : null)}
                  </td>

                  <td className="bi-money">
                    {moeda(r.comparaveis
                      ? r.realizado_comparavel_centavos
                      : null)}
                  </td>

                  <td
                    className="bi-money bi-resultado"
                    data-tom={r.economia_bruta_centavos > 0
                      ? 'positivo' : 'neutro'}
                  >
                    {moeda(r.comparaveis
                      ? r.economia_bruta_centavos
                      : null)}
                  </td>

                  <td
                    className="bi-money bi-resultado"
                    data-tom={r.excesso_centavos > 0
                      ? 'negativo' : 'neutro'}
                  >
                    {moeda(r.comparaveis
                      ? r.excesso_centavos
                      : null)}
                  </td>

                  <td
                    className="bi-money bi-resultado"
                    data-tom={tom(r.economia_liquida_centavos)}
                  >
                    {moeda(r.economia_liquida_centavos)}
                  </td>

                  <td
                    className="bi-resultado"
                    data-tom={tom(r.economia_liquida_centavos)}
                  >
                    {percentual(r.economia_percentual)}
                  </td>
                </tr>
              ))}

              {!linhas.length && (
                <tr>
                  <td colSpan={8}>
                    Nenhum resultado no filtro selecionado.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <p className="bi-muted">
        A economia frente ao aprovado não comprova economia
        frente ao preço de mercado. Os valores históricos das
        planilhas não são somados a estes indicadores.
      </p>
    </section>
  )
}
