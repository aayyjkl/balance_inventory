from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('equipment/', views.equipment_list, name='equipment_list'),
    path('events/', views.event_list, name='event_list'),
    path('events/new/', views.event_new, name='event_new'),
    path('events/<str:event_id>/', views.event_manage, name='event_manage'),
    path('events/<str:event_id>/export/', views.export_event_excel, name='export_event_excel'),
    
    # 💡 補上說明書與更新日誌的路由
    path('manual/', views.manual_view, name='manual'),
    path('changelog/', views.changelog_view, name='changelog'),
    path('version/', views.app_version_view, name='app_version'),
]