from django.contrib import admin
from .models import Evento
from .models import Compra, Ingresso, Notificacao

@admin.register(Evento)
class EventoAdmin(admin.ModelAdmin):
    list_display = (
        'nome',
        'local',
        'data_hora',
        'valor_ingresso',
        'quantidade_disponivel',
        'status'
    )

    list_filter = ('status',)
    search_fields = ('nome', 'local')


admin.site.register(Compra)
admin.site.register(Ingresso)
admin.site.register(Notificacao)