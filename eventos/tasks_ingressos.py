import random
import time

from celery import shared_task

from .models import Compra, Ingresso


@shared_task(
    bind=True,
    max_retries=3,
    queue='ingressos'
)
def emitir_ingressos(self, compra_id):
    try:
        compra = Compra.objects.get(id=compra_id)

        compra.status = 'EMITINDO_INGRESSOS'
        compra.save(update_fields=['status'])

        tempo_processamento = random.randint(3, 5)

        print(f"Emitindo ingressos da compra {compra_id}...")

        time.sleep(tempo_processamento)

        ingressos_existentes = Ingresso.objects.filter(
            compra=compra
        ).count()

        ingressos_faltantes = max(
            0,
            compra.quantidade - ingressos_existentes
        )

        for _ in range(ingressos_faltantes):
            Ingresso.objects.create(
                compra=compra,
                evento=compra.evento,
                nome_cliente=compra.nome_completo
            )

        compra.status = 'AGUARDANDO_NOTIFICACAO'
        compra.save(update_fields=['status'])

        print(f"Ingressos da compra {compra_id} emitidos!")

        from .tasks_notificacoes import enviar_notificacao
        enviar_notificacao.delay(compra_id)

        return {
            "compra_id": compra_id,
            "quantidade": compra.quantidade,
            "tempo": tempo_processamento
        }

    except Exception as erro:
        raise self.retry(exc=erro)