"""Serviços internos V2: múltiplos executores e fiscalizadores por solicitação.

WhatsApp não é integrado nesta etapa; apenas avisos internos. Registros V1 sem
participantes continuam legíveis via fallback da coluna responsavel_id.
"""
from datetime import date, datetime, timezone
from io import BytesIO
from collections import defaultdict
from zoneinfo import ZoneInfo
from typing import Literal
from types import SimpleNamespace

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_, case
from sqlalchemy.orm import Session, load_only

import models
import push_automatico
from database import SessionLocal

router = APIRouter(prefix='/servicos', tags=['Serviços internos'])

STATUS_NOVO = 'Aguardando ciência'
STATUS_CIENTE = 'Recebido'
STATUS_EXECUCAO = 'Em andamento'
STATUS_FISCALIZACAO = 'Aguardando fiscalização'
STATUS_VALIDACAO = 'Aguardando validação'
STATUS_FECHADO = 'Concluído'
STATUS_EXEC_CONCLUIDO = 'Finalizado'
STATUS_FISC_APROVADO = 'Aprovado'
STATUS_DISPENSADO = 'Dispensado'
PRIORIDADES = ('Baixa', 'Normal', 'Alta', 'Urgente')
MAX_FOTO_ENTRADA = 4 * 1024 * 1024  # 4 MiB por arquivo antes de compactar
MAX_FOTOS_SERVICO = 15
ETAPAS_FOTOS = {'antes', 'durante', 'depois', 'fiscalizacao'}
Image.MAX_IMAGE_PIXELS = 18_000_000


def sessao():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def agora():
    return datetime.now(timezone.utc)


def hoje():
    return datetime.now(ZoneInfo('America/Sao_Paulo')).date()


class ServicoNovo(BaseModel):
    condominio_id: int = Field(gt=0)
    # responsavel_id permanece compatível com a V1 e com testes antigos.
    responsavel_id: int | None = Field(default=None, gt=0)
    executores_ids: list[int] = Field(default_factory=list, max_length=30)
    fiscalizadores_ids: list[int] = Field(default_factory=list, max_length=30)
    titulo: str = Field(min_length=4, max_length=180)
    descricao: str = Field(min_length=5, max_length=4000)
    prioridade: Literal['Baixa', 'Normal', 'Alta', 'Urgente'] = 'Normal'
    prazo: date


class ServicoAcao(BaseModel):
    acao: Literal['confirmar', 'iniciar', 'concluir', 'concluir_validar', 'validar', 'devolver']
    observacao: str = Field(default='', max_length=3000)


def obter_usuario(request: Request, db: Session):
    user = db.get(models.Usuario, request.state.auth_user_id)
    if user is None:
        raise HTTPException(401, detail='Usuário não encontrado.')
    return user


def obter_usuario_leitura(request, db):
    # Somente dados da identidade validada pelo servidor,
    # dentro da requisicao atual. Nunca dados do cliente.
    if getattr(request.state, 'auth_validado_turbo', False) is True:
        uid = request.state.auth_user_id
        perfil = request.state.auth_user_role

        if type(uid) is not int or uid <= 0:
            raise HTTPException(401, detail='Usuario invalido.')

        if perfil not in ('Controladoria', 'Solicitante', 'Checklist'):
            raise HTTPException(403, detail='Perfil nao autorizado.')

        return SimpleNamespace(
            id=uid,
            nome=request.state.auth_user_name,
            perfil=perfil,
            condominio_id=request.state.auth_condominio_id,
        )

    return obter_usuario(request, db)


def participantes_legados(servico):
    # Compatibilidade: tarefas V1 sem participantes nao sao alteradas em GET.
    if servico.responsavel_id:
        return [models.ServicoParticipante(
            servico_id=servico.id, usuario_id=servico.responsavel_id,
            usuario_nome=servico.responsavel_nome, papel='executor',
            status={STATUS_NOVO: STATUS_NOVO, STATUS_CIENTE: STATUS_CIENTE,
                    STATUS_EXECUCAO: STATUS_EXECUCAO,
                    STATUS_VALIDACAO: STATUS_EXEC_CONCLUIDO,
                    STATUS_FECHADO: STATUS_EXEC_CONCLUIDO}.get(servico.status, STATUS_NOVO),
        )]
    return []


def participantes(db, servico):
    registros = db.query(models.ServicoParticipante).filter(
        models.ServicoParticipante.servico_id == servico.id
    ).order_by(models.ServicoParticipante.id).all()
    return registros if registros else participantes_legados(servico)


def garantir_participantes_legados(db, servico):
    atuais = db.query(models.ServicoParticipante).filter(
        models.ServicoParticipante.servico_id == servico.id
    ).first()
    if not atuais and servico.responsavel_id:
        p = participantes(db, servico)[0]
        db.add(p)
        db.flush()


def pessoa_visivel(p, servico, user):
    return p.usuario_id == user.id and (
        user.perfil != 'Checklist' or (
            user.condominio_id is not None and user.condominio_id == servico.condominio_id
        )
    )


def visivel(servico, user, db=None):
    if user.perfil == 'Controladoria':
        return True
    if db is None:
        return servico.responsavel_id == user.id and pessoa_visivel(
            models.ServicoParticipante(usuario_id=user.id), servico, user)
    return any(pessoa_visivel(p, servico, user) for p in participantes(db, servico))


def obter_servico(db: Session, id_servico: int, user):
    servico = db.get(models.ServicoInterno, id_servico)
    if not servico or not visivel(servico, user, db):
        raise HTTPException(404, detail='Serviço não encontrado.')
    return servico


def evento(db, servico, autor, acao, observacao=''):
    registro = models.ServicoEvento(
        servico_id=servico.id, autor_id=autor.id, autor_nome=autor.nome,
        acao=acao, observacao=observacao.strip(), criado_em=agora(),
    )
    db.add(registro)
    db.flush()  # ID disponivel para todos os avisos desta acao, sem commit antecipado
    return registro


TIPOS_AVISO = frozenset(('nova_tarefa', 'designacao_fiscal', 'pronto_fiscalizacao', 'devolucao', 'validacao_final', 'servico_validado'))




def notificar(db, destino_id, servico, mensagem, *, evento_origem=None, tipo_evento=None):
    if tipo_evento is not None and tipo_evento not in TIPOS_AVISO:
        raise ValueError('Tipo de aviso desconhecido.')
    if tipo_evento is not None and evento_origem is None:
        raise ValueError('Aviso tipado exige evento de origem.')
    if not destino_id:
        return
    if evento_origem is not None and (
        evento_origem.id is None or evento_origem.servico_id != servico.id
    ):
        raise ValueError('Evento de origem inconsistente com a tarefa.')
    aviso = models.ServicoAviso(
        usuario_id=destino_id, servico_id=servico.id,
        evento_id=evento_origem.id if evento_origem is not None else None,
        mensagem=mensagem, tipo_evento=tipo_evento, criado_em=agora(),
    )
    db.add(aviso)
    # V7.5: fila por dispositivo na MESMA transacao. Por padrao, desligada.
    push_automatico.enfileirar_aviso(db, aviso)
    # Na mesma transação: sem aviso persistido, não há item para WhatsApp.
    # Sem consentimento prévio, não há fila de envio.
    preferencia = db.get(models.PreferenciaWhatsApp, destino_id)
    if preferencia and preferencia.consentimento and preferencia.telefone:
        db.flush()  # gera o ID do aviso, sem fazer commit antecipado
        db.add(models.FilaWhatsApp(
            aviso_id=aviso.id, usuario_id=destino_id,
            servico_id=servico.id, status='preparada', criada_em=agora(),
        ))




def publicar_para(db, servico, pessoas, mensagem, excluir=None, *, evento_origem=None, tipo_evento=None):
    ids = {p.usuario_id for p in pessoas if p.usuario_id and p.usuario_id != excluir}
    for uid in ids:
        notificar(db, uid, servico, mensagem, evento_origem=evento_origem, tipo_evento=tipo_evento)


def perfis_participantes(db, pessoas):
    ids = {p.usuario_id for p in pessoas if p.usuario_id is not None}
    return dict(db.query(models.Usuario.id, models.Usuario.perfil).filter(models.Usuario.id.in_(ids)).all()) if ids else {}


def status_participante(p, perfis):
    if p.status == STATUS_NOVO and perfis.get(p.usuario_id) in ('Controladoria', 'Solicitante'):
        return STATUS_CIENTE
    return p.status


def rotulo_participante(p, perfis):
    status = status_participante(p, perfis)
    if status == STATUS_CIENTE and perfis.get(p.usuario_id) in ('Controladoria', 'Solicitante') and p.confirmado_em is None:
        return 'Ciência dispensada'
    return status


def fiscais_independentes(pessoas, perfis):
    # Controladoria faz uma única validação final; demais fiscalizadores mantêm sua etapa.
    return [p for p in pessoas if p.papel == 'fiscalizador' and perfis.get(p.usuario_id) != 'Controladoria']


def foto_conclusao(db, servico, participante):
    """Evidência própria, após o início ou a última devolução, nunca foto inicial."""
    q = db.query(models.ServicoFoto.id).filter(
        models.ServicoFoto.servico_id == servico.id,
        models.ServicoFoto.usuario_id == participante.usuario_id,
        models.ServicoFoto.etapa == 'depois',
        models.ServicoFoto.tamanho_bytes > 0,
    )
    inicio = participante.iniciado_em or servico.criado_em
    if inicio is not None:
        q = q.filter(models.ServicoFoto.criado_em >= inicio)
    devolucao = db.query(models.ServicoEvento).filter_by(servico_id=servico.id, acao='devolver').order_by(models.ServicoEvento.id.desc()).first()
    if devolucao is not None:
        q = q.filter(models.ServicoFoto.criado_em > devolucao.criado_em)
    return q.first() is not None


def derivar_status(pessoas, perfis=None):
    perfis = perfis or {}
    executores = [p for p in pessoas if p.papel == 'executor']
    fiscais = fiscais_independentes(pessoas, perfis)
    if not executores:
        return STATUS_NOVO
    if not all(p.status == STATUS_EXEC_CONCLUIDO for p in executores):
        if any(p.status in (STATUS_EXECUCAO, STATUS_EXEC_CONCLUIDO) for p in executores):
            return STATUS_EXECUCAO
        if all(status_participante(p, perfis) != STATUS_NOVO for p in executores):
            return STATUS_CIENTE
        return STATUS_NOVO
    if fiscais and not all(p.status == STATUS_FISC_APROVADO for p in fiscais):
        return STATUS_FISCALIZACAO
    return STATUS_VALIDACAO


def status_efetivo(servico, pessoas, perfis):
    # Compatibilidade com tarefas abertas na versão anterior, sem alterar dados em GET.
    if servico.status == STATUS_FECHADO or not pessoas:
        return servico.status
    if any(perfis.get(p.usuario_id) in ('Controladoria', 'Solicitante') for p in pessoas):
        return derivar_status(pessoas, perfis)
    return servico.status


def serializar(servico, db=None, user=None, pessoas=None, perfis=None):
    if pessoas is None:
        pessoas = participantes(db, servico) if db else []
    executores = [p for p in pessoas if p.papel == 'executor']
    fiscais = [p for p in pessoas if p.papel == 'fiscalizador']
    if perfis is None:
        perfis = perfis_participantes(db, pessoas) if db is not None else {}
    atual = status_efetivo(servico, pessoas, perfis)
    obrigatoria = False
    evidencia_ok = False
    acoes = []
    if user is not None:
        me = next((p for p in pessoas if p.usuario_id == user.id), None)
        if me and status_participante(me, perfis) == STATUS_NOVO and atual != STATUS_FECHADO:
            acoes.append('confirmar')
        if me and me.papel == 'executor':
            if status_participante(me, perfis) == STATUS_CIENTE and atual != STATUS_FECHADO:
                acoes.append('iniciar')
            if me.status == STATUS_EXECUCAO and atual != STATUS_FECHADO:
                direto = (
                    user.perfil == 'Controladoria'
                    and not fiscais
                    and all(p.usuario_id == user.id
                            or p.status == STATUS_EXEC_CONCLUIDO
                            for p in executores)
                )
                acoes.append('concluir_validar' if direto else 'concluir')
                obrigatoria = user.perfil == 'Checklist'
                evidencia_ok = foto_conclusao(db, servico, me) if obrigatoria else False
        if me and me.papel == 'fiscalizador' and user.perfil != 'Controladoria' and atual == STATUS_FISCALIZACAO and status_participante(me, perfis) == STATUS_CIENTE:
            acoes += ['validar', 'devolver']
        if user.perfil == 'Controladoria' and atual == STATUS_VALIDACAO:
            acoes += ['validar', 'devolver']
    return {
        'id': servico.id, 'condominio_id': servico.condominio_id,
        'condominio': servico.condominio_nome,
        'responsavel_id': servico.responsavel_id,
        'responsavel': servico.responsavel_nome,
        'executores': [{'usuario_id': p.usuario_id, 'nome': p.usuario_nome,
                        'status': rotulo_participante(p, perfis)} for p in executores],
        'fiscalizadores': [{'usuario_id': p.usuario_id, 'nome': p.usuario_nome,
                            'status': rotulo_participante(p, perfis)} for p in fiscais],
        'acoes_disponiveis': list(dict.fromkeys(acoes)),
        'foto_conclusao_obrigatoria': obrigatoria, 'foto_conclusao_ok': evidencia_ok,
        'foto_conclusao_registrada': evidencia_ok,
        'fiscalizacao_final_controladoria': bool(
            user is not None and user.perfil == 'Controladoria'
            and atual == STATUS_VALIDACAO and any(
                p.usuario_id == user.id for p in fiscais)),
        'criador_id': servico.criador_id, 'criador': servico.criador_nome,
        'titulo': servico.titulo, 'descricao': servico.descricao,
        'prioridade': servico.prioridade, 'prazo': servico.prazo.isoformat(),
        'status': atual,
        'criado_em': servico.criado_em.isoformat() if servico.criado_em else None,
        'atualizado_em': servico.atualizado_em.isoformat() if servico.atualizado_em else None,
        'atrasado': servico.status != STATUS_FECHADO and servico.prazo < hoje(),
    }





@router.get('/responsaveis')
def responsaveis(request: Request, db: Session = Depends(sessao)):
    user = obter_usuario_leitura(request, db)
    if user.perfil != 'Controladoria':
        raise HTTPException(403, detail='Somente Controladoria.')
    pessoas = db.query(models.Usuario).filter(
        models.Usuario.perfil.in_(['Checklist', 'Solicitante', 'Controladoria'])
    ).order_by(models.Usuario.nome).all()
    return [{'id': p.id, 'nome': p.nome, 'perfil': p.perfil,
             'condominio_id': p.condominio_id} for p in pessoas]


@router.get('')
def listar(request: Request, db: Session = Depends(sessao)):
    user = obter_usuario_leitura(request, db)
    query = db.query(models.ServicoInterno)
    if user.perfil == 'Checklist' and not user.condominio_id:
        return []
    if user.perfil != 'Controladoria':
        subq = db.query(models.ServicoParticipante.servico_id).filter(
            models.ServicoParticipante.usuario_id == user.id
        )
        query = query.filter(or_(
            models.ServicoInterno.id.in_(subq),
            and_(models.ServicoInterno.responsavel_id == user.id,
                 ~models.ServicoInterno.id.in_(db.query(models.ServicoParticipante.servico_id)))
        ))
        if user.perfil == 'Checklist':
            query = query.filter(models.ServicoInterno.condominio_id == user.condominio_id)
    itens = query.order_by(models.ServicoInterno.id.desc()).limit(500).all()
    if not itens:
        return []
    # Antigo: uma ida ao Neon para CADA tarefa (N+1).
    # Novo: busca participantes de todas as tarefas visiveis em uma consulta.
    por_servico = defaultdict(list)
    atuais = db.query(models.ServicoParticipante).filter(
        models.ServicoParticipante.servico_id.in_([s.id for s in itens])
    ).order_by(models.ServicoParticipante.id).all()
    for pessoa in atuais:
        por_servico[pessoa.servico_id].append(pessoa)
    pessoas_por_servico = {
        s.id: por_servico.get(s.id) or participantes_legados(s)
        for s in itens
    }

    perfis = perfis_participantes(
        db,
        [
            p
            for pessoas in pessoas_por_servico.values()
            for p in pessoas
        ],
    )

    return [
        serializar(
            s, db, user,
            pessoas=pessoas_por_servico[s.id],
            perfis=perfis,
        )
        for s in itens
    ]


@router.post('', status_code=201)
def criar(dados: ServicoNovo, request: Request, db: Session = Depends(sessao),
          background_tasks: BackgroundTasks = None):
    autor = obter_usuario(request, db)
    if autor.perfil != 'Controladoria':
        raise HTTPException(403, detail='Somente Controladoria pode criar serviços.')
    cond = db.get(models.Condominio, dados.condominio_id)
    if not cond:
        raise HTTPException(400, detail='Condomínio inválido.')
    exec_ids = dados.executores_ids or ([dados.responsavel_id] if dados.responsavel_id else [])
    fiscais_ids = dados.fiscalizadores_ids
    if not exec_ids or len(exec_ids) > 30 or len(fiscais_ids) > 30:
        raise HTTPException(400, detail='Selecione de 1 a 30 executores e até 30 fiscalizadores.')
    if any(type(uid) is not int or uid <= 0 for uid in exec_ids + fiscais_ids):
        raise HTTPException(400, detail='Participante inválido.')
    if len(set(exec_ids)) != len(exec_ids) or len(set(fiscais_ids)) != len(fiscais_ids):
        raise HTTPException(400, detail='Participantes duplicados não são permitidos.')
    if set(exec_ids) & set(fiscais_ids):
        raise HTTPException(400, detail='Uma pessoa não pode executar e fiscalizar a mesma tarefa.')
    ids = set(exec_ids + fiscais_ids)
    pessoas = db.query(models.Usuario).filter(models.Usuario.id.in_(ids)).all()
    por_id = {p.id: p for p in pessoas}
    if len(por_id) != len(ids):
        raise HTTPException(400, detail='Um dos participantes não foi encontrado.')
    for pessoa in pessoas:
        if pessoa.perfil not in ('Checklist', 'Solicitante', 'Controladoria'):
            raise HTTPException(400, detail='Participante sem perfil permitido.')
        if pessoa.perfil == 'Checklist' and pessoa.condominio_id != cond.id:
            raise HTTPException(400, detail=f'{pessoa.nome} não está vinculado ao condomínio escolhido.')
    if dados.prazo < hoje():
        raise HTTPException(400, detail='O prazo não pode estar no passado.')
    if len(dados.titulo.strip()) < 4 or len(dados.descricao.strip()) < 5:
        raise HTTPException(400, detail='Título ou descrição inválida.')

    principal = por_id[exec_ids[0]]
    servico = models.ServicoInterno(
        condominio_id=cond.id, condominio_nome=cond.nome,
        responsavel_id=principal.id, responsavel_nome=principal.nome,
        criador_id=autor.id, criador_nome=autor.nome,
        titulo=dados.titulo.strip(), descricao=dados.descricao.strip(),
        prioridade=dados.prioridade, prazo=dados.prazo,
        status=STATUS_NOVO, criado_em=agora(), atualizado_em=agora(),
    )
    db.add(servico)
    db.flush()
    evento_criacao = evento(db, servico, autor, 'criado',
           f'Executores: {", ".join(por_id[i].nome for i in exec_ids)}; '
           f'Fiscalizadores: {", ".join(por_id[i].nome for i in fiscais_ids) or "nenhum"}')
    criados = []
    for papel, lista in (('executor', exec_ids), ('fiscalizador', fiscais_ids)):
        for uid in lista:
            pessoa = por_id[uid]
            requer_ciencia = pessoa.perfil == 'Checklist'
            participante = models.ServicoParticipante(
                servico_id=servico.id, usuario_id=uid,
                usuario_nome=pessoa.nome, papel=papel,
                status=STATUS_NOVO if requer_ciencia else STATUS_CIENTE,
                confirmado_em=None,
            )
            db.add(participante)
            criados.append(participante)
            if not requer_ciencia:
                # Registro de auditoria: o usuário NÃO confirmou manualmente.
                evento(db, servico, autor, 'ciencia_automatica',
                       f'Ciência dispensada para {pessoa.nome} ({pessoa.perfil}), designado como {papel}.')
            notificar(db, uid, servico, (
                f'Nova tarefa para executar: {servico.titulo}' if papel == 'executor'
                else f'Você foi designado para fiscalizar: {servico.titulo}'
            ), evento_origem=evento_criacao, tipo_evento='nova_tarefa' if papel == 'executor' else 'designacao_fiscal')
    servico.status = derivar_status(
        criados, {uid: p.perfil for uid, p in por_id.items()})
    db.commit()
    if background_tasks is not None and push_automatico.despacho_habilitado():
        background_tasks.add_task(push_automatico.processar_fila)
    db.refresh(servico)
    return serializar(servico, db, autor)


def _avisos_visiveis(db: Session, user):
    """Mesma regra de acesso da tarefa para listar e marcar avisos.

    O aviso pode ter sido emitido antes de uma troca de condomínio ou da
    revogação da participação; isso não dá acesso permanente ao conteúdo.
    Filtrar ANTES do limite evita que avisos antigos e inacessíveis ocultem
    avisos legítimos mais antigos na central.
    """
    consulta = (
        db.query(models.ServicoAviso)
        .join(models.ServicoInterno,
              models.ServicoAviso.servico_id == models.ServicoInterno.id)
        .filter(models.ServicoAviso.usuario_id == user.id)
    )
    if user.perfil == 'Controladoria':
        return consulta
    if user.perfil not in ('Checklist', 'Solicitante'):
        return consulta.filter(False)

    # Participantes efetivos têm precedência sobre o responsável legado.
    # O fallback legado só vale quando não há NENHUM participante registrado.
    participantes_existentes = db.query(models.ServicoParticipante.id).filter(
        models.ServicoParticipante.servico_id == models.ServicoInterno.id
    ).exists()
    participacao_atual = db.query(models.ServicoParticipante.id).filter(
        models.ServicoParticipante.servico_id == models.ServicoInterno.id,
        models.ServicoParticipante.usuario_id == user.id,
    ).exists()
    autorizado = or_(
        participacao_atual,
        and_(~participantes_existentes,
             models.ServicoInterno.responsavel_id == user.id),
    )
    if user.perfil == 'Checklist':
        if user.condominio_id is None:
            return consulta.filter(False)
        autorizado = and_(
            autorizado, models.ServicoInterno.condominio_id == user.condominio_id
        )
    return consulta.filter(autorizado)


@router.get('/alertas-prazos')
def alertas_prazos(request: Request, db: Session = Depends(sessao)):
    """Pendências de PRAZO, recalculadas no servidor, sem gerar mensagens.

    Não usa fila WhatsApp nem registra aviso a cada leitura: uma tarefa
    atrasada aparece até ser concluída, sem inundar a caixa de notificações.
    Escopo idêntico ao de /servicos, inclusive na compatibilidade legada.
    """
    user = obter_usuario_leitura(request, db)
    if user.perfil not in ('Controladoria', 'Checklist', 'Solicitante'):
        raise HTTPException(403, detail='Perfil não autorizado.')
    if user.perfil == 'Checklist' and not user.condominio_id:
        return {'total': 0, 'alertas': []}
    query = db.query(models.ServicoInterno).filter(
        models.ServicoInterno.status != STATUS_FECHADO,
        models.ServicoInterno.prazo < hoje(),
    )
    if user.perfil != 'Controladoria':
        vinculados = db.query(models.ServicoParticipante.servico_id).filter(
            models.ServicoParticipante.usuario_id == user.id
        )
        registrados = db.query(models.ServicoParticipante.servico_id)
        query = query.filter(or_(
            models.ServicoInterno.id.in_(vinculados),
            and_(models.ServicoInterno.responsavel_id == user.id,
                 ~models.ServicoInterno.id.in_(registrados)),
        ))
        if user.perfil == 'Checklist':
            query = query.filter(models.ServicoInterno.condominio_id == user.condominio_id)
    total = query.count()
    servicos = query.order_by(
        models.ServicoInterno.prazo.asc(), models.ServicoInterno.id.asc()
    ).limit(100).all()
    return {
        'total': total,
        'alertas': [{
            'servico_id': item.id,
            'titulo': item.titulo,
            'condominio': item.condominio_nome,
            'prazo': item.prazo.isoformat(),
            'dias_atraso': (hoje() - item.prazo).days,
        } for item in servicos],
        'limite': 100,
    }


def expressao_aviso_resolvido(db, user):
    a, s, p, e = models.ServicoAviso, models.ServicoInterno, models.ServicoParticipante, models.ServicoEvento
    vinculo = db.query(p.id).filter(p.servico_id == a.servico_id, p.usuario_id == a.usuario_id)
    tem_execucao = vinculo.filter(p.papel == 'executor', p.status.in_((STATUS_EXECUCAO, STATUS_EXEC_CONCLUIDO))).exists()
    tem_ciencia = vinculo.filter(p.status != STATUS_NOVO).exists()
    tem_fiscalizacao = vinculo.filter(p.papel == 'fiscalizador', p.status.in_((STATUS_FISC_APROVADO, STATUS_DISPENSADO))).exists()
    concluiu = vinculo.filter(p.papel == 'executor', p.status == STATUS_EXEC_CONCLUIDO).exists()
    anterior_a_devolucao = db.query(e.id).filter(e.servico_id == a.servico_id, e.acao == 'devolver', e.id > a.evento_id).exists()
    fechou = s.status == STATUS_FECHADO
    # Tipos NULL são legados: não inferir a intenção pelo texto da mensagem.
    # 'servico_validado' é informativo e permanece até a leitura real.
    ciencia = tem_execucao if user.perfil != 'Checklist' else tem_ciencia
    return case(
        (a.tipo_evento == 'nova_tarefa', or_(fechou, ciencia, and_(~vinculo.exists(), s.status != STATUS_NOVO))),
        (a.tipo_evento == 'designacao_fiscal', or_(
            fechou,
            tem_ciencia if user.perfil == 'Checklist' else tem_fiscalizacao,
            user.perfil == 'Controladoria'
        )),
        (a.tipo_evento == 'pronto_fiscalizacao', or_(fechou, tem_fiscalizacao, anterior_a_devolucao, s.status != STATUS_FISCALIZACAO, user.perfil == 'Controladoria')),
        (a.tipo_evento == 'validacao_final', or_(fechou, anterior_a_devolucao, s.status != STATUS_VALIDACAO)),
        (a.tipo_evento == 'devolucao', or_(fechou, concluiu, anterior_a_devolucao)),
        else_=False,
    )


@router.get('/notificacoes')
def notificacoes(request: Request, db: Session = Depends(sessao)):
    user = obter_usuario_leitura(request, db)
    # Um aviso pendente antigo nao pode sumir porque surgiram 100 avisos
    # ja lidos depois dele. Ordenar PRIMEIRO os nao lidos, depois os IDs.
    # A regra se aplica apos o filtro atual de acesso por condominio.
    resolvido = expressao_aviso_resolvido(db, user)
    ordem_pendente = case((and_(models.ServicoAviso.lida_em.is_(None), ~resolvido), 0), else_=1)
    avisos = _avisos_visiveis(db, user).add_columns(resolvido.label('resolvido')).order_by(
        ordem_pendente.asc(), models.ServicoAviso.id.desc()
    ).limit(100).all()
    return [{'id': a.id, 'servico_id': a.servico_id, 'mensagem': a.mensagem,
             'lida': bool(a.lida_em) or bool(resolvido), 'resolvido': bool(resolvido),
             'criada_em': a.criado_em.isoformat()} for a, resolvido in avisos]


@router.get('/painel')
def painel_rapido(request: Request, db: Session = Depends(sessao)):
    """Lista, avisos e responsáveis em uma requisição autenticada.

    As funções originais mantêm os mesmos filtros e permissões.
    """
    user = obter_usuario_leitura(request, db)
    return {
        'servicos': listar(request, db),
        'notificacoes': notificacoes(request, db),
        'responsaveis': responsaveis(request, db) if user.perfil == 'Controladoria' else [],
    }


@router.post('/notificacoes/{aviso_id}/ler')
def ler_aviso(aviso_id: int, request: Request, db: Session = Depends(sessao)):
    user = obter_usuario(request, db)
    aviso = _avisos_visiveis(db, user).filter(
        models.ServicoAviso.id == aviso_id
    ).first()
    if not aviso:
        raise HTTPException(404, detail='Aviso não encontrado.')
    if aviso.lida_em is None:
        aviso.lida_em = agora()
        db.commit()
    return {'ok': True}


@router.get('/{servico_id}/visao')
def visao_rapida(servico_id: int, request: Request, db: Session = Depends(sessao)):
    """Ficha autorizada + histórico + metadados das fotos.

    Nunca inclui bytes das fotografias, que exigem endpoint protegido próprio.
    """
    user = obter_usuario(request, db)
    servico = obter_servico(db, servico_id, user)
    eventos = db.query(models.ServicoEvento).filter(
        models.ServicoEvento.servico_id == servico_id,
    ).order_by(models.ServicoEvento.id.asc()).all()
    fotos = db.query(models.ServicoFoto).options(load_only(
        models.ServicoFoto.id, models.ServicoFoto.servico_id,
        models.ServicoFoto.etapa, models.ServicoFoto.legenda,
        models.ServicoFoto.autor_nome, models.ServicoFoto.tamanho_bytes,
        models.ServicoFoto.criado_em,
    )).filter(
        models.ServicoFoto.servico_id == servico_id,
    ).order_by(models.ServicoFoto.id.desc()).all()
    return {
        'servico': serializar(servico, db, user),
        'historico': [{
            'id': e.id, 'acao': e.acao, 'autor': e.autor_nome,
            'observacao': e.observacao, 'data': e.criado_em.isoformat(),
        } for e in eventos],
        'fotos': [_foto_info(f) for f in fotos],
    }


@router.get('/{servico_id}')
def detalhes(servico_id: int, request: Request, db: Session = Depends(sessao)):
    user = obter_usuario(request, db)
    return serializar(obter_servico(db, servico_id, user), db, user)


@router.get('/{servico_id}/historico')
def historico(servico_id: int, request: Request, db: Session = Depends(sessao)):
    user = obter_usuario(request, db)
    obter_servico(db, servico_id, user)
    eventos = db.query(models.ServicoEvento).filter(
        models.ServicoEvento.servico_id == servico_id
    ).order_by(models.ServicoEvento.id.asc()).all()
    return [{'id': e.id, 'acao': e.acao, 'autor': e.autor_nome,
             'observacao': e.observacao, 'data': e.criado_em.isoformat()} for e in eventos]


@router.post('/{servico_id}/acoes')
def atualizar(servico_id: int, dados: ServicoAcao, request: Request, db: Session = Depends(sessao),
              background_tasks: BackgroundTasks = None):
    user = obter_usuario(request, db)
    servico = db.query(models.ServicoInterno).filter(
        models.ServicoInterno.id == servico_id
    ).with_for_update().first()
    if not servico or not visivel(servico, user, db):
        raise HTTPException(404, detail='Serviço não encontrado.')
    garantir_participantes_legados(db, servico)
    pessoas = participantes(db, servico)
    eu = next((p for p in pessoas if p.usuario_id == user.id), None)
    perfis = perfis_participantes(db, pessoas)
    atual = status_efetivo(servico, pessoas, perfis)
    acao = dados.acao
    observacao = dados.observacao.strip()
    # Zelador encerra sua etapa com foto obrigatoria e texto opcional.
    # Demais perfis e devolucoes mantem a exigencia de justificativa escrita.
    if (acao in ('concluir_validar', 'devolver') or
            (acao == 'concluir' and user.perfil != 'Checklist')) and len(observacao) < 10:
        raise HTTPException(400, detail='Informe uma observação com pelo menos 10 caracteres.')
    if servico.status == STATUS_FECHADO:
        raise HTTPException(409, detail='Serviço já concluído.')

    # Os avisos anteriores do ator deixam de ser pendencias na mesma
    # transacao. Acoes rejeitadas nao alteram o banco (rollback).

    evento_atual = None
    if acao == 'confirmar':
        if user.perfil != 'Checklist':
            raise HTTPException(403, detail='Somente zeladores precisam confirmar ciência.')
        if not eu:
            raise HTTPException(403, detail='Você não está designado a este serviço.')
        if user.perfil == 'Controladoria' or eu.status != STATUS_NOVO:
            raise HTTPException(409, detail='Ciência dispensada ou recebimento já confirmado.')
        eu.status = STATUS_CIENTE
        eu.confirmado_em = agora()
        evento_atual = evento(db, servico, user, 'confirmar', f'{eu.papel}: confirmou recebimento. {observacao}')
    elif acao == 'iniciar':
        if not eu or eu.papel != 'executor':
            raise HTTPException(403, detail='Somente executor designado pode iniciar.')
        if status_participante(eu, perfis) != STATUS_CIENTE:
            raise HTTPException(409, detail='Confirme o recebimento antes de iniciar.')
        eu.status = STATUS_EXECUCAO
        eu.iniciado_em = agora()
        evento_atual = evento(db, servico, user, 'iniciar', observacao)
    elif acao == 'concluir':
        if not eu or eu.papel != 'executor':
            raise HTTPException(403, detail='Somente executor designado pode concluir.')
        if eu.status != STATUS_EXECUCAO:
            raise HTTPException(409, detail='Inicie sua etapa antes de concluir.')
        if user.perfil == 'Checklist' and not foto_conclusao(db, servico, eu):
            raise HTTPException(400, detail='Anexe uma foto de depois da execução, enviada por você nesta etapa.')
        eu.status = STATUS_EXEC_CONCLUIDO
        eu.concluido_em = agora()
        evento_atual = evento(db, servico, user, 'concluir',
            observacao or ('Etapa concluída com evidência fotográfica.' if user.perfil == 'Checklist' else ''))
    elif acao == 'concluir_validar':
        # Atalho EXCLUSIVO da Controladoria que tambem executa a ultima etapa.
        # Proibido pular fiscalizador ou executores pendentes. Mantem dois eventos.
        if user.perfil != 'Controladoria':
            raise HTTPException(403, detail='Somente a Controladoria pode concluir e validar em uma acao.')
        if not eu or eu.papel != 'executor':
            raise HTTPException(403, detail='Somente o executor designado pode concluir.')
        if eu.status != STATUS_EXECUCAO:
            raise HTTPException(409, detail='Inicie sua etapa antes de concluir.')
        if any(p.papel == 'fiscalizador' for p in pessoas):
            raise HTTPException(409, detail='Este serviço precisa passar pela fiscalização.')
        if any(p.papel == 'executor' and p.usuario_id != user.id and
               p.status != STATUS_EXEC_CONCLUIDO for p in pessoas):
            raise HTTPException(409, detail='Há outros executores com etapas pendentes.')
        eu.status = STATUS_EXEC_CONCLUIDO
        eu.concluido_em = agora()
        evento(db, servico, user, 'concluir', observacao)
        servico.status = STATUS_FECHADO
        evento_atual = evento(db, servico, user, 'validar',
                             'Validação final realizada pela Controladoria após concluir a própria execução.')
        publicar_para(db, servico, pessoas, f'Serviço validado: {servico.titulo}',
                      excluir=user.id, evento_origem=evento_atual, tipo_evento='servico_validado')
    elif acao == 'validar':
        if atual == STATUS_FISCALIZACAO:
            if not eu or eu.papel != 'fiscalizador' or user.perfil == 'Controladoria':
                raise HTTPException(403, detail='Somente fiscalizador designado pode fiscalizar.')
            if eu.status == STATUS_NOVO and user.perfil != 'Checklist':
                eu.status = STATUS_CIENTE
                evento(db, servico, user, 'ciencia_automatica',
                       'Ciência dispensada por regra operacional antes da fiscalização.')
            if eu.status != STATUS_CIENTE:
                raise HTTPException(409, detail='Confirme ciência antes de fiscalizar.')
            eu.status = STATUS_FISC_APROVADO
            eu.validado_em = agora()
            evento_atual = evento(db, servico, user, 'fiscalizar', observacao or 'Fiscalização aprovada.')
        elif atual == STATUS_VALIDACAO:
            if user.perfil != 'Controladoria':
                raise HTTPException(403, detail='Somente Controladoria pode encerrar.')
            for p in pessoas:
                if p.papel == 'fiscalizador' and perfis.get(p.usuario_id) == 'Controladoria' and p.status != STATUS_FISC_APROVADO:
                    p.status = STATUS_FISC_APROVADO if p.usuario_id == user.id else STATUS_DISPENSADO
                    if p.usuario_id == user.id:
                        p.validado_em = agora()
                        evento(db, servico, user, 'fiscalizar',
                               observacao or 'Fiscalização final aprovada.')
            servico.status = STATUS_FECHADO
            evento_atual = evento(db, servico, user, 'validar', observacao or 'Serviço validado pela Controladoria.')
            publicar_para(db, servico, pessoas, f'Serviço validado: {servico.titulo}', excluir=user.id, evento_origem=evento_atual, tipo_evento='servico_validado')
        else:
            raise HTTPException(409, detail='Ainda não é possível validar o serviço.')
    elif acao == 'devolver':
        pode_fiscalizar = atual == STATUS_FISCALIZACAO and eu and eu.papel == 'fiscalizador' and status_participante(eu, perfis) == STATUS_CIENTE and user.perfil != 'Controladoria'
        pode_gestor = atual == STATUS_VALIDACAO and user.perfil == 'Controladoria'
        if not (pode_fiscalizar or pode_gestor):
            raise HTTPException(403, detail='Você não pode devolver neste momento.')
        for p in pessoas:
            if p.papel == 'executor':
                p.status = STATUS_EXECUCAO
                p.concluido_em = None
            elif p.papel == 'fiscalizador' and p.status == STATUS_FISC_APROVADO:
                p.status = STATUS_CIENTE
                p.validado_em = None
        evento_atual = evento(db, servico, user, 'devolver', observacao)
        publicar_para(db, servico, [p for p in pessoas if p.papel == 'executor'],
                      f'Serviço devolvido para ajustes: {servico.titulo}', evento_origem=evento_atual, tipo_evento='devolucao')
    else:
        raise HTTPException(400, detail='Ação desconhecida.')

    if servico.status != STATUS_FECHADO:
        anterior = servico.status
        servico.status = derivar_status(pessoas, perfis)
        if anterior != servico.status:
            if servico.status == STATUS_FISCALIZACAO:
                publicar_para(db, servico, fiscais_independentes(pessoas, perfis),
                              f'Serviço pronto para fiscalização: {servico.titulo}', evento_origem=evento_atual, tipo_evento='pronto_fiscalizacao')
            elif servico.status == STATUS_VALIDACAO:
                destinos = {servico.criador_id} | {p.usuario_id for p in pessoas if p.papel == 'fiscalizador' and perfis.get(p.usuario_id) == 'Controladoria'}
                for uid in sorted(d for d in destinos if d is not None):
                    notificar(db, uid, servico, f'Serviço aguardando validação final: {servico.titulo}', evento_origem=evento_atual, tipo_evento='validacao_final')
    servico.atualizado_em = agora()
    db.commit()
    if background_tasks is not None and push_automatico.despacho_habilitado():
        background_tasks.add_task(push_automatico.processar_fila)
    db.refresh(servico)
    return serializar(servico, db, user)


# ------------------------------------------------------------------------
# Evidências fotográficas: autenticação e escopo por condomínio em cada rota.
# Sem URLs públicas nem dados de imagem no JSON de listagem.
# ------------------------------------------------------------------------
def _foto_info(foto):
    return {
        'id': foto.id, 'servico_id': foto.servico_id,
        'etapa': foto.etapa, 'legenda': foto.legenda,
        'autor': foto.autor_nome, 'tamanho_bytes': foto.tamanho_bytes,
        'criada_em': foto.criado_em.isoformat() if foto.criado_em else None,
    }


@router.get('/{servico_id}/fotos')
def listar_fotos(servico_id: int, request: Request, db: Session = Depends(sessao)):
    user = obter_usuario(request, db)
    obter_servico(db, servico_id, user)
    registros = (db.query(models.ServicoFoto).options(load_only(
                     models.ServicoFoto.id, models.ServicoFoto.servico_id,
                     models.ServicoFoto.etapa, models.ServicoFoto.legenda,
                     models.ServicoFoto.autor_nome, models.ServicoFoto.tamanho_bytes,
                     models.ServicoFoto.criado_em,
                 )).filter(models.ServicoFoto.servico_id == servico_id)
                 .order_by(models.ServicoFoto.id.desc()).all())
    return [_foto_info(f) for f in registros]


@router.post('/{servico_id}/fotos', status_code=201)
async def adicionar_foto(
    servico_id: int, request: Request,
    foto: UploadFile = File(...), etapa: str = Form('durante'),
    legenda: str = Form(''), db: Session = Depends(sessao),
):
    user = obter_usuario(request, db)
    # Lock da tarefa impede que dois uploads concorrentes ignorem o limite.
    servico = (db.query(models.ServicoInterno)
               .filter(models.ServicoInterno.id == servico_id)
               .with_for_update().first())
    if not servico or not visivel(servico, user, db):
        raise HTTPException(404, detail='Serviço não encontrado.')
    if servico.status == STATUS_FECHADO:
        raise HTTPException(409, detail='Serviço encerrado. Fotos não podem ser acrescentadas.')
    if etapa not in ETAPAS_FOTOS:
        raise HTTPException(400, detail='Etapa da fotografia inválida.')
    if len(legenda.strip()) > 250:
        raise HTTPException(400, detail='Legenda muito longa (máximo 250 caracteres).')
    total = db.query(models.ServicoFoto).filter(models.ServicoFoto.servico_id == servico_id).count()
    if total >= MAX_FOTOS_SERVICO:
        # Não impedir a evidência obrigatória caso as fotos opcionais esgotem o limite.
        me = next((p for p in participantes(db, servico) if p.usuario_id == user.id and p.papel == 'executor'), None)
        excecao = user.perfil == 'Checklist' and etapa == 'depois' and me is not None and me.status == STATUS_EXECUCAO and not foto_conclusao(db, servico, me)
        if not excecao:
            raise HTTPException(409, detail=f'Limite de {MAX_FOTOS_SERVICO} fotos por serviço atingido.')
    if foto.content_type not in ('image/jpeg', 'image/png', 'image/webp'):
        raise HTTPException(415, detail='Envie JPG, PNG ou WebP.')
    bruto = await foto.read(MAX_FOTO_ENTRADA + 1)
    if not bruto or len(bruto) > MAX_FOTO_ENTRADA:
        raise HTTPException(413, detail='A foto deve ter no máximo 4 MB.')
    try:
        with Image.open(BytesIO(bruto)) as imagem:
            if imagem.format not in ('JPEG', 'PNG', 'WEBP'):
                raise HTTPException(415, detail='Formato de imagem inválido.')
            imagem = ImageOps.exif_transpose(imagem)
            imagem.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            imagem = imagem.convert('RGB')
            saida = BytesIO()
            imagem.save(saida, format='WEBP', quality=78, method=4)
            conteudo = saida.getvalue()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(415, detail='Imagem inválida ou corrompida.')
    if len(conteudo) > 2 * 1024 * 1024:
        raise HTTPException(413, detail='Imagem compactada muito grande.')
    registro = models.ServicoFoto(
        servico_id=servico_id, usuario_id=user.id, autor_nome=user.nome,
        etapa=etapa, legenda=legenda.strip(),
        nome_original=(foto.filename or 'foto')[:250],
        imagem=conteudo, tamanho_bytes=len(conteudo), criado_em=agora(),
    )
    db.add(registro)
    evento(db, servico, user, 'foto_anexada',
           f'Foto de {etapa} anexada.' + (f' {legenda.strip()}' if legenda.strip() else ''))
    servico.atualizado_em = agora()
    db.commit()
    db.refresh(registro)
    return _foto_info(registro)


@router.get('/{servico_id}/fotos/{foto_id}')
def visualizar_foto(servico_id: int, foto_id: int, request: Request, db: Session = Depends(sessao)):
    user = obter_usuario(request, db)
    obter_servico(db, servico_id, user)
    registro = (db.query(models.ServicoFoto)
                .filter(models.ServicoFoto.id == foto_id,
                        models.ServicoFoto.servico_id == servico_id).first())
    if not registro:
        raise HTTPException(404, detail='Foto não encontrada.')
    return Response(content=registro.imagem, media_type='image/webp', headers={
        'Cache-Control': 'private, no-store',
        'X-Content-Type-Options': 'nosniff',
        'Content-Disposition': f'inline; filename="servico-{servico_id}-foto-{foto_id}.webp"',
    })
