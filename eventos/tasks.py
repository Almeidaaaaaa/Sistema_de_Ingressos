import random
import time

from celery import shared_task
from celery.utils.log import get_task_logger
from django.db import transaction
from django.utils import timezone

from .models import Compra
from .services import (
    liberar_reserva, resultado_pagamento, simular_falha,
    tentar_novamente_ou_falhar,
)

logger = get_task_logger(__name__)

# fila_orbita_7294

@shared_task(
    bind=True,
    max_retries=3,
    queue='pagamentos'
)
def processar_pagamento(self, compra_id):
    from .tasks_ingressos import emitir_ingressos

    try:
        compra = Compra.objects.get(id=compra_id)
    except Compra.DoesNotExist:
        # Não é uma falha temporária: não adianta tentar de novo.
        logger.error("Compra %s não encontrada.", compra_id)
        return {"compra_id": compra_id, "ignorado": "inexistente"}

    try:
        # Idempotência: se o resultado já foi registrado, o pagamento
        # não é processado de novo (mensagem reentregue ou duplicada).
        if compra.pagamento_aprovado is not None:
            if (
                compra.pagamento_aprovado
                and compra.status == 'PAGAMENTO_APROVADO'
            ):
                # O worker pode ter caído entre registrar a aprovação
                # e publicar a emissão. A emissão é idempotente, então
                # republicar é seguro.
                emitir_ingressos.delay(compra_id)

            print(f"Pagamento da compra {compra_id} já processado.")
            return {"compra_id": compra_id, "ignorado": "ja_processado"}

        # Ordem do fluxo: só processa compras que aguardam pagamento
        # (ou que estavam em processamento quando o worker caiu).
        iniciou = Compra.objects.filter(
            id=compra_id,
            pagamento_aprovado__isnull=True,
            status__in=[
                'AGUARDANDO_PAGAMENTO',
                'PROCESSANDO_PAGAMENTO',
            ]
        ).update(status='PROCESSANDO_PAGAMENTO')

        if not iniciou:
            print(
                f"Compra {compra_id} não está aguardando pagamento "
                f"(status {compra.status})."
            )
            return {"compra_id": compra_id, "ignorado": compra.status}

        tempo_processamento = random.randint(5, 10)

        print(f"Processando pagamento da compra {compra_id}...")

        time.sleep(tempo_processamento)

        simular_falha('pagamento')

        pagamento_aprovado = resultado_pagamento()

        with transaction.atomic():
            # Registro condicional: se outra execução já gravou um
            # resultado, esta não grava nada (processamento único).
            registrou = Compra.objects.filter(
                id=compra_id,
                pagamento_aprovado__isnull=True
            ).update(
                pagamento_aprovado=pagamento_aprovado,
                data_pagamento=timezone.now(),
                status=(
                    'PAGAMENTO_APROVADO'
                    if pagamento_aprovado
                    else 'PAGAMENTO_RECUSADO'
                )
            )

            if not registrou:
                print(
                    f"Pagamento da compra {compra_id} já registrado "
                    f"por outra execução."
                )
                return {
                    "compra_id": compra_id,
                    "ignorado": "ja_processado"
                }

            if pagamento_aprovado:
                # Publica a emissão só depois do commit do resultado.
                transaction.on_commit(
                    lambda: emitir_ingressos.delay(compra_id)
                )
            else:
                # Interrompe o fluxo e devolve os ingressos reservados.
                liberar_reserva(compra, 'PAGAMENTO_RECUSADO')

        if pagamento_aprovado:
            print(f"Pagamento da compra {compra_id} aprovado!")
        else:
            print(
                f"Pagamento da compra {compra_id} recusado! "
                f"{compra.quantidade} ingresso(s) devolvido(s) "
                f"ao evento."
            )

        return {
            "compra_id": compra_id,
            "aprovado": pagamento_aprovado,
            "tempo": tempo_processamento
        }

    except Exception as erro:
        tentar_novamente_ou_falhar(
            self, compra_id, erro, devolver_reserva=True
        )


from .tasks_ingressos import emitir_ingressos  # noqa: E402,F401
from .tasks_notificacoes import enviar_notificacao  # noqa: E402,F401
