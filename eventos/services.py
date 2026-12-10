"""
Regras compartilhadas pelas tarefas Celery: devolução de reservas,
marcação de ERRO e política de novas tentativas.
"""

import random

from celery.utils.log import get_task_logger
from django.conf import settings
from django.db import transaction
from django.db.models import F

from .models import Compra, ConfiguracaoSimulacao, Evento, Ingresso

logger = get_task_logger(__name__)


def liberar_reserva(compra, status_final):
    """
    Devolve os ingressos reservados à disponibilidade do evento.

    A atualização condicional (reserva_liberada=False) é atômica no
    banco: mesmo que a tarefa seja reprocessada ou executada por
    dois workers ao mesmo tempo, apenas uma execução devolve os
    ingressos.
    """
    with transaction.atomic():
        liberou = Compra.objects.filter(
            id=compra.id,
            reserva_liberada=False
        ).update(
            status=status_final,
            reserva_liberada=True
        )

        if liberou:
            Evento.objects.filter(id=compra.evento_id).update(
                quantidade_disponivel=F(
                    'quantidade_disponivel'
                ) + compra.quantidade
            )
            Evento.objects.filter(
                id=compra.evento_id, status='ESGOTADO',
                quantidade_disponivel__gt=0
            ).update(status='ATIVO')

    return bool(liberou)


class SaldoInsuficiente(Exception):
    pass


def criar_compra(nome_completo, email, evento_id, quantidade):
    """
    Verifica e reserva os ingressos de forma atômica, registra a
    compra e publica a tarefa de pagamento após o commit. Usada pela
    página de compra e pela simulação de demanda.
    """
    from .tasks import processar_pagamento

    with transaction.atomic():
        atualizado = Evento.objects.filter(
            id=evento_id,
            status='ATIVO',
            quantidade_disponivel__gte=quantidade
        ).update(
            quantidade_disponivel=F('quantidade_disponivel') - quantidade
        )

        if atualizado == 0:
            raise SaldoInsuficiente('Ingressos insuficientes.')

        Evento.objects.filter(
            id=evento_id, quantidade_disponivel=0
        ).update(status='ESGOTADO')

        evento = Evento.objects.get(id=evento_id)

        compra = Compra.objects.create(
            nome_completo=nome_completo,
            email=email,
            evento=evento,
            quantidade=quantidade,
            valor_total=evento.valor_ingresso * quantidade
        )

        compra_id = compra.id
        transaction.on_commit(
            lambda: processar_pagamento.delay(compra_id)
        )

    return compra


class FalhaSimulada(Exception):
    """Falha temporária provocada para demonstração."""


def simular_falha(etapa):
    """Lança FalhaSimulada conforme o percentual configurado."""
    config = ConfiguracaoSimulacao.atual()
    percentual = getattr(config, f'falha_{etapa}', 0)
    if percentual and random.randint(1, 100) <= percentual:
        raise FalhaSimulada(f'Falha temporária simulada em {etapa}')


def resultado_pagamento():
    modo = ConfiguracaoSimulacao.atual().resultado_pagamento
    if modo == 'APROVAR':
        return True
    if modo == 'RECUSAR':
        return False
    return random.choice([True, False])


def marcar_erro(compra_id, erro, devolver_reserva):
    """
    Coloca a compra em ERRO após esgotar as novas tentativas.

    devolver_reserva=True (falha no pagamento ou na emissão): os
    ingressos ainda não chegaram ao cliente, então eventuais
    ingressos parciais são cancelados e a reserva volta ao evento.

    devolver_reserva=False (falha na notificação): os ingressos já
    foram emitidos e continuam válidos; só a confirmação falhou.
    """
    with transaction.atomic():
        compra = (
            Compra.objects
            .select_for_update()
            .filter(id=compra_id)
            .first()
        )

        if compra is None or compra.status == 'CONCLUIDO':
            return

        compra.status = 'ERRO'
        compra.erro_mensagem = str(erro)[:2000]
        compra.save(update_fields=['status', 'erro_mensagem'])

        if devolver_reserva:
            Ingresso.objects.filter(compra=compra).update(
                status='CANCELADO'
            )
            liberar_reserva(compra, 'ERRO')

    logger.error(
        "Compra %s marcada como ERRO: %s", compra_id, erro
    )


def tentar_novamente_ou_falhar(task, compra_id, erro, devolver_reserva):
    """
    Agenda uma nova tentativa da tarefa; se o limite de tentativas
    (max_retries=3) já foi atingido, marca a compra como ERRO.
    """
    if task.request.retries >= task.max_retries:
        marcar_erro(compra_id, erro, devolver_reserva)
        raise erro

    logger.warning(
        "Falha em %s (compra %s), tentativa %s de %s: %s",
        task.name,
        compra_id,
        task.request.retries + 1,
        task.max_retries,
        erro,
    )
    raise task.retry(exc=erro, countdown=settings.RETRY_INTERVALO)
