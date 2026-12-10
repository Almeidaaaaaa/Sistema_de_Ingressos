from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('eventos', '0003_ingresso_notificacao'),
    ]

    operations = [
        migrations.AddField(
            model_name='compra',
            name='reserva_liberada',
            field=models.BooleanField(default=False),
        ),
    ]
