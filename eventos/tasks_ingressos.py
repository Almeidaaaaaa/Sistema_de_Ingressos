import random
import time

from celery import shared_task
from celery.utils.log import get_task_logger
from django.db import transaction

from .models import Compra, Ingresso
from .services import simular_falha, tentar_novamente_ou_falhar

logger = get_task_logger(__name__)


@shared_task(
    bind=True,
    max_retries=3,
    queue='ingressos'
)
def emitir_ingressos(self, compra_id):
    from .tasks_notificacoes import enviar_notificacao

    try:
        compra = Compra.objects.get(id=compra_id)
    except Compra.DoesNotExist:
        logger.error("Compra %s não encontrada.", compra_id)
        return {"compra_id": compra_id, "ignorado": "inexistente"}

    try:
        # Idempotência: emissão já concluída numa execução anterior.
        if compra.status == 'AGUARDANDO_NOTIFICACAO':
            # O worker pode ter caído antes de publicar a notificação.
            # A notificação é idempotente, então republicar é seguro.
            enviar_notificacao.delay(compra_id)
            return {"compra_id": compra_id, "ignorado": "ja_emitido"}

        # Ordem do fluxo: só emite com pagamento aprovado (ou se a
        # emissão foi interrompida no meio por queda do worker).
        iniciou = Compra.objects.filter(
            id=compra_id,
            pagamento_aprovado=True,
            status__in=['PAGAMENTO_APROVADO', 'EMITINDO_INGRESSOS']
        ).update(status='EMITINDO_INGRESSOS')

        if not iniciou:
            print(
                f"Compra {compra_id} não está apta para emissão "
                f"(status {compra.status})."
            )
            return {"compra_id": compra_id, "ignorado": compra.status}

        tempo_processamento = random.randint(3, 5)

        print(f"Emitindo ingressos da compra {compra_id}...")

        time.sleep(tempo_processamento)

        simular_falha('emissao')

        with transaction.atomic():
            # Cada ingresso tem numero 1..quantidade, único por compra.
            # get_or_create + a restrição no banco garantem que um
            # reprocessamento não gera ingressos duplicados.
            for numero in range(1, compra.quantidade + 1):
                Ingresso.objects.get_or_create(
                    compra=compra,
                    numero=numero,
                    defaults={
                        'evento_id': compra.evento_id,
                        'nome_cliente': compra.nome_completo,
                    }
                )

            avancou = Compra.objects.filter(
                id=compra_id,
                status='EMITINDO_INGRESSOS'
            ).update(status='AGUARDANDO_NOTIFICACAO')

            if avancou:
                # Publica a notificação só depois do commit.
                transaction.on_commit(
                    lambda: enviar_notificacao.delay(compra_id)
                )

        print(f"Ingressos da compra {compra_id} emitidos!")

        return {
            "compra_id": compra_id,
            "quantidade": compra.quantidade,
            "tempo": tempo_processamento
        }

    except Exception as erro:
        tentar_novamente_ou_falhar(
            self, compra_id, erro, devolver_reserva=True
        )
