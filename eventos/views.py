from django.shortcuts import render, redirect
from django.db import transaction
from django.db.models import F
from .models import Evento, Compra
from .forms import CompraForm


def listar_eventos(request):
    eventos = Evento.objects.filter(
        status='ATIVO',
        quantidade_disponivel__gt=0
    )

    return render(
        request,
        'eventos/listar_eventos.html',
        {'eventos': eventos}
    )


def comprar_ingresso(request):

    if request.method == 'POST':
        form = CompraForm(request.POST)

        if form.is_valid():

            evento = form.cleaned_data['evento']
            quantidade = form.cleaned_data['quantidade']

            with transaction.atomic():

                atualizado = Evento.objects.filter(
                    id=evento.id,
                    status='ATIVO',
                    quantidade_disponivel__gte=quantidade
                ).update(
                    quantidade_disponivel=F(
                        'quantidade_disponivel'
                    ) - quantidade
                )

                if atualizado == 0:
                    form.add_error(
                        'quantidade',
                        'Ingressos insuficientes.'
                    )

                else:
                    evento.refresh_from_db()

                    compra = Compra.objects.create(
                        nome_completo=form.cleaned_data[
                            'nome_completo'
                        ],
                        email=form.cleaned_data['email'],
                        evento=evento,
                        quantidade=quantidade,
                        valor_total=evento.valor_ingresso * quantidade
                    )

                    return render(
                        request,
                        'eventos/compra_sucesso.html',
                        {'compra': compra}
                    )

    else:
        form = CompraForm()

    return render(
        request,
        'eventos/comprar.html',
        {'form': form}
    )