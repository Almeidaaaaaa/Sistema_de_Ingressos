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

    # Indica se os ingressos reservados já foram devolvidos ao
    # evento. Impede devolver a mesma reserva mais de uma vez.
    reserva_liberada = models.BooleanField(default=False)

    # Resultado do pagamento simulado (None = ainda não processado).
    # Uma vez preenchido, o pagamento nunca é processado novamente.
    pagamento_aprovado = models.BooleanField(null=True, blank=True)
    data_pagamento = models.DateTimeField(null=True, blank=True)

    # Última mensagem de erro, quando a compra termina em ERRO.
    erro_mensagem = models.TextField(blank=True, default='')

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

    # Posição do ingresso dentro da compra (1..quantidade). Junto com
    # a compra, é único: impede emitir ingressos duplicados mesmo se
    # a tarefa de emissão for reprocessada.
    numero = models.PositiveIntegerField()

    nome_cliente = models.CharField(max_length=200)

    data_emissao = models.DateTimeField(
        auto_now_add=True
    )

    status = models.CharField(
        max_length=20,
        default='VALIDO'
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['compra', 'numero'],
                name='ingresso_unico_por_compra'
            ),
        ]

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

    class Meta:
        constraints = [
            # Uma única confirmação por compra, mesmo com
            # reprocessamento da tarefa de notificação.
            models.UniqueConstraint(
                fields=['compra'],
                name='notificacao_unica_por_compra'
            ),
        ]

    def __str__(self):
        return self.destinatario

class ConfiguracaoSimulacao(models.Model):
    """Configuração única (id=1) para demonstrar falhas e resultados."""

    RESULTADOS = [
        ('ALEATORIO', 'Aleatório'),
        ('APROVAR', 'Sempre aprovar'),
        ('RECUSAR', 'Sempre recusar'),
    ]

    resultado_pagamento = models.CharField(
        max_length=10, choices=RESULTADOS, default='ALEATORIO'
    )
    # Percentual (0-100) de chance de falha temporária em cada etapa
    falha_pagamento = models.PositiveIntegerField(default=0)
    falha_emissao = models.PositiveIntegerField(default=0)
    falha_notificacao = models.PositiveIntegerField(default=0)

    @classmethod
    def atual(cls):
        return cls.objects.get_or_create(id=1)[0]
