// Cache de servicos somente em memoria. Dados nunca vao para storage.
// Isolamento estrito por token; invalida em mutacoes ou mudanca de sessao.
export function criarCacheServicos() {
  return { token: null, geracao: 0, painel: null, painelEm: 0, painelPendente: null,
    visoes: new Map(), visoesPendentes: new Map() }
}
export function limparCacheServicos(cache) {
  const geracao = (cache.geracao || 0) + 1
  Object.assign(cache, criarCacheServicos(), { geracao })
}
function garantirSessao(cache, token) {
  if (cache.token !== token) {
    limparCacheServicos(cache)
    cache.token = token
  }
}
export function lerPainelServicos(cache, token) {
  return cache.token === token ? cache.painel : null
}
export function invalidarCacheServicos(cache) {
  cache.geracao += 1
  cache.painel = null
  cache.painelEm = 0
  cache.painelPendente = null
  cache.visoes.clear()
  cache.visoesPendentes.clear()
}
async function consultar(url, token) {
  const res = await fetch(url, {
    headers: { Authorization: `Bearer ${token}` }, cache: 'no-store',
  })
  if (!res.ok) {
    let mensagem
    try { mensagem = await res.json() } catch { /* resposta não JSON */ }
    const erro = new Error(typeof mensagem?.detail === 'string'
      ? mensagem.detail : `Falha na consulta de serviços (HTTP ${res.status}).`)
    erro.status = res.status
    throw erro
  }
  return res.json()
}
// Uma consulta iniciada antes de uma mutacao pode terminar depois do POST.
// Nunca substituir uma etapa ja confirmada por um snapshot mais antigo.
// O servidor fornece atualizado_em para cada transicao de estado.
export function escolherServicoMaisAtual(atual, recebido) {
  if (!atual || !recebido || atual.id !== recebido.id) return recebido
  const atualEm = Date.parse(atual.atualizado_em || atual.criado_em || '')
  const recebidoEm = Date.parse(recebido.atualizado_em || recebido.criado_em || '')
  if (Number.isFinite(atualEm) && Number.isFinite(recebidoEm) && recebidoEm <= atualEm) {
    return atual
  }
  return recebido
}

export function buscarPainelServicos(cache, apiUrl, token, { forcar = false } = {}) {
  if (!token) return Promise.reject(new Error('Sessão necessária.'))
  garantirSessao(cache, token)
  if (cache.painelPendente) return cache.painelPendente
  if (!forcar && cache.painel && Date.now() - cache.painelEm < 12000) {
    return Promise.resolve(cache.painel)
  }
  const geracao = cache.geracao
  const pedido = consultar(`${apiUrl}/servicos/painel`, token).then(dados => {
    if (!Array.isArray(dados?.servicos) || !Array.isArray(dados?.notificacoes) ||
        !Array.isArray(dados?.responsaveis)) throw new Error('Resposta do painel inválida.')
    if (cache.token === token && cache.geracao === geracao) {
      cache.painel = dados
      cache.painelEm = Date.now()
    }
    return dados
  })
  cache.painelPendente = pedido
  pedido.then(
    () => { if (cache.painelPendente === pedido) cache.painelPendente = null },
    () => { if (cache.painelPendente === pedido) cache.painelPendente = null }
  )
  return pedido
}
export function buscarVisaoServico(cache, apiUrl, token, id, { forcar = false } = {}) {
  if (!token) return Promise.reject(new Error('Sessão necessária.'))
  garantirSessao(cache, token)
  const chave = Number(id)
  if (!Number.isSafeInteger(chave) || chave <= 0) return Promise.reject(new Error('Serviço inválido.'))
  const pendente = cache.visoesPendentes.get(chave)
  if (pendente) return pendente
  const anterior = cache.visoes.get(chave)
  // Janela curta: somente para clique que segue um prefetch recente.
  if (!forcar && anterior && Date.now() - anterior.em < 3000) {
    return Promise.resolve(anterior.dados)
  }
  const geracao = cache.geracao
  const pedido = consultar(`${apiUrl}/servicos/${chave}/visao`, token).then(dados => {
    if (!dados?.servico || dados.servico.id !== chave ||
        !Array.isArray(dados.historico) || !Array.isArray(dados.fotos)) {
      throw new Error('Resposta de detalhes inválida.')
    }
    if (cache.token === token && cache.geracao === geracao) {
      cache.visoes.set(chave, { dados, em: Date.now() })
      if (cache.visoes.size > 10) cache.visoes.delete(cache.visoes.keys().next().value)
    }
    return dados
  })
  cache.visoesPendentes.set(chave, pedido)
  pedido.then(
    () => { if (cache.visoesPendentes.get(chave) === pedido) cache.visoesPendentes.delete(chave) },
    () => { if (cache.visoesPendentes.get(chave) === pedido) cache.visoesPendentes.delete(chave) }
  )
  return pedido
}
