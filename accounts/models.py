from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
import datetime


class UserProfile(models.Model):
    """
    Extended profile for every Chronova user.
    Pure 3NF: Stores user identity, role, and contact number. All delivery addresses are
    normalized into the dedicated Address table.
    """
    ROLE_CHOICES = (
        ('customer', 'Customer'),
        ('admin', 'Admin'),
    )
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='customer')

    phone_number = models.CharField(max_length=20, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} ({self.role})"

    @property
    def default_address(self):
        """Authoritative default delivery address resolved from the Address model."""
        return self.user.saved_addresses.filter(is_default=True).first() or self.user.saved_addresses.first()

    @property
    def address(self):
        addr = self.default_address
        return addr.street_address if addr else ""

    @property
    def city(self):
        addr = self.default_address
        return addr.city if addr else ""

    @property
    def state(self):
        addr = self.default_address
        return addr.state if addr else ""

    @property
    def postal_code(self):
        addr = self.default_address
        return addr.postal_code if addr else ""

    @property
    def default_delivery_address(self):
        return self.address


class Address(models.Model):
    """
    Normalized multi-address storage for patrons (e.g. Home, Office, Summer Residence).
    Eliminates duplicated address columns from UserProfile.
    """
    ADDRESS_TYPE_CHOICES = (
        ('home', 'Home Residence'),
        ('office', 'Corporate / Office'),
        ('other', 'Other Bespoke Location'),
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='saved_addresses')
    address_type = models.CharField(max_length=10, choices=ADDRESS_TYPE_CHOICES, default='home')
    full_name = models.CharField(max_length=20)
    phone_number = models.CharField(max_length=20)
    street_address = models.TextField()
    city = models.CharField(max_length=20)
    state = models.CharField(max_length=20, blank=True)
    postal_code = models.CharField(max_length=10)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Addresses'
        ordering = ['-is_default', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user'],
                condition=models.Q(is_default=True),
                name='unique_default_address_per_user'
            )
        ]

    def __str__(self):
        return f"{self.full_name} - {self.get_address_type_display()} ({self.city})"

    def save(self, *args, **kwargs):
        if self.is_default:
            Address.objects.filter(user=self.user, is_default=True).exclude(id=self.id).update(is_default=False)
        super().save(*args, **kwargs)


class SavedPaymentMethod(models.Model):
    """
    Normalized saved payment credentials for patrons (Cards, UPI IDs, Net Banking).
    Single-Table-Inheritance pattern with strict type validation.
    """
    METHOD_CHOICES = (
        ('card', 'Credit / Debit Card'),
        ('upi', 'Instant UPI VPA'),
        ('netbanking', 'Private Net Banking'),
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='saved_payment_methods')
    method_type = models.CharField(max_length=10, choices=METHOD_CHOICES, default='card')
    card_brand = models.CharField(max_length=20, blank=True)  # Visa, MasterCard, Amex
    card_last_four = models.CharField(max_length=10, blank=True)
    cardholder_name = models.CharField(max_length=20, blank=True)
    expiry_month = models.IntegerField(null=True, blank=True)
    expiry_year = models.IntegerField(null=True, blank=True)
    upi_id = models.CharField(max_length=20, blank=True)
    bank_name = models.CharField(max_length=20, blank=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-is_default', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user'],
                condition=models.Q(is_default=True),
                name='unique_default_payment_per_user'
            )
        ]

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.method_type == 'card':
            if not self.card_last_four:
                raise ValidationError({'card_last_four': 'Card last 4 digits are required for card methods.'})
            if self.expiry_month is not None and not (1 <= self.expiry_month <= 12):
                raise ValidationError({'expiry_month': 'Expiry month must be between 1 and 12.'})
        elif self.method_type == 'upi':
            if not self.upi_id:
                raise ValidationError({'upi_id': 'UPI ID is required for UPI methods.'})
        elif self.method_type == 'netbanking':
            if not self.bank_name:
                raise ValidationError({'bank_name': 'Bank name is required for net banking.'})

    def __str__(self):
        if self.method_type == 'card':
            return f"{self.card_brand.upper()} ending in {self.card_last_four}"
        elif self.method_type == 'upi':
            return f"UPI ({self.upi_id})"
        return f"Net Banking ({self.bank_name})"

    def save(self, *args, **kwargs):
        self.full_clean()
        if self.is_default:
            SavedPaymentMethod.objects.filter(user=self.user, is_default=True).exclude(id=self.id).update(is_default=False)
        super().save(*args, **kwargs)


class EmailOTP(models.Model):
    """
    Security verification token storage for login and high-value orders.
    Atomic attributes, no transitive dependencies.
    """
    email = models.EmailField(max_length=30)
    otp = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)
    is_verified = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']

    def is_valid(self):
        return timezone.now() - self.created_at < datetime.timedelta(minutes=10) and not self.is_verified

    def __str__(self):
        status = "Verified" if self.is_verified else ("Valid" if self.is_valid() else "Expired")
        return f"Security OTP for {self.email} (Status: {status})"
