# -*- coding: utf-8 -*-
"""Ensaio local de e-mail V85. Não usa SMTP, banco, credenciais ou agendamento."""
import os
from collections import Counter
from datetime import date
from email.message import EmailMessage
from email.parser import BytesParser
from email import policy
from urllib.parse import quote

from .previa_relatorio_executivo_v81 import carregar_ciclo, gerar, moeda, data_br, e, DESTINO, traduzir_fato
from .previa_relatorio_executivo_v82 import nome_condominio
from .previa_relatorio_executivo_v84 import painel_financeiro, CSS as CSS_V84
from .previa_relatorio_executivo_v85 import gerar_v85, history_values


def body(doc, mem):
    central = doc['central']; ds = central['decisoes']; cov = doc['cobertura_financeira']
    p1 = [d for d in ds if d['prioridade']==1]
    if len(ds)!=doc['carteira']['total_casos'] or len(p1)!=doc['carteira']['total_p1']:
        raise ValueError('Contagens divergentes')
    hist = sorted(central['resultados'].get('historico',{}).get('casos',[]),key=lambda c:-c['impacto_centavos'])
    finances = sorted([d for d in ds if d['chave'].startswith('solicitacao:')],key=lambda d:(d['prioridade'],-(d['valor_centavos'] or 0),d['chave']))
    duplicates = cov['candidatos_duplicidade']
    missing = sum(x['competencia_anterior_sem_positivo_classificado'] for x in cov['cobertura'])
    new = sum(x['contagem'].get('novo',0) for x in mem['origens'].values())
    ct = cov['totais']['classificado']['registros']; nt = cov['totais']['nao_classificado']['registros']
    classified = f'{100*ct/(ct+nt):.1f}%'.replace('.',',') if ct+nt else 'Sem registros'
    def title(s): return '<h2 style="font-size:19px;color:#10243d;margin:25px 0 12px">'+e(s)+'</h2>'
    def text(s): return '<p style="margin:8px 0;color:#475569;font-size:14px;line-height:1.6">'+e(s)+'</p>'
    def metric(label,value,color='#10243d'):
        return '<td width="50%" valign="top" bgcolor="#f0f4f8" style="padding:12px;word-break:break-word"><span style="color:#52667a;font-size:12px">'+e(label)+'</span><br><strong style="font-size:24px;color:'+color+'">'+e(value)+'</strong></td>'
    def rank(name,sub,val,action):
        return '<tr><td style="border-bottom:1px solid #dce5ee;padding:13px 0"><strong style="color:#10243d">'+e(name)+'</strong><br><span style="font-size:13px;color:#475569">'+e(sub)+'</span><br><strong style="color:#ae343c;font-size:19px">'+e(val)+'</strong><br><span style="font-size:13px;color:#334155">'+e(action)+'</span></td></tr>'
    h=['<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head><body style="margin:0;background:#eef2f6;font-family:Arial,sans-serif"><table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr><td align="center"><table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:640px;background:#fff"><tr><td bgcolor="#10243d" style="padding:24px;color:#fff"><span style="font-size:12px;letter-spacing:2px;color:#bdcede">HAIZE INTELLIGENCE | CONFIDENCIAL</span><h1 style="font-size:26px;margin:14px 0 4px">Visão executiva semanal</h1><span style="font-size:14px;color:#dbeafe">'+e(data_br(central['data_referencia']))+'</span></td></tr><tr><td style="padding:20px">',title('Panorama'),'<table role="presentation" width="100%" cellspacing="5" cellpadding="0"><tr>',metric('Prioridades altas',len(p1),'#ae343c'),metric('Novos sinais',new),'</tr><tr>',metric('Aumentos investigados',len(hist)),metric('Possíveis duplicidades',len(duplicates),'#926011'),'</tr></table>',text('Economia comprovada: não apurada neste ciclo. Prioridades são sinais para conferência, não irregularidades confirmadas.'),title('Onde investigar redução de custos')]
    if hist:
        h.append('<table width="100%" cellspacing="0" cellpadding="0">')
        for c in hist[:3]:
            base,recent,diff=history_values(c)
            top=max(c['decomposicao'],key=lambda x:x['contribuicao_centavos'])
            h.append(rank(nome_condominio(doc,'planilhas',c['condominio_id']),c['categoria']+' | '+f'{100*diff/base:.1f}%'.replace('.',',')+' acima da referência','+ '+moeda(diff),'Conferir primeiro: '+top['descricao_normalizada']+'.'))
        h.append('</table>')
        h.append(text('Diferenças históricas exploratórias, sem fechamento confirmado. Referência = 3 × mediana mensal dos três primeiros meses. Não são economias recuperáveis.'))
    else: h.append(text('Nenhuma categoria atendeu à regra de aumento histórico nos registros disponíveis.'))
    h.append(title('Compras e pagamentos'))
    if finances:
        h.append('<table width="100%" cellspacing="0" cellpadding="0">')
        for d in finances[:3]:
            h.append(rank(nome_condominio(doc,d['origem'],d['condominio_id']), 'Solicitação nº '+str(d['referencias']['solicitacao_id'])+' | '+traduzir_fato(d['fato']),moeda(d['valor_centavos']),'Conciliar valores e comprovantes.'))
        h.append('</table>')
    else: h.append(text('Nenhum sinal nesta categoria nos registros disponíveis.'))
    h.append(title('Prioridades por condomínio'))
    counts=Counter((d['origem'],d['condominio_id']) for d in p1)
    if counts:
        h.append('<table width="100%" cellspacing="0" cellpadding="0">')
        for (orig,cid),q in counts.most_common():
            h.append('<tr><td style="padding:8px 0;border-bottom:1px solid #e2e8f0;font-size:13px">'+e(nome_condominio(doc,orig,cid))+'<br><small style="color:#64748b">'+('Planilhas' if orig=='planilhas' else 'Aplicativo')+'</small></td><td align="right" style="color:#ae343c;font-weight:bold">'+str(q)+' P1</td></tr>')
        h.append('</table>')
    else: h.append(text('Nenhum sinal P1 identificado.'))
    h.append(title('Confiabilidade da análise'))
    h.append(text(f'{classified} dos registros classificados.' if ct+nt else 'Sem registros para avaliar a classificação.'))
    h.append(text(f'{missing} de {len(cov["cobertura"])} condomínios sem valores positivos classificados em {data_br(cov["competencia_anterior"])}.'))
    signals=sorted(cov['sinais'],key=lambda x:x['mes'],reverse=True)
    if signals:
        s=signals[0]; v=s['positivos_nao_classificados_centavos']; ref=s['mediana_tres_meses_centavos']
        h.append(text('Movimentação positiva não classificada em '+data_br(s['mes'])+': '+moeda(v)+' (mediana anterior: '+moeda(ref)+'). Não é prejuízo comprovado.'))
    h.extend([title('Relatórios anexos'),text('Visão executiva V85: painel completo com gráficos e comparações. Detalhamento: todas as '+str(len(ds))+' investigações e referências. Baixe e abra os arquivos HTML no navegador.'),text('Não somar valores de naturezas distintas ou cruzar valores das planilhas com pagamentos do aplicativo sem conciliação.'),'</td></tr><tr><td bgcolor="#10243d" style="padding:16px;text-align:center;color:#cbd5e1;font-size:11px">HAIZE INTELLIGENCE · USO PRIVADO</td></tr></table></td></tr></table></body></html>'])
    return ''.join(h)


def construir(doc,mem):
    ref=date.fromisoformat(doc['central']['data_referencia']).isoformat()
    det_name=f'DETALHAMENTO_V85_{ref}.html'
    dash_name=f'DIAGNOSTICO_V85_{ref}.html'
    full,n=gerar(doc,mem)
    if n!=doc['carteira']['total_casos']: raise ValueError('Detalhamento incompleto')
    extra='<div style="max-width:800px;margin:24px auto;background:white;padding:24px;font-family:Arial,sans-serif;color:#10243d"><h2>Análise financeira complementar</h2>'+painel_financeiro(doc,detalhado=True)+'</div>'
    full=full.replace('</head>','<style>'+CSS_V84+'</style></head>',1).replace('</body></html>',extra+'</body></html>',1)
    dash=gerar_v85(doc,mem,det_name)
    # Anexos abertos separadamente não têm acesso garantido ao arquivo vizinho.
    link='<a class="button" href="'+e(quote(det_name))+'">Abrir detalhamento integral</a>'
    if dash.count(link)!=1: raise ValueError('Link do detalhamento divergente')
    dash=dash.replace(link,'<span class="muted">Consulte o anexo de detalhamento do e-mail.</span>')
    html=body(doc,mem)
    msg=EmailMessage(policy=policy.SMTP)
    # Identidades deliberadamente não entregáveis; ensaio sem acesso à configuração real.
    msg['From']='HAIZE Intelligence <previa@example.invalid>'
    msg['To']='previa@example.invalid'
    msg['Subject']='[PRÉVIA LOCAL - NÃO ENVIAR] HAIZE INTELLIGENCE | '+ref
    msg.set_content(f'Prévia local. Referência: {ref}. {n} sinais, {doc["carteira"]["total_p1"]} P1. Economia comprovada: não apurada. Consulte a versão HTML e os dois anexos.')
    msg.add_alternative(html,subtype='html')
    msg.add_attachment(dash,subtype='html',filename=dash_name)
    msg.add_attachment(full,subtype='html',filename=det_name)
    raw=msg.as_bytes()
    parsed=BytesParser(policy=policy.default).parsebytes(raw)
    if parsed.defects or any(p.defects for p in parsed.walk()): raise ValueError('MIME inválido')
    attachments=list(parsed.iter_attachments())
    if [p.get_filename() for p in attachments]!=[dash_name,det_name]: raise ValueError('Anexos divergentes')
    if any(p.get_content_type()!='text/html' for p in attachments): raise ValueError('Tipo de anexo divergente')
    if not parsed.get_body(preferencelist=('plain',)) or not parsed.get_body(preferencelist=('html',)): raise ValueError('Corpo alternativo ausente')
    return ref,html,raw,n


def main():
    _,doc,mem=carregar_ciclo()
    ref,html,raw,n=construir(doc,mem)
    out=DESTINO/'EMAIL_V85_LOCAL';out.mkdir(parents=True,exist_ok=True)
    preview=out/f'CORPO_EMAIL_{ref}.html'
    preview.write_text(html,encoding='utf-8')
    (out/f'PREVIA_EMAIL_{ref}.eml').write_bytes(raw)
    print('PREVIA DE EMAIL V85 GERADA')
    print('Referencia:',ref)
    print('Investigacoes preservadas:',n)
    print('OK: Corpo HTML e alternativa de texto')
    print('OK: Dois anexos HTML')
    print('OK: Estrutura MIME conferida')
    print('Tamanho da mensagem:',len(raw),'bytes (limite atual do envio oficial: 1048576)')
    print('NENHUM EMAIL ENVIADO; PRODUCAO INTACTA')
    print('Previa:',preview)
    os.startfile(str(preview))

if __name__=='__main__': main()
