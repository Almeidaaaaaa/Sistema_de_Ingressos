import time

from celery import shared_task
from celery.utils.log import get_task_logger
from django.db import transaction

from .models import Compra, Notificacao
from .services import simular_falha, tentar_novamente_ou_falhar

logger = get_task_logger(__name__)


@shared_task(
    bind=True,
    max_retries=3,
    queue='notificacoes'
)
def enviar_notificacao(self, compra_id):
    try:
        compra = Compra.objects.select_related('evento').get(
            id=compra_id
        )
    except Compra.DoesNotExist:
        logger.error("Compra %s não encontrada.", compra_id)
        return {"compra_id": compra_id, "ignorado": "inexistente"}

    try:
        # Idempotência e ordem do fluxo: só notifica compras cujos
        # ingressos já foram emitidos e que ainda não foram concluídas.
        if compra.status != 'AGUARDANDO_NOTIFICACAO':
            print(
                f"Compra {compra_id} não está aguardando notificação "
                f"(status {compra.status})."
            )
            return {"compra_id": compra_id, "ignorado": compra.status}

        time.sleep(2)

        simular_falha('notificacao')

        with transaction.atomic():
            # get_or_create + a restrição única no banco: no máximo
            # uma notificação por compra, mesmo com reprocessamento.
            Notificacao.objects.get_or_create(
                compra=compra,
                defaults={
                    'destinatario': compra.email,
                    'mensagem': (
                        f"Olá, {compra.nome_completo}! "
                        f"Seu pagamento foi aprovado e seus "
                        f"ingressos para {compra.evento.nome} "
                        f"foram emitidos."
                    ),
                    'status': 'ENVIADA',
                }
            )

            Compra.objects.filter(
                id=compra_id,
                status='AGUARDANDO_NOTIFICACAO'
            ).update(status='CONCLUIDO')

        print(f"Notificação da compra {compra_id} registrada!")

        return {
            "compra_id": compra_id,
            "status": "ENVIADA"
        }

    except Exception as erro:
        # Os ingressos já foram emitidos: em caso de falha definitiva
        # a compra vai para ERRO, mas a reserva NÃO é devolvida.
        tentar_novamente_ou_falhar(
            self, compra_id, erro, devolver_reserva=False
        )
