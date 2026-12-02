import test from 'node:test'
import assert from 'node:assert/strict'
import {
  criarCacheServicos, limparCacheServicos, lerPainelServicos,
  buscarPainelServicos, buscarVisaoServico, invalidarCacheServicos, escolherServicoMaisAtual,
} from './cacheServicosExpress.js'

const url = 'https://api.exemplo.test'

test('painel conserva dados apenas na propria sessao', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  let calls = 0
  globalThis.fetch = async (_url, opcoes) => ({
    ok: true, json: async () => ({
      servicos: [{ id: ++calls, sessao: opcoes.headers.Authorization }],
      notificacoes: [], responsaveis: [],
    })
  })
  try {
    const primeiro = await buscarPainelServicos(cache, url, 'conta-A')
    const mesmo = await buscarPainelServicos(cache, url, 'conta-A')
    assert.equal(calls, 1)
    assert.deepEqual(primeiro, mesmo)
    const proximo = await buscarPainelServicos(cache, url, 'conta-B')
    assert.equal(calls, 2)
    assert.equal(proximo.servicos[0].sessao, 'Bearer conta-B')
    assert.equal(lerPainelServicos(cache, 'conta-A'), null)
    limparCacheServicos(cache)
    assert.equal(lerPainelServicos(cache, 'conta-B'), null)
  } finally { globalThis.fetch = original }
})

test('consultas pendentes sao compartilhadas e resultados antigos nao repovoam cache', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  let finalizar
  let calls = 0
  globalThis.fetch = async () => {
    calls++
    return new Promise(resolve => { finalizar = resolve })
  }
  try {
    const a = buscarPainelServicos(cache, url, 'A')
    const b = buscarPainelServicos(cache, url, 'A')
    assert.strictEqual(a, b)
    assert.equal(calls, 1)
    invalidarCacheServicos(cache)
    finalizar({ ok: true, json: async () => ({
      servicos: [{ id: 1 }], notificacoes: [], responsaveis: [],
    }) })
    await a
    assert.equal(lerPainelServicos(cache, 'A'), null)
    globalThis.fetch = async () => ({
      ok: true, json: async () => ({ servicos: [{ id: 2 }], notificacoes: [], responsaveis: [] })
    })
    assert.equal((await buscarPainelServicos(cache, url, 'A')).servicos[0].id, 2)
  } finally { globalThis.fetch = original }
})

test('visao reutiliza prefetch recente e exige novo GET quando forca', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  let calls = 0
  globalThis.fetch = async () => ({ ok: true, json: async () => ({
    servico: { id: 17, revisao: ++calls }, historico: [], fotos: [],
  }) })
  try {
    const a = await buscarVisaoServico(cache, url, 'A', 17)
    const b = await buscarVisaoServico(cache, url, 'A', 17)
    assert.equal(calls, 1)
    assert.deepEqual(a, b)
    const c = await buscarVisaoServico(cache, url, 'A', 17, { forcar: true })
    assert.equal(calls, 2)
    assert.equal(c.servico.revisao, 2)
    invalidarCacheServicos(cache)
    await buscarVisaoServico(cache, url, 'A', 17)
    assert.equal(calls, 3)
  } finally { globalThis.fetch = original }
})

test('resposta 403 nao fica em cache nem autoriza exibir detalhes', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  globalThis.fetch = async () => ({ ok: false, status: 403,
    json: async () => ({ detail: 'Acesso revogado.' }) })
  try {
    await assert.rejects(() => buscarVisaoServico(cache, url, 'A', 17), /Acesso revogado/)
    assert.equal(cache.visoes.size, 0)
    assert.equal(cache.visoesPendentes.size, 0)
  } finally { globalThis.fetch = original }
})

test('apos iniciar, um painel atrasado nao pode remover o botao Concluir', () => {
  const confirmado = {
    id: 37, status: 'Em andamento', atualizado_em: '2026-11-13T11:00:05.000000',
    acoes_disponiveis: ['concluir'],
  }
  const antigo = {
    id: 37, status: 'Aguardando ciencia', atualizado_em: '2026-11-13T11:00:04.000000',
    acoes_disponiveis: ['iniciar'],
  }
  assert.strictEqual(escolherServicoMaisAtual(confirmado, antigo), confirmado)
  // Mesmo instante: a ficha ja confirmada pelo POST nao deve ser revertida.
  assert.strictEqual(escolherServicoMaisAtual(confirmado, { ...antigo, atualizado_em: confirmado.atualizado_em }), confirmado)
  const futuro = { ...confirmado, status: 'Aguardando validação', atualizado_em: '2026-11-13T11:00:06.000000', acoes_disponiveis: ['validar'] }
  assert.strictEqual(escolherServicoMaisAtual(confirmado, futuro), futuro)
  // Revogacao de acesso: servico ausente no painel encerra a ficha, sem preservar dados.
  assert.equal(escolherServicoMaisAtual(confirmado, null), null)
})

test('alteracoes de outros servicos nao sao mescladas com a ficha aberta', () => {
  const visao = { id: 12, atualizado_em: '2026-11-13T11:00:00.000000' }
  const outro = { id: 23, atualizado_em: '2026-11-12T11:00:00.000000' }
  assert.strictEqual(escolherServicoMaisAtual(visao, outro), outro)
  assert.strictEqual(escolherServicoMaisAtual(null, outro), outro)
})


test('falha de rede libera tentativa nova sem reutilizar painel pendente', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  let chamadas = 0
  globalThis.fetch = async () => {
    chamadas++
    if (chamadas === 1) throw new TypeError('Failed to fetch')
    return { ok: true, json: async () => ({ servicos: [], notificacoes: [], responsaveis: [] }) }
  }
  try {
    await assert.rejects(() => buscarPainelServicos(cache, url, 'A'), /Failed to fetch/)
    assert.equal(cache.painel, null)
    assert.equal(cache.painelPendente, null)
    const recuperado = await buscarPainelServicos(cache, url, 'A')
    assert.deepEqual(recuperado.notificacoes, [])
    assert.equal(chamadas, 2)
  } finally { globalThis.fetch = original }
})

test('falha de rede na ficha permite recuperar detalhes e nao deixa cache parcial', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  let chamadas = 0
  globalThis.fetch = async () => {
    chamadas++
    if (chamadas === 1) throw new TypeError('NetworkError')
    return { ok: true, json: async () => ({ servico: { id: 7 }, historico: [], fotos: [] }) }
  }
  try {
    await assert.rejects(() => buscarVisaoServico(cache, url, 'A', 7), /NetworkError/)
    assert.equal(cache.visoesPendentes.size, 0)
    assert.equal(cache.visoes.size, 0)
    assert.equal((await buscarVisaoServico(cache, url, 'A', 7)).servico.id, 7)
    assert.equal(chamadas, 2)
  } finally { globalThis.fetch = original }
})

test('resposta invalida nao popula cache e permite tentar novamente', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  let chamadas = 0
  globalThis.fetch = async () => {
    chamadas++
    return { ok: true, json: async () => chamadas === 1
      ? { servicos: [], notificacoes: null, responsaveis: [] }
      : { servicos: [], notificacoes: [{ id: 9 }], responsaveis: [] } }
  }
  try {
    await assert.rejects(() => buscarPainelServicos(cache, url, 'A'), /Resposta do painel inválida/)
    assert.equal(lerPainelServicos(cache, 'A'), null)
    assert.equal((await buscarPainelServicos(cache, url, 'A')).notificacoes[0].id, 9)
    assert.equal(chamadas, 2)
  } finally { globalThis.fetch = original }
})

test('resposta de outra sessao nao repovoa cache apos troca de conta', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  let responderAntigo
  globalThis.fetch = async (_url, options) => {
    if (options.headers.Authorization === 'Bearer A') {
      return new Promise(resolve => { responderAntigo = resolve })
    }
    return { ok: true, json: async () => ({ servicos: [{ id: 2 }], notificacoes: [], responsaveis: [] }) }
  }
  try {
    const a = buscarPainelServicos(cache, url, 'A')
    const b = await buscarPainelServicos(cache, url, 'B')
    responderAntigo({ ok: true, json: async () => ({ servicos: [{ id: 1 }], notificacoes: [], responsaveis: [] }) })
    await a
    assert.equal(b.servicos[0].id, 2)
    assert.equal(lerPainelServicos(cache, 'A'), null)
    assert.equal(lerPainelServicos(cache, 'B').servicos[0].id, 2)
  } finally { globalThis.fetch = original }
})

test('resposta tardia apos invalidacao nao restaura notificacoes antigas', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  let concluir
  globalThis.fetch = async () => new Promise(resolve => { concluir = resolve })
  try {
    const pendente = buscarPainelServicos(cache, url, 'A')
    invalidarCacheServicos(cache)
    concluir({ ok: true, json: async () => ({
      servicos: [{ id: 3, status: 'Concluído' }],
      notificacoes: [{ id: 100, servico_id: 3 }], responsaveis: [],
    }) })
    await pendente
    assert.equal(lerPainelServicos(cache, 'A'), null)
  } finally { globalThis.fetch = original }
})


test('dez leituras simultaneas do mesmo servico utilizam uma so consulta', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  let chamadas = 0
  let responder
  globalThis.fetch = async () => {
    chamadas++
    return new Promise(resolve => { responder = resolve })
  }
  try {
    const pedidos = Array.from({ length: 10 }, () => buscarVisaoServico(cache, url, 'A', 51))
    assert.equal(chamadas, 1)
    for (const pedido of pedidos) assert.strictEqual(pedido, pedidos[0])
    responder({ ok: true, json: async () => ({ servico: { id: 51 }, historico: [], fotos: [] }) })
    const resultados = await Promise.all(pedidos)
    assert.ok(resultados.every(dados => dados.servico.id === 51))
    assert.equal(cache.visoesPendentes.size, 0)
  } finally { globalThis.fetch = original }
})

test('fichas simultaneas de servicos distintos nao misturam dados', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  const respostas = new Map()
  globalThis.fetch = async endereco => new Promise(resolve => {
    const id = Number(endereco.match(/servicos\/(\d+)\/visao$/)?.[1])
    respostas.set(id, resolve)
  })
  try {
    const primeiro = buscarVisaoServico(cache, url, 'A', 51)
    const segundo = buscarVisaoServico(cache, url, 'A', 52)
    assert.equal(respostas.size, 2)
    respostas.get(52)({ ok: true, json: async () => ({ servico: { id: 52 }, historico: [], fotos: [] }) })
    respostas.get(51)({ ok: true, json: async () => ({ servico: { id: 51 }, historico: [], fotos: [] }) })
    const [a, b] = await Promise.all([primeiro, segundo])
    assert.equal(a.servico.id, 51)
    assert.equal(b.servico.id, 52)
    assert.equal(cache.visoes.get(51).dados.servico.id, 51)
    assert.equal(cache.visoes.get(52).dados.servico.id, 52)
  } finally { globalThis.fetch = original }
})

test('resposta atrasada de ficha da conta anterior nao contamina conta nova', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  let resolverAntigo
  globalThis.fetch = async (_url, opcoes) => {
    if (opcoes.headers.Authorization === 'Bearer A') {
      return new Promise(resolve => { resolverAntigo = resolve })
    }
    return { ok: true, json: async () => ({ servico: { id: 51, conta: 'B' }, historico: [], fotos: [] }) }
  }
  try {
    const antigo = buscarVisaoServico(cache, url, 'A', 51)
    const atual = await buscarVisaoServico(cache, url, 'B', 51)
    resolverAntigo({ ok: true, json: async () => ({ servico: { id: 51, conta: 'A' }, historico: [], fotos: [] }) })
    await antigo
    assert.equal(atual.servico.conta, 'B')
    assert.equal(cache.token, 'B')
    assert.equal(cache.visoes.get(51).dados.servico.conta, 'B')
    assert.equal(cache.visoesPendentes.size, 0)
  } finally { globalThis.fetch = original }
})

test('resposta 500 na ficha nao deixa pendencia e permite tentar de novo', async () => {
  const original = globalThis.fetch
  const cache = criarCacheServicos()
  let chamadas = 0
  globalThis.fetch = async () => {
    chamadas++
    return chamadas === 1
      ? { ok: false, status: 500, json: async () => { throw new Error('falha sem JSON') } }
      : { ok: true, json: async () => ({ servico: { id: 51 }, historico: [], fotos: [] }) }
  }
  try {
    await assert.rejects(() => buscarVisaoServico(cache, url, 'A', 51), /HTTP 500/)
    assert.equal(cache.visoesPendentes.size, 0)
    assert.equal(cache.visoes.size, 0)
    assert.equal((await buscarVisaoServico(cache, url, 'A', 51)).servico.id, 51)
    assert.equal(chamadas, 2)
  } finally { globalThis.fetch = original }
})
