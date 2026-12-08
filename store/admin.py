from django.contrib import admin
from .models import (
    Category, Collection, Tag, Product, ProductVariant,
    Cart, CartItem, WishlistItem,
    Order, OrderItem, OrderStatusHistory, Review, Offer
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'display_order', 'is_active']
    prepopulated_fields = {'slug': ('name',)}
    list_editable = ['display_order', 'is_active']
    search_fields = ['name']


@admin.register(Collection)
class CollectionAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'is_active']
    prepopulated_fields = {'slug': ('name',)}
    list_editable = ['is_active']
    search_fields = ['name']


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'badge_color', 'created_at']
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ['name']


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 1
    fields = ['name', 'sku', 'dial_color', 'strap_type', 'additional_price', 'stock', 'is_available']


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'category', 'collection', 'price', 'discount_price',
                    'stock', 'is_available', 'is_featured']
    list_editable = ['price', 'discount_price', 'stock', 'is_available', 'is_featured']
    list_filter = ['category', 'collection', 'gender', 'tags', 'is_featured', 'is_available']
    search_fields = ['name', 'model_number', 'description']
    prepopulated_fields = {'slug': ('name',)}
    filter_horizontal = ['tags']
    inlines = [ProductVariantInline]
    fieldsets = (
        ('Basic Info', {
            'fields': ('name', 'slug', 'model_number', 'tagline', 'description',
                       'category', 'collection', 'tags')
        }),
        ('Pricing & Inventory', {
            'fields': ('price', 'discount_price', 'stock', 'is_available', 'is_featured')
        }),
        ('Images', {
            'fields': ('image', 'image_filename')
        }),
        ('Technical Specifications', {
            'fields': ('dial_size_mm', 'case_thickness_mm', 'movement',
                       'strap_material', 'water_resistance', 'glass_type',
                       'case_material', 'gender', 'warranty_years', 'power_reserve')
        }),
    )


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    list_display = ['name', 'product', 'sku', 'dial_color', 'strap_type', 'additional_price', 'stock', 'is_available']
    list_filter = ['is_available', 'product']
    search_fields = ['name', 'sku', 'product__name']


class CartItemInline(admin.TabularInline):
    model = CartItem
    extra = 0
    raw_id_fields = ['product']


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'session_key', 'created_at', 'updated_at']
    list_filter = ['created_at']
    search_fields = ['user__username', 'session_key']
    inlines = [CartItemInline]


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ['id', 'cart', 'product', 'variant', 'quantity', 'added_at']
    list_filter = ['added_at']
    search_fields = ['cart__user__username', 'product__name']


@admin.register(WishlistItem)
class WishlistItemAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'product', 'added_at']
    list_filter = ['added_at']
    search_fields = ['user__username', 'product__name']


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ['subtotal']


class OrderStatusHistoryInline(admin.TabularInline):
    model = OrderStatusHistory
    extra = 1
    readonly_fields = ['timestamp']


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['order_number', 'full_name', 'email', 'total_amount',
                    'status', 'payment_method', 'is_paid', 'created_at']
    list_filter = ['status', 'payment_method', 'is_paid', 'created_at']
    search_fields = ['order_number', 'full_name', 'email', 'phone']
    list_editable = ['status', 'is_paid']
    readonly_fields = ['order_number', 'created_at', 'updated_at']
    inlines = [OrderItemInline, OrderStatusHistoryInline]


@admin.register(OrderStatusHistory)
class OrderStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ['order', 'status', 'title', 'location', 'timestamp']
    list_filter = ['status', 'timestamp']
    search_fields = ['order__order_number', 'title', 'location']


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ['id', 'order', 'product_name', 'price', 'quantity', 'subtotal']
    search_fields = ['product_name', 'order__order_number']


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ['product', 'customer', 'rating', 'title', 'is_approved', 'created_at']
    list_filter = ['rating', 'is_approved', 'created_at']
    list_editable = ['is_approved']
    search_fields = ['product__name', 'customer__username', 'title']


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = ['code', 'title', 'discount_percentage', 'active', 'created_at']
    list_editable = ['discount_percentage', 'active']
    search_fields = ['code', 'title']
