from decimal import Decimal
from django.db import models
from django.contrib.auth.models import User
import uuid


# ─── 1. CATEGORY ─────────────────────────────────────────────────────────────
class Category(models.Model):
    name = models.CharField(max_length=10, unique=True)
    slug = models.SlugField(max_length=10, unique=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='categories/', null=True, blank=True)
    display_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['display_order', 'name']

    def __str__(self):
        return self.name


# ─── 2. COLLECTION ───────────────────────────────────────────────────────────
class Collection(models.Model):
    """Chronova signature collections: Heritage, Diver, Chronograph, Smart."""
    name = models.CharField(max_length=30, unique=True)
    slug = models.SlugField(max_length=20, unique=True)
    description = models.TextField(blank=True)
    banner_image = models.ImageField(upload_to='collections/', null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


# ─── 2B. PRODUCT TAGS (MARKETING / CERTIFICATION BADGES) ─────────────────────
class Tag(models.Model):
    """Marketing and horological badges (e.g. COSC Certified, Limited Edition, Best Seller)."""
    name = models.CharField(max_length=20, unique=True)
    slug = models.SlugField(max_length=20, unique=True)
    badge_color = models.CharField(max_length=10, default='#E5C158', help_text="Hex code or CSS badge color")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


# ─── 3. PRODUCT (Watch) ──────────────────────────────────────────────────────
class Product(models.Model):
    GENDER_CHOICES = (
        ('men', 'Men'),
        ('women', 'Women'),
        ('unisex', 'Unisex'),
    )

    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, related_name='products')
    collection = models.ForeignKey(Collection, on_delete=models.SET_NULL, null=True, blank=True, related_name='products')
    tags = models.ManyToManyField(Tag, blank=True, related_name='products')

    # Basic Info
    name = models.CharField(max_length=40)
    slug = models.SlugField(max_length=40, unique=True)
    model_number = models.CharField(max_length=20, blank=True)
    description = models.TextField()
    tagline = models.CharField(max_length=60, blank=True)

    # Pricing
    price = models.DecimalField(max_digits=10, decimal_places=2)
    discount_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    # Inventory
    stock = models.IntegerField(default=0)
    is_available = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)

    # Images
    image = models.ImageField(upload_to='products/', null=True, blank=True)
    image_filename = models.CharField(max_length=20, default='analog_watch.jpg')

    # Technical Specifications (Fixed watch chassis properties - Normalized 3NF)
    dial_size_mm = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True, help_text="Diameter across the dial in mm")
    case_thickness_mm = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    movement = models.CharField(max_length=70, blank=True, help_text="Calibre mechanism specifications (e.g. In-House Calibre C-9800 Automatic Skeleton)")
    strap_material = models.CharField(max_length=40, blank=True, help_text="Factory-fitted baseline strap material. Variants provide alternate straps.")
    water_resistance = models.CharField(max_length=30, blank=True, default='50 Meters')
    glass_type = models.CharField(max_length=50, blank=True, default='Sapphire Crystal', help_text="Dial crystal specifications")
    case_material = models.CharField(max_length=50, blank=True)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, default='unisex')
    warranty_years = models.IntegerField(default=2)
    power_reserve = models.CharField(max_length=30, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_featured', '-created_at']

    def __str__(self):
        return f"{self.name} - Rs {self.price}"

    @property
    def get_image_url(self):
        if self.image and hasattr(self.image, 'url'):
            try:
                return self.image.url
            except Exception:
                pass
        return f"/static/images/{self.image_filename or 'analog_watch.jpg'}"

    # 3NF Property: category_type derived authoritatively from foreign key Category
    @property
    def category_type(self):
        return self.category.slug if self.category else 'analog'

    def get_category_type_display(self):
        return self.category.name if self.category else 'Analog'

    # Backward-compatible property delegates for removed duplicate legacy fields
    @property
    def movement_type(self):
        return self.movement

    @property
    def dial_glass(self):
        return self.glass_type

    @property
    def case_diameter(self):
        return f"{self.dial_size_mm} mm" if self.dial_size_mm else ""

    @property
    def original_price(self):
        return self.discount_price

    def savings(self):
        if self.discount_price and self.price > self.discount_price:
            return self.price - self.discount_price
        return None

    def total_stock(self):
        """Returns total available stock across variants, or product stock if no variants."""
        variants = self.variants.filter(is_available=True)
        if variants.exists():
            return sum(v.stock for v in variants)
        return self.stock or 0

    def sync_stock(self):
        """
        Synchronizes product.stock as the sum of all its variant stocks.
        Only updates if the product actually HAS variants. If no variants exist,
        product.stock is managed manually (e.g. directly in admin) and is left untouched.
        """
        variants = self.variants.all()
        if variants.exists():
            total = sum(v.stock or 0 for v in variants)
            if self.stock != total:
                self.stock = total
                self.save(update_fields=['stock'])
            return total
        # No variants: product.stock is manually managed - do NOT overwrite it
        return self.stock or 0

    def is_out_of_stock(self):
        """Returns True if this timepiece has no active stock left."""
        variants = self.variants.filter(is_available=True)
        if variants.exists():
            return not variants.filter(stock__gt=0).exists()
        return (self.stock or 0) <= 0


# Backward-compat alias so existing imports like 'from .models import Watch' still work
Watch = Product


# ─── 3B. PRODUCT VARIANTS (STRAPS & FINISHES) ────────────────────────────────
class ProductVariant(models.Model):
    """
    Stores configuration choices that vary per watch model (dial colors, strap materials).
    Fixed chassis attributes like dial_size_mm and case_thickness_mm remain on Product.
    """
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants')
    name = models.CharField(max_length=50, help_text="Variant label, e.g. 904L Steel Bracelet / Sunburst Blue")
    sku = models.CharField(max_length=20, unique=True)
    dial_color = models.CharField(max_length=30, blank=True)
    strap_type = models.CharField(max_length=30, blank=True)
    additional_price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Price surcharge relative to base watch")
    stock = models.PositiveIntegerField(default=10)
    is_available = models.BooleanField(default=True)
    image = models.ImageField(upload_to='variants/', blank=True, null=True)
    image_filename = models.CharField(max_length=100, blank=True)

    @property
    def get_image_url(self):
        if self.image and hasattr(self.image, 'url'):
            try:
                return self.image.url
            except Exception:
                pass
        if self.image_filename:
            return f"/static/images/{self.image_filename}"
        if self.product:
            return self.product.get_image_url
        return "/static/images/analog_watch.jpg"

    def get_price(self):
        base = self.product.discount_price or self.product.price
        return base + self.additional_price

    def sync_stock(self):
        """
        Triggers re-sync of the parent product's aggregated stock.
        ProductVariant itself has a direct stock field; call product.sync_stock() to aggregate.
        """
        if self.product_id:
            try:
                self.product.sync_stock()
            except Exception:
                pass
        return self.stock or 0

    def is_out_of_stock(self):
        return (self.stock or 0) <= 0 or not self.is_available

    def get_strap(self):
        return self.strap_type or self.product.strap_material

    def __str__(self):
        return f"{self.product.name} - {self.name}"


# ─── 4. WISHLIST ─────────────────────────────────────────────────────────────
class WishlistItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='wishlist_items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='wishlisted_by', null=True, blank=True)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'product')

    def __str__(self):
        return f"{self.product.name if self.product else 'Product'} on {self.user.username}'s wishlist"

    @property
    def watch(self):
        return self.product


# ─── 5. CART ─────────────────────────────────────────────────────────────────
class Cart(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='carts')
    session_key = models.CharField(max_length=40, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        if self.user:
            return f"Cart of {self.user.username}"
        return f"Guest Cart ({self.session_key})"

    def total(self):
        return sum(item.subtotal for item in self.items.all())


# ─── 6. CART ITEM ─────────────────────────────────────────────────────────────
class CartItem(models.Model):
    """
    Pure 3NF: Stores line items inside Cart.
    Redundant user_id removed (ownership resolved through cart.user).
    Redundant legacy watch_id removed.
    """
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, null=True, blank=True, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='cart_entries', null=True, blank=True)
    variant = models.ForeignKey(ProductVariant, on_delete=models.SET_NULL, null=True, blank=True, related_name='cart_items')
    quantity = models.PositiveIntegerField(default=1)
    added_at = models.DateTimeField(auto_now_add=True)

    @property
    def user(self):
        return self.cart.user if self.cart else None

    @property
    def watch(self):
        return self.product

    def get_product(self):
        return self.product

    @property
    def subtotal(self):
        if self.variant:
            price = self.variant.get_price()
        else:
            price = self.product.discount_price or self.product.price
        return price * self.quantity

    def clean(self):
        from django.core.exceptions import ValidationError
        super().clean()
        if self.variant and self.product and self.variant.product_id != self.product_id:
            raise ValidationError({'variant': 'The selected variant does not belong to the selected product.'})

    def save(self, *args, **kwargs):
        if self.variant and not self.product_id:
            self.product = self.variant.product
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        owner = self.user.username if self.user else f"cart {self.cart_id}"
        return f"{self.quantity}x {self.product.name} for {owner}"


# ─── 7. ORDER ─────────────────────────────────────────────────────────────────
class Order(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('shipped', 'Shipped'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    )
    PAYMENT_METHOD_CHOICES = (
        ('card', 'Card'),
        ('upi', 'UPI'),
        ('netbanking', 'Net Banking'),
        ('cod', 'Cash on Delivery'),
    )

    customer = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='orders')
    order_number = models.CharField(max_length=20, unique=True, blank=True)
    full_name = models.CharField(max_length=20)
    email = models.EmailField(max_length=30)
    phone = models.CharField(max_length=20)
    shipping_address = models.TextField()
    city = models.CharField(max_length=20)
    postal_code = models.CharField(max_length=10, blank=True)
    order_notes = models.TextField(blank=True)
    total_amount = models.DecimalField(
        max_digits=10, decimal_places=2,
        help_text="Immutable financial ledger snapshot of the actual settled acquisition amount (net of discounts, shipping, and taxes)."
    )
    coupon_code = models.CharField(max_length=50, blank=True, default='')
    discount_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    payment_method = models.CharField(max_length=10, choices=PAYMENT_METHOD_CHOICES, default='cod')
    is_paid = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.order_number:
            self.order_number = 'CHR-' + uuid.uuid4().hex[:10].upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Order {self.order_number} by {self.full_name}"

    @property
    def subtotal_amount(self):
        items_sum = sum((item.price * item.quantity for item in self.items.all()), Decimal('0.00'))
        return items_sum if items_sum > Decimal('0.00') else self.total_amount

    @property
    def savings_amount(self):
        if self.discount_amount and self.discount_amount > Decimal('0.00'):
            return self.discount_amount
        if self.subtotal_amount > self.total_amount:
            return self.subtotal_amount - self.total_amount
        return Decimal('0.00')

    @property
    def savings_percentage(self):
        if self.discount_percentage and self.discount_percentage > Decimal('0.00'):
            return self.discount_percentage
        if self.subtotal_amount > Decimal('0.00') and self.savings_amount > Decimal('0.00'):
            return round((self.savings_amount / self.subtotal_amount) * Decimal('100.0'), 0)
        return Decimal('0.00')


# ─── 7B. ORDER STATUS TRACKING HISTORY (TIMELINE) ───────────────────────────
class OrderStatusHistory(models.Model):
    """
    Audit log & tracking timeline milestones for commissioned orders.
    """
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='tracking_history')
    status = models.CharField(max_length=10, choices=Order.STATUS_CHOICES)
    title = models.CharField(max_length=60)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=60, blank=True, default='Chronova Atelier, Mumbai')
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp']

    def __str__(self):
        return f"[{self.order.order_number}] {self.title} ({self.timestamp.strftime('%d %b %H:%M')})"


# ─── 8. ORDER ITEM ────────────────────────────────────────────────────────────
class OrderItem(models.Model):
    """
    Historical immutable purchase snapshot.
    subtotal is dynamic (price * quantity) to avoid stored derived redundancy.
    """
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, related_name='order_items')
    product_name = models.CharField(max_length=40)
    model_number = models.CharField(max_length=20, blank=True)
    variant_name = models.CharField(max_length=50, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.IntegerField(default=1)

    @property
    def subtotal(self):
        return self.price * self.quantity

    def __str__(self):
        return f"{self.quantity}x {self.product_name} in {self.order.order_number}"


# ─── 9. REVIEW ────────────────────────────────────────────────────────────────
class Review(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    customer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reviews')
    rating = models.IntegerField(default=5, choices=[(i, i) for i in range(1, 6)])
    title = models.CharField(max_length=30, blank=True)
    comment = models.TextField()
    is_approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('product', 'customer')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.rating} by {self.customer.username} on {self.product.name}"


# ─── 10. OFFER ───────────────────────────────────────────────────────────────
class Offer(models.Model):
    code = models.CharField(max_length=10, unique=True)
    title = models.CharField(max_length=30)
    description = models.TextField(blank=True)
    discount_percentage = models.IntegerField(default=10)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.code} - {self.discount_percentage}pct off"


# ─── SIGNALS FOR AUTOMATIC STOCK SYNCHRONIZATION ────────────────────────────
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver

@receiver(post_save, sender=ProductVariant)
def on_variant_save_sync_watch_stock(sender, instance, **kwargs):
    """Automatically recalculates the parent watch's total stock when any variant is saved."""
    if instance.product_id:
        try:
            product = Product.objects.get(id=instance.product_id)
            product.sync_stock()
        except Product.DoesNotExist:
            pass

@receiver(post_delete, sender=ProductVariant)
def on_variant_delete_sync_watch_stock(sender, instance, **kwargs):
    """Automatically recalculates the parent watch's total stock when any variant is deleted."""
    if instance.product_id:
        try:
            product = Product.objects.get(id=instance.product_id)
            product.sync_stock()
        except Product.DoesNotExist:
            pass
