from django.contrib import admin
from .models import UserProfile, Address, SavedPaymentMethod, EmailOTP


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'role', 'phone_number', 'created_at']
    list_filter = ['role', 'created_at']
    search_fields = ['user__username', 'user__email', 'phone_number']


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ['full_name', 'user', 'address_type', 'city', 'postal_code', 'is_default', 'created_at']
    list_filter = ['address_type', 'is_default', 'city']
    search_fields = ['full_name', 'user__username', 'street_address', 'city', 'postal_code']


@admin.register(SavedPaymentMethod)
class SavedPaymentMethodAdmin(admin.ModelAdmin):
    list_display = [
        'user',
        'method_type',
        'card_brand',
        'cardholder_name',
        'card_last_four',
        'card_expiry_display',
        'upi_id',
        'is_default',
        'created_at'
    ]
    list_filter = ['method_type', 'is_default', 'card_brand']
    search_fields = ['user__username', 'cardholder_name', 'card_last_four', 'upi_id', 'bank_name']

    def card_expiry_display(self, obj):
        if obj.method_type == 'card' and obj.expiry_month and obj.expiry_year:
            return f"{obj.expiry_month:02d}/{str(obj.expiry_year)[-2:]}"
        return "-"
    card_expiry_display.short_description = "Card Expiry (MM/YY)"


@admin.register(EmailOTP)
class EmailOTPAdmin(admin.ModelAdmin):
    list_display = ['email', 'otp', 'is_verified', 'created_at']
    list_filter = ['is_verified', 'created_at']
    search_fields = ['email']
    readonly_fields = ['created_at']
