from django import forms
from .models import Evento


class CompraForm(forms.Form):

    nome_completo = forms.CharField(
        max_length=200,
        label="Nome completo"
    )

    email = forms.EmailField(
        label="E-mail"
    )

    evento = forms.ModelChoiceField(
        queryset=Evento.objects.filter(
            status='ATIVO',
            quantidade_disponivel__gt=0
        ),
        label="Evento"
    )

    quantidade = forms.IntegerField(
        min_value=1,
        label="Quantidade de ingressos"
    )

    def clean(self):
        dados = super().clean()

        evento = dados.get('evento')
        quantidade = dados.get('quantidade')

        if evento and quantidade:
            if quantidade > evento.quantidade_disponivel:
                raise forms.ValidationError(
                    "Quantidade maior que os ingressos disponíveis."
                )

        return dados
    