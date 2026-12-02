import { useCallback, useEffect, useEffectEvent, useMemo, useRef, useState } from 'react'
import './CentralServicos.css'
import { buscarPainelServicos, buscarVisaoServico, lerPainelServicos, invalidarCacheServicos, limparCacheServicos, escolherServicoMaisAtual } from './cacheServicosExpress'

// V3: apresentação e usabilidade. Mantém os contratos HTTP da Central de Serviços V2.
const NOVO = { titulo: '', descricao: '', condominio_id: '', executores_ids: [], fiscalizadores_ids: [], prioridade: 'Normal', prazo: '' }
const NOMES_ACOES = { confirmar: 'Confirmar ciência', iniciar: 'Iniciar minha etapa', concluir: 'Concluir minha etapa', concluir_validar: 'Concluir e encerrar serviço', validar: 'Aprovar etapa', devolver: 'Devolver para ajustes' }
const ACENTOS = { Baixa: 1, Normal: 2, Alta: 3, Urgente: 4 }
const horarioBR = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Sao_Paulo' })
const dataBR = data => {
  if (!data) return 'Sem prazo'
  const texto = String(data)
  if (/^\d{4}-\d{2}-\d{2}$/.test(texto)) {
    const [ano, mes, dia] = texto.split('-')
    return `${dia}/${mes}/${ano}`
  }
  const d = new Date(texto)
  return Number.isNaN(d.getTime()) ? 'Data indisponível' : horarioBR.format(d)
}
const diaHoje = () => {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date())
}
const prazoInfo = (texto, concluido = false) => {
  if (!texto) return { texto: 'Sem prazo', tom: 'neutral' }
  if (concluido) return { texto: `Prazo ${dataBR(texto)}`, tom: 'neutral' }
  const hoje = diaHoje()
  const utc = d => Date.parse(`${d}T12:00:00Z`)
  const dif = Math.round((utc(String(texto).slice(0, 10)) - utc(hoje)) / 86400000)
  if (!Number.isFinite(dif)) return { texto: dataBR(texto), tom: 'neutral' }
  if (dif < 0) return { texto: `Atrasado ${Math.abs(dif)} ${dif === -1 ? 'dia' : 'dias'}`, tom: 'danger' }
  if (dif === 0) return { texto: 'Vence hoje', tom: 'warning' }
  if (dif === 1) return { texto: 'Vence amanhã', tom: 'warning' }
  if (dif <= 3) return { texto: `Vence em ${dif} dias`, tom: 'warning' }
  return { texto: dataBR(texto), tom: 'neutral' }
}
const iniciais = nome => String(nome || '?').trim().split(/\s+/).slice(0, 2).map(p => p.charAt(0)).join('').toUpperCase()
const normaliza = valor => String(valor ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('pt-BR')
const classeStatus = status => {
  if (status === 'Concluído' || status === 'Finalizado' || status === 'Aprovado') return 'done'
  if (status === 'Aguardando ciência') return 'new'
  if (status === 'Aguardando fiscalização' || status === 'Aguardando validação') return 'review'
  return 'progress'
}

function SIcon({ nome, size = 18 }) {
  const props = { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true }
  const p = {
    plus: <><path d="M12 5v14M5 12h14"/></>,
    refresh: <><path d="M20 11a8 8 0 0 0-14.6-4.5L3 9m0-5v5h5M4 13a8 8 0 0 0 14.6 4.5L21 15m0 5v-5h-5"/></>,
    search: <><circle cx="10.8" cy="10.8" r="6.5"/><path d="m16 16 5 5"/></>,
    close: <><path d="M18 6 6 18M6 6l12 12"/></>,
    bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/></>,
    calendar: <><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l4 2"/></>,
    check: <><path d="M20 6 9 17l-5-5"/></>,
    checkCircle: <><circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/></>,
    alert: <><path d="M12 3 2 20h20L12 3Z"/><path d="M12 9v5M12 17h.01"/></>,
    layers: <><path d="m12 3 9 5-9 5-9-5 9-5ZM3 12l9 5 9-5M3 16l9 5 9-5"/></>,
    users: <><circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2M17 5a3 3 0 0 1 0 6M17 14a5 5 0 0 1 4 5v1"/></>,
    clipboard: <><rect x="5" y="4" width="14" height="17" rx="2"/><rect x="9" y="2" width="6" height="4" rx="1"/><path d="M9 11h6M9 15h6"/></>,
    arrow: <><path d="m9 18 6-6-6-6"/></>,
    chevron: <path d="m6 9 6 6 6-6"/>,
    back: <><path d="m15 18-6-6 6-6"/></>,
    filter: <><path d="M4 7h16M7 12h10M10 17h4"/></>,
    spark: <><path d="m12 3 1.9 6.1L20 11l-6.1 1.9L12 19l-1.9-6.1L4 11l6.1-1.9L12 3Z"/></>,
    info: <><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/></>,
    camera: <><path d="M4 7h4l2-3h4l2 3h4v13H4V7Z"/><circle cx="12" cy="13" r="3.5"/></>,
  }
  return <svg {...props}>{p[nome] || p.info}</svg>
}


const FOTOS_TIPO = {antes:'Antes',durante:'Durante',depois:'Depois',fiscalizacao:'Fiscalização'}
const MAX_UPLOAD = 4 * 1024 * 1024
function validarArquivos(arquivos) {
  const todos = Array.from(arquivos || [])
  if (todos.some(f => !['image/jpeg', 'image/png', 'image/webp'].includes(f.type) || f.size > MAX_UPLOAD || f.size === 0)) {
    throw new Error('Selecione fotos JPG, PNG ou WebP de até 4 MB cada.')
  }
  return todos
}

function GradeFotos({ fotos, apiUrl, token, servicoId }) {
  // Downloads protegidos apenas quando a grade entra proxima da area visivel.
  // Limite de 3 fotos em paralelo para nao bloquear outras funcoes do app.
  const [resultado, setResultado] = useState({ chave: '', links: {} })
  const [visivel, setVisivel] = useState(false)
  const alvoRef = useRef(null)
  const ids = fotos.map(f => f.id).join(',')
  const chaveAtual = JSON.stringify([apiUrl, token, servicoId, ids])
  const links = resultado.chave === chaveAtual ? resultado.links : {}

  useEffect(() => {
    if (!fotos.length || !alvoRef.current) return
    if (typeof IntersectionObserver === 'undefined') {
      queueMicrotask(() => setVisivel(true))
      return
    }
    const observer = new IntersectionObserver(entradas => {
      if (entradas.some(item => item.isIntersecting)) {
        setVisivel(true)
        observer.disconnect()
      }
    }, { rootMargin: '250px' })
    observer.observe(alvoRef.current)
    return () => observer.disconnect()
  }, [ids, fotos.length])

  useEffect(() => {
    if (!visivel || !servicoId || !ids || !token) return
    const controller = new AbortController()
    const gerados = []
    let indice = 0
    async function baixarFotos() {
      while (!controller.signal.aborted && indice < fotos.length) {
        const f = fotos[indice++]
        try {
          const resposta = await fetch(`${apiUrl}/servicos/${servicoId}/fotos/${f.id}`, {
            headers: { Authorization: `Bearer ${token}` },
            signal: controller.signal, cache: 'no-store',
          })
          if (!resposta.ok || controller.signal.aborted) continue
          const url = URL.createObjectURL(await resposta.blob())
          gerados.push(url)
          if (controller.signal.aborted) continue
          setResultado(anterior => ({
            chave: chaveAtual,
            links: { ...(anterior.chave === chaveAtual ? anterior.links : {}), [f.id]: url },
          }))
        } catch {
          // Uma fotografia com falha nao impede carregar as demais.
        }
      }
    }
    void Promise.all(Array.from({ length: Math.min(3, fotos.length) }, () => baixarFotos()))
    return () => {
      controller.abort()
      gerados.forEach(url => URL.revokeObjectURL(url))
    }
  }, [visivel, fotos, ids, chaveAtual, servicoId, apiUrl, token])
  if (!fotos.length) return <p className="hs-v5-empty">Nenhuma foto anexada a este serviço.</p>
  return <div className="hs-v5-photo-grid" ref={alvoRef}>{fotos.map(f => <a key={f.id} href={links[f.id] || undefined} target="_blank" rel="noreferrer" className="hs-v5-photo-card" onClick={e => { if (!links[f.id]) e.preventDefault() }} title="Abrir fotografia">
    <span className="hs-v5-photo-thumb">{links[f.id] ? <img src={links[f.id]} loading="lazy" alt={f.legenda || `Foto de ${FOTOS_TIPO[f.etapa] || f.etapa}`}/> : <SIcon nome="camera" size={24}/>}</span>
    <span className="hs-v5-photo-meta"><strong>{FOTOS_TIPO[f.etapa] || f.etapa}</strong><small>{f.autor} · {dataBR(f.criada_em)}</small>{f.legenda && <span>{f.legenda}</span>}</span>
  </a>)}</div>
}


// Cabecalhos acessiveis: cada painel abre apenas quando solicitado.
function SecaoRecolhivel({ id, titulo, resumo, icone, aberta, onAlternar, children, destaque = false }) {
  return <section className={`hs-v6-fold ${destaque ? 'hs-v6-fold-main' : ''} ${aberta ? 'is-open' : ''}`}>
    <h4 className="hs-v6-fold-heading">
      <button type="button" className="hs-v6-fold-toggle" aria-expanded={aberta} aria-controls={id} onClick={onAlternar}>
        <span className="hs-v6-fold-icon"><SIcon nome={icone} size={17}/></span>
        <span className="hs-v6-fold-copy"><strong>{titulo}</strong>{resumo && <small>{resumo}</small>}</span>
        <span className="hs-v6-fold-chevron"><SIcon nome="chevron" size={18}/></span>
      </button>
    </h4>
    {aberta && <div id={id} className="hs-v6-fold-content">{children}</div>}
  </section>
}

function Etiqueta({ status }) { return <span className={`hs-v3-status hs-v3-${classeStatus(status)}`}>{status || 'Indefinido'}</span> }
function Avatar({ nome }) { return <span className="hs-v3-avatar" aria-hidden="true">{iniciais(nome)}</span> }

export default function CentralServicos({ apiUrl, usuario, condominios = [], cacheRef, linkServicoId = null, onLinkConcluido, onAvisosLidos, onAvisosAlterados }) {
  const gestor = usuario?.perfil === 'Controladoria'
  const token = usuario?.token
  const [servicos, setServicos] = useState([])
  const [pessoas, setPessoas] = useState([])
  const [avisos, setAvisos] = useState([])
  const [selecionado, setSelecionado] = useState(null)
  const [secoesAbertas, setSecoesAbertas] = useState({
    acao: true, detalhes: false, equipe: false, fotos: false, historico: false,
  })
  const [historico, setHistorico] = useState([])
  const [fotos, setFotos] = useState([])
  const [fotosCriacao, setFotosCriacao] = useState([])
  const [fotosEnvio, setFotosEnvio] = useState([])
  const [etapaFoto, setEtapaFoto] = useState('durante')
  const [legendaFoto, setLegendaFoto] = useState('')
  const [enviandoFotos, setEnviandoFotos] = useState(false)
  const [erroFoto, setErroFoto] = useState('')
  const [form, setForm] = useState(NOVO)
  const [novoAberto, setNovoAberto] = useState(false)
  const [pesquisaExec, setPesquisaExec] = useState('')
  const [pesquisaFiscal, setPesquisaFiscal] = useState('')
  const [textoAcao, setTextoAcao] = useState('')
  const [fotoConclusaoZelador, setFotoConclusaoZelador] = useState(null)
  const [erroAcao, setErroAcao] = useState('')
  const [filtro, setFiltro] = useState('todos')
  const [ordem, setOrdem] = useState('recentes')
  const [busca, setBusca] = useState('')
  const [carregando, setCarregando] = useState(true)
  const [abrindoServicoId, setAbrindoServicoId] = useState(null)
  const [falhaLink, setFalhaLink] = useState(false)
  const [tentativaLink, setTentativaLink] = useState(0)
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState('')
  // Mensagem de link protegido não pode desaparecer quando o refresh
  // de tarefas termina logo após um 403/404 (corrida de requisições).
  const [erroLink, setErroLink] = useState('')
  const [erroForm, setErroForm] = useState('')
  const [mensagem, setMensagem] = useState('')
  const [mostraAvisos, setMostraAvisos] = useState(false)
  const modalRef = useRef(null)
  const abrirRef = useRef(null)
  const ultimaRequisicao = useRef(0)
  const ultimaAbertura = useRef(0)
  const gavetaRef = useRef(null)
  const focoAnteriorGaveta = useRef(null)
  const prefetchTimerRef = useRef(null)
  const selecionadoIdRef = useRef(null)
  const revisaoAcaoRef = useRef(0)

  const requisitar = useCallback(async (caminho, opcoes = {}) => {
    const resposta = await fetch(`${apiUrl}${caminho}`, {
      ...opcoes, cache: 'no-store',
      headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json', ...opcoes.headers },
    })
    if (!resposta.ok) {
      let detalhe = `Não foi possível concluir a operação (${resposta.status}).`
      try { const json = await resposta.json(); detalhe = json.detail || detalhe } catch { /* erro sem JSON */ }
      throw new Error(typeof detalhe === 'string' ? detalhe : JSON.stringify(detalhe))
    }
    return resposta.json()
  }, [apiUrl, token])

  const atualizar = useCallback(async (silencioso = false) => {
    if (!token) return
    const chave = ++ultimaRequisicao.current
    if (!silencioso && !lerPainelServicos(cacheRef.current, token)) setCarregando(true)
    try {
      // Uma unica requisicao autenticada para lista, avisos e responsaveis.
      const dados = await buscarPainelServicos(cacheRef.current, apiUrl, token, { forcar: true })
      if (chave !== ultimaRequisicao.current) return
      setServicos(dados.servicos)
      setAvisos(dados.notificacoes)
      if (gestor) setPessoas(dados.responsaveis)
      // O painel pode chegar atrasado; preservar a etapa mais recente, inclusive os botoes de acao.
      // A ausencia do servico continua revogando o detalhe por seguranca.
      setSelecionado(anterior => anterior
        ? escolherServicoMaisAtual(anterior, dados.servicos.find(s => s.id === anterior.id) || null)
        : null)
      setErro('')
    } catch {
      if (chave === ultimaRequisicao.current) {
        // Nao manter dados de acesso revogado ou sessoes antigas no navegador.
        limparCacheServicos(cacheRef.current)
        setServicos([])
        setAvisos([])
        setPessoas([])
        setSelecionado(null)
        selecionadoIdRef.current = null
        setHistorico([])
        setFotos([])
        setErro('Não foi possível confirmar suas permissões e atualizar os serviços. Tente novamente.')
      }
    } finally {
      if (chave === ultimaRequisicao.current) setCarregando(false)
    }
  }, [token, gestor, apiUrl, cacheRef])

  const atualizarNoEfeito = useEffectEvent((silencioso = false) => {
    if (!silencioso || (!salvando && !enviandoFotos && !carregando)) return atualizar(silencioso)
  })
  useEffect(() => {
    // Ao voltar para a aba, o cache da sessao mostra a lista imediatamente.
    // Nao limpamos dados sincronamente em useEffect para evitar render em cascata.
    let ativo = true
    let emCurso = false
    const sincronizar = async (silencioso = true) => {
      if (!ativo || emCurso || (silencioso && document.visibilityState !== 'visible')) return
      emCurso = true
      try { await atualizarNoEfeito(silencioso) } finally { emCurso = false }
    }
    const aoRetornar = () => sincronizar()
    queueMicrotask(() => sincronizar(false))
    const timer = setInterval(aoRetornar, 20000)
    window.addEventListener('focus', aoRetornar)
    window.addEventListener('haize-servicos-sincronizar-v1', aoRetornar)
    document.addEventListener('visibilitychange', aoRetornar)
    const ref = ultimaRequisicao
    return () => { ativo = false; ref.current++; clearInterval(timer); window.removeEventListener('focus', aoRetornar); window.removeEventListener('haize-servicos-sincronizar-v1', aoRetornar); document.removeEventListener('visibilitychange', aoRetornar) }
  }, [atualizar])

  // Abertura direta após login: sempre consulta o endpoint protegido de detalhes.
  function iniciarSecoes() {
    setSecoesAbertas({ acao: true, detalhes: false, equipe: false, fotos: false, historico: false })
  }

  async function abrirServico(s) {
    setErroAcao('')
    selecionadoIdRef.current = s.id
    iniciarSecoes()
    setSelecionado(s); setHistorico([]); setFotos([]); setFotosEnvio([]); setEtapaFoto('durante'); setLegendaFoto(''); setErroFoto(''); setFotoConclusaoZelador(null); setTextoAcao(''); setErro(''); setMensagem('')
    const pendentes = avisos.filter(a => a.servico_id === s.id && !a.lida)
    if (pendentes.length) {
      // A leitura é por usuário; o backend nunca altera avisos de terceiros.
      const resultados = await Promise.allSettled(pendentes.map(a => requisitar(`/servicos/notificacoes/${a.id}/ler`, { method: 'POST' })))
      const lidos = new Set(pendentes.filter((_, i) => resultados[i].status === 'fulfilled').map(a => a.id))
      setAvisos(anterior => anterior.map(a => lidos.has(a.id) ? { ...a, lida: true } : a))
      if (lidos.size) { onAvisosLidos?.([...lidos]); onAvisosAlterados?.(); await atualizar(true) }
    }
  }

  const abrirServicoDoEfeito = useEffectEvent(visao => {
    abrirServico(visao.servico)
    setHistorico(visao.historico)
    setFotos(visao.fotos)
  })
  useEffect(() => {
    if (!linkServicoId || !token || carregando) return
    const controller = new AbortController()
    const abrirLink = async () => {
      try {
        const resposta = await fetch(`${apiUrl}/servicos/${linkServicoId}/visao`, {
          headers: { Authorization: `Bearer ${token}` }, signal: controller.signal, cache: 'no-store',
        })
        if (controller.signal.aborted) return
        if (resposta.status === 401) return // Mantém o link para uma nova autenticação.
        if (resposta.status === 403 || resposta.status === 404) {
          setFalhaLink(false)
          setErroLink('A tarefa do link não existe ou não está disponível para seu perfil.')
          onLinkConcluido?.(linkServicoId)
          return
        }
        if (!resposta.ok) {
          setFalhaLink(true)
          setErroLink('O servidor está temporariamente indisponível. Tente abrir o link novamente.')
          return
        }
        const visao = await resposta.json()
        if (controller.signal.aborted) return
        if (!visao?.servico || !Array.isArray(visao.historico) || !Array.isArray(visao.fotos)) throw new Error('Resposta inválida')
        setFalhaLink(false)
        setErroLink('')
        focoAnteriorGaveta.current = document.activeElement
        abrirServicoDoEfeito(visao)
        onLinkConcluido?.(linkServicoId)
      } catch {
        if (!controller.signal.aborted) {
          setFalhaLink(true)
          setErroLink('Falha de conexão ao abrir a tarefa. Verifique sua rede e tente novamente.')
        }
      }
    }
    abrirLink()
    return () => { controller.abort() }
  }, [linkServicoId, token, carregando, apiUrl, onLinkConcluido, tentativaLink])

  useEffect(() => {
    if (!novoAberto) return
    const anterior = document.activeElement
    const tecla = e => {
      // Escape nao descarta um formulario parcialmente preenchido.
      if (e.key === 'Escape') { e.preventDefault(); return }
      if (e.key !== 'Tab' || !modalRef.current) return
      const focaveis = [...modalRef.current.querySelectorAll('button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled)')]
      if (!focaveis.length) return
      const primeiro = focaveis[0], ultimo = focaveis[focaveis.length - 1]
      if (e.shiftKey && document.activeElement === primeiro) { e.preventDefault(); ultimo.focus() }
      else if (!e.shiftKey && document.activeElement === ultimo) { e.preventDefault(); primeiro.focus() }
    }
    document.addEventListener('keydown', tecla)
    document.body.style.overflow = 'hidden'
    const primeiroCampo = modalRef.current?.querySelector('input[name="titulo"]')
    primeiroCampo?.focus()
    return () => { document.removeEventListener('keydown', tecla); document.body.style.overflow = ''; anterior?.focus?.() }
  }, [novoAberto, salvando])

  // A ficha completa abre em uma gaveta: mantém a lista legível até em notebooks.
  useEffect(() => {
    if (!selecionado) return
    const retorno = focoAnteriorGaveta.current
    const overflowAnterior = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const fechar = e => {
      if (e.key === 'Escape') { e.preventDefault(); return }
      if (e.key !== 'Tab' || !gavetaRef.current) return
      const elementos = [...gavetaRef.current.querySelectorAll('button:not(:disabled), input:not(:disabled), textarea:not(:disabled), select:not(:disabled), a[href]')]
      if (!elementos.length) return
      const primeiro = elementos[0], ultimo = elementos[elementos.length - 1]
      if (e.shiftKey && document.activeElement === primeiro) { e.preventDefault(); ultimo.focus() }
      else if (!e.shiftKey && document.activeElement === ultimo) { e.preventDefault(); primeiro.focus() }
    }
    document.addEventListener('keydown', fechar)
    gavetaRef.current?.querySelector('[data-fechar-detalhe]')?.focus()
    return () => {
      document.removeEventListener('keydown', fechar)
      document.body.style.overflow = overflowAnterior
      retorno?.focus?.()
    }
  }, [selecionado])

  function alternarSecao(chave) {
    setSecoesAbertas(anteriores => ({ ...anteriores, [chave]: !anteriores[chave] }))
  }
  function fecharDetalhe() {
    ultimaAbertura.current += 1
    selecionadoIdRef.current = null
    setSelecionado(null)
    setHistorico([])
    setFotos([])
    setFotoConclusaoZelador(null)
  }
  function anteciparDetalhe(id) {
    clearTimeout(prefetchTimerRef.current)
    prefetchTimerRef.current = setTimeout(() => {
      buscarVisaoServico(cacheRef.current, apiUrl, token, id).catch(() => {})
    }, 160)
  }
  function cancelarAntecipacao() {
    clearTimeout(prefetchTimerRef.current)
  }
  useEffect(() => () => clearTimeout(prefetchTimerRef.current), [])

  async function mostrarDetalhe(item) {
    if (!item?.id || abrindoServicoId !== null) return
    // Mostra apenas dados cuja permissao foi verificada na API.
    // O prefetch em voo eh compartilhado com o clique.
    const tentativa = ++ultimaAbertura.current
    focoAnteriorGaveta.current = document.activeElement
    setAbrindoServicoId(item.id)
    try {
      const visao = await buscarVisaoServico(cacheRef.current, apiUrl, token, item.id)
      if (tentativa !== ultimaAbertura.current) return
      abrirServico(visao.servico)
      setHistorico(visao.historico)
      setFotos(visao.fotos)
    } catch {
      if (tentativa !== ultimaAbertura.current) return
      setErro('Não foi possível abrir esta tarefa. Ela pode ter sido alterada ou seu acesso revogado.')
      // Se a permissao mudou, remova o cache e confira novamente o acesso.
      invalidarCacheServicos(cacheRef.current)
      atualizar(true)
    } finally {
      if (tentativa === ultimaAbertura.current) setAbrindoServicoId(null)
    }
  }

  const candidatos = useMemo(() => form.condominio_id ? pessoas.filter(p => p.perfil !== 'Checklist' || Number(p.condominio_id) === Number(form.condominio_id)) : [], [pessoas, form.condominio_id])
  const candidatosExec = useMemo(() => candidatos.filter(p => normaliza(`${p.nome} ${p.perfil}`).includes(normaliza(pesquisaExec))), [candidatos, pesquisaExec])
  const candidatosFiscal = useMemo(() => candidatos.filter(p => normaliza(`${p.nome} ${p.perfil}`).includes(normaliza(pesquisaFiscal))), [candidatos, pesquisaFiscal])
  const nomePorId = useMemo(() => new Map(pessoas.map(p => [p.id, p.nome])), [pessoas])

  const filtrados = useMemo(() => {
    const termo = normaliza(busca.trim())
    const itens = servicos.filter(s => {
      if (filtro === 'atrasados' && !s.atrasado) return false
      if (filtro === 'abertos' && s.status === 'Concluído') return false
      if (filtro === 'concluidos' && s.status !== 'Concluído') return false
      if (filtro === 'revisao' && !['Aguardando fiscalização', 'Aguardando validação'].includes(s.status)) return false
      const nomes = [...(s.executores || []), ...(s.fiscalizadores || [])].map(p => p.nome).join(' ')
      return !termo || normaliza(`${s.id} ${s.titulo} ${s.condominio} ${s.descricao} ${s.criador} ${nomes}`).includes(termo)
    })
    return [...itens].sort((a, b) => {
      if (ordem === 'prazo') return (a.prazo || '9999').localeCompare(b.prazo || '9999') || b.id - a.id
      if (ordem === 'prioridade') return (ACENTOS[b.prioridade] || 0) - (ACENTOS[a.prioridade] || 0) || b.id - a.id
      if (ordem === 'antigos') return a.id - b.id
      return b.id - a.id
    })
  }, [servicos, filtro, busca, ordem])

  const abertos = servicos.filter(s => s.status !== 'Concluído').length
  const atrasados = servicos.filter(s => s.atrasado).length
  const revisao = servicos.filter(s => ['Aguardando fiscalização', 'Aguardando validação'].includes(s.status)).length
  const naoLidas = avisos.filter(a => !a.lida)
  const acoes = selecionado?.acoes_disponiveis || []
  const fotoObrigatoriaZelador = usuario?.perfil === 'Checklist' && acoes.includes('concluir')
  const concluidos = selecionado?.executores?.filter(p => p.status === 'Finalizado').length || 0
  const totalExec = selecionado?.executores?.length || 0

  function abrirModal() { setFotosCriacao([]); setForm({ ...NOVO, executores_ids: [], fiscalizadores_ids: [] }); setPesquisaExec(''); setPesquisaFiscal(''); setErroForm(''); setMensagem(''); setNovoAberto(true) }
  function fecharModal() { if (!salvando) { setNovoAberto(false); setErroForm('') } }
  function alterarForm(campo, valor) { setForm(anterior => ({ ...anterior, [campo]: valor })); if (erroForm) setErroForm('') }
  function alternarParticipante(campo, id) {
    setForm(anterior => ({ ...anterior, [campo]: anterior[campo].includes(id) ? anterior[campo].filter(p => p !== id) : [...anterior[campo], id] }))
    if (erroForm) setErroForm('')
  }


  async function enviarImagem(id, arquivo, etapa, legenda = '') {
    const corpo = new FormData()
    corpo.append('foto', arquivo)
    corpo.append('etapa', etapa)
    corpo.append('legenda', legenda)
    const resposta = await fetch(`${apiUrl}/servicos/${id}/fotos`, {
      method:'POST', headers:{Authorization:`Bearer ${token}`}, body:corpo, cache:'no-store',
    })
    if (!resposta.ok) {
      let motivo = `Não foi possível enviar ${arquivo.name} (${resposta.status}).`
      try { const j = await resposta.json(); motivo = j.detail || motivo } catch { /* sem JSON */ }
      throw new Error(motivo)
    }
    return resposta.json()
  }

  // Atualiza documentos e histórico em segundo plano, sempre com o acesso
  // confirmado no servidor e sem misturar dados de outra tarefa.
  async function atualizarFichaEmSegundoPlano(id) {
    const revisaoNaConsulta = revisaoAcaoRef.current
    try {
      const visao = await buscarVisaoServico(cacheRef.current, apiUrl, token, id, { forcar: true })
      // Uma resposta iniciada antes da acao nao pode apagar a etapa confirmada.
      if (selecionadoIdRef.current !== id || revisaoNaConsulta !== revisaoAcaoRef.current) return
      setSelecionado(anterior => anterior?.id === id
        ? escolherServicoMaisAtual(anterior, visao.servico) : anterior)
      setHistorico(visao.historico)
      setFotos(visao.fotos)
    } catch {
      if (selecionadoIdRef.current === id && revisaoNaConsulta === revisaoAcaoRef.current) {
        setErroFoto('Não foi possível atualizar os documentos desta tarefa. Use Atualizar para tentar novamente.')
      }
    }
  }

  async function adicionarFotos() {
    if (!selecionado || !fotosEnvio.length || enviandoFotos) return
    const id = selecionado.id
    setEnviandoFotos(true); setErroFoto('')
    let quantidade = 0
    try {
      for (const arquivo of fotosEnvio) {
        await enviarImagem(id, arquivo, etapaFoto, legendaFoto.trim())
        quantidade++
      }
      setFotosEnvio([]); setLegendaFoto('')
      setMensagem(`${quantidade} foto(s) adicionada(s) ao histórico do serviço.`)
    } catch(e) {
      setErroFoto(`${quantidade} foto(s) enviadas. ${e.message}`)
    } finally {
      setEnviandoFotos(false)
      invalidarCacheServicos(cacheRef.current)
      void atualizarFichaEmSegundoPlano(id)
    }
  }

  async function criar(e) {
    e.preventDefault(); if (salvando) return
    if (form.titulo.trim().length < 4 || form.descricao.trim().length < 5) { setErroForm('Preencha o título e a descrição com detalhes suficientes.'); return }
    if (!form.condominio_id) { setErroForm('Selecione o condomínio.'); return }
    if (!form.executores_ids.length) { setErroForm('Escolha pelo menos um executor.'); return }
    if (!form.prazo) { setErroForm('Informe o prazo do serviço.'); return }
    if (form.prazo < diaHoje()) { setErroForm('O prazo não pode estar no passado.'); return }
    setSalvando(true); setErroForm(''); setErro('')
    let criado = null
    try {
      const dados = { ...form, titulo: form.titulo.trim(), descricao: form.descricao.trim(), condominio_id: Number(form.condominio_id) }
      criado = await requisitar('/servicos', { method: 'POST', body: JSON.stringify(dados) })
      // A API confirmou o commit: a nova tarefa aparece imediatamente.
      ultimaRequisicao.current++
      invalidarCacheServicos(cacheRef.current)
      setServicos(prev => [criado, ...prev.filter(s => s.id !== criado.id)])
      setNovoAberto(false)
      setMensagem('Serviço criado! Os participantes receberam avisos internos na Controladoria.')
      selecionadoIdRef.current = criado.id
      iniciarSecoes()
      setSelecionado(criado)
      setHistorico([]); setFotos([])
      setFotosEnvio([])
      setEtapaFoto('durante'); setTextoAcao('')
      onAvisosAlterados?.()

      let enviadas = 0
      let falhaFoto = ''
      for (const arquivo of fotosCriacao) {
        try { await enviarImagem(criado.id, arquivo, 'antes'); enviadas++ }
        catch (erroEnvio) { falhaFoto = erroEnvio.message; break }
      }
      setFotosCriacao([])
      if (falhaFoto) setErro(`Serviço #${criado.id} foi criado, mas somente ${enviadas} foto(s) enviadas. ${falhaFoto}`)
      else if (enviadas) setMensagem(`Serviço criado com ${enviadas} foto(s) anexadas. Avisos internos enviados.`)
      // Não bloquear o usuário aguardando uma listagem completa nem histórico.
      void atualizarFichaEmSegundoPlano(criado.id)
      void atualizar(true)
    } catch (e) {
      if (!criado) setErroForm(e.message || 'Não foi possível criar o serviço.')
    } finally { setSalvando(false) }
  }

  async function executar(acao) {
    if (!selecionado || salvando || enviandoFotos) return
    const envioZelador = acao === 'concluir' && usuario?.perfil === 'Checklist'
    if (envioZelador && !fotoConclusaoZelador && !selecionado.foto_conclusao_ok) {
      setErroAcao('Para concluir sua etapa, tire ou selecione uma foto do serviço realizado. O texto é opcional.')
      return
    }
    if ((['concluir_validar', 'devolver'].includes(acao) ||
      (acao === 'concluir' && !envioZelador)) && textoAcao.trim().length < 10) {
      setErroAcao('Descreva o resultado ou motivo com pelo menos 10 caracteres.'); return
    }
    setSalvando(true); setErro(''); setErroAcao(''); setMensagem('')
    try {
      const id = selecionado.id
      if (envioZelador) {
        const atual = await requisitar(`/servicos/${id}`)
        if (!atual.acoes_disponiveis?.includes('concluir')) {
          throw new Error('A etapa mudou. Confira a situação atual.')
        }
        if (!atual.foto_conclusao_ok) {
          if (!fotoConclusaoZelador) {
            throw new Error('Selecione a foto obrigatória.')
          }
          await enviarImagem(id, fotoConclusaoZelador, 'depois')
        }
        setFotoConclusaoZelador(null)
      }
      const atualizado = await requisitar(`/servicos/${id}/acoes`, { method: 'POST', body: JSON.stringify({ acao, observacao: textoAcao.trim() }) })
      // Invalida consultas de ficha iniciadas antes da confirmacao do banco.
      revisaoAcaoRef.current += 1
      // Só muda o status depois da confirmação do banco.
      ultimaRequisicao.current++
      invalidarCacheServicos(cacheRef.current)
      setServicos(prev => prev.map(s => s.id === id ? atualizado : s))
      if (selecionadoIdRef.current === id) setSelecionado(atualizado)
      // O backend ja resolveu os avisos anteriores desta tarefa na mesma
      // transacao da acao. Nao esperar a proxima consulta do painel.
      setTextoAcao('')
      setMensagem(envioZelador
        ? 'Etapa concluída com foto anexada. Observação e histórico preservados.'
        : acao === 'concluir_validar'
        ? 'Execução concluída e serviço validado pela Controladoria. Os dois registros foram salvos no histórico.'
        : acao === 'validar' && atualizado.status === 'Concluído'
          ? 'Fiscalização e validação concluídas. Serviço encerrado e histórico atualizado.'
          : 'Atualização registrada no histórico do serviço.')
      // Novas tarefas/avisos podem chegar na próxima consulta, sem travar botões.
      onAvisosAlterados?.(atualizado)
      void atualizarFichaEmSegundoPlano(id)
      void atualizar(true)
    } catch (e) {
      setErroAcao(e.message || 'Não foi possível registrar a ação.')
      if (selecionado?.id) void atualizarFichaEmSegundoPlano(selecionado.id)
      void atualizar(true)
    } finally { setSalvando(false) }
  }

  return <section className="haize-servicos hs-v3 hs-v4" aria-label="Central de Serviços">
    <header className="hs-v4-topbar">
      <div className="hs-v4-topbar-text"><span className="hs-v4-kicker">PAINEL OPERACIONAL</span><h2>Visão geral dos serviços</h2><p>Acompanhe responsáveis, prazos e validações em um único lugar.</p></div>
      <div className="hs-v4-topbar-actions"><button type="button" className="hs-v3-button hs-v3-button-light hs-v4-refresh" onClick={() => atualizar()} disabled={carregando || salvando} title="Atualizar informações"><SIcon nome="refresh" size={16}/><span>Atualizar</span></button>{gestor && <button type="button" ref={abrirRef} className="hs-v3-button hs-v3-button-primary" onClick={abrirModal}><SIcon nome="plus" size={18}/>Novo serviço</button>}</div>
    </header>

    <div className="hs-v4-overview" aria-label="Resumo dos serviços">
      {[
        {chave: 'todos', nome: 'Total', valor: servicos.length, sub: 'Serviços cadastrados', icone: 'layers'},
        {chave: 'abertos', nome: 'Em aberto', valor: abertos, sub: 'Em acompanhamento', icone: 'clock'},
        {chave: 'atrasados', nome: 'Atrasados', valor: atrasados, sub: 'Fora do prazo', icone: 'alert'},
        {chave: 'revisao', nome: 'Para validar', valor: revisao, sub: 'Aguardam conferência', icone: 'checkCircle'},
      ].map(k => <button type="button" key={k.chave} className={`hs-v4-summary ${filtro === k.chave ? 'is-active' : ''} ${k.chave === 'atrasados' && k.valor > 0 ? 'is-alert' : ''}`} onClick={() => setFiltro(k.chave)} aria-pressed={filtro === k.chave}>
        <span className="hs-v4-summary-label">{k.nome}<SIcon nome={k.icone} size={17}/></span><span className="hs-v4-summary-number">{k.valor}</span><span className="hs-v4-summary-sub">{k.sub}</span>
      </button>)}
    </div>

    {(erroLink || erro) && <div className="hs-v3-flash hs-v3-flash-error" role="alert"><SIcon nome="alert"/><span>{erroLink || erro}</span>{falhaLink && linkServicoId && <button type="button" onClick={() => { setFalhaLink(false); setErroLink(''); setTentativaLink(v => v + 1) }}>Tentar abrir novamente</button>}<button type="button" aria-label="Fechar mensagem" onClick={() => { setErro(''); setErroLink('') }}><SIcon nome="close" size={16}/></button></div>}
    {abrindoServicoId !== null && <p role="status" className="hs-v3-loading">Confirmando acesso ao serviço #{abrindoServicoId}...</p>}
    {mensagem && <div className="hs-v3-flash hs-v3-flash-ok" role="status"><SIcon nome="checkCircle"/><span>{mensagem}</span><button type="button" aria-label="Fechar mensagem" onClick={() => setMensagem('')}><SIcon nome="close" size={16}/></button></div>}

    {naoLidas.length > 0 && <div className={`hs-v4-notification ${mostraAvisos ? 'is-open' : ''}`}>
      <button type="button" className="hs-v4-notification-toggle" onClick={() => setMostraAvisos(v => !v)} aria-expanded={mostraAvisos} aria-controls="hs-v4-aviso-lista"><span className="hs-v4-notification-bell"><SIcon nome="bell" size={17}/></span><strong>{naoLidas.length} {naoLidas.length === 1 ? 'notificação pendente' : 'notificações pendentes'}</strong><span className="hs-v4-notification-hint">Veja o que precisa da sua atenção</span><span className="hs-v4-notification-action">{mostraAvisos ? 'Recolher' : 'Ver avisos'} <SIcon nome="arrow" size={15}/></span></button>
      {mostraAvisos && <div className="hs-v4-notification-items" id="hs-v4-aviso-lista">{naoLidas.slice(0, 8).map(aviso => <button type="button" key={aviso.id} onClick={() => { const item = servicos.find(s => s.id === aviso.servico_id); if (item) mostrarDetalhe(item); else setErro('Este serviço não está disponível para o seu perfil.') }}><SIcon nome="bell" size={15}/><span>{aviso.mensagem}<small>{dataBR(aviso.criada_em)}</small></span><SIcon nome="arrow" size={15}/></button>)}{naoLidas.length > 8 && <p>Exibindo os 8 avisos mais recentes de {naoLidas.length} pendências.</p>}</div>}
    </div>}

    <section className="hs-v4-board" aria-label="Lista de solicitações">
      <div className="hs-v4-board-title"><div><h3>Solicitações de serviço</h3><p>{filtrados.length} {filtrados.length === 1 ? 'serviço encontrado' : 'serviços encontrados'}</p></div><span className="hs-v4-board-count">{filtrados.length}</span></div>
      <div className="hs-v4-toolbar">
        <div className="hs-v3-searchbar hs-v4-query"><SIcon nome="search" size={18}/><input type="search" aria-label="Pesquisar serviços" value={busca} placeholder="Buscar serviço, condomínio ou pessoa..." onChange={e => setBusca(e.target.value)}/>{busca && <button type="button" aria-label="Limpar busca" onClick={() => setBusca('')}><SIcon nome="close" size={16}/></button>}</div>
        <label className="hs-v4-order"><SIcon nome="filter" size={16}/><select aria-label="Ordenação das solicitações" value={ordem} onChange={e => setOrdem(e.target.value)}><option value="recentes">Mais recentes</option><option value="prazo">Prazo mais próximo</option><option value="prioridade">Maior prioridade</option><option value="antigos">Mais antigos</option></select></label>
      </div>
      <div className="hs-v4-filterbar" aria-label="Filtrar serviços">{[['todos', 'Todos'], ['abertos', 'Em aberto'], ['atrasados', 'Atrasados'], ['revisao', 'Para validar'], ['concluidos', 'Concluídos']].map(([id, nome]) => <button key={id} type="button" className={filtro === id ? 'is-active' : ''} aria-pressed={filtro === id} onClick={() => setFiltro(id)}>{nome}</button>)}</div>
      <div className="hs-v4-table" role="list" aria-label="Serviços encontrados">
        <div className="hs-v4-table-heading" aria-hidden="true"><span>SERVIÇO</span><span>CONDOMÍNIO</span><span>EQUIPE</span><span>PRAZO</span><span>SITUAÇÃO</span><span></span></div>
        {carregando ? <div className="hs-v3-loading" role="status"><span className="hs-v3-spinner"/>Carregando serviços...</div> : filtrados.length === 0 ? <div className="hs-v3-zero"><span className="hs-v3-zero-icon"><SIcon nome="clipboard" size={26}/></span><h4>{servicos.length ? 'Nenhum serviço encontrado' : 'Nenhuma solicitação registrada'}</h4><p>{servicos.length ? 'Ajuste seus filtros para localizar a tarefa.' : gestor ? 'Crie o primeiro serviço para distribuir atividades e acompanhar prazos.' : 'Quando você receber uma tarefa, ela aparecerá aqui.'}</p>{servicos.length ? <button className="hs-v3-button hs-v3-button-light" type="button" onClick={() => { setFiltro('todos'); setBusca('') }}>Limpar filtros</button> : gestor && <button className="hs-v3-button hs-v3-button-primary" type="button" onClick={abrirModal}><SIcon nome="plus" size={16}/>Novo serviço</button>}</div> : filtrados.map(item => {
          const due = prazoInfo(item.prazo, item.status === 'Concluído')
          const listaExec = item.executores || []
          const nomesEquipe = listaExec.length ? listaExec.slice(0, 2).map(x => x.nome).join(', ') : item.responsavel || 'A definir'
          const extra = listaExec.length > 2 ? ` +${listaExec.length - 2}` : ''
          return <div role="listitem" key={item.id}><button type="button" className="hs-v4-taskrow" onMouseEnter={() => anteciparDetalhe(item.id)} onMouseLeave={cancelarAntecipacao} onFocus={() => anteciparDetalhe(item.id)} onBlur={cancelarAntecipacao} onClick={() => mostrarDetalhe(item)} aria-label={`Abrir serviço ${item.id}: ${item.titulo}`}>
            <span className="hs-v4-task-main"><span className="hs-v4-task-code"># {String(item.id).padStart(4, '0')} <span className={`hs-v3-tag hs-v3-priority-${normaliza(item.prioridade)}`}>{item.prioridade}</span></span><strong>{item.titulo}</strong><small className="hs-v4-inline-condo">{item.condominio}</small></span>
            <span className="hs-v4-task-condo">{item.condominio}</span>
            <span className="hs-v4-task-people"><SIcon nome="users" size={16}/><span>{nomesEquipe}{extra}<small>{item.fiscalizadores?.length ? `${item.fiscalizadores.length} fiscalização(ões)` : 'Sem fiscalização adicional'}</small></span></span>
            <span className={`hs-v4-task-due hs-v4-due-${due.tom}`}><SIcon nome="calendar" size={15}/>{due.texto}</span>
            <span className="hs-v4-task-state"><Etiqueta status={item.status}/></span>
            <span className="hs-v4-row-arrow"><SIcon nome="arrow" size={17}/></span>
          </button></div>
        })}
      </div>
      {!carregando && filtrados.length > 0 && <div className="hs-v4-board-footer"><span>{filtrados.length} {filtrados.length === 1 ? 'solicitação exibida' : 'solicitações exibidas'}</span><span>Selecione um serviço para ver detalhes e registrar ações.</span></div>}
    </section>

    {selecionado && <div className="hs-v4-drawer-layer">
      <div className="hs-v4-drawer-backdrop" aria-hidden="true"/>
      <aside className="hs-v4-drawer" role="dialog" aria-modal="true" aria-labelledby="hs-v4-drawer-title" ref={gavetaRef}>
        <div className="hs-v4-drawer-bar"><div><span className="hs-v4-drawer-eyebrow">DETALHES DA SOLICITAÇÃO</span><strong id="hs-v4-drawer-title">Serviço #{selecionado.id}</strong></div><button type="button" className="hs-v4-drawer-close" onClick={fecharDetalhe} data-fechar-detalhe aria-label="Fechar detalhes"><SIcon nome="close" size={19}/></button></div>
        <div className="hs-v3-detail-inner hs-v4-drawer-scroll hs-v6-drawer-scroll">
          <div className="hs-v6-task-summary">
            <div className="hs-v6-task-meta"><span className="hs-v3-task-id">SERVIÇO #{String(selecionado.id).padStart(4, '0')}</span><Etiqueta status={selecionado.status}/></div>
            <h3 className="hs-v3-detail-title">{selecionado.titulo}</h3>
            <div className="hs-v6-task-stats">
              <span><SIcon nome="layers" size={15}/>{selecionado.condominio}</span>
              <span className={selecionado.atrasado ? 'hs-v3-red' : ''}><SIcon nome="calendar" size={15}/>{dataBR(selecionado.prazo)}</span>
            </div>
          </div>
          <div className="hs-v6-fold-list">
            <SecaoRecolhivel id={`hs-v6-${selecionado.id}-acao`} icone="checkCircle" titulo="Próxima ação"
              resumo={acoes.length ? 'O que você precisa fazer agora' : 'Nenhuma ação pendente para seu perfil'}
              aberta={secoesAbertas.acao} onAlternar={() => alternarSecao('acao')} destaque>
              {acoes.length ? <section className="hs-v3-action">
                <div className="hs-v3-action-title"><SIcon nome="checkCircle" size={18}/><strong>Sua próxima ação</strong></div>
                <p>As atualizações são vinculadas ao seu usuário e ficam no histórico.</p>
                {fotoObrigatoriaZelador && <div className="hs-v8-evidencia-conclusao">
                  <strong><SIcon nome="camera" size={18}/> Foto de conclusão obrigatória</strong>
                  <p>Tire uma foto do serviço realizado ou escolha uma imagem. Ela será enviada como evidência da sua etapa.</p>
                  {selecionado.foto_conclusao_ok && !fotoConclusaoZelador
                    ? <p className="hs-v8-evidencia-ok" role="status">✓ Foto de conclusão desta etapa já registrada. Você pode finalizar.</p>
                    : <label htmlFor="hs-v8-foto-conclusao" className="hs-v5-upload-label">
                        <SIcon nome="camera" size={18}/>{fotoConclusaoZelador ? 'Trocar foto selecionada' : 'Tirar ou escolher foto'}
                      </label>}
                  <input id="hs-v8-foto-conclusao" type="file" accept="image/jpeg,image/png,image/webp"
                    aria-label="Foto obrigatória de conclusão do serviço" disabled={salvando || enviandoFotos}
                    onChange={e => {
                      try {
                        const escolhidas = validarArquivos(e.target.files)
                        setFotoConclusaoZelador(escolhidas[0] || null)
                        setErro('')
                      } catch (erroArquivo) { setErro(erroArquivo.message) }
                      e.target.value = ''
                    }}/>
                  {fotoConclusaoZelador && <div className="hs-v5-photo-selection"><span>
                    {fotoConclusaoZelador.name}
                    <button type="button" disabled={salvando} aria-label="Remover foto selecionada"
                      onClick={() => setFotoConclusaoZelador(null)}>×</button>
                  </span></div>}
                  <small>JPG, PNG ou WebP · máximo de 4 MB. O texto abaixo é opcional.</small>
                </div>}
                <label htmlFor="hs-v3-observacao">{fotoObrigatoriaZelador ? 'Observação ou resultado (opcional)' : 'Observação ou resultado'}</label>
                <textarea id="hs-v3-observacao" rows={3} maxLength={3000} value={textoAcao}
                  onChange={e => setTextoAcao(e.target.value)}
                  placeholder={fotoObrigatoriaZelador ? 'Se quiser, descreva o serviço realizado...' : 'Descreva o andamento, os resultados ou o motivo da devolução...'}/>
                {erroAcao && <p className="hs-v5-upload-error" role="alert">{erroAcao}</p>}
                <div className="hs-v3-action-buttons">{acoes.map(acao => <button key={acao} type="button"
                  className={`hs-v3-button ${acao === 'devolver' ? 'hs-v3-button-warn' : 'hs-v3-button-primary'}`}
                  onClick={() => executar(acao)} disabled={salvando || enviandoFotos}>
                  {salvando ? 'Salvando...' : acao === 'concluir' && fotoObrigatoriaZelador && fotoConclusaoZelador
                    ? 'Enviar foto e concluir minha etapa'
                    : acao === 'validar'
                      ? selecionado.fiscalizacao_final_controladoria ? 'Fiscalizar e encerrar serviço'
                        : selecionado.status === 'Aguardando validação' ? 'Encerrar serviço' : 'Aprovar fiscalização'
                      : NOMES_ACOES[acao] || acao}
                </button>)}</div>
                {acoes.some(acao => ['concluir_validar', 'devolver'].includes(acao) ||
                  (acao === 'concluir' && !fotoObrigatoriaZelador)) &&
                  <small>Ao concluir ou devolver, informe pelo menos 10 caracteres.</small>}
              </section> : <p className="hs-v6-empty-action">Nenhuma ação pendente neste momento. Você pode consultar os detalhes e o histórico do serviço.</p>}
            </SecaoRecolhivel>
            <SecaoRecolhivel id={`hs-v6-${selecionado.id}-detalhes`} icone="info" titulo="Detalhes do serviço"
              resumo="Descrição, prioridade e informações gerais"
              aberta={secoesAbertas.detalhes} onAlternar={() => alternarSecao('detalhes')}>
              <p className="hs-v3-detail-desc">{selecionado.descricao}</p>
          <div className="hs-v3-detail-info"><div><span>Condomínio</span><strong>{selecionado.condominio}</strong></div><div><span>Prioridade</span><strong><span className={`hs-v3-tag hs-v3-priority-${normaliza(selecionado.prioridade)}`}>{selecionado.prioridade}</span></strong></div><div><span>Prazo</span><strong className={selecionado.atrasado ? 'hs-v3-red' : ''}>{dataBR(selecionado.prazo)}</strong></div><div><span>Criado por</span><strong>{selecionado.criador}</strong></div></div>
            </SecaoRecolhivel>
            <SecaoRecolhivel id={`hs-v6-${selecionado.id}-equipe`} icone="users" titulo="Equipe e responsáveis"
              resumo={`${concluidos} de ${totalExec} executor(es) concluídos`}
              aberta={secoesAbertas.equipe} onAlternar={() => alternarSecao('equipe')}>
          {totalExec > 0 && <div className="hs-v3-execution-progress"><div className="hs-v3-progress-head"><span>Execução concluída</span><strong>{concluidos} de {totalExec}</strong></div><div className="hs-v3-progress-track" role="progressbar" aria-valuemin={0} aria-valuemax={totalExec} aria-valuenow={concluidos} aria-label="Etapas dos executores concluídas"><span style={{ width: `${100 * concluidos / totalExec}%` }}/></div></div>}
          <div className="hs-v3-team"><h5>Quem executa</h5>{(selecionado.executores || []).map(p => <div className="hs-v3-person" key={`e-${p.usuario_id}`}><Avatar nome={p.nome}/><span className="hs-v3-person-name">{p.nome}<small>Executor</small></span><Etiqueta status={p.status}/></div>)}<h5>Quem fiscaliza</h5>{selecionado.fiscalizadores?.length ? selecionado.fiscalizadores.map(p => <div className="hs-v3-person" key={`f-${p.usuario_id}`}><Avatar nome={p.nome}/><span className="hs-v3-person-name">{p.nome}<small>Fiscalizador</small></span><Etiqueta status={p.status}/></div>) : <p className="hs-v3-no-inspector">Sem fiscalizador designado. A validação final será realizada pela Controladoria.</p>}</div>
            </SecaoRecolhivel>
            <SecaoRecolhivel id={`hs-v6-${selecionado.id}-fotos`} icone="camera" titulo="Fotos e evidências"
              resumo={`${fotos.length} de 15 foto(s)`}
              aberta={secoesAbertas.fotos} onAlternar={() => alternarSecao('fotos')}>
          <section className="hs-v5-photo-section" aria-label="Fotos do serviço">
            <p className="hs-v5-photo-hint">Fotografias de antes, durante, depois e da fiscalização. Cada foto fica registrada com o autor e a data.</p>
            <GradeFotos key={selecionado.id} fotos={fotos} apiUrl={apiUrl} token={token} servicoId={selecionado.id}/>
            {selecionado.status !== 'Concluído' && <div className="hs-v5-photo-upload">
              <label htmlFor="hs-v5-etapa-foto">Etapa da fotografia</label>
              <select id="hs-v5-etapa-foto" value={etapaFoto} onChange={e=>setEtapaFoto(e.target.value)} disabled={enviandoFotos}>
                {Object.entries(FOTOS_TIPO).map(([v,n])=><option value={v} key={v}>{n}</option>)}
              </select>
              <label htmlFor="hs-v5-legenda-foto">Observação (opcional)</label>
              <input id="hs-v5-legenda-foto" maxLength={250} value={legendaFoto} onChange={e=>setLegendaFoto(e.target.value)} placeholder="Ex.: Reparo realizado na área comum" disabled={enviandoFotos}/>
              <label htmlFor="hs-v5-arquivos" className="hs-v5-upload-label"><SIcon nome="camera" size={18}/>Escolher fotos do celular ou computador</label>
              <input id="hs-v5-arquivos" type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={e => { try { const novos=validarArquivos(e.target.files); if (novos.length + fotosEnvio.length > 5) throw new Error('Selecione até 5 fotos por envio.'); setFotosEnvio(v=>[...v,...novos]); setErroFoto('') } catch (err) { setErroFoto(err.message) } e.target.value = '' }} disabled={enviandoFotos}/>
              {fotosEnvio.length > 0 && <div className="hs-v5-photo-selection">{fotosEnvio.map((f,i)=><span key={`${f.name}-${i}`}>{f.name}<button type="button" aria-label={`Remover ${f.name}`} onClick={()=>setFotosEnvio(p=>p.filter((_,k)=>k!==i))}>×</button></span>)}</div>}
              {erroFoto && <p className="hs-v5-upload-error" role="alert">{erroFoto}</p>}
              <button type="button" className="hs-v3-button hs-v3-button-primary hs-v5-photo-submit" disabled={enviandoFotos || !fotosEnvio.length || fotos.length+fotosEnvio.length>15} onClick={adicionarFotos}>{enviandoFotos ? 'Enviando fotos...' : `Anexar ${fotosEnvio.length || ''} foto(s)`}</button>
              <small>JPG, PNG e WebP · até 4 MB por foto · máximo de 15 por serviço, exceto evidência obrigatória de conclusão.</small>
            </div>}
          </section>
            </SecaoRecolhivel>
            <SecaoRecolhivel id={`hs-v6-${selecionado.id}-historico`} icone="clock" titulo="Histórico de atividades"
              resumo={`${historico.length} registro(s)`}
              aberta={secoesAbertas.historico} onAlternar={() => alternarSecao('historico')}>
              <ol className="hs-v3-timeline">{historico.length ? historico.map(ev => <li key={ev.id}><span className="hs-v3-timeline-dot"/><div><strong>{String(ev.acao || 'Atualização').replaceAll('_', ' ')}</strong><small>{ev.autor} · {dataBR(ev.data)}</small>{ev.observacao && <p>{ev.observacao}</p>}</div></li>) : <li className="hs-v3-timeline-empty">Nenhum evento encontrado.</li>}</ol>
            </SecaoRecolhivel>
          </div>
        </div>
      </aside>
    </div>}

    {novoAberto && <div className="hs-v3-modal-backdrop" ><form className="hs-v3-modal" ref={modalRef} onSubmit={criar} role="dialog" aria-modal="true" aria-labelledby="hs-v3-modal-title" noValidate>
      <div className="hs-v3-modal-top"><div><span className="hs-v3-eyebrow">NOVA DEMANDA</span><h3 id="hs-v3-modal-title">Criar solicitação de serviço</h3><p>Organize a execução e a fiscalização em uma única tarefa.</p></div></div>
      <div className="hs-v3-modal-body"><div className="hs-v3-form-block"><div className="hs-v3-form-step"><span>01</span><div><strong>Dados da solicitação</strong><small>Identifique o serviço, o condomínio e o prazo.</small></div></div>
        <div className="hs-v3-field"><label htmlFor="hs-v3-titulo">Título do serviço <em>*</em></label><input name="titulo" id="hs-v3-titulo" minLength={4} maxLength={180} required value={form.titulo} placeholder="Ex.: Verificar iluminação da garagem" onChange={e => alterarForm('titulo', e.target.value)}/></div>
        <div className="hs-v3-form-row"><div className="hs-v3-field"><label htmlFor="hs-v3-condominio">Condomínio <em>*</em></label><select id="hs-v3-condominio" required value={form.condominio_id} onChange={e => { setForm(f => ({ ...f, condominio_id: e.target.value, executores_ids: [], fiscalizadores_ids: [] })); setPesquisaExec(''); setPesquisaFiscal(''); setErroForm('') }}><option value="">Selecione o condomínio</option>{condominios.map(c => <option key={c.id} value={c.id}>{c.nome}</option>)}</select></div><div className="hs-v3-field"><label htmlFor="hs-v3-prazo">Prazo <em>*</em></label><input type="date" id="hs-v3-prazo" min={diaHoje()} value={form.prazo} onChange={e => alterarForm('prazo', e.target.value)} required/></div></div>
        <div className="hs-v3-field"><label htmlFor="hs-v3-prioridade">Prioridade</label><select id="hs-v3-prioridade" value={form.prioridade} onChange={e => alterarForm('prioridade', e.target.value)}><option>Baixa</option><option>Normal</option><option>Alta</option><option>Urgente</option></select></div>
        <div className="hs-v3-field"><label htmlFor="hs-v3-descricao">Descrição e orientações <em>*</em></label><textarea id="hs-v3-descricao" rows={4} minLength={5} maxLength={4000} required value={form.descricao} placeholder="Explique o que deve ser feito, o local e os critérios de conclusão." onChange={e => alterarForm('descricao', e.target.value)}/><small>Inclua instruções que evitem dúvidas e retrabalho.</small></div>
        <div className="hs-v5-create-photos"><label htmlFor="hs-v5-fotos-iniciais"><SIcon nome="camera" size={17}/> Fotos iniciais (opcional)</label><p>Mostre a situação antes do serviço. As fotos serão anexadas automaticamente após a criação.</p>
        <input id="hs-v5-fotos-iniciais" type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={e=>{try {const lista=validarArquivos(e.target.files); if(lista.length+fotosCriacao.length>5) throw new Error('Selecione até 5 fotos iniciais.'); setFotosCriacao(v=>[...v,...lista]);setErroForm('')}catch(err){setErroForm(err.message)} e.target.value=''}}/>
        {fotosCriacao.length>0 && <div className="hs-v5-photo-selection">{fotosCriacao.map((f,i)=><span key={`${f.name}-${i}`}>{f.name}<button type="button" aria-label={`Remover ${f.name}`} onClick={()=>setFotosCriacao(p=>p.filter((_,k)=>k!==i))}>×</button></span>)}</div>}
        <small>Até 5 fotos JPG, PNG ou WebP, com 4 MB cada.</small></div>
      </div>
      <div className="hs-v3-form-block"><div className="hs-v3-form-step"><span>02</span><div><strong>Execução</strong><small>Selecione quantas pessoas forem necessárias. Cada uma registra sua própria etapa.</small></div></div>
        <div className="hs-v3-select-head"><label htmlFor="hs-v3-busca-exec">Executores <em>*</em></label><strong>{form.executores_ids.length} selecionado(s)</strong></div><div className="hs-v3-searchbar hs-v3-people-search"><SIcon nome="search" size={16}/><input type="search" id="hs-v3-busca-exec" placeholder="Buscar colaborador ou zelador" value={pesquisaExec} onChange={e => setPesquisaExec(e.target.value)} disabled={!form.condominio_id}/></div>
        <div className="hs-v3-selected-people">{form.executores_ids.map(id => <button type="button" key={id} onClick={() => alternarParticipante('executores_ids', id)} title="Remover executor">{nomePorId.get(id) || `Usuário ${id}`} <SIcon nome="close" size={13}/></button>)}</div>
        <div className="hs-v3-people-list" role="group" aria-label="Escolher executores">{!form.condominio_id ? <p>Selecione um condomínio para ver os colaboradores disponíveis.</p> : candidatosExec.length === 0 ? <p>Nenhum colaborador encontrado.</p> : candidatosExec.map(p => <label key={p.id} className={`hs-v3-person-option ${form.executores_ids.includes(p.id) ? 'is-checked' : ''} ${form.fiscalizadores_ids.includes(p.id) ? 'is-disabled' : ''}`}><input type="checkbox" checked={form.executores_ids.includes(p.id)} disabled={form.fiscalizadores_ids.includes(p.id)} onChange={() => alternarParticipante('executores_ids', p.id)}/><Avatar nome={p.nome}/><span>{p.nome}<small>{p.perfil === 'Checklist' ? 'Zelador' : p.perfil}</small></span><SIcon nome="check" size={16}/></label>)}</div>
      </div>
      <div className="hs-v3-form-block"><div className="hs-v3-form-step"><span>03</span><div><strong>Fiscalização <small className="hs-v3-optional">Opcional</small></strong><small>Escolha quem irá conferir a execução, sem acumular o papel de executor.</small></div></div>
        <div className="hs-v3-select-head"><label htmlFor="hs-v3-busca-fiscal">Fiscalizadores</label><strong>{form.fiscalizadores_ids.length} selecionado(s)</strong></div><div className="hs-v3-searchbar hs-v3-people-search"><SIcon nome="search" size={16}/><input type="search" id="hs-v3-busca-fiscal" placeholder="Buscar fiscalizador" value={pesquisaFiscal} onChange={e => setPesquisaFiscal(e.target.value)} disabled={!form.condominio_id}/></div>
        <div className="hs-v3-selected-people">{form.fiscalizadores_ids.map(id => <button type="button" key={id} onClick={() => alternarParticipante('fiscalizadores_ids', id)} title="Remover fiscalizador">{nomePorId.get(id) || `Usuário ${id}`} <SIcon nome="close" size={13}/></button>)}</div>
        <div className="hs-v3-people-list" role="group" aria-label="Escolher fiscalizadores">{!form.condominio_id ? <p>Selecione um condomínio para ver os colaboradores disponíveis.</p> : candidatosFiscal.length === 0 ? <p>Nenhum colaborador encontrado.</p> : candidatosFiscal.map(p => <label key={p.id} className={`hs-v3-person-option ${form.fiscalizadores_ids.includes(p.id) ? 'is-checked' : ''} ${form.executores_ids.includes(p.id) ? 'is-disabled' : ''}`}><input type="checkbox" checked={form.fiscalizadores_ids.includes(p.id)} disabled={form.executores_ids.includes(p.id)} onChange={() => alternarParticipante('fiscalizadores_ids', p.id)}/><Avatar nome={p.nome}/><span>{p.nome}<small>{p.perfil === 'Checklist' ? 'Zelador' : p.perfil}</small></span><SIcon nome="check" size={16}/></label>)}</div>
      </div></div>
      <footer className="hs-v3-modal-footer">{erroForm && <div className="hs-v3-form-error" role="alert"><SIcon nome="alert" size={16}/>{erroForm}</div>}<div className="hs-v3-modal-footer-row"><p><SIcon nome="info" size={15}/>Avisos internos serão criados automaticamente. WhatsApp ainda não está ativado.</p><div><button type="button" className="hs-v3-button hs-v3-button-light" onClick={fecharModal} disabled={salvando}>Cancelar</button><button type="submit" className="hs-v3-button hs-v3-button-primary" disabled={salvando || !form.condominio_id || !form.executores_ids.length}>{salvando ? 'Salvando...' : `Criar serviço${form.executores_ids.length > 1 ? ` (${form.executores_ids.length} executores)` : ''}`}</button></div></div></footer>
    </form></div>}
  </section>
}
