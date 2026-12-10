from django.urls import path
from . import views

urlpatterns = [
    path('', views.listar_eventos, name='listar_eventos'),
    path('comprar/', views.comprar_ingresso, name='comprar_ingresso'),
    path('compra/<int:compra_id>/', views.acompanhar_compra, name='acompanhar_compra'),
    path('compra/<int:compra_id>/status/', views.compra_status, name='compra_status'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('dashboard/dados/', views.dashboard_dados, name='dashboard_dados'),
    path('dashboard/simular/', views.simular_demanda, name='simular_demanda'),
    path('dashboard/configurar/', views.configurar_simulacao, name='configurar_simulacao'),
]
