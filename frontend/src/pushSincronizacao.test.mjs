// Teste isolado do receptor Web Push: sem navegador, envios ou rede real.
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'

const codigo = readFileSync(new URL('../public/push-sw-v74.js', import.meta.url), 'utf8')

function criarReceptor() {
  const ouvintes = {}
  const exibidas = []
  const recebidas = []
  const self = {
    location: { origin: 'https://haize.exemplo.test' },
    registration: {
      scope: 'https://haize.exemplo.test/',
      showNotification: async (titulo, opcoes) => { exibidas.push({ titulo, opcoes }) },
    },
    clients: {
      matchAll: async () => [
        { url: 'https://haize.exemplo.test/', postMessage: mensagem => recebidas.push(mensagem) },
        { url: 'https://dominio-externo.test/', postMessage: () => { throw Error('origem externa') } },
      ],
    },
    addEventListener: (tipo, funcao) => { ouvintes[tipo] = funcao },
  }
  runInNewContext(codigo, { self, URL, Number, Promise })
  return {
    exibidas, recebidas,
    async receber(payload) {
      let processo = null
      ouvintes.push({
        data: { json: () => payload },
        waitUntil: promessa => { processo = promessa },
      })
      assert.ok(processo, 'push deve chamar waitUntil')
      await processo
    },
  }
}

test('push de servico avisa imediatamente as abas da mesma origem', async () => {
  const receptor = criarReceptor()
  await receptor.receber({ tipo: 'haize-servico-v1', servico_id: 17, evento_id: 9 })
  assert.equal(receptor.exibidas.length, 1)
  assert.equal(receptor.exibidas[0].opcoes.data.destino, 'https://haize.exemplo.test/?servico=17')
  assert.equal(receptor.recebidas.length, 1)
  assert.equal(receptor.recebidas[0].tipo, 'haize-avisos-sincronizar-v1')
  assert.deepEqual(Object.keys(receptor.recebidas[0]), ['tipo'])
})

test('push de teste continua visivel mas nao dispara sincronizacao de tarefas', async () => {
  const receptor = criarReceptor()
  await receptor.receber({ tipo: 'haize-teste-v1', id: 'abcdef0123456789' })
  assert.equal(receptor.exibidas.length, 1)
  assert.equal(receptor.recebidas.length, 0)
})

test('payload desconhecido ainda gera notificacao visivel', async () => {
  const receptor = criarReceptor()
  await receptor.receber({ tipo: 'outro' })
  assert.equal(receptor.exibidas.length, 1)
  assert.equal(receptor.recebidas.length, 0)
})
