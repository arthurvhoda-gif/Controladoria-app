# -*- coding: utf-8 -*-
"""Apresentação do parecer: função pura, sem rede, banco, ou credenciais."""
from email import policy
from email.parser import BytesParser
from .previa_email_intelligence_v85 import construir


def montar(msg, doc, mem, dia, run):
    ref, html, raw, n = construir(doc, mem)
    if ref != dia.isoformat() or doc['execucao'] != run or n != doc['carteira']['total_casos']:
        raise ValueError('RELATORIO_V85_REFERENCIA')
    previa = BytesParser(policy=policy.default).parsebytes(raw)
    anexos = list(previa.iter_attachments())
    if len(anexos) != 2:
        raise ValueError('RELATORIO_V85_ANEXOS')
    msg.set_content(
        f'HAIZE Intelligence | Parecer integrado {ref}\n'
        f'{n} sinais para investigação; {doc["carteira"]["total_p1"]} prioridades altas.\n'
        'Economia comprovada: não apurada. Consulte o corpo HTML e os dois anexos.\n'
        'Confidencial. Prioridades não comprovam irregularidades.\n',
        charset='utf-8', cte='base64'
    )
    msg.add_alternative(html, subtype='html', charset='utf-8', cte='base64')
    for p in anexos:
        texto = p.get_content().replace('CONFIDENCIAL · PRÉVIA LOCAL', 'CONFIDENCIAL · USO INTERNO').replace('CONTROLADORIA · PRÉVIA LOCAL', 'CONTROLADORIA · USO INTERNO').replace('Prévia privada — sem envio de e-mail', 'Relatório privado — uso interno')
        msg.add_attachment(texto, subtype='html', charset='utf-8', cte='base64', filename=p.get_filename())
    msg.set_boundary('haize-v85-'+run+'-mixed')
    list(msg.iter_parts())[0].set_boundary('haize-v85-'+run+'-alt')
    return msg.as_bytes()
