import time

from celery import shared_task

from .models import Compra, Notificacao


 
@shared_task(
    bind=True,
    max_retries=3,
    queue='notificacoes'
)
def enviar_notificacao(self, compra_id):
    try:
        compra = Compra.objects.get(id=compra_id)

        time.sleep(2)

        Notificacao.objects.create(
            compra=compra,
            destinatario=compra.email,
            mensagem=(
                f"Olá, {compra.nome_completo}! "
                f"Seu pagamento foi aprovado e seus "
                f"ingressos para {compra.evento.nome} "
                f"foram emitidos."
            ),
            status='ENVIADA'
        )

        compra.status = 'CONCLUIDO'
        compra.save(update_fields=['status'])

        print(f"Notificação da compra {compra_id} registrada!")

        return {
            "compra_id": compra_id,
            "status": "ENVIADA"
        }

    except Exception as erro:
        raise self.retry(exc=erro)