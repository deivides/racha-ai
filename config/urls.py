'''URL routes for the Racha Aí MVP.'''
from django.urls import path

from core import views

urlpatterns = [
    path('', views.landing, name='landing'),
    path('g/<str:token>/', views.group_detail, name='group_detail'),
    path('g/<str:token>/saldos/', views.group_balances, name='group_balances'),
    path('g/<str:token>/membro/', views.member_add, name='member_add'),
    path('g/<str:token>/despesa/', views.expense_add, name='expense_add'),
    path('g/<str:token>/pagar/', views.payment_add, name='payment_add'),
    path('g/<str:token>/pix/', views.pix_qr, name='pix_qr'),
]
