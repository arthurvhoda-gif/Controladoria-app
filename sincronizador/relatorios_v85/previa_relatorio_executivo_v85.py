# -*- coding: utf-8 -*-
"""Prévia local V85. Não envia e-mail, não consulta banco nem altera a produção."""
import os
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import quote

from .previa_relatorio_executivo_v81 import carregar_ciclo, gerar, moeda, data_br, descricao, traduzir_fato, e, DESTINO, TEMAS, NATUREZAS
from .previa_relatorio_executivo_v82 import nome_condominio
from .previa_relatorio_executivo_v84 import painel_financeiro, CSS as CSS_V84

CSS = '''
*{box-sizing:border-box}body{margin:0;background:#eef2f6;color:#152b43;font:14px/1.5 'Segoe UI',Arial,sans-serif;-webkit-font-smoothing:antialiased}a{color:inherit}main{max-width:1160px;margin:auto;padding:26px 30px 45px}header{background:#10243d;color:#fff}header .inner{max-width:1160px;margin:auto;padding:28px 30px 32px}.brand{display:flex;align-items:center;gap:14px}.logo{font-size:21px;letter-spacing:5px;font-weight:750}.brand small{letter-spacing:2px;color:#b6c9dd;border-left:1px solid #587087;padding-left:14px}.private{margin-left:auto;color:#b6c9dd;font-size:10px;letter-spacing:1px}h1{font-size:36px;line-height:1.13;letter-spacing:-1px;margin:25px 0 4px;font-weight:650}header p{color:#c5d4e2;margin:0}.nav{display:flex;gap:20px;flex-wrap:wrap;margin:0 0 20px;font-size:12px;font-weight:650;color:#50667d}.nav a{text-decoration:none;border-bottom:1px solid #bdcddd;padding-bottom:4px}.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.tile,.panel{background:#fff;border:1px solid #dce5ee;border-radius:13px;min-width:0;box-shadow:0 3px 10px #10243d05}.tile{padding:16px}.klabel{font-size:12px;font-weight:600;color:#52667a}.kvalue{font-size:32px;line-height:1.15;font-weight:700;letter-spacing:-1px;margin:7px 0 4px;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}.kvalue.words{font-size:21px;letter-spacing:-.4px}.kfoot,.muted{font-size:12px;color:#63768a}.red{color:#ae343c}.amber{color:#926011}.blue{color:#244e76}.section{margin:28px 0 12px;display:flex;gap:15px;align-items:baseline;justify-content:space-between;flex-wrap:wrap}h2{font-size:23px;letter-spacing:-.5px;line-height:1.2;margin:0;font-weight:650}h3{font-size:16px;margin:0 0 6px;line-height:1.35}p{margin:5px 0 10px;color:#475d71}.eyebrow{font-size:10px;color:#667a90;text-transform:uppercase;letter-spacing:1.2px;font-weight:700;margin-bottom:6px}.panel{padding:20px}.cols{display:grid;grid-template-columns:minmax(0,1.18fr) minmax(0,1fr);gap:15px;align-items:start}.stack{display:grid;gap:15px;min-width:0}.actions{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.action{border-top:3px solid #244e76}.action.urgent{border-top-color:#ae343c}.action.check{border-top-color:#aa792f}.action .amount{font-size:23px;line-height:1.2;font-weight:700;letter-spacing:-.5px;margin:8px 0;overflow-wrap:anywhere}.next{font-size:13px;color:#263e58;border-top:1px solid #e5ebf1;margin-top:12px;padding-top:10px}.badge{display:inline-block;font-size:10px;letter-spacing:.65px;font-weight:700;color:#4e657b;margin-bottom:8px}.badge.red{color:#ae343c}.badge.amber{color:#926011}.row{display:flex;align-items:baseline;justify-content:space-between;gap:10px}.rank{border-top:1px solid #e4ebf1;padding:12px 0}.rank:first-of-type{border-top:none}.name{font-weight:650;overflow-wrap:anywhere}.amount{font-variant-numeric:tabular-nums;text-align:right;font-weight:650;overflow-wrap:anywhere}.rank .amount{white-space:normal}.track{height:8px;border-radius:6px;background:#e9eef3;overflow:hidden;margin:7px 0 4px}.fill{height:100%;background:#38658a;border-radius:6px}.fill.red{background:#ae343c}.fill.amber{background:#b68138}.fill.gray{background:#91a5ba}.compare{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:13px 0}.compare>div{min-width:0;background:#f1f5f8;padding:11px;border-radius:8px}.compare strong{display:block;font-size:18px;line-height:1.25;overflow-wrap:anywhere;letter-spacing:-.3px;font-variant-numeric:tabular-nums}.delta{display:flex;align-items:baseline;justify-content:space-between;gap:8px;border-top:1px solid #e1e8ef;padding-top:12px;margin-top:13px}.delta strong{font-size:23px;letter-spacing:-.5px;overflow-wrap:anywhere}.chart{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:6px;margin:14px 0 8px}.column{text-align:center;min-width:0}.column .plot{height:82px;display:flex;align-items:flex-end;justify-content:center;background:linear-gradient(to top,#edf2f7 1px,transparent 1px);background-size:100% 25%}.column .bar{width:67%;background:#90a5ba;border-radius:3px 3px 0 0}.column .bar.recent{background:#38658a}.column .month{font-size:10px;color:#64788c;margin-top:4px}.column .smallmoney{font-size:9px;line-height:1.2;overflow-wrap:anywhere;margin-top:5px;color:#334a60}.legend{font-size:10px;color:#64788c}.legend b{color:#38658a}.table{width:100%;border-collapse:collapse;font-size:12px;margin-top:10px;table-layout:fixed}.table th{text-align:left;font-size:10px;color:#63768a;background:#f2f5f8;padding:9px 7px;font-weight:650}.table td{padding:10px 7px;border-bottom:1px solid #e4ebf1;vertical-align:top;overflow-wrap:anywhere}.table .right{text-align:right;font-variant-numeric:tabular-nums}.callout{background:#f3f6fa;border-left:3px solid #38658a;padding:11px 12px;margin:12px 0 0;border-radius:0 6px 6px 0;font-size:12px;color:#344c63}.callout.warn{border-left-color:#b68138}.donutrow{display:flex;align-items:center;gap:16px;margin:16px 0}.donut{width:104px;height:104px;flex:0 0 104px;border-radius:50%;background:conic-gradient(#38658a var(--pct),#e4ebf1 0);display:grid;place-items:center}.donut>div{width:79px;height:79px;background:white;border-radius:50%;display:grid;place-items:center;font-size:19px;font-weight:700}.big{font-size:27px;font-weight:700;letter-spacing:-.7px;line-height:1.2;overflow-wrap:anywhere}.note{font-size:11px;color:#63768a;line-height:1.6;margin-top:11px}.op{display:grid;grid-template-columns:1fr auto;gap:9px;align-items:baseline;border-top:1px solid #e4ebf1;padding:10px 0}.op small{color:#62778a;display:block}.pill{padding:3px 8px;background:#fceef0;color:#a7323c;font-size:12px;font-weight:650;border-radius:5px;white-space:nowrap}.button{display:inline-block;padding:12px 19px;background:#10243d;color:white;text-decoration:none;border-radius:7px;font-weight:650;font-size:13px}.foot{padding:22px;text-align:center;color:#667a90;font-size:11px;letter-spacing:.5px}.detailbar{display:flex;align-items:center;justify-content:space-between;gap:15px;flex-wrap:wrap}.empty{font-size:13px;color:#667a90;padding:12px 0}.subheading{font-size:12px;color:#63768a;font-weight:650;margin:17px 0 8px}.break{overflow-wrap:anywhere}
@media(max-width:780px){main{padding:18px 15px 30px}header .inner{padding:25px 18px}.cols{grid-template-columns:1fr}.actions{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.private{display:none}.panel{padding:15px}.kvalue{font-size:27px}.kvalue.words{font-size:18px}h1{font-size:30px}.section h2{font-size:21px}.chart{gap:4px}.column .smallmoney{font-size:9px}.delta strong{font-size:20px}.compare strong{font-size:16px}.nav{gap:10px}}
@media print{body{background:#fff}.panel,.tile{box-shadow:none;break-inside:avoid}.nav,.button{display:none}main{padding:10px}header .inner{padding:15px}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
'''


def pct(x):
    return f'{x:.1f}%'.replace('.', ',')


def signed(v):
    if v is None:
        return 'Não informado'
    return ('+ ' if v > 0 else '- ' if v < 0 else '') + moeda(abs(v))


def track(v, maximum, color=''):
    w = max(0, min(100, 100 * v / maximum)) if maximum > 0 else 0
    return f'<div class="track"><div class="fill {color}" style="width:{w:.3f}%"></div></div>'


def tile(label, value, foot, cls='', words=False):
    return f'<div class="tile"><div class="klabel">{e(label)}</div><div class="kvalue {cls} {"words" if words else ""}">{e(value)}</div><div class="kfoot">{e(foot)}</div></div>'


def panel(title, body, sub=''):
    return '<section class="panel">' + (f'<div class="eyebrow">{e(sub)}</div>' if sub else '') + f'<h3>{e(title)}</h3>{body}</section>'


def card(label, title, amount, description, action, cls=''):
    tone = 'red' if cls == 'urgent' else 'amber' if cls == 'check' else 'blue'
    return f'<article class="panel action {cls}"><div class="badge {tone}">{e(label)}</div><h3>{e(title)}</h3><div class="amount" style="text-align:left">{e(amount)}</div><p>{e(description)}</p><div class="next"><strong>Próximo passo</strong><br>{e(action)}</div></article>'


def table(headers, rows, numeric=()):
    h = ['<table class="table"><thead><tr>']
    h.extend(f'<th class="{"right" if i in numeric else ""}">{e(x)}</th>' for i,x in enumerate(headers))
    h.append('</tr></thead><tbody>')
    for row in rows:
        h.append('<tr>')
        h.extend(f'<td class="{"right" if i in numeric else ""}">{e(x)}</td>' for i,x in enumerate(row))
        h.append('</tr>')
    h.append('</tbody></table>')
    return ''.join(h)


def history_values(c):
    months = c['competencias']; totals = c['totais_mensais_centavos']
    if len(months) != 6 or c['mes_referencia'] not in months[:3]:
        raise ValueError('Competências históricas divergentes')
    base = 3 * totals[c['mes_referencia']]
    recent = sum(totals[m] for m in months[3:])
    diff = c['impacto_centavos']
    if base <= 0 or diff <= 0 or recent - base != diff or sum(x['contribuicao_centavos'] for x in c['decomposicao']) != diff:
        raise ValueError('Comparação histórica divergente')
    return base, recent, diff


def rank_row(title, subtitle, value, maxval, color=''):
    return f'<div class="rank"><div class="row"><span class="name">{e(title)}</span><span class="amount {color}">{e(signed(value) if color=="red" else moeda(value))}</span></div><div class="muted">{e(subtitle)}</div>{track(value,maxval,color)}</div>'


def gerar_v85(doc, mem, detail_name):
    central, carteira, coverage, app = doc['central'], doc['carteira'], doc['cobertura_financeira'], doc['auditoria_app']
    results = central['resultados']; decisions = central['decisoes']
    p1 = [d for d in decisions if d['prioridade']==1]
    if len(decisions) != carteira['total_casos'] or len(p1) != carteira['total_p1']:
        raise ValueError('Contagem de investigações divergente')
    new = sum(x['contagem'].get('novo',0) for x in mem['origens'].values())
    hist = sorted(results.get('historico',{}).get('casos',[]), key=lambda c:(-c['impacto_centavos'],c['condominio_id'],c['categoria']))
    for c in hist: history_values(c)
    finance = sorted([d for d in decisions if d['chave'].startswith('solicitacao:')],key=lambda d:(d['prioridade'],-(d['valor_centavos'] or 0),d['chave']))
    suppliers = [d for d in decisions if d['chave'].split(':')[0] in ('concentracao','demanda')]
    recurring = [d for d in decisions if d['chave'].startswith('recorrencia:')]
    duplicates = coverage['candidatos_duplicidade']
    signals = sorted(coverage['sinais'],key=lambda x:x['mes'],reverse=True)
    classified = coverage['totais']['classificado']; unclassified = coverage['totais']['nao_classificado']
    total_records = classified['registros']+unclassified['registros']
    completeness = 100*classified['registros']/total_records if total_records else None
    missing = sum(x['competencia_anterior_sem_positivo_classificado'] for x in coverage['cobertura'])
    def local(cid): return nome_condominio(doc,'planilhas',cid)
    def name(d): return nome_condominio(doc,d['origem'],d['condominio_id'])
    def covname(cid): return coverage['nomes'].get(str(cid),coverage['nomes'].get(cid,'Condomínio não identificado'))
    def topic(d): return d['chave'].split(':')[0]
    def desc(d): return descricao(d)
    snapshots = {s['id']:s for s in (doc.get('snapshot_app',{}).get('solicitacoes') or [])}
    def req_desc(d):
        sid=d['referencias']['solicitacao_id']; s=snapshots.get(sid,{})
        label='Solicitação nº '+str(sid)
        return label + (' · '+str(s['descricao']) if s.get('descricao') else '')
    def section(id_,title,subtitle=''):
        return f'<div class="section" id="{id_}"><h2>{e(title)}</h2><span class="muted">{e(subtitle)}</span></div>'
    # Panorama: ações distintas, não um ranking de valores incomparáveis.
    h=['<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>HAIZE Intelligence | Visão executiva V85</title><style>'+CSS+'</style></head><body>',
       '<header><div class="inner"><div class="brand"><span class="logo">HAIZE</span><small>INTELLIGENCE</small><span class="private">CONFIDENCIAL · PRÉVIA LOCAL</span></div><h1>Visão executiva</h1><p>Controladoria e inteligência de custos · '+e(data_br(central['data_referencia']))+'</p></div></header><main>',
       '<nav class="nav"><a href="#acoes">Ações prioritárias</a><a href="#custos">Custos</a><a href="#compras">Compras e pagamentos</a><a href="#dados">Qualidade da base</a><a href="#operacao">Operação</a></nav>',
       '<div class="kpis">',tile('Prioridades altas',len(p1),f'{len(decisions)} sinais no total · {new} novos','red' if p1 else ''),tile('Aumentos investigados',len(hist),'Casos por condomínio e categoria'),tile('Possíveis duplicidades',len(duplicates),'Grupos candidatos · não confirmados','amber' if duplicates else ''),tile('Economia comprovada','Não apurada','Sem valor confirmado pelo motor',words=True),'</div>',
       section('acoes','Por onde começar','Ações sugeridas · não autorizações de intervenção'),'<div class="actions">']
    if finance:
        d=finance[0]; h.append(card('COMPRAS E PAGAMENTOS',name(d),moeda(d['valor_centavos']),req_desc(d)+' — '+traduzir_fato(d['fato']),'Conciliar aprovação, realização, pagamentos e documentos.', 'urgent' if d['prioridade']==1 else 'check'))
    if hist:
        c=hist[0]; top=max(c['decomposicao'],key=lambda x:x['contribuicao_centavos'])
        h.append(card('MAIOR DIFERENÇA HISTÓRICA',local(c['condominio_id']),signed(c['impacto_centavos']),c['categoria'].capitalize()+' · diferença frente à referência de três meses.','Conferir '+top['descricao_normalizada']+' e seus documentos.', 'check'))
    agenda=[d for d in p1 if topic(d)=='agenda']
    if agenda:
        group=Counter((d['origem'],d['condominio_id']) for d in agenda)
        (orig,cid),q=group.most_common(1)[0]
        h.append(card('MANUTENÇÕES · PRIORIDADE ALTA',nome_condominio(doc,orig,cid),str(q)+(' prazo' if q==1 else ' prazos'),f'{len(agenda)} prazo(s) registrado(s) como vencido(s) no total.','Confirmar execução e programar os serviços realmente pendentes.','urgent'))
    if missing and not (finance or hist or agenda):
        h.append(card('QUALIDADE DA BASE','Atualizar classificação',f'{missing} de {len(coverage["cobertura"])}',f'Condomínios sem valores positivos classificados em {data_br(coverage["competencia_anterior"])}.','Revisar a classificação antes de concluir sobre custos recentes.','check'))
    if duplicates and not (finance or hist or agenda):
        h.append(card('CONFERÊNCIA DOCUMENTAL','Possíveis duplicidades',str(len(duplicates))+(' grupo' if len(duplicates)==1 else ' grupos'),'Registros coincidentes no mesmo condomínio.','Confrontar registros com notas e comprovantes.','check'))
    if not (finance or hist or agenda or missing or duplicates): h.append('<p class="empty">Nenhum destaque nessas categorias. Consulte a cobertura e as demais investigações.</p>')
    h.append('</div>')
    if missing and (finance or hist or agenda):
        h.append(f'<div class="callout warn"><strong>Limite da análise:</strong> {missing} de {len(coverage["cobertura"])} condomínios sem valores positivos classificados em {e(data_br(coverage["competencia_anterior"]))}. <a href="#dados">Ver qualidade da base</a>.</div>')
    # Custo: ranking de mesma natureza, detalhe apenas do primeiro caso.
    h.extend([section('custos','Onde investigar redução de custos','Diferenças históricas exploratórias · não economias'),'<div class="cols">'])
    if hist:
        maxval=hist[0]['impacto_centavos']; body='<p class="muted">Maiores diferenças individuais da mesma natureza.</p>'
        for i,c in enumerate(hist[:5],1):
            base,recent,diff=history_values(c)
            body+=rank_row(f'{i:02d} · {local(c["condominio_id"])}',c['categoria'].capitalize()+' · '+pct(100*diff/base)+' acima da referência',diff,maxval,'red')
        body+=f'<p class="note">{len(hist)} investigações históricas no total. Comparação exploratória sem fechamento confirmado.</p>'
        h.append(panel('Ranking de aumentos',body,'01 / Priorizar investigação'))
        c=hist[0];base,recent,diff=history_values(c); months=c['competencias']; totals=c['totais_mensais_centavos']; biggest=max(totals[m] for m in months)
        body=f'<p>{e(local(c["condominio_id"]))} · {e(c["categoria"].capitalize())}</p><div class="compare"><div><span class="muted">Referência de 3 meses</span><strong>{e(moeda(base))}</strong></div><div><span class="muted">3 meses observados</span><strong>{e(moeda(recent))}</strong></div></div><div class="delta red"><strong>{e(signed(diff))}</strong><strong>{e(pct(100*diff/base))}</strong></div><div class="chart">'
        for i,m in enumerate(months):
            ht=100*totals[m]/biggest if biggest else 0
            body+=f'<div class="column"><div class="plot"><div class="bar {"recent" if i>=3 else ""}" style="height:{ht:.3f}%"></div></div><div class="month">{e(data_br(m))}</div><div class="smallmoney">{e(moeda(totals[m]))}</div></div>'
        body+='</div><div class="legend">Cinza: três meses de referência · <b>Azul: três meses recentes</b></div><div class="subheading">O que mais contribuiu para o aumento</div>'
        pos=sorted([x for x in c['decomposicao'] if x['contribuicao_centavos']>0],key=lambda x:-x['contribuicao_centavos'])
        body+=table(['Descrição','Contribuição'],[(x['descricao_normalizada'].capitalize(),signed(x['contribuicao_centavos'])) for x in pos[:3]],(1,))
        body+=f'<p class="note">Contribuições positivas: {e(moeda(c["contribuicoes_positivas_centavos"]))} · Compensações: {e(signed(c["compensacoes_centavos"]))}.</p><div class="callout"><strong>Investigue primeiro:</strong> {e(pos[0]["descricao_normalizada"] if pos else c["categoria"])}. Verifique notas, frequência de registros e escopo.</div><p class="note">Referência = 3 × mediana mensal dos três primeiros meses, não o total efetivo do trimestre anterior.</p>'
        h.append(panel('Radiografia do maior aumento',body,'02 / Entender a diferença'))
    else:
        h.append(panel('Aumentos históricos','<p class="empty">Nenhum caso atendeu à regra de aumento nos dados disponíveis.</p>'))
        h.append(panel('Comparativo','<p class="empty">Não há caso histórico comparável neste ciclo.</p>'))
    h.append('</div>')
    # Pagamentos e possibilidades comerciais separadas.
    h.extend([section('compras','Compras, pagamentos e negociação','Registros do aplicativo e recorrências históricas separados'),'<div class="cols">'])
    conciliacoes={x['solicitacao_id']:x for x in results.get('financeiro',{}).get('casos',[])}
    body=f'<p class="muted">{len(finance)} solicitações sinalizadas · valores não somáveis entre alertas.</p>'
    if finance:
        for d in finance[:3]:
            sid=d['referencias']['solicitacao_id']; c=conciliacoes.get(sid)
            body+=f'<div class="rank"><div class="row"><span class="name">{e(name(d))}</span><span class="amount {"red" if d["prioridade"]==1 else "amber"}">{e(moeda(d["valor_centavos"]))}</span></div><div class="muted">{e(req_desc(d))}</div><p>{e(traduzir_fato(d["fato"]))}</p>'
            if c:
                body+=table(['Aprovado','Realizado','Pago líquido'],[(moeda(c.get('aprovado_centavos_aproximado')),moeda(c.get('realizado_centavos_aproximado')),moeda(c.get('pago_liquido_centavos')))],(0,1,2))
            body+=f'<div class="note">{e(NATUREZAS.get(d["natureza_valor"],"Diferença sinalizada"))}. Conferir autorizações e comprovantes.</div></div>'
        if len(finance)>3: body+=f'<p class="note">+ {len(finance)-3} solicitações no detalhamento.</p>'
    else: body+='<p class="empty">Nenhum sinal nos registros disponíveis; ausência de sinal não garante ausência de divergências.</p>'
    h.append(panel('Divergências financeiras',body,'Aplicativo'))
    body=''
    for title,items in [('Fornecedores concentrados',[d for d in suppliers if topic(d)=='concentracao']),('Compras compartilhadas',[d for d in suppliers if topic(d)=='demanda']),('Manutenções recorrentes',recurring)]:
        body+=f'<div class="subheading">{e(title)} · {len(items)}</div>'
        if items:
            for d in sorted(items,key=lambda x:-(x['valor_centavos'] or 0))[:2]:
                body+=f'<div class="rank"><div class="row"><span class="name">{e(name(d))}</span><span class="amount">{e(moeda(d["valor_centavos"]))}</span></div><div class="muted">{e(desc(d))} · {e(NATUREZAS.get(d["natureza_valor"],"Valor observado"))}</div></div>'
            body+=('<div class="note">Avaliar propostas comparáveis e validar escopo.</div>' if title!='Manutenções recorrentes' else '<div class="note">Identificar o ativo e avaliar a natureza dos gastos antes de propor mudanças.</div>')
        else: body+='<p class="empty">Nenhum candidato identificado.</p>'
    h.append(panel('Possibilidades de revisão',body,'Negociação e planejamento'))
    h.append('</div>')
    # Dados: separar movimento bruto de redução de custo.
    h.extend([section('dados','Confiabilidade e valores a esclarecer','Movimentações não classificadas não são despesas confirmadas'),'<div class="cols"><div class="stack">'])
    if signals:
        s=signals[0]; observed=s['positivos_nao_classificados_centavos']; base=s['mediana_tres_meses_centavos']; maxi=max(observed,base,0)
        body=f'<p>{e(data_br(s["mes"]))} · movimentação positiva não classificada</p><div class="big">{e(moeda(observed))}</div><div class="subheading">Mediana dos 3 meses anteriores</div><div class="row"><span class="muted">Referência</span><strong>{e(moeda(base))}</strong></div>{track(base,maxi,"gray")}<div class="row"><span class="muted">Observado</span><strong>{e(moeda(observed))}</strong></div>{track(observed,maxi,"amber")}'
        if base>0: body+=f'<div class="delta amber"><strong>{e(f"{observed/base:.1f}".replace(".",","))}×</strong><span> a referência</span></div>'
        conc=sorted([x for x in coverage['concentracoes'] if x['mes']==s['mes']],key=lambda x:-x['positivos_nao_classificados_centavos'])
        if conc and observed>0:
            x=conc[0]; v=x['positivos_nao_classificados_centavos']; share=100*v/observed
            body+=f'<div class="donutrow"><div class="donut" style="--pct:{max(0,min(100,share)):.3f}%"><div>{e(pct(share))}</div></div><div class="break"><div class="muted">Maior concentração</div><h3>{e(covname(x["condominio_id"]))}</h3><strong>{e(moeda(v))}</strong></div></div>'
            body+=table(['Maiores linhas da planilha','Valor'],[(str(r['linha']),moeda(r['valor_centavos'])) for r in x['maiores_linhas']],(1,))
        body+='<div class="callout warn">Verificar a natureza dos lançamentos (despesas, transferências ou outras movimentações). Não é prejuízo comprovado.</div>'
        if len(signals)>1: body+=f'<p class="note">+ {len(signals)-1} sinais temporais no detalhamento.</p>'
        h.append(panel('Movimentação financeira atípica',body,'Triagem histórica'))
    else: h.append(panel('Movimentações atípicas','<p class="empty">Nenhum sinal temporal pela regra atual.</p>'))
    dcounts=Counter(x['condominio_id'] for x in duplicates)
    body=f'<div class="big amber">{len(duplicates)}</div><p>Grupos de registros coincidentes. Nenhuma duplicidade confirmada.</p>'
    if dcounts: body+=table(['Condomínio','Grupos'],[(covname(cid),q) for cid,q in dcounts.most_common()],(1,))
    body+='<div class="callout warn">Conferir notas e comprovantes antes de corrigir ou excluir qualquer registro.</div>'
    h.append(panel('Possíveis duplicidades',body,'Conferência documental'))
    h.append('</div><div class="stack">')
    body='<p class="muted">Registros classificados</p>'
    if completeness is not None:
        body+=f'<div class="big">{e(pct(completeness))}</div>{track(completeness,100)}<div class="row"><span>{classified["registros"]} classificados</span><span>{unclassified["registros"]} não classificados</span></div>'
    else: body+='<div class="big">Sem registros</div>'
    body+=table(['Valores positivos brutos','Valor'],[('Classificados',moeda(classified['positivos_centavos'])),('Não classificados',moeda(unclassified['positivos_centavos']))],(1,))
    body+=f'<div class="callout warn"><strong>{missing} de {len(coverage["cobertura"])} condomínios</strong> sem valores positivos classificados em {e(data_br(coverage["competencia_anterior"]))}.</div><p class="note">Não são totais contábeis fechados. Não somar ao livro financeiro do aplicativo.</p>'
    h.append(panel('Qualidade da classificação',body,'Cobertura das planilhas'))
    body=table(['Fonte operacional','Registros'],[('Condomínios',len(doc['nomes_app'])),('Solicitações',app['solicitacoes']),('Lançamentos',app['lancamentos']),('Serviços',app['servicos']),('Vistorias',app['vistorias']),('Valor líquido registrado',moeda(app['pago_liquido_centavos']))],(1,))
    body+='<p class="note">Ausência de registros não comprova ausência de problemas.</p>'
    h.append(panel('Cobertura do aplicativo',body,'Monitoramento'))
    h.append('</div></div>')
    # Operação: todas as prioridades altas representadas por grupo, com detalhe integral separado.
    h.extend([section('operacao','Prioridades por condomínio',f'{len(p1)} sinais P1 · {new} novos sinais no ciclo'),'<div class="cols">'])
    groups=defaultdict(list)
    for d in p1: groups[(d['origem'],d['condominio_id'])].append(d)
    body=''
    for (origin,cid),items in sorted(groups.items(),key=lambda kv:(-len(kv[1]),str(kv[0]))):
        topics=Counter(TEMAS.get(topic(d),topic(d)) for d in items)
        source='Planilhas' if origin=='planilhas' else 'Aplicativo'
        body+=f'<div class="op"><div><span class="name">{e(nome_condominio(doc,origin,cid))}</span><small>{e(source+" · "+", ".join(f"{q} {t.lower()}" for t,q in topics.most_common()))}</small></div><span class="pill">{len(items)} P1</span></div>'
    if not groups: body='<p class="empty">Nenhum sinal P1 identificado.</p>'
    body+='<p class="note">Ordenação por quantidade, não por gravidade técnica comprovada. Cadastros de fontes distintas não são fundidos.</p>'
    h.append(panel('Onde concentrar a atenção',body,'Triagem por condomínio'))
    body=''
    if agenda:
        by=defaultdict(list)
        for d in agenda: by[(d['origem'],d['condominio_id'])].append(d)
        for (origin,cid),items in sorted(by.items(),key=lambda x:(-len(x[1]),str(x[0]))):
            ordered=sorted(items,key=lambda d:str(d['referencias'].get('proxima') or '9999'))
            body+=f'<div class="rank"><div class="row"><strong>{e(nome_condominio(doc,origin,cid))}</strong><span class="pill">{len(items)}</span></div>'
            for d in ordered[:2]: body+=f'<p>{e(desc(d))}</p>'
            if len(items)>2: body+=f'<div class="note">+ {len(items)-2} itens no detalhamento.</div>'
            body+='</div>'
        body+='<div class="callout">Prazo registrado vencido não comprova falta de execução. Conferir serviços e evidências.</div>'
    else: body='<p class="empty">Nenhum prazo de manutenção classificado como P1 neste ciclo.</p>'
    h.append(panel('Manutenções com prazo vencido',body,'Itens para verificar'))
    h.extend(['</div>',section('detalhes','Relatório completo','Aprofundamento e rastreabilidade'),'<div class="panel detailbar"><div><h3>'+e(str(len(decisions)))+' investigações preservadas</h3><p>Casos individuais, comparações, evolução e referências disponíveis no detalhamento.</p></div><a class="button" href="'+e(quote(detail_name))+'">Abrir detalhamento integral</a></div><p class="note">Prioridade P1 é triagem, não irregularidade comprovada. Valores históricos, movimentos brutos, diferenças financeiras e volumes observados não devem ser somados. A análise não autoriza intervenções nem estima economia automaticamente.</p></main><footer class="foot">HAIZE INTELLIGENCE · CONTROLADORIA · PRÉVIA LOCAL<br>Ciclo '+e(doc['execucao'])+'</footer></body></html>'])
    return '\n'.join(h)


def main():
    pasta,doc,mem=carregar_ciclo()
    referencia=date.fromisoformat(doc['central']['data_referencia']).isoformat()
    DESTINO.mkdir(parents=True,exist_ok=True)
    detalhado=DESTINO/f'DETALHAMENTO_V85_{referencia}.html'
    executivo=DESTINO/f'DIAGNOSTICO_V85_{referencia}.html'
    completo,quantidade=gerar(doc,mem)
    if quantidade != doc['carteira']['total_casos']:
        raise ValueError('Detalhamento incompleto')
    extra='<div style="max-width:800px;margin:24px auto;background:white;padding:24px;font-family:Arial,sans-serif;color:#10243d"><h2>Análise financeira complementar</h2>'+painel_financeiro(doc,detalhado=True)+'</div>'
    completo=completo.replace('</head>','<style>'+CSS_V84+'</style></head>',1).replace('</body></html>',extra+'</body></html>',1)
    preview=gerar_v85(doc,mem,detalhado.name)
    detalhado.write_text(completo,encoding='utf-8')
    executivo.write_text(preview,encoding='utf-8')
    print('HAIZE INTELLIGENCE - PREVIA V85')
    print('Referencia:',referencia)
    print('Investigacoes preservadas:',quantidade)
    print('Prioridades altas:',doc['carteira']['total_p1'])
    print('OK: Painel executivo e detalhamento gerados')
    print('OK: Nenhum email enviado; sem alteracao de producao')
    print('Arquivo:',executivo)
    os.startfile(str(executivo))


if __name__=='__main__':
    main()
