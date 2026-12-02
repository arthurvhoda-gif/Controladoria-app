import test from 'node:test'
import assert from 'node:assert/strict'
import {
  criarCacheFinanceiro, limparCacheFinanceiro, lerListaFinanceira,
  lerDetalheFinanceiro, invalidarCacheFinanceiro,
  buscarListaFinanceira, buscarDetalheFinanceiro
} from './cacheFinanceiroExpress.js'

const url = 'https://api.exemplo.test'

test('lista financeira reutiliza a consulta da mesma sessão e não cruza usuários', async () => {
  const original = globalThis.fetch
  const cache = criarCacheFinanceiro()
  let chamadas = 0
  globalThis.fetch = async (_, opcoes) => ({
    ok: true,
    json: async () => ({ solicitacoes: [{ id: ++chamadas, token: opcoes.headers.Authorization }] })
  })
  try {
    const a = await buscarListaFinanceira(cache, url, 'sessao-A')
    const b = await buscarListaFinanceira(cache, url, 'sessao-A')
    assert.equal(chamadas, 1)
    assert.deepEqual(a, b)
    const c = await buscarListaFinanceira(cache, url, 'sessao-B')
    assert.equal(chamadas, 2)
    assert.equal(c.solicitacoes[0].token, 'Bearer sessao-B')
    assert.equal(lerListaFinanceira(cache, 'sessao-A'), null)
  } finally { globalThis.fetch = original }
})

test('compartilha pedido em andamento e invalida dados após uma gravação', async () => {
  const original = globalThis.fetch
  const cache = criarCacheFinanceiro()
  let chamadas = 0
  let resolver
  globalThis.fetch = () => {
    chamadas++
    return new Promise(resolve => { resolver = resolve })
  }
  try {
    const a = buscarListaFinanceira(cache, url, 'sessao-A')
    const b = buscarListaFinanceira(cache, url, 'sessao-A')
    assert.strictEqual(a, b)
    assert.equal(chamadas, 1)
    invalidarCacheFinanceiro(cache)
    resolver({ ok: true, json: async () => ({ solicitacoes: ['antigo'] }) })
    await a
    assert.equal(lerListaFinanceira(cache, 'sessao-A'), null)
    globalThis.fetch = async () => ({ ok: true, json: async () => ({ solicitacoes: ['novo'] }) })
    const novo = await buscarListaFinanceira(cache, url, 'sessao-A')
    assert.deepEqual(novo.solicitacoes, ['novo'])
    limparCacheFinanceiro(cache)
    assert.equal(lerListaFinanceira(cache, 'sessao-A'), null)
  } finally { globalThis.fetch = original }
})

test('detalhes financeiros ficam apenas na memória da sessão', async () => {
  const original = globalThis.fetch
  const cache = criarCacheFinanceiro()
  let chamadas = 0
  globalThis.fetch = async () => ({
    ok: true, json: async () => ({ lancamentos: [{ id: ++chamadas }] })
  })
  try {
    const a = await buscarDetalheFinanceiro(cache, url, 'sessao-A', 5)
    const b = await buscarDetalheFinanceiro(cache, url, 'sessao-A', 5)
    assert.equal(chamadas, 1)
    assert.deepEqual(a, b)
    assert.deepEqual(lerDetalheFinanceiro(cache, 'sessao-A', 5), a)
    invalidarCacheFinanceiro(cache)
    assert.equal(lerDetalheFinanceiro(cache, 'sessao-A', 5), null)
  } finally { globalThis.fetch = original }
})
