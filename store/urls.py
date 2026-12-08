from django.urls import path
from . import views

urlpatterns = [
    path('', views.home_view, name='home'),
    path('api/cart/add/<int:watch_id>/', views.api_add_to_cart, name='api_add_to_cart'),
    path('api/cart/update/', views.api_update_cart, name='api_update_cart'),
    path('api/cart/remove/<int:watch_id>/', views.api_remove_from_cart, name='api_remove_from_cart'),
    path('api/wishlist/toggle/<int:watch_id>/', views.api_toggle_wishlist, name='api_toggle_wishlist'),
    path('api/watch/<int:watch_id>/', views.api_quick_view, name='api_quick_view'),
    path('watch/<int:watch_id>/', views.watch_detail_view, name='watch_detail'),
    path('watch/<int:watch_id>/review/', views.submit_review, name='submit_review'),
    path('cart/', views.cart_view, name='cart_view'),
    path('cart/', views.cart_view, name='cart'),
    path('wishlist/', views.wishlist_view, name='wishlist_view'),
    path('wishlist/', views.wishlist_view, name='wishlist'),
    path('cart/apply-offer/', views.apply_offer_view, name='apply_offer'),
    path('cart/remove-offer/', views.remove_offer_view, name='remove_offer'),
    path('checkout/', views.checkout_view, name='checkout'),
    path('order-confirmation/<str:order_number>/', views.order_confirmation_view, name='order_confirmation'),
    path('order/cancel/<str:order_number>/', views.cancel_order_view, name='cancel_order'),
    path('my-orders/', views.my_orders_view, name='my_orders'),
]
