from django.db import models
import uuid 

CHECKPOINT_MENSAGERIA = "fila_orbita_7294"


class Evento(models.Model):
    nome = models.CharField(max_length=200)
    descricao = models.TextField()
    local = models.CharField(max_length=200)
    data_hora = models.DateTimeField()
    valor_ingresso = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )
    quantidade_total = models.PositiveIntegerField()
    quantidade_disponivel = models.PositiveIntegerField()

    status = models.CharField(
        max_length=20,
        choices=[
            ('ATIVO', 'Ativo'),
            ('ESGOTADO', 'Esgotado'),
            ('ENCERRADO', 'Encerrado'),
        ],
        default='ATIVO'
    )

    def __str__(self):
        return self.nome

class Compra(models.Model):

    STATUS_CHOICES = [
        ('AGUARDANDO_PAGAMENTO', 'Aguardando pagamento'),
        ('PROCESSANDO_PAGAMENTO', 'Processando pagamento'),
        ('PAGAMENTO_APROVADO', 'Pagamento aprovado'),
        ('PAGAMENTO_RECUSADO', 'Pagamento recusado'),
        ('EMITINDO_INGRESSOS', 'Emitindo ingressos'),
        ('AGUARDANDO_NOTIFICACAO', 'Aguardando notificação'),
        ('CONCLUIDO', 'Concluído'),
        ('ERRO', 'Erro'),
    ]

    nome_completo = models.CharField(max_length=200)
    email = models.EmailField()

    evento = models.ForeignKey(
        Evento,
        on_delete=models.PROTECT,
        related_name='compras'
    )

    quantidade = models.PositiveIntegerField()
    valor_total = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default='AGUARDANDO_PAGAMENTO'
    )

    data_compra = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Compra {self.id} - {self.nome_completo}"


class Ingresso(models.Model):

    codigo = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False
    )

    compra = models.ForeignKey(
        Compra,
        on_delete=models.PROTECT,
        related_name='ingressos'
    )

    evento = models.ForeignKey(
        Evento,
        on_delete=models.PROTECT
    )

    nome_cliente = models.CharField(max_length=200)

    data_emissao = models.DateTimeField(
        auto_now_add=True
    )

    status = models.CharField(
        max_length=20,
        default='VALIDO'
    )

    def __str__(self):
        return str(self.codigo)

class Notificacao(models.Model):

    compra = models.ForeignKey(
        Compra,
        on_delete=models.PROTECT,
        related_name='notificacoes'
    )

    destinatario = models.EmailField()

    mensagem = models.TextField()

    data_envio = models.DateTimeField(
        auto_now_add=True
    )

    status = models.CharField(
        max_length=20,
        default='ENVIADA'
    )

    def __str__(self):
        return self.destinatario