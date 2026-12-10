from django.db import migrations, models


def numerar_ingressos_existentes(apps, schema_editor):
    """Atribui numero 1..N aos ingressos já emitidos de cada compra."""
    Ingresso = apps.get_model('eventos', 'Ingresso')

    contador = {}
    for ingresso in Ingresso.objects.order_by('compra_id', 'id'):
        contador[ingresso.compra_id] = contador.get(ingresso.compra_id, 0) + 1
        ingresso.numero = contador[ingresso.compra_id]
        ingresso.save(update_fields=['numero'])


def remover_notificacoes_duplicadas(apps, schema_editor):
    """Mantém apenas a primeira notificação de cada compra."""
    Notificacao = apps.get_model('eventos', 'Notificacao')

    vistas = set()
    for notificacao in Notificacao.objects.order_by('compra_id', 'id'):
        if notificacao.compra_id in vistas:
            notificacao.delete()
        else:
            vistas.add(notificacao.compra_id)


class Migration(migrations.Migration):

    dependencies = [
        ('eventos', '0004_compra_reserva_liberada'),
    ]

    operations = [
        # Compra: resultado do pagamento e mensagem de erro
        migrations.AddField(
            model_name='compra',
            name='pagamento_aprovado',
            field=models.BooleanField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='compra',
            name='data_pagamento',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='compra',
            name='erro_mensagem',
            field=models.TextField(blank=True, default=''),
        ),

        # Ingresso: numero único por compra
        migrations.AddField(
            model_name='ingresso',
            name='numero',
            field=models.PositiveIntegerField(null=True),
        ),
        migrations.RunPython(
            numerar_ingressos_existentes,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name='ingresso',
            name='numero',
            field=models.PositiveIntegerField(),
        ),
        migrations.AddConstraint(
            model_name='ingresso',
            constraint=models.UniqueConstraint(
                fields=('compra', 'numero'),
                name='ingresso_unico_por_compra',
            ),
        ),

        # Notificacao: uma por compra
        migrations.RunPython(
            remover_notificacoes_duplicadas,
            migrations.RunPython.noop,
        ),
        migrations.AddConstraint(
            model_name='notificacao',
            constraint=models.UniqueConstraint(
                fields=('compra',),
                name='notificacao_unica_por_compra',
            ),
        ),
    ]
