from django.urls import path
from . import views

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('send-otp/', views.send_otp_view, name='send_otp'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.profile_view, name='profile'),
    path('profile/address/add/', views.add_address_view, name='add_address'),
    path('profile/address/<int:address_id>/edit/', views.edit_address_view, name='edit_address'),
    path('profile/address/<int:address_id>/default/', views.set_default_address_view, name='set_default_address'),
    path('profile/address/<int:address_id>/delete/', views.delete_address_view, name='delete_address'),
]
