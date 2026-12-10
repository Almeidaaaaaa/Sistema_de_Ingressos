import random
import time

from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import CompraForm
from .models import Compra, ConfiguracaoSimulacao, Evento, Ingresso
from .services import SaldoInsuficiente, criar_compra

PENDENTES = [
    'AGUARDANDO_PAGAMENTO', 'PROCESSANDO_PAGAMENTO', 'PAGAMENTO_APROVADO',
    'EMITINDO_INGRESSOS', 'AGUARDANDO_NOTIFICACAO',
]


def listar_eventos(request):
    eventos = Evento.objects.filter(
        status='ATIVO',
        quantidade_disponivel__gt=0
    )
    return render(request, 'eventos/listar_eventos.html', {'eventos': eventos})


def comprar_ingresso(request):
    if request.method == 'POST':
        form = CompraForm(request.POST)

        if form.is_valid():
            try:
                compra = criar_compra(
                    nome_completo=form.cleaned_data['nome_completo'],
                    email=form.cleaned_data['email'],
                    evento_id=form.cleaned_data['evento'].id,
                    quantidade=form.cleaned_data['quantidade'],
                )
            except SaldoInsuficiente:
                form.add_error('quantidade', 'Ingressos insuficientes.')
            else:
                # Resposta imediata: o pagamento segue na fila.
                return render(
                    request, 'eventos/compra_sucesso.html', {'compra': compra}
                )
    else:
        form = CompraForm(initial={'evento': request.GET.get('evento')})

    return render(request, 'eventos/comprar.html', {'form': form})


def _compra_json(compra):
    return {
        'id': compra.id,
        'cliente': compra.nome_completo,
        'email': compra.email,
        'evento': compra.evento.nome,
        'quantidade': compra.quantidade,
        'valor_total': str(compra.valor_total),
        'status': compra.status,
        'status_display': compra.get_status_display(),
        'pagamento_aprovado': compra.pagamento_aprovado,
        'erro': compra.erro_mensagem,
        'data_compra': compra.data_compra.strftime('%d/%m/%Y %H:%M:%S'),
    }


def acompanhar_compra(request, compra_id):
    compra = get_object_or_404(Compra, id=compra_id)
    return render(request, 'eventos/acompanhar.html', {'compra': compra})


def compra_status(request, compra_id):
    compra = get_object_or_404(Compra.objects.select_related('evento'), id=compra_id)
    dados = _compra_json(compra)
    dados['ingressos'] = [
        {
            'codigo': str(i.codigo),
            'numero': i.numero,
            'evento': compra.evento.nome,
            'cliente': i.nome_cliente,
            'data_emissao': i.data_emissao.strftime('%d/%m/%Y %H:%M:%S'),
            'status': i.status,
        }
        for i in compra.ingressos.order_by('numero')
    ]
    return JsonResponse(dados)


def dashboard(request):
    return render(request, 'eventos/dashboard.html', {
        'eventos': Evento.objects.order_by('nome'),
        'config': ConfiguracaoSimulacao.atual(),
    })


def dashboard_dados(request):
    compras = Compra.objects.aggregate(
        total=Count('id'),
        pendentes=Count('id', filter=Q(status__in=PENDENTES)),
        concluidas=Count('id', filter=Q(status='CONCLUIDO')),
        aprovados=Count('id', filter=Q(pagamento_aprovado=True)),
        recusados=Count('id', filter=Q(pagamento_aprovado=False)),
        falhas=Count('id', filter=Q(status='ERRO')),
    )
    lista = Compra.objects.select_related('evento').order_by('-id')[:100]
    return JsonResponse({
        'totais': {
            'eventos': Evento.objects.count(),
            'compras': compras['total'],
            'pendentes': compras['pendentes'],
            'concluidas': compras['concluidas'],
            'pagamentos_aprovados': compras['aprovados'],
            'pagamentos_recusados': compras['recusados'],
            'ingressos_emitidos': Ingresso.objects.filter(status='VALIDO').count(),
            'falhas': compras['falhas'],
        },
        'eventos': [
            {'nome': e.nome, 'disponivel': e.quantidade_disponivel,
             'total': e.quantidade_total, 'status': e.status}
            for e in Evento.objects.order_by('nome')
        ],
        'compras': [_compra_json(c) for c in lista],
    })


@require_POST
def simular_demanda(request):
    """Gera N compras automáticas com as mesmas regras da compra normal."""
    quantidade = int(request.POST.get('quantidade', 10))
    evento_id = request.POST.get('evento')
    ingressos_por_compra = int(request.POST.get('ingressos', 1))

    eventos = (
        [int(evento_id)] if evento_id
        else list(Evento.objects.filter(status='ATIVO').values_list('id', flat=True))
    )

    criadas, recusadas = 0, 0
    inicio = time.time()
    for n in range(1, quantidade + 1):
        if not eventos:
            recusadas += quantidade - n + 1
            break
        try:
            criar_compra(
                nome_completo=f'Cliente Simulado {n}',
                email=f'cliente{n}@simulacao.local',
                evento_id=random.choice(eventos),
                quantidade=ingressos_por_compra,
            )
            criadas += 1
        except SaldoInsuficiente:
            recusadas += 1

    request.session['ultima_simulacao'] = (
        f'{quantidade} solicitações: {criadas} registradas, '
        f'{recusadas} recusadas por falta de ingressos '
        f'({time.time() - inicio:.2f}s para publicar).'
    )
    return redirect('dashboard')


@require_POST
def configurar_simulacao(request):
    config = ConfiguracaoSimulacao.atual()
    config.resultado_pagamento = request.POST.get('resultado_pagamento', 'ALEATORIO')
    for etapa in ('pagamento', 'emissao', 'notificacao'):
        valor = max(0, min(100, int(request.POST.get(f'falha_{etapa}', 0) or 0)))
        setattr(config, f'falha_{etapa}', valor)
    config.save()
    return redirect('dashboard')
