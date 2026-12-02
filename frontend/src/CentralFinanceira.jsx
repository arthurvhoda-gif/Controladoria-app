import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import './CentralFinanceira.css'
import {
  buscarListaFinanceira, buscarDetalheFinanceiro, lerListaFinanceira,
  lerDetalheFinanceiro, invalidarCacheFinanceiro
} from './cacheFinanceiroExpress'

const moeda = c => c == null ? '—' : (c / 100).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })
const formas = { pix: 'Pix', boleto: 'Boleto bancário', transferencia: 'Transferência bancária', credito: 'Cartão de crédito', debito: 'Cartão de débito', dinheiro: 'Dinheiro', outros: 'Outros' }
const situacoes = { valor_final_indefinido: 'Valor final ainda não definido', quitado: 'Pagamento quitado', parcial: 'Pagamento parcial', pendente: 'Pagamento pendente', divergencia_financeira: 'Divergência financeira', sobrepagamento: 'Sobrepagamento' }
const hoje = () => new Date().toLocaleDateString('en-CA')
const valorParaAPI = valor => {
  const v = String(valor || '').trim()
  if (/^\d+(?:\.\d{3})*,\d{1,2}$/.test(v)) return v.replaceAll('.', '').replace(',', '.')
  if (/^\d+(?:[.,]\d{1,2})?$/.test(v)) return v.replace(',', '.')
  return null
}
const erroHttp = async res => {
  let info
  try { info = await res.json() } catch { /* servidor sem JSON */ }
  return typeof info?.detail === 'string' ? info.detail : `Falha na operação (HTTP ${res.status}).`
}

export default function CentralFinanceira({ apiUrl, token, perfil, cacheRef }) {
  const [itens, setItens] = useState([])
  const [selecionado, setSelecionado] = useState(null)
  const [detalhe, setDetalhe] = useState(null)
  const [busca, setBusca] = useState('')
  const [estado, setEstado] = useState('Carregando dados financeiros...')
  const [erro, setErro] = useState('')
  const [processando, setProcessando] = useState(false)
  const [form, setForm] = useState({ data: hoje(), valor: '', forma: '', observacao: '', arquivo: null })
  const [usuarios, setUsuarios] = useState([])
  const [vinculoId, setVinculoId] = useState('')
  const [justificativa, setJustificativa] = useState('')
  const [novoUsuario, setNovoUsuario] = useState({ nome: '', email: '', senha: '' })
  const [mostrarCadastro, setMostrarCadastro] = useState(false)
  const chaveRef = useRef(null)
  const versaoDetalheRef = useRef(0)
  const prefetchDetalheRef = useRef(null)
  const [quantidadeVisivel, setQuantidadeVisivel] = useState(80)
  const headers = { Authorization: `Bearer ${token}` }

  // Busca compartilhada com o prefetched do Dashboard. Sem cache no disco.
  const buscarSolicitacoes = useCallback(
    (forcar = false) => buscarListaFinanceira(cacheRef.current, apiUrl, token, { forcar }),
    [apiUrl, token, cacheRef]
  )
  const buscarDetalhe = useCallback(
    (id, forcar = false) => buscarDetalheFinanceiro(cacheRef.current, apiUrl, token, id, { forcar }),
    [apiUrl, token, cacheRef]
  )

  const aplicarLista = useCallback(dados => {
    if (lerListaFinanceira(cacheRef.current, token) !== dados) return
    setItens(dados.solicitacoes || [])
    setEstado(`${dados.solicitacoes?.length ?? 0} solicitações listadas (limite de ${dados.limite}).`)
    setErro('')
  }, [cacheRef, token])

  const carregar = useCallback(async (id = null) => {
    const versao = ++versaoDetalheRef.current
    // Atualizacao manual/apos gravacao: consulta nova mesmo com cache recente.
    const pedidos = [buscarSolicitacoes(true).then(aplicarLista)]
    if (id != null) {
      pedidos.push(buscarDetalhe(id, true).then(d => {
        if (versao === versaoDetalheRef.current) {
          setDetalhe(d)
          setSelecionado(id)
        }
      }))
    }
    await Promise.all(pedidos)
  }, [buscarSolicitacoes, buscarDetalhe, aplicarLista])

  useEffect(() => {
    let ativo = true
    buscarSolicitacoes()
      .then(data => { if (ativo) aplicarLista(data) })
      .catch(e => { if (ativo) setErro(e.message) })
    return () => { ativo = false }
  }, [buscarSolicitacoes, aplicarLista])

  const abrir = async id => {
    const versao = ++versaoDetalheRef.current
    setErro('')
    // Dados visitados recentemente ficam visiveis imediatamente; so a API
    // pode validar novas gravacoes financeiras.
    setDetalhe(lerDetalheFinanceiro(cacheRef.current, token, id))
    setSelecionado(id)
    setVinculoId('')
    setJustificativa('')
    buscarSolicitacoes().then(aplicarLista).catch(() => {})
    try {
      const dados = await buscarDetalhe(id)
      if (versao === versaoDetalheRef.current) setDetalhe(dados)
    } catch (e) {
      if (versao === versaoDetalheRef.current) setErro(e.message)
    }
  }

  function agendarPrefetchDetalhe(id) {
    clearTimeout(prefetchDetalheRef.current)
    prefetchDetalheRef.current = setTimeout(() => {
      buscarDetalhe(id).catch(() => {})
    }, 180)
  }
  function cancelarPrefetchDetalhe() {
    clearTimeout(prefetchDetalheRef.current)
  }
  useEffect(() => () => clearTimeout(prefetchDetalheRef.current), [])

  const atualizarForm = (campo, valor) => {
    chaveRef.current = null
    setForm(p => ({ ...p, [campo]: valor }))
  }

  const enviar = async ev => {
    ev.preventDefault()
    if (perfil !== 'Controladoria' || !selecionado || processando) return
    const valor = valorParaAPI(form.valor)
    if (!valor || Number(valor) <= 0 || !form.arquivo || !form.data || !Object.hasOwn(formas, form.forma)) {
      setErro('Informe data, valor positivo, forma de pagamento e comprovante em PDF, PNG ou JPG.'); return
    }
    if (form.arquivo.size > 5 * 1024 * 1024) {
      setErro('O comprovante não pode ultrapassar 5 MB.'); return
    }
    // Mantém chave durante falha de rede para que uma repetição não lance em dobro.
    if (!chaveRef.current) chaveRef.current = crypto.randomUUID()
    const corpo = new FormData()
    corpo.append('data_pagamento', form.data)
    corpo.append('valor', valor)
    corpo.append('forma_pagamento', form.forma)
    corpo.append('observacao', form.observacao)
    corpo.append('chave_operacao', chaveRef.current)
    corpo.append('comprovante', form.arquivo)
    setProcessando(true); setErro('')
    try {
      const res = await fetch(`${apiUrl}/financeiro/solicitacoes/${selecionado}/pagamentos`, { method: 'POST', headers, body: corpo })
      if (!res.ok) throw new Error(await erroHttp(res))
      chaveRef.current = null
      invalidarCacheFinanceiro(cacheRef.current)
      setForm({ data: hoje(), valor: '', forma: '', observacao: '', arquivo: null })
      const entrada = document.querySelector('#comprovante-financeiro')
      if (entrada) entrada.value = ''
      await carregar(selecionado)
      setEstado('Pagamento registrado. Confira o saldo e a auditoria abaixo.')
    } catch (e) { setErro(e.message) }
    finally { setProcessando(false) }
  }

  const estornar = async lancamento => {
    if (processando || perfil !== 'Controladoria') return
    const motivo = window.prompt(`Motivo do estorno do lançamento #${lancamento.id} (mínimo 10 caracteres):`)
    if (motivo === null) return
    if (motivo.trim().length < 10) { setErro('Informe justificativa com pelo menos 10 caracteres.'); return }
    if (!window.confirm('Confirmar estorno auditado? O pagamento original será preservado.')) return
    setProcessando(true); setErro('')
    try {
      const res = await fetch(`${apiUrl}/financeiro/lancamentos/${lancamento.id}/estornar`, {
        method: 'POST', headers: { ...headers, 'Content-Type': 'application/json' },
        body: JSON.stringify({ motivo: motivo.trim(), chave_operacao: crypto.randomUUID() }),
      })
      if (!res.ok) throw new Error(await erroHttp(res))
      invalidarCacheFinanceiro(cacheRef.current)
      await carregar(selecionado)
      setEstado('Estorno registrado como novo evento; pagamento original preservado.')
    } catch (e) { setErro(e.message) }
    finally { setProcessando(false) }
  }

  const baixar = async lancamento => {
    setErro('')
    try {
      const res = await fetch(`${apiUrl}/financeiro/comprovantes/${lancamento.id}`, { headers })
      if (!res.ok) throw new Error(await erroHttp(res))
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a'); a.href = url
      a.download = lancamento.comprovante?.nome || `comprovante-${lancamento.id}`
      document.body.appendChild(a); a.click(); a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 5000)
    } catch (e) { setErro(e.message) }
  }

  const carregarUsuarios = async () => {
    if (perfil !== 'Controladoria') return
    try {
      const r = await fetch(`${apiUrl}/usuarios`, { headers })
      if (!r.ok) throw new Error(await erroHttp(r))
      setUsuarios(await r.json())
    } catch (e) { setErro(e.message) }
  }

  const vincular = async () => {
    if (!selecionado || !vinculoId || justificativa.trim().length < 10 || processando) {
      setErro('Selecione o usuário e informe uma justificativa com pelo menos 10 caracteres.'); return
    }
    if (!window.confirm('Vincular esta solicitação legada ao usuário escolhido? A ação será auditada.')) return
    setProcessando(true); setErro('')
    try {
      const r = await fetch(`${apiUrl}/solicitacoes/${selecionado}/vinculo-solicitante`, {
        method: 'PUT', headers: { ...headers, 'Content-Type': 'application/json' },
        body: JSON.stringify({ usuario_id: Number(vinculoId), justificativa }),
      })
      if (!r.ok) throw new Error(await erroHttp(r))
      invalidarCacheFinanceiro(cacheRef.current)
      await carregar(selecionado)
      setEstado('Vínculo de usuário corrigido e auditado.')
    } catch (e) { setErro(e.message) }
    finally { setProcessando(false) }
  }

  const cadastrarFinanceiro = async ev => {
    ev.preventDefault()
    if (processando) return
    setProcessando(true); setErro('')
    try {
      const r = await fetch(`${apiUrl}/usuarios`, {
        method: 'POST', headers: { ...headers, 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...novoUsuario, perfil: 'Financeiro' }),
      })
      if (!r.ok) throw new Error(await erroHttp(r))
      setEstado('Usuário Financeiro cadastrado. Repasse a senha por canal seguro e solicite troca no primeiro login.')
      setNovoUsuario({ nome: '', email: '', senha: '' })
      setMostrarCadastro(false)
    } catch (e) { setErro(e.message) }
    finally { setProcessando(false) }
  }

  const filtrados = useMemo(() => {
    const consulta = busca.toLocaleLowerCase('pt-BR')
    return itens.filter(i => [i.numero, i.condominio, i.fornecedor, i.descricao, i.categoria].some(v =>
      String(v || '').toLocaleLowerCase('pt-BR').includes(consulta)))
  }, [itens, busca])
  const itensVisiveis = filtrados.slice(0, quantidadeVisivel)
  const { sum, excesso } = useMemo(() => itens.reduce((acc, item) => ({
    sum: acc.sum + (item.pago_centavos || 0),
    excesso: acc.excesso + (item.excedente_centavos || 0)
  }), { sum: 0, excesso: 0 }), [itens])
  const excessoFinal = itens.reduce((acc, item) => acc + (item.excedente_realizado_centavos || 0), 0)
  const estornos = new Set((detalhe?.lancamentos || []).filter(i => i.tipo === 'estorno').map(i => i.estorno_de_id))

  return <div className="fin-root">
    <header className="fin-title">
      <div><span className="eyebrow">CONTROLE FINANCEIRO • LIVRO DE PAGAMENTOS</span><h2>Central Financeira</h2>
        <p>Pagamentos comprovados, estornos auditados e alertas de excedentes. Valores de pagamento são mantidos em centavos.</p></div>
      <div className="fin-tools">
        <button className="button-secondary" type="button" onClick={() => carregar(selecionado).catch(e => setErro(e.message))}>Atualizar</button>
        {perfil === 'Controladoria' && <button className="button-secondary" type="button" onClick={() => setMostrarCadastro(p => !p)}>Cadastrar Financeiro</button>}
      </div>
    </header>
    {erro && <div className="fin-alerta" role="alert">{erro}</div>}
    <div className="fin-estado" role="status">{estado}</div>
    {mostrarCadastro && perfil === 'Controladoria' && <form className="fin-card fin-cadastro" onSubmit={cadastrarFinanceiro}>
      <h3>Cadastrar usuário do Financeiro</h3><p>Este perfil é exclusivamente de consulta: não registra pagamentos, não estorna e não altera solicitações.</p>
      <label>Nome<input required maxLength={150} value={novoUsuario.nome} onChange={e => setNovoUsuario(p => ({ ...p, nome: e.target.value }))} /></label>
      <label>E-mail<input type="email" required value={novoUsuario.email} onChange={e => setNovoUsuario(p => ({ ...p, email: e.target.value }))} /></label>
      <label>Senha inicial segura<input type="password" required minLength={10} value={novoUsuario.senha} onChange={e => setNovoUsuario(p => ({ ...p, senha: e.target.value }))} /></label>
      <button className="button-primary" type="submit" disabled={processando}>Criar acesso Financeiro</button>
    </form>}
    <section className="fin-kpis">
      <article><span>Pagamentos líquidos</span><strong>{moeda(sum)}</strong></article>
      <article className={excesso > 0 ? 'fin-danger' : ''}><span>Excedentes sobre o aprovado</span><strong>{moeda(excesso)}</strong></article>
      <article className={excessoFinal > 0 ? 'fin-warning' : ''}><span>Divergências acima do valor final</span><strong>{moeda(excessoFinal)}</strong></article>
      <article><span>Solicitações listadas</span><strong>{itens.length}</strong></article>
    </section>
    <div className="fin-layout">
      <section className="fin-card fin-lista">
        <label htmlFor="busca-financeiro">Buscar solicitação</label>
        <input id="busca-financeiro" type="search" value={busca} onChange={e => { setBusca(e.target.value); setQuantidadeVisivel(80) }} placeholder="Código, condomínio, fornecedor..." />
        <div className="fin-linhas" role="list">
          {itensVisiveis.map(i => <button role="listitem" type="button" key={i.solicitacao_id} onMouseEnter={() => agendarPrefetchDetalhe(i.solicitacao_id)} onMouseLeave={cancelarPrefetchDetalhe} onFocus={() => agendarPrefetchDetalhe(i.solicitacao_id)} onBlur={cancelarPrefetchDetalhe} onClick={() => abrir(i.solicitacao_id)} className={`fin-linha ${selecionado === i.solicitacao_id ? 'fin-ativa' : ''}`}>
            <span className="fin-linha-top"><strong>{i.numero}</strong><small>{i.status}</small></span>
            <span>{i.condominio} · {i.fornecedor}</span>
            <span className="fin-linha-valor">Pago: <b>{moeda(i.pago_centavos)}</b>{i.alerta_sobrepagamento && <em>Acima do aprovado {moeda(i.excedente_centavos)}</em>}{i.excedente_realizado_centavos > 0 && <em className="fin-warning-text">Divergência sobre valor final {moeda(i.excedente_realizado_centavos)}</em>}</span>
          </button>)}
          {filtrados.length > quantidadeVisivel && <button className="button-secondary" type="button" onClick={() => setQuantidadeVisivel(q => q + 80)}>Mostrar mais ({filtrados.length - quantidadeVisivel} restantes)</button>}
          {!filtrados.length && <p className="fin-vazio">Nenhuma solicitação localizada.</p>}
        </div>
      </section>
      <section className="fin-card fin-detalhe">
        {!detalhe ? <div className="fin-vazio">{selecionado != null ? 'Carregando detalhes e lançamentos...' : 'Selecione uma solicitação para acompanhar pagamentos e comprovantes.'}</div> : <>
          <header><h3>{detalhe.resumo.numero} · {detalhe.resumo.condominio}</h3><p>{detalhe.resumo.descricao}</p></header>
          <div className="fin-resumo">
            <span>Valor solicitado <b>{moeda(detalhe.resumo.solicitado_centavos)}</b></span>
            <span>Valor aprovado <b>{moeda(detalhe.resumo.aprovado_centavos)}</b></span>
            <span>Valor final da compra <b>{moeda(detalhe.resumo.realizado_centavos)}</b></span>
            <span>Total pago <b>{moeda(detalhe.resumo.pago_centavos)}</b></span>
            <span>Saldo versus aprovado <b>{moeda(detalhe.resumo.saldo_centavos)}</b></span>
            <span>Saldo a pagar <b>{detalhe.resumo.saldo_a_pagar_centavos == null ? 'Ainda não definido' : moeda(detalhe.resumo.saldo_a_pagar_centavos)}</b></span>
            <span>Diferença: aprovado menos valor final <b>{detalhe.resumo.diferenca_orcamento_centavos == null ? '—' : moeda(detalhe.resumo.diferenca_orcamento_centavos)}</b></span>
          </div>
          {detalhe.resumo.progresso_pagamento_pontos_base != null && <div className={`fin-progresso ${detalhe.resumo.alerta_sobrepagamento ? 'fin-progresso-danger' : detalhe.resumo.excedente_realizado_centavos > 0 ? 'fin-progresso-warning' : ''}`}><strong>{detalhe.resumo.alerta_sobrepagamento ? 'Sobrepagamento' : detalhe.resumo.excedente_realizado_centavos > 0 ? 'Divergência financeira' : situacoes[detalhe.resumo.situacao_pagamento]}</strong><progress aria-label="Progresso do pagamento" max={10000} value={detalhe.resumo.progresso_pagamento_pontos_base} /><small>{(detalhe.resumo.progresso_pagamento_pontos_base / 100).toLocaleString('pt-BR')}% do valor final (limitado a 100%)</small></div>}
          {detalhe.resumo.alerta_sobrepagamento && <div className="fin-alerta" role="alert"><strong>Alerta de sobrepagamento</strong><p>Acima do aprovado: {moeda(detalhe.resumo.excedente_centavos)}</p><p>Lançamento permitido e auditado.</p></div>}
          {detalhe.resumo.excedente_realizado_centavos > 0 && <div className="fin-alerta fin-alerta-warning" role="status"><strong>Divergência financeira</strong><p>Acima do valor final: {moeda(detalhe.resumo.excedente_realizado_centavos)}</p><p>{detalhe.resumo.alerta_sobrepagamento ? 'Comparação distinta do sobrepagamento; não somar os valores.' : 'Pagamento dentro do limite aprovado.'}</p></div>}
          {detalhe.resumo.solicitante_id == null && perfil === 'Controladoria' && <section className="fin-legado">
            <h4>Solicitação legada sem vínculo de identidade</h4>
            <p>Para preservar o acesso seguro, vincule manualmente após confirmar a autoria. Não será feita atribuição por nome.</p>
            <button className="button-secondary" type="button" onClick={carregarUsuarios}>Carregar usuários</button>
            {usuarios.length > 0 && <>
              <select value={vinculoId} onChange={e => setVinculoId(e.target.value)}><option value="">Selecione usuário</option>{usuarios.filter(u => ['Solicitante', 'Controladoria'].includes(u.perfil)).map(u => <option key={u.id} value={u.id}>{u.nome} · {u.email}</option>)}</select>
              <textarea placeholder="Justificativa da conferência documental (mínimo 10 caracteres)" value={justificativa} onChange={e => setJustificativa(e.target.value)} />
              <button className="button-secondary" type="button" onClick={vincular} disabled={processando}>Vincular e registrar auditoria</button>
            </>}
          </section>}
          {perfil === 'Financeiro' && <p className="fin-aviso">Acesso somente para consulta de saldos, histórico de lançamentos e comprovantes. O registro de pagamentos e os estornos são restritos à Controladoria.</p>}
          {perfil === 'Controladoria' && detalhe.resumo.pagamento_permitido && <form className="fin-form" onSubmit={enviar}>
            <h4>Registrar pagamento</h4>
            <div className="fin-form-grid"><label>Data do pagamento<input type="date" max={hoje()} value={form.data} onChange={e => atualizarForm('data', e.target.value)} required /></label>
            <label>Valor (R$)<input inputMode="decimal" placeholder="700,00" value={form.valor} onChange={e => atualizarForm('valor', e.target.value)} required /></label></div>
            <label>Forma de pagamento<select required value={form.forma} onChange={e => atualizarForm('forma', e.target.value)}><option value="">Selecione a forma de pagamento</option>{Object.entries(formas).map(([k,v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label>Comprovante (PDF, PNG ou JPG — até 5 MB)<input id="comprovante-financeiro" type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={e => atualizarForm('arquivo', e.target.files?.[0] || null)} required /></label>
            <label>Observação (opcional)<textarea maxLength={500} value={form.observacao} onChange={e => atualizarForm('observacao', e.target.value)} /></label>
            <button className="button-primary" type="submit" disabled={processando}>{processando ? 'Registrando...' : 'Registrar pagamento auditado'}</button>
          </form>}
          {perfil === 'Controladoria' && !detalhe.resumo.pagamento_permitido && <p className="fin-aviso">Para registrar pagamento, a solicitação precisa estar aprovada e ter valor aprovado positivo.</p>}
          <div className="fin-historico"><h4>Livro de lançamentos e comprovantes</h4>
            {detalhe.lancamentos.length === 0 && <p className="fin-vazio">Nenhum pagamento registrado.</p>}
            {detalhe.lancamentos.map(l => <article className={`fin-evento ${l.tipo === 'estorno' ? 'fin-estorno' : ''}`} key={l.id}>
              <div><strong>#{l.id} · {l.tipo === 'estorno' ? `Estorno do #${l.estorno_de_id}` : 'Pagamento'}</strong><strong>{l.tipo === 'estorno' ? '−' : '+'}{moeda(l.valor_centavos)}</strong></div>
              <small>{l.data_pagamento || l.criado_em?.slice(0, 10)} · {l.autor_nome}</small>
              {l.tipo === 'pagamento' && <small>Forma: {formas[l.forma_pagamento] || 'Não informado'}</small>}
              {l.excedente_centavos_no_lancamento > 0 && <p className="fin-alerta"><b>Alerta histórico:</b> acima do aprovado {moeda(l.excedente_centavos_no_lancamento)} após este lançamento.</p>}
              {l.excedente_realizado_centavos_no_lancamento > 0 && <p className="fin-alerta fin-alerta-warning"><b>Divergência histórica:</b> acima do valor final {moeda(l.excedente_realizado_centavos_no_lancamento)} após este lançamento.</p>}
              {l.observacao && <p>{l.observacao}</p>}
              <div className="fin-evento-botoes">
                {l.comprovante && <button type="button" className="button-secondary" onClick={() => baixar(l)}>Baixar comprovante</button>}
                {perfil === 'Controladoria' && l.tipo === 'pagamento' && !estornos.has(l.id) && <button type="button" className="button-secondary" onClick={() => estornar(l)} disabled={processando}>Estornar com justificativa</button>}
                {estornos.has(l.id) && <span className="fin-rotulo-estornado">Estornado</span>}
              </div>
            </article>)}
          </div>
        </>}
      </section>
    </div>
    <p className="fin-nota">O valor aprovado é herdado do cadastro de compras (Float legado); não deve ser confundido com o total efetivamente pago. Os pagamentos são preservados em centavos e comprovados individualmente.</p>
  </div>
}
