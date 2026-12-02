// Cache temporario exclusivamente na memoria do navegador, isolado por token.
// Nunca guarda comprovantes, tokens ou informacoes financeiras no localStorage.
export function criarCacheFinanceiro() {
  return { token: null, lista: null, listaEm: 0, pendenteLista: null,
    detalhes: new Map(), pendentesDetalhes: new Map(), geracao: 0 }
}

export function limparCacheFinanceiro(cache) {
  Object.assign(cache, criarCacheFinanceiro(), { geracao: (cache.geracao || 0) + 1 })
}

function garantirSessao(cache, token) {
  if (cache.token !== token) {
    limparCacheFinanceiro(cache)
    cache.token = token
  }
}

export function lerListaFinanceira(cache, token) {
  return cache.token === token ? cache.lista : null
}

export function lerDetalheFinanceiro(cache, token, id) {
  return cache.token === token ? cache.detalhes.get(Number(id))?.dados || null : null
}

export function invalidarCacheFinanceiro(cache) {
  cache.geracao += 1
  cache.listaEm = 0
  cache.lista = null
  cache.pendenteLista = null
  cache.detalhes.clear()
  cache.pendentesDetalhes.clear()
}

async function obterJson(url, token) {
  const res = await fetch(url, {
    headers: { Authorization: `Bearer ${token}` }, cache: 'no-store'
  })
  if (!res.ok) {
    let dados
    try { dados = await res.json() } catch { /* resposta sem JSON */ }
    throw new Error(typeof dados?.detail === 'string' ? dados.detail : `Falha na consulta (HTTP ${res.status}).`)
  }
  return res.json()
}

export function buscarListaFinanceira(cache, apiUrl, token, { forcar = false } = {}) {
  if (!token) return Promise.reject(new Error('Sessão necessária.'))
  garantirSessao(cache, token)
  if (!forcar && cache.lista && Date.now() - cache.listaEm < 15000) {
    return Promise.resolve(cache.lista)
  }
  if (cache.pendenteLista) return cache.pendenteLista
  const versao = cache.geracao
  const pedido = obterJson(`${apiUrl}/financeiro/solicitacoes`, token).then(dados => {
    if (cache.token === token && cache.geracao === versao) {
      cache.lista = dados
      cache.listaEm = Date.now()
    }
    return dados
  })
  cache.pendenteLista = pedido
  pedido.then(
    () => { if (cache.pendenteLista === pedido) cache.pendenteLista = null },
    () => { if (cache.pendenteLista === pedido) cache.pendenteLista = null }
  )
  return pedido
}

export function buscarDetalheFinanceiro(cache, apiUrl, token, id, { forcar = false } = {}) {
  if (!token) return Promise.reject(new Error('Sessão necessária.'))
  garantirSessao(cache, token)
  const chave = Number(id)
  const guardado = cache.detalhes.get(chave)
  if (!forcar && guardado && Date.now() - guardado.atualizadoEm < 15000) {
    return Promise.resolve(guardado.dados)
  }
  const pendente = cache.pendentesDetalhes.get(chave)
  if (pendente) return pendente
  const versao = cache.geracao
  const pedido = obterJson(`${apiUrl}/financeiro/solicitacoes/${chave}/lancamentos`, token).then(dados => {
    if (cache.token === token && cache.geracao === versao) {
      cache.detalhes.set(chave, { dados, atualizadoEm: Date.now() })
      if (cache.detalhes.size > 12) cache.detalhes.delete(cache.detalhes.keys().next().value)
    }
    return dados
  })
  cache.pendentesDetalhes.set(chave, pedido)
  pedido.then(
    () => { if (cache.pendentesDetalhes.get(chave) === pedido) cache.pendentesDetalhes.delete(chave) },
    () => { if (cache.pendentesDetalhes.get(chave) === pedido) cache.pendentesDetalhes.delete(chave) }
  )
  return pedido
}
