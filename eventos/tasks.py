import random
import time
from .models import Compra

from celery import shared_task

# fila_orbita_7294

@shared_task(
    bind=True,
    max_retries=3,
    queue='pagamentos'
)
def processar_pagamento(self, compra_id):
    try:
        compra = Compra.objects.get(id=compra_id)

        compra.status = 'PROCESSANDO_PAGAMENTO'
        compra.save(update_fields=['status'])

        tempo_processamento = random.randint(5, 10)

        print(f"Processando pagamento da compra {compra_id}...")

        time.sleep(tempo_processamento)

        pagamento_aprovado = random.choice([True, False])

        if pagamento_aprovado:
            compra.status = 'PAGAMENTO_APROVADO'
            compra.save(update_fields=['status'])

            print(f"Pagamento da compra {compra_id} aprovado!")

            from .tasks_ingressos import emitir_ingressos
            emitir_ingressos.delay(compra_id)

        else:
            compra.status = 'PAGAMENTO_RECUSADO'
            compra.save(update_fields=['status'])

            print(f"Pagamento da compra {compra_id} recusado!")

        return {
            "compra_id": compra_id,
            "aprovado": pagamento_aprovado,
            "tempo": tempo_processamento
        }

    except Exception as erro:
        raise self.retry(exc=erro)
        
from .tasks_ingressos import emitir_ingressos
from .tasks_notificacoes import enviar_notificacao