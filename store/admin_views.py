from decimal import Decimal, InvalidOperation
import json
import os
import re
import shutil
from pathlib import Path
from functools import wraps
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Sum, Count, Q, Avg
from django.utils.text import slugify
from django.core.paginator import Paginator

from .models import (
    Product, ProductVariant, Category, Collection, Tag,
    Order, OrderItem, OrderStatusHistory, Review, Cart, CartItem, Offer
)
from accounts.models import UserProfile, Address


def staff_required(view_func):
    """Decorator ensuring that only staff or superusers can access administrative endpoints."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.error(request, 'Please log in with an administrator account to access the Admin Portal.')
            return redirect('login')
        if not (request.user.is_staff or request.user.is_superuser):
            messages.error(request, 'Access denied. You do not have permission to view the Admin Portal.')
            return redirect('home')
        return view_func(request, *args, **kwargs)
    return _wrapped_view



def parse_decimal_safe(val, max_digits=10, decimal_places=2, min_val=None, max_val=None, default=None):
    """Safely converts input to a quantized Decimal without raising InvalidOperation or exceeding field limits."""
    if val is None or str(val).strip() == '':
        return default
    try:
        dec = Decimal(str(val).strip()).quantize(Decimal(10) ** -decimal_places)
        if min_val is not None and dec < min_val:
            return None
        if max_val is not None and dec > max_val:
            return None
        sign, digits, exponent = dec.as_tuple()
        if len(digits) > max_digits:
            return None
        return dec
    except (InvalidOperation, ValueError, TypeError):
        return None
# ─── 1. DASHBOARD OVERVIEW ───────────────────────────────────────────────────
@staff_required
def admin_dashboard_view(request):
    """
    Main Administration Command Center.
    Calculates key metrics, revenue, order pipeline breakdown, and inventory warnings.
    """
    total_orders = Order.objects.count()
    revenue_sum = Order.objects.exclude(status='cancelled').aggregate(Sum('total_amount'))['total_amount__sum'] or 0.0

    pending_count = Order.objects.filter(status='pending').count()
    processing_count = Order.objects.filter(status='processing').count()
    shipped_count = Order.objects.filter(status='shipped').count()
    delivered_count = Order.objects.filter(status='delivered').count()
    cancelled_count = Order.objects.filter(status='cancelled').count()

    total_products = Product.objects.count()
    active_products = Product.objects.filter(is_available=True).count()
    low_stock_watches = Product.objects.filter(stock__lte=5, is_available=True).order_by('stock')[:5]
    total_users = User.objects.filter(is_staff=False).count()

    recent_orders = Order.objects.select_related('customer').order_by('-created_at')[:8]
    recent_reviews = Review.objects.select_related('product', 'customer').order_by('-created_at')[:5]
    pending_reviews_count = Review.objects.filter(is_approved=False).count()

    context = {
        'page_title': 'Executive Dashboard',
        'active_tab': 'dashboard',
        'total_orders': total_orders,
        'revenue_sum': revenue_sum,
        'pending_count': pending_count,
        'processing_count': processing_count,
        'shipped_count': shipped_count,
        'delivered_count': delivered_count,
        'cancelled_count': cancelled_count,
        'total_products': total_products,
        'active_products': active_products,
        'low_stock_watches': low_stock_watches,
        'low_stock_count': Product.objects.filter(stock__lte=5, is_available=True).count(),
        'total_users': total_users,
        'recent_orders': recent_orders,
        'recent_reviews': recent_reviews,
        'pending_reviews_count': pending_reviews_count,
    }
    return render(request, 'admin_panel/dashboard.html', context)


# ─── 2. WATCHES MANAGEMENT ───────────────────────────────────────────────────
@staff_required
def admin_watches_view(request):
    """Lists all timepieces in catalog with filtering, stock indicators, and management actions."""
    query = request.GET.get('q', '').strip()
    category_slug = request.GET.get('category', '')
    stock_status = request.GET.get('stock', '')

    watches = Product.objects.select_related('category', 'collection').prefetch_related('variants').order_by('-created_at')

    if query:
        watches = watches.filter(
            Q(name__icontains=query) |
            Q(model_number__icontains=query) |
            Q(movement__icontains=query)
        )

    if category_slug:
        watches = watches.filter(category__slug=category_slug)

    if stock_status == 'low':
        watches = watches.filter(stock__gt=0, stock__lte=5)
    elif stock_status == 'out':
        watches = watches.filter(stock__lte=0)
    elif stock_status == 'available':
        watches = watches.filter(stock__gt=0, is_available=True)

    paginator = Paginator(watches, 15)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    categories = Category.objects.all()

    context = {
        'page_title': 'Watch Catalog Management',
        'active_tab': 'watches',
        'watches': page_obj,
        'categories': categories,
        'selected_category': category_slug,
        'selected_stock': stock_status,
        'query': query,
    }
    return render(request, 'admin_panel/watches_list.html', context)


@staff_required
def admin_watch_add_view(request):
    """Creates a new luxury timepiece in the catalog with full input validation."""
    categories = Category.objects.all()
    collections = Collection.objects.all()
    all_tags = Tag.objects.all()

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        model_number = request.POST.get('model_number', '').strip().upper()
        category_id = request.POST.get('category_id')
        collection_id = request.POST.get('collection_id')
        description = request.POST.get('description', '').strip()
        tagline = request.POST.get('tagline', '').strip()
        price_raw = request.POST.get('price', '').strip()
        discount_price_raw = request.POST.get('discount_price', '').strip() or None
        stock_raw = request.POST.get('stock', '0').strip()
        is_available = 'is_available' in request.POST
        is_featured = 'is_featured' in request.POST
        uploaded_img = request.FILES.get('image')
        image_filename = request.POST.get('image_filename', 'analog_watch.jpg').strip()
        if uploaded_img:
            image_filename = uploaded_img.name

        # Specs
        dial_size_raw = request.POST.get('dial_size_mm', '').strip() or None
        case_thickness_raw = request.POST.get('case_thickness_mm', '').strip() or None
        movement = request.POST.get('movement', '').strip()
        strap_material = request.POST.get('strap_material', '').strip()
        water_resistance = request.POST.get('water_resistance', '50 Meters').strip()
        glass_type = request.POST.get('glass_type', 'Sapphire Crystal').strip()
        case_material = request.POST.get('case_material', '').strip()
        gender = request.POST.get('gender', 'unisex')
        warranty_years_raw = request.POST.get('warranty_years', '2').strip()
        power_reserve = request.POST.get('power_reserve', '').strip()

        form_context = {
            'page_title': 'Add New Timepiece',
            'active_tab': 'watches',
            'categories': categories,
            'collections': collections,
            'all_tags': all_tags,
            'product_tag_ids': [],
            'is_edit': False,
            'existing_model_numbers_json': json.dumps([m.upper() for m in Product.objects.exclude(model_number='').values_list('model_number', flat=True)]),
            'current_model_number': '',
        }
        if not name:
            messages.error(request, 'Watch Name cannot be empty or contain only spaces.')
            return render(request, 'admin_panel/watch_form.html', form_context)
        if len(name) > 40:
            messages.error(request, 'Watch Name cannot exceed 40 characters.')
            return render(request, 'admin_panel/watch_form.html', form_context)
        if not model_number:
            messages.error(request, 'Model Number cannot be empty or contain only spaces.')
            return render(request, 'admin_panel/watch_form.html', form_context)
        if len(model_number) > 20:
            messages.error(request, 'Model Number cannot exceed 20 characters.')
            return render(request, 'admin_panel/watch_form.html', form_context)
        if not re.match(r'^CRN-[A-Z0-9]+(-[A-Z0-9]+)+$', model_number):
            messages.error(request, 'Model Reference Number must follow the pattern CRN-XXX-YYY (e.g. CRN-SKL-9800) with uppercase letters, numbers, and hyphens.')
            return render(request, 'admin_panel/watch_form.html', form_context)
        if Product.objects.filter(model_number__iexact=model_number).exists():
            messages.error(request, f'A watch with Model Reference Number "{model_number}" already exists. Model Reference Number must be unique.')
            return render(request, 'admin_panel/watch_form.html', form_context)
        if not description:
            messages.error(request, 'Description cannot be empty or contain only spaces.')
            return render(request, 'admin_panel/watch_form.html', form_context)
        if not movement:
            messages.error(request, 'Movement cannot be empty or contain only spaces.')
            return render(request, 'admin_panel/watch_form.html', form_context)
        if not case_material:
            messages.error(request, 'Case Material cannot be empty or contain only spaces.')
            return render(request, 'admin_panel/watch_form.html', form_context)

        # Validate Price: Minimum base retail price of ₹50,000 required
        price_dec = parse_decimal_safe(price_raw, max_digits=10, decimal_places=2, min_val=Decimal('50000.00'), max_val=Decimal('99999999.99'))
        if price_dec is None:
            messages.error(request, 'Base retail price must be at least ₹50,000.00 (up to ₹99,999,999.99).')
            return render(request, 'admin_panel/watch_form.html', form_context)

        # Validate Discount Price: Optional, but if provided must be strictly less than base retail price
        disc_dec = None
        if discount_price_raw:
            disc_dec = parse_decimal_safe(discount_price_raw, max_digits=10, decimal_places=2, min_val=Decimal('0.01'), max_val=Decimal('99999999.99'))
            if disc_dec is None:
                messages.error(request, 'Please enter a valid discount price between ₹0.01 and ₹99,999,999.99.')
                return render(request, 'admin_panel/watch_form.html', form_context)
            if disc_dec >= price_dec:
                messages.error(request, f'Discounted price must be less than the base retail price (₹{price_dec:,.2f}).')
                return render(request, 'admin_panel/watch_form.html', form_context)

        # Validate Dial Size (max 999.9 mm)
        dial_dec = None
        if dial_size_raw:
            dial_dec = parse_decimal_safe(dial_size_raw, max_digits=4, decimal_places=1, min_val=Decimal('0.1'), max_val=Decimal('999.9'))
            if dial_dec is None:
                messages.error(request, 'Dial diameter must be a numeric value between 0.1 mm and 999.9 mm.')
                return render(request, 'admin_panel/watch_form.html', form_context)

        # Validate Case Thickness (max 999.9 mm)
        thick_dec = None
        if case_thickness_raw:
            thick_dec = parse_decimal_safe(case_thickness_raw, max_digits=4, decimal_places=1, min_val=Decimal('0.1'), max_val=Decimal('999.9'))
            if thick_dec is None:
                messages.error(request, 'Case thickness must be a numeric value between 0.1 mm and 999.9 mm.')
                return render(request, 'admin_panel/watch_form.html', form_context)

        try:
            stock_val = int(stock_raw) if stock_raw else 0
            if stock_val < 0 or stock_val > 1000000:
                messages.error(request, 'Stock quantity must be between 0 and 1,000,000.')
                return render(request, 'admin_panel/watch_form.html', form_context)
        except (ValueError, TypeError):
            messages.error(request, 'Please enter a valid numeric stock quantity.')
            return render(request, 'admin_panel/watch_form.html', form_context)

        try:
            warranty_val = int(warranty_years_raw) if warranty_years_raw else 2
            if warranty_val < 0 or warranty_val > 50:
                warranty_val = 2
        except (ValueError, TypeError):
            warranty_val = 2

        base_slug = slugify(name) or 'watch'
        slug = base_slug
        counter = 1
        while Product.objects.filter(slug=slug).exists():
            slug = f"{base_slug}-{counter}"
            counter += 1

        product = Product.objects.create(
            name=name,
            slug=slug,
            model_number=model_number,
            category_id=category_id if category_id else None,
            collection_id=collection_id if collection_id else None,
            description=description,
            tagline=tagline,
            price=price_dec,
            discount_price=disc_dec,
            stock=stock_val,
            is_available=is_available,
            is_featured=is_featured,
            image=uploaded_img,
            image_filename=image_filename[:20] if image_filename else 'analog_watch.jpg',
            dial_size_mm=dial_dec,
            case_thickness_mm=thick_dec,
            movement=movement,
            strap_material=strap_material,
            water_resistance=water_resistance,
            glass_type=glass_type,
            case_material=case_material,
            gender=gender,
            warranty_years=warranty_val,
            power_reserve=power_reserve
        )

        if product.image:
            try:
                real_name = os.path.basename(product.image.name)
                if product.image_filename != real_name[:20]:
                    product.image_filename = real_name[:20]
                    product.save(update_fields=['image_filename'])
                static_img_dir = Path(settings.BASE_DIR) / 'static' / 'images'
                static_img_dir.mkdir(parents=True, exist_ok=True)
                if hasattr(product.image, 'path') and os.path.exists(product.image.path):
                    shutil.copy(product.image.path, static_img_dir / real_name)
            except Exception as e:
                import traceback
                traceback.print_exc()

        # Handle marketing & horological tags
        selected_tag_ids = request.POST.getlist('tag_ids')
        if selected_tag_ids:
            product.tags.set(selected_tag_ids)
        new_tag_names = request.POST.get('new_tag_name', '').strip()
        if new_tag_names:
            for tag_name in new_tag_names.split(','):
                tag_name = tag_name.strip()
                if tag_name:
                    tag, _ = Tag.objects.get_or_create(
                        name=tag_name,
                        defaults={'slug': slugify(tag_name) or 'tag'}
                    )
                    product.tags.add(tag)

        messages.success(request, f'Watch "{product.name}" created successfully!')
        return redirect('admin_watch_variants', watch_id=product.id)

    context = {
        'page_title': 'Add New Timepiece',
        'active_tab': 'watches',
        'categories': categories,
        'collections': collections,
        'all_tags': all_tags,
        'product_tag_ids': [],
        'is_edit': False,
        'existing_model_numbers_json': json.dumps([m.upper() for m in Product.objects.exclude(model_number='').values_list('model_number', flat=True)]),
        'current_model_number': '',
    }
    return render(request, 'admin_panel/watch_form.html', context)
@staff_required
def admin_watch_edit_view(request, watch_id):
    """Edits an existing timepiece specifications and details with full validation."""
    try:
        product = Product.objects.get(id=watch_id)
    except (Product.DoesNotExist, InvalidOperation):
        messages.error(request, f'Watch #{watch_id} could not be loaded or has been removed.')
        return redirect('admin_watches')

    categories = Category.objects.all()
    collections = Collection.objects.all()
    all_tags = Tag.objects.all()
    product_tag_ids = list(product.tags.values_list('id', flat=True))
    context = {
        'page_title': f'Edit Timepiece: {product.name}',
        'active_tab': 'watches',
        'product': product,
        'categories': categories,
        'collections': collections,
        'all_tags': all_tags,
        'product_tag_ids': product_tag_ids,
        'is_edit': True,
        'existing_model_numbers_json': json.dumps([m.upper() for m in Product.objects.exclude(model_number='').values_list('model_number', flat=True)]),
        'current_model_number': (product.model_number or '').upper(),
    }

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        model_number = request.POST.get('model_number', '').strip().upper()
        description = request.POST.get('description', '').strip()
        tagline = request.POST.get('tagline', '').strip()
        price_raw = request.POST.get('price', '').strip()
        stock_raw = request.POST.get('stock', '').strip()
        discount_price_raw = request.POST.get('discount_price', '').strip() or None
        dial_size_raw = request.POST.get('dial_size_mm', '').strip() or None
        case_thickness_raw = request.POST.get('case_thickness_mm', '').strip() or None

        if not name:
            messages.error(request, 'Watch Name cannot be empty or contain only spaces.')
            return render(request, 'admin_panel/watch_form.html', context)
        if len(name) > 40:
            messages.error(request, 'Watch Name cannot exceed 40 characters.')
            return render(request, 'admin_panel/watch_form.html', context)
        if not model_number:
            messages.error(request, 'Model Number cannot be empty or contain only spaces.')
            return render(request, 'admin_panel/watch_form.html', context)
        if len(model_number) > 20:
            messages.error(request, 'Model Number cannot exceed 20 characters.')
            return render(request, 'admin_panel/watch_form.html', context)
        if not re.match(r'^CRN-[A-Z0-9]+(-[A-Z0-9]+)+$', model_number):
            messages.error(request, 'Model Reference Number must follow the pattern CRN-XXX-YYY (e.g. CRN-SKL-9800) with uppercase letters, numbers, and hyphens.')
            return render(request, 'admin_panel/watch_form.html', context)
        if Product.objects.filter(model_number__iexact=model_number).exclude(id=product.id).exists():
            messages.error(request, f'A watch with Model Reference Number "{model_number}" already exists. Model Reference Number must be unique.')
            return render(request, 'admin_panel/watch_form.html', context)
        if not description:
            messages.error(request, 'Description cannot be empty or contain only spaces.')
            return render(request, 'admin_panel/watch_form.html', context)
        movement = request.POST.get('movement', '').strip()
        case_material = request.POST.get('case_material', '').strip()
        if not movement:
            messages.error(request, 'Movement cannot be empty or contain only spaces.')
            return render(request, 'admin_panel/watch_form.html', context)
        if not case_material:
            messages.error(request, 'Case Material cannot be empty or contain only spaces.')
            return render(request, 'admin_panel/watch_form.html', context)

        # Validate Price: Minimum base retail price of ₹50,000 required
        price_dec = parse_decimal_safe(price_raw, max_digits=10, decimal_places=2, min_val=Decimal('50000.00'), max_val=Decimal('99999999.99'))
        if price_dec is None:
            messages.error(request, 'Base retail price must be at least ₹50,000.00 (up to ₹99,999,999.99).')
            return render(request, 'admin_panel/watch_form.html', context)

        # Validate Discount Price: Optional, but if provided must be strictly less than base retail price
        disc_dec = None
        if discount_price_raw:
            disc_dec = parse_decimal_safe(discount_price_raw, max_digits=10, decimal_places=2, min_val=Decimal('0.01'), max_val=Decimal('99999999.99'))
            if disc_dec is None:
                messages.error(request, 'Please enter a valid discount price between ₹0.01 and ₹99,999,999.99.')
                return render(request, 'admin_panel/watch_form.html', context)
            if disc_dec >= price_dec:
                messages.error(request, f'Discounted price must be less than the base retail price (₹{price_dec:,.2f}).')
                return render(request, 'admin_panel/watch_form.html', context)

        # Validate Dial Size
        dial_dec = None
        if dial_size_raw:
            dial_dec = parse_decimal_safe(dial_size_raw, max_digits=4, decimal_places=1, min_val=Decimal('0.1'), max_val=Decimal('999.9'))
            if dial_dec is None:
                messages.error(request, 'Dial diameter must be between 0.1 mm and 999.9 mm.')
                return render(request, 'admin_panel/watch_form.html', context)

        # Validate Case Thickness
        thick_dec = None
        if case_thickness_raw:
            thick_dec = parse_decimal_safe(case_thickness_raw, max_digits=4, decimal_places=1, min_val=Decimal('0.1'), max_val=Decimal('999.9'))
            if thick_dec is None:
                messages.error(request, 'Case thickness must be between 0.1 mm and 999.9 mm.')
                return render(request, 'admin_panel/watch_form.html', context)

        # If variants exist, stock is strictly the sum of all variants. Otherwise, user-specified or 0.
        if product.variants.exists():
            stock_val = sum(v.stock or 0 for v in product.variants.all())
        else:
            try:
                stock_val = int(stock_raw) if stock_raw else 0
                if stock_val < 0 or stock_val > 1000000:
                    messages.error(request, 'Stock quantity must be between 0 and 1,000,000.')
                    return render(request, 'admin_panel/watch_form.html', context)
            except (ValueError, TypeError):
                messages.error(request, 'Please enter a valid numeric stock quantity.')
                return render(request, 'admin_panel/watch_form.html', context)

        product.name = name
        product.model_number = model_number
        product.description = description
        product.tagline = tagline
        product.price = price_dec
        product.discount_price = disc_dec
        product.stock = stock_val
        product.dial_size_mm = dial_dec
        product.case_thickness_mm = thick_dec

        cat_id = request.POST.get('category_id')
        product.category_id = cat_id if cat_id else None

        col_id = request.POST.get('collection_id')
        product.collection_id = col_id if col_id else None

        product.is_available = 'is_available' in request.POST
        product.is_featured = 'is_featured' in request.POST

        uploaded_img = request.FILES.get('image')
        if uploaded_img:
            product.image = uploaded_img
            product.image_filename = uploaded_img.name[:20]
        else:
            img_fn = request.POST.get('image_filename')
            if img_fn:
                product.image_filename = img_fn.strip()[:20]

        product.movement = request.POST.get('movement', '').strip()
        product.strap_material = request.POST.get('strap_material', '').strip()
        product.water_resistance = request.POST.get('water_resistance', product.water_resistance).strip()
        product.glass_type = request.POST.get('glass_type', product.glass_type).strip()
        product.case_material = request.POST.get('case_material', '').strip()
        product.gender = request.POST.get('gender', product.gender)

        warranty_raw = request.POST.get('warranty_years')
        if warranty_raw:
            try:
                product.warranty_years = int(warranty_raw)
            except (ValueError, TypeError):
                pass
        product.power_reserve = request.POST.get('power_reserve', '').strip()

        product.save()
        if product.image:
            try:
                real_name = os.path.basename(product.image.name)
                if product.image_filename != real_name[:20]:
                    product.image_filename = real_name[:20]
                    product.save(update_fields=['image_filename'])
                static_img_dir = Path(settings.BASE_DIR) / 'static' / 'images'
                static_img_dir.mkdir(parents=True, exist_ok=True)
                if hasattr(product.image, 'path') and os.path.exists(product.image.path):
                    shutil.copy(product.image.path, static_img_dir / real_name)
            except Exception as e:
                import traceback
                traceback.print_exc()

        # Handle marketing & horological tags
        selected_tag_ids = request.POST.getlist('tag_ids')
        product.tags.set(selected_tag_ids)
        new_tag_names = request.POST.get('new_tag_name', '').strip()
        if new_tag_names:
            for tag_name in new_tag_names.split(','):
                tag_name = tag_name.strip()
                if tag_name:
                    tag, _ = Tag.objects.get_or_create(
                        name=tag_name,
                        defaults={'slug': slugify(tag_name) or 'tag'}
                    )
                    product.tags.add(tag)

        messages.success(request, f'Timepiece "{product.name}" updated successfully!')
        return redirect('admin_watches')
    context = {
        'page_title': f'Edit Timepiece: {product.name}',
        'active_tab': 'watches',
        'product': product,
        'categories': categories,
        'collections': collections,
        'all_tags': all_tags,
        'product_tag_ids': product_tag_ids,
        'is_edit': True,
    }
    return render(request, 'admin_panel/watch_form.html', context)


@staff_required
def admin_watch_toggle_block_view(request, watch_id):
    """Toggles watch block status (Available in store vs Blocked/Hidden)."""
    try:
        product = Product.objects.get(id=watch_id)
    except (Product.DoesNotExist, InvalidOperation):
        messages.error(request, f'Watch #{watch_id} could not be loaded or has been removed.')
        return redirect('admin_watches')
    if request.method == 'POST':
        product.is_available = not product.is_available
        product.save()
        if product.is_available:
            messages.success(request, f'Timepiece "{product.name}" has been unblocked and is active in the store.')
        else:
            messages.warning(request, f'Timepiece "{product.name}" has been blocked and hidden from client catalog.')
    return redirect('admin_watches')


@staff_required
def admin_watch_delete_view(request, watch_id):
    """Permanently deletes a timepiece and its associated variants and images."""
    try:
        product = Product.objects.get(id=watch_id)
    except (Product.DoesNotExist, InvalidOperation):
        messages.error(request, f'Watch #{watch_id} could not be loaded or has been removed.')
        return redirect('admin_watches')
    if request.method == 'POST':
        name = product.name
        product.delete()
        messages.success(request, f'Timepiece "{name}" has been permanently deleted.')
    return redirect('admin_watches')


@staff_required
def admin_watch_variants_view(request, watch_id):
    """Manages color, dial, and strap variants for a specific watch."""
    try:
        product = Product.objects.get(id=watch_id)
    except (Product.DoesNotExist, InvalidOperation):
        messages.error(request, f'Watch #{watch_id} could not be loaded or has been removed.')
        return redirect('admin_watches')

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        sku = request.POST.get('sku', '').strip().upper()
        dial_color = request.POST.get('dial_color', '').strip()
        strap_type = request.POST.get('strap_type', '').strip()
        additional_price_raw = request.POST.get('additional_price', '0').strip()
        stock_raw = request.POST.get('stock', '5').strip()
        is_available = 'is_available' in request.POST

        if not name:
            messages.error(request, 'Variant Name cannot be empty or contain only spaces.')
            return redirect('admin_watch_variants', watch_id=product.id)
        if len(name) > 50:
            messages.error(request, 'Variant Name cannot exceed 50 characters.')
            return redirect('admin_watch_variants', watch_id=product.id)
        if not sku:
            messages.error(request, 'Variant SKU cannot be empty or contain only spaces.')
            return redirect('admin_watch_variants', watch_id=product.id)
        if len(sku) > 20:
            messages.error(request, 'Variant SKU cannot exceed 20 characters.')
            return redirect('admin_watch_variants', watch_id=product.id)
        if not re.match(r'^CRN-[A-Z0-9]+(-[A-Z0-9]+)+$', sku):
            messages.error(request, 'Variant SKU must follow the pattern CRN-XXX-YYY (e.g. CRN-APX-SPORT) with uppercase letters, numbers, and hyphens.')
            return redirect('admin_watch_variants', watch_id=product.id)
        if not dial_color:
            messages.error(request, 'Dial Color cannot be empty or contain only spaces.')
            return redirect('admin_watch_variants', watch_id=product.id)
        if len(dial_color) > 30:
            messages.error(request, 'Dial Color cannot exceed 30 characters.')
            return redirect('admin_watch_variants', watch_id=product.id)
        if not strap_type:
            messages.error(request, 'Strap Material cannot be empty or contain only spaces.')
            return redirect('admin_watch_variants', watch_id=product.id)
        if len(strap_type) > 30:
            messages.error(request, 'Strap Material cannot exceed 30 characters.')
            return redirect('admin_watch_variants', watch_id=product.id)

        target_sku = sku
        if ProductVariant.objects.filter(sku__iexact=target_sku).exists():
            messages.error(request, f'A variant with SKU "{target_sku}" already exists. SKU must be unique.')
            return redirect('admin_watch_variants', watch_id=product.id)

        add_dec = parse_decimal_safe(additional_price_raw, max_digits=10, decimal_places=2, min_val=Decimal('0.00'), max_val=Decimal('99999999.99'), default=Decimal('0.00'))
        if add_dec is None:
            messages.error(request, 'Additional price must be between ₹0.00 and ₹99,999,999.99.')
            return redirect('admin_watch_variants', watch_id=product.id)

        try:
            stock_val = int(stock_raw) if stock_raw else 0
            if stock_val < 0 or stock_val > 1000000:
                messages.error(request, 'Stock quantity must be between 0 and 1,000,000.')
                return redirect('admin_watch_variants', watch_id=product.id)
        except (ValueError, TypeError):
            messages.error(request, 'Please enter a valid numeric stock quantity.')
            return redirect('admin_watch_variants', watch_id=product.id)

        uploaded_img = request.FILES.get('image')
        image_filename = request.POST.get('image_filename', '').strip()
        if uploaded_img:
            image_filename = uploaded_img.name

        ProductVariant.objects.create(
            product=product,
            name=name,
            sku=target_sku,
            dial_color=dial_color,
            strap_type=strap_type,
            additional_price=add_dec,
            stock=stock_val,
            is_available=is_available,
            image=uploaded_img if uploaded_img else None,
            image_filename=image_filename
        )
        messages.success(request, f'Variant "{name}" added to {product.name}!')
        return redirect('admin_watch_variants', watch_id=product.id)

    variants = product.variants.all().order_by('id')
    all_skus = list(ProductVariant.objects.exclude(sku='').values_list('sku', flat=True))
    context = {
        'page_title': f'Manage Variants: {product.name}',
        'active_tab': 'watches',
        'product': product,
        'variants': variants,
        'existing_skus_json': json.dumps([s.upper() for s in all_skus]),
    }
    return render(request, 'admin_panel/watch_variants.html', context)
@staff_required
def admin_variant_toggle_block_view(request, variant_id):
    """Toggles active/blocked availability status of a watch variant."""
    try:
        variant = ProductVariant.objects.get(id=variant_id)
    except (ProductVariant.DoesNotExist, InvalidOperation):
        messages.error(request, 'Variant could not be loaded.')
        return redirect('admin_watches')
    watch_id = variant.product_id
    if request.method == 'POST':
        variant.is_available = not variant.is_available
        variant.save()
        status_text = 'unblocked and active' if variant.is_available else 'blocked and hidden from clients'
        messages.success(request, f'Variant "{variant.name}" is now {status_text}.')
    return redirect('admin_watch_variants', watch_id=watch_id)


@staff_required
def admin_variant_edit_view(request, variant_id):
    """Updates specifications, SKU, pricing, and stock for a watch variant."""
    try:
        variant = ProductVariant.objects.get(id=variant_id)
    except (ProductVariant.DoesNotExist, InvalidOperation):
        messages.error(request, 'Variant could not be loaded.')
        return redirect('admin_watches')
    watch_id = variant.product_id

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        sku = request.POST.get('sku', '').strip().upper()
        dial_color = request.POST.get('dial_color', '').strip()
        strap_type = request.POST.get('strap_type', '').strip()
        additional_price_raw = request.POST.get('additional_price', '0').strip()
        stock_raw = request.POST.get('stock', '0').strip()
        is_available = 'is_available' in request.POST

        if not name:
            messages.error(request, 'Variant Name cannot be empty or contain only spaces.')
            return redirect('admin_watch_variants', watch_id=watch_id)
        if len(name) > 50:
            messages.error(request, 'Variant Name cannot exceed 50 characters.')
            return redirect('admin_watch_variants', watch_id=watch_id)
        if not sku:
            messages.error(request, 'Variant SKU cannot be empty or contain only spaces.')
            return redirect('admin_watch_variants', watch_id=watch_id)
        if len(sku) > 20:
            messages.error(request, 'Variant SKU cannot exceed 20 characters.')
            return redirect('admin_watch_variants', watch_id=watch_id)
        if not re.match(r'^CRN-[A-Z0-9]+(-[A-Z0-9]+)+$', sku):
            messages.error(request, 'Variant SKU must follow the pattern CRN-XXX-YYY (e.g. CRN-APX-SPORT) with uppercase letters, numbers, and hyphens.')
            return redirect('admin_watch_variants', watch_id=watch_id)
        if not dial_color:
            messages.error(request, 'Dial Color cannot be empty or contain only spaces.')
            return redirect('admin_watch_variants', watch_id=watch_id)
        if len(dial_color) > 30:
            messages.error(request, 'Dial Color cannot exceed 30 characters.')
            return redirect('admin_watch_variants', watch_id=watch_id)
        if not strap_type:
            messages.error(request, 'Strap Material cannot be empty or contain only spaces.')
            return redirect('admin_watch_variants', watch_id=watch_id)
        if len(strap_type) > 30:
            messages.error(request, 'Strap Material cannot exceed 30 characters.')
            return redirect('admin_watch_variants', watch_id=watch_id)

        # SKU uniqueness check excluding this variant
        if ProductVariant.objects.filter(sku__iexact=sku).exclude(id=variant.id).exists():
            messages.error(request, f'A variant with SKU "{sku}" already exists. SKU must be unique.')
            return redirect('admin_watch_variants', watch_id=watch_id)

        add_dec = parse_decimal_safe(additional_price_raw, max_digits=10, decimal_places=2, min_val=Decimal('0.00'), max_val=Decimal('99999999.99'), default=Decimal('0.00'))
        if add_dec is None:
            messages.error(request, 'Please enter a valid additional price between ₹0.00 and ₹99,999,999.99.')
            return redirect('admin_watch_variants', watch_id=watch_id)

        try:
            stock = int(stock_raw) if stock_raw else 0
            if stock < 0 or stock > 1000000:
                messages.error(request, 'Stock units must be between 0 and 1,000,000.')
                return redirect('admin_watch_variants', watch_id=watch_id)
        except (ValueError, TypeError):
            messages.error(request, 'Please enter a valid numeric stock quantity.')
            return redirect('admin_watch_variants', watch_id=watch_id)

        uploaded_img = request.FILES.get('image')
        image_filename = request.POST.get('image_filename', '').strip()
        if uploaded_img:
            variant.image = uploaded_img
            variant.image_filename = uploaded_img.name
        elif image_filename:
            variant.image_filename = image_filename

        variant.name = name
        variant.sku = sku
        variant.dial_color = dial_color
        variant.strap_type = strap_type
        variant.additional_price = add_dec
        variant.stock = stock
        variant.is_available = is_available
        variant.save()

        messages.success(request, f'Variant "{variant.name}" updated successfully.')

    return redirect('admin_watch_variants', watch_id=watch_id)


@staff_required
def admin_variant_delete_view(request, variant_id):
    """Removes a variant from a watch."""
    try:
        variant = ProductVariant.objects.get(id=variant_id)
    except (ProductVariant.DoesNotExist, InvalidOperation):
        messages.error(request, 'Variant could not be loaded.')
        return redirect('admin_watches')
    watch_id = variant.product_id
    if request.method == 'POST':
        variant_name = variant.name
        variant.delete()
        messages.success(request, f'Variant "{variant_name}" removed.')
    return redirect('admin_watch_variants', watch_id=watch_id)


# ─── 3. ORDERS MANAGEMENT ───────────────────────────────────────────────────
@staff_required
def admin_orders_view(request):
    """
    Lists customer orders with status filters, customer search, and financial summaries.
    """
    status_filter = request.GET.get('status', 'all')
    query = request.GET.get('q', '').strip()

    orders = Order.objects.select_related('customer').prefetch_related('items').order_by('-created_at')

    if status_filter and status_filter != 'all':
        orders = orders.filter(status=status_filter)

    if query:
        orders = orders.filter(
            Q(order_number__icontains=query) |
            Q(full_name__icontains=query) |
            Q(email__icontains=query) |
            Q(phone__icontains=query) |
            Q(city__icontains=query)
        )

    counts = {
        'all': Order.objects.count(),
        'pending': Order.objects.filter(status='pending').count(),
        'processing': Order.objects.filter(status='processing').count(),
        'shipped': Order.objects.filter(status='shipped').count(),
        'delivered': Order.objects.filter(status='delivered').count(),
        'cancelled': Order.objects.filter(status='cancelled').count(),
    }

    paginator = Paginator(orders, 15)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    context = {
        'page_title': 'Orders Dispatch & Fulfillment',
        'active_tab': 'orders',
        'orders': page_obj,
        'status_filter': status_filter,
        'counts': counts,
        'query': query,
    }
    return render(request, 'admin_panel/orders_list.html', context)


ORDER_STATUS_FLOW = {
    'pending': {
        'choices': [
            ('pending', 'Pending (Current State)'),
            ('processing', 'Processing (Advance to Fulfillment)'),
            ('cancelled', 'Cancelled (Cancel Commission)'),
        ],
        'allowed': ['processing', 'cancelled'],
        'is_terminal': False,
    },
    'processing': {
        'choices': [
            ('processing', 'Processing (Current State)'),
            ('shipped', 'Shipped (Dispatch via Insured Courier)'),
            ('cancelled', 'Cancelled (Cancel Commission)'),
        ],
        'allowed': ['shipped', 'cancelled'],
        'is_terminal': False,
    },
    'shipped': {
        'choices': [
            ('shipped', 'Shipped (Current State)'),
            ('delivered', 'Delivered (Client Handover Complete)'),
            ('cancelled', 'Cancelled (Return / Cancel)'),
        ],
        'allowed': ['delivered', 'cancelled'],
        'is_terminal': False,
    },
    'delivered': {
        'choices': [
            ('delivered', 'Delivered (Order Fulfilled & Completed)'),
        ],
        'allowed': [],
        'is_terminal': True,
    },
    'cancelled': {
        'choices': [
            ('cancelled', 'Cancelled (Order Terminated)'),
        ],
        'allowed': [],
        'is_terminal': True,
    },
}


@staff_required
def admin_order_detail_view(request, order_id):
    """
    Complete Order Inspection Dossier.
    Displays customer contact, destination, line items with variant details, and timeline history.
    Enforces sequential lifecycle options (Pending -> Processing -> Shipped -> Delivered).
    """
    order = get_object_or_404(
        Order.objects.select_related('customer').prefetch_related('items', 'tracking_history'),
        id=order_id
    )

    flow = ORDER_STATUS_FLOW.get(order.status, {
        'choices': [(order.status, order.get_status_display())],
        'allowed': [],
        'is_terminal': order.status in ['delivered', 'cancelled'],
    })

    context = {
        'page_title': f'Order Dossier: {order.order_number}',
        'active_tab': 'orders',
        'order': order,
        'items': order.items.all(),
        'tracking_history': order.tracking_history.order_by('-timestamp'),
        'status_choices': flow['choices'],
        'is_terminal_status': flow['is_terminal'],
        'current_status': order.status,
    }
    return render(request, 'admin_panel/order_detail.html', context)


@staff_required
def admin_order_update_status_view(request, order_id):
    """
    Updates order status, payment clearance, and logs tracking milestones.
    Enforces strict status progression (Pending -> Processing -> Shipped -> Delivered)
    and mandates proper milestone entry before updating status.
    """
    order = get_object_or_404(Order, id=order_id)

    if request.method == 'POST':
        new_status = request.POST.get('status', '').strip().lower()
        is_paid = 'is_paid' in request.POST
        milestone_title = request.POST.get('milestone_title', '').strip()
        milestone_loc = request.POST.get('milestone_location', '').strip()
        milestone_desc = request.POST.get('milestone_desc', '').strip()

        old_status = order.status
        status_changed = (new_status != '' and new_status != old_status)

        # 1. If status is being changed, verify order is not already concluded
        if status_changed and old_status in ['delivered', 'cancelled']:
            messages.error(
                request,
                f'Order #{order.order_number} is already {old_status.title()} and its status cannot be changed.'
            )
            return redirect('admin_order_detail', order_id=order.id)

        # 2. If status is being changed, enforce strict sequential order:
        # Pending -> Processing -> Shipped -> Delivered
        if status_changed:
            allowed = ORDER_STATUS_FLOW.get(old_status, {}).get('allowed', [])
            if new_status not in allowed:
                flow_guide = "Pending → Processing → Shipped → Delivered"
                messages.error(
                    request,
                    f'Invalid status change from "{old_status.title()}" to "{new_status.title()}". '
                    f'Order status must strictly follow the workflow: {flow_guide}.'
                )
                return redirect('admin_order_detail', order_id=order.id)

            # 3. Mandatory milestone fields when status is updated
            if not milestone_title or len(milestone_title) < 3:
                messages.error(
                    request,
                    'Milestone Title is required when updating status (minimum 3 characters, e.g. "Dispatched via Express Courier").'
                )
                return redirect('admin_order_detail', order_id=order.id)
            if len(milestone_title) > 60:
                messages.error(request, 'Milestone Title cannot exceed 60 characters.')
                return redirect('admin_order_detail', order_id=order.id)

            if not milestone_loc or len(milestone_loc) < 3:
                messages.error(
                    request,
                    'Operating Facility / Location is required when updating status (minimum 3 characters, e.g. "Chronova Hub, Mumbai Airport").'
                )
                return redirect('admin_order_detail', order_id=order.id)
            if len(milestone_loc) > 60:
                messages.error(request, 'Operating Facility / Location cannot exceed 60 characters.')
                return redirect('admin_order_detail', order_id=order.id)

            if not milestone_desc or len(milestone_desc) < 5:
                messages.error(
                    request,
                    'Status Details / Tracking AWB is required when updating status (minimum 5 characters, e.g. "Airway bill BD-982194 assigned. Estimated delivery in 48 hours.").'
                )
                return redirect('admin_order_detail', order_id=order.id)
            if len(milestone_desc) > 500:
                messages.error(request, 'Status Details cannot exceed 500 characters.')
                return redirect('admin_order_detail', order_id=order.id)

            # Validations passed: update order status, payment status, and create milestone
            order.status = new_status
            order.is_paid = is_paid
            order.save()

            OrderStatusHistory.objects.create(
                order=order,
                status=order.status,
                title=milestone_title,
                location=milestone_loc,
                description=milestone_desc
            )

            messages.success(
                request,
                f'Order #{order.order_number} status updated to "{order.get_status_display()}" and milestone logged successfully.'
            )
            return redirect('admin_order_detail', order_id=order.id)

        # 4. Status was NOT changed:
        has_any_milestone = bool(milestone_title or milestone_loc or milestone_desc)
        if has_any_milestone:
            if not milestone_title or len(milestone_title) < 3:
                messages.error(request, 'Milestone Title must have at least 3 characters.')
                return redirect('admin_order_detail', order_id=order.id)
            if not milestone_loc or len(milestone_loc) < 3:
                messages.error(request, 'Operating Facility / Location must have at least 3 characters.')
                return redirect('admin_order_detail', order_id=order.id)
            if not milestone_desc or len(milestone_desc) < 5:
                messages.error(request, 'Status Details / Tracking AWB must have at least 5 characters.')
                return redirect('admin_order_detail', order_id=order.id)

            OrderStatusHistory.objects.create(
                order=order,
                status=order.status,
                title=milestone_title,
                location=milestone_loc,
                description=milestone_desc
            )
            messages.success(request, f'New milestone "{milestone_title}" logged for order #{order.order_number}.')

        if order.is_paid != is_paid:
            order.is_paid = is_paid
            order.save()
            status_text = "Payment Verified & Settled" if is_paid else "Payment Marked as Pending"
            messages.success(request, f'Order #{order.order_number}: {status_text}.')
        elif not has_any_milestone:
            messages.info(request, f'No changes were submitted for order #{order.order_number}.')

        return redirect('admin_order_detail', order_id=order.id)

    return redirect('admin_order_detail', order_id=order.id)


# ─── 4. USERS & PATRONS MANAGEMENT ───────────────────────────────────────────
@staff_required
def admin_users_view(request):
    """
    Customer & Staff Directory.
    Shows user profile, contact info, total orders placed, and lifetime expenditure.
    """
    role_filter = request.GET.get('role', 'all')
    query = request.GET.get('q', '').strip()

    users = User.objects.select_related('profile').annotate(
        orders_count=Count('orders'),
        total_spent=Sum('orders__total_amount')
    ).order_by('-date_joined')

    if role_filter == 'staff':
        users = users.filter(Q(is_staff=True) | Q(is_superuser=True))
    elif role_filter == 'customers':
        users = users.filter(is_staff=False, is_superuser=False)
    elif role_filter == 'inactive':
        users = users.filter(is_active=False)

    if query:
        users = users.filter(
            Q(username__icontains=query) |
            Q(first_name__icontains=query) |
            Q(last_name__icontains=query) |
            Q(email__icontains=query)
        )

    paginator = Paginator(users, 20)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    context = {
        'page_title': 'Users & Patrons Directory',
        'active_tab': 'users',
        'users': page_obj,
        'role_filter': role_filter,
        'query': query,
    }
    return render(request, 'admin_panel/users_list.html', context)


@staff_required
def admin_user_toggle_status_view(request, user_id):
    """Toggles account active state (suspension) or staff privileges."""
    target_user = get_object_or_404(User, id=user_id)
    action = request.POST.get('action')

    if target_user == request.user:
        messages.error(request, 'You cannot modify your own administrator account status.')
        return redirect('admin_users')

    if action == 'toggle_active':
        target_user.is_active = not target_user.is_active
        target_user.save()
        status_word = "Activated" if target_user.is_active else "Suspended"
        messages.success(request, f'User {target_user.username} has been {status_word}.')
    elif action == 'toggle_staff':
        target_user.is_staff = not target_user.is_staff
        target_user.save()
        staff_word = "granted Staff privileges" if target_user.is_staff else "revoked from Staff"
        messages.success(request, f'User {target_user.username} was {staff_word}.')

    return redirect('admin_users')


@staff_required
def admin_user_delete_view(request, user_id):
    """Permanently deletes a user account."""
    target_user = get_object_or_404(User, id=user_id)
    if request.method == 'POST':
        if target_user == request.user:
            messages.error(request, 'You cannot delete your own administrator account.')
            return redirect('admin_users')
        username = target_user.username
        target_user.delete()
        messages.success(request, f'User account "{username}" has been permanently deleted.')
    return redirect('admin_users')


# ─── 5. REVIEWS MANAGEMENT ───────────────────────────────────────────────────
@staff_required
def admin_reviews_view(request):
    """Lists patron reviews for moderation, approval, or deletion."""
    filter_val = request.GET.get('filter', 'all')
    reviews = Review.objects.select_related('product', 'customer').order_by('-created_at')

    if filter_val == 'pending':
        reviews = reviews.filter(is_approved=False)
    elif filter_val == 'approved':
        reviews = reviews.filter(is_approved=True)

    paginator = Paginator(reviews, 15)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    context = {
        'page_title': 'Patron Reviews Moderation',
        'active_tab': 'reviews',
        'reviews': page_obj,
        'filter_val': filter_val,
        'pending_count': Review.objects.filter(is_approved=False).count(),
    }
    return render(request, 'admin_panel/reviews_list.html', context)


@staff_required
def admin_review_toggle_approval_view(request, review_id):
    """Toggles approval status of a review."""
    review = get_object_or_404(Review, id=review_id)
    if request.method == 'POST':
        review.is_approved = not review.is_approved
        review.save()
        status_msg = "approved and published" if review.is_approved else "unapproved / hidden"
        messages.success(request, f'Review by {review.customer.username} {status_msg}.')
    return redirect('admin_reviews')


@staff_required
def admin_review_delete_view(request, review_id):
    """Permanently deletes an inappropriate or spam review."""
    review = get_object_or_404(Review, id=review_id)
    if request.method == 'POST':
        review.delete()
        messages.success(request, 'Review permanently deleted.')
    return redirect('admin_reviews')


# ─── 6. CATEGORIES & COLLECTIONS MANAGEMENT ─────────────────────────────────
@staff_required
def admin_categories_view(request):
    """
    Manages horology categories and designer collections.
    Supports adding new categories and collections.
    """
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_category':
            name = request.POST.get('name', '').strip()
            description = request.POST.get('description', '').strip()
            display_order = request.POST.get('display_order', 0)
            is_active = 'is_active' in request.POST

            if not name:
                messages.error(request, 'Category Name cannot be empty or contain only spaces.')
                return redirect('admin_categories')
            if not description:
                messages.error(request, 'Category Description cannot be empty or contain only spaces.')
                return redirect('admin_categories')

            base_slug = slugify(name)
            slug = base_slug
            counter = 1
            while Category.objects.filter(slug=slug).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1

            Category.objects.create(
                name=name,
                slug=slug,
                description=description,
                display_order=display_order or 0,
                is_active=is_active
            )
            messages.success(request, f'Category "{name}" created successfully!')
            return redirect('admin_categories')

        elif action == 'add_collection':
            name = request.POST.get('name', '').strip()
            description = request.POST.get('description', '').strip()
            is_active = 'is_active' in request.POST

            if not name:
                messages.error(request, 'Collection Name cannot be empty or contain only spaces.')
                return redirect('admin_categories')
            if not description:
                messages.error(request, 'Collection Description cannot be empty or contain only spaces.')
                return redirect('admin_categories')

            base_slug = slugify(name)
            slug = base_slug
            counter = 1
            while Collection.objects.filter(slug=slug).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1

            Collection.objects.create(
                name=name,
                slug=slug,
                description=description,
                is_active=is_active
            )
            messages.success(request, f'Collection "{name}" created successfully!')
            return redirect('admin_categories')

    categories = Category.objects.annotate(products_count=Count('products')).order_by('display_order', 'name')
    collections = Collection.objects.annotate(products_count=Count('products')).order_by('name')

    context = {
        'page_title': 'Categories & Collections',
        'active_tab': 'categories',
        'categories': categories,
        'collections': collections,
    }
    return render(request, 'admin_panel/categories_list.html', context)


@staff_required
def admin_category_toggle_block_view(request, category_id):
    """
    Toggles category block status.
    If unblocking: restores category immediately.
    If blocking and category has assigned watches: redirects to review page to reassign or block watches.
    If blocking and has 0 watches: blocks immediately.
    """
    category = get_object_or_404(Category, id=category_id)
    if request.method == 'POST':
        if not category.is_active:
            category.is_active = True
            category.save()
            messages.success(request, f'Category "{category.name}" has been unblocked and restored to store.')
            return redirect('admin_categories')
        else:
            watches_count = category.products.count()
            if watches_count > 0:
                return redirect('admin_category_block_review', category_id=category.id)
            else:
                category.is_active = False
                category.save()
                messages.warning(request, f'Category "{category.name}" has been blocked.')
                return redirect('admin_categories')
    return redirect('admin_categories')


@staff_required
def admin_category_block_review_view(request, category_id):
    """
    Review page shown before blocking a category with assigned watches.
    Allows reassigning watches to another active category or blocking them.
    """
    category = get_object_or_404(Category, id=category_id)
    other_categories = Category.objects.filter(is_active=True).exclude(id=category.id)
    watches = category.products.all().order_by('name')

    if request.method == 'POST':
        block_action = request.POST.get('block_action', 'block_watches')
        reassign_cat_id = request.POST.get('reassign_category_id')

        reassigned_count = 0
        blocked_count = 0

        if block_action == 'reassign' and reassign_cat_id:
            target_cat = Category.objects.filter(id=reassign_cat_id).first()
            if target_cat:
                reassigned_count = watches.update(category=target_cat)
        elif block_action == 'block_watches':
            blocked_count = watches.update(is_available=False)
        elif block_action == 'reassign_and_block' and reassign_cat_id:
            target_cat = Category.objects.filter(id=reassign_cat_id).first()
            if target_cat:
                reassigned_count = watches.update(category=target_cat, is_available=False)
        else:
            watches.update(category=None)

        category.is_active = False
        category.save()

        summary_parts = []
        if reassigned_count:
            summary_parts.append(f"{reassigned_count} watch(es) reassigned")
        if blocked_count:
            summary_parts.append(f"{blocked_count} watch(es) blocked")

        detail = f" ({', '.join(summary_parts)})" if summary_parts else ""
        messages.warning(request, f'Category "{category.name}" has been blocked{detail}.')
        return redirect('admin_categories')

    context = {
        'page_title': f'Block Category: {category.name}',
        'active_tab': 'categories',
        'category': category,
        'other_categories': other_categories,
        'watches': watches,
    }
    return render(request, 'admin_panel/category_block_review.html', context)


@staff_required
def admin_collection_toggle_block_view(request, collection_id):
    """
    Toggles collection block status.
    If unblocking: restores collection immediately.
    If blocking and has assigned watches: redirects to review page to reassign or block watches.
    If blocking and has 0 watches: blocks immediately.
    """
    collection = get_object_or_404(Collection, id=collection_id)
    if request.method == 'POST':
        if not collection.is_active:
            collection.is_active = True
            collection.save()
            messages.success(request, f'Collection "{collection.name}" has been unblocked and restored.')
            return redirect('admin_categories')
        else:
            watches_count = collection.products.count()
            if watches_count > 0:
                return redirect('admin_collection_block_review', collection_id=collection.id)
            else:
                collection.is_active = False
                collection.save()
                messages.warning(request, f'Collection "{collection.name}" has been blocked.')
                return redirect('admin_categories')
    return redirect('admin_categories')


@staff_required
def admin_collection_block_review_view(request, collection_id):
    """
    Review page shown before blocking a collection with assigned watches.
    """
    collection = get_object_or_404(Collection, id=collection_id)
    other_collections = Collection.objects.filter(is_active=True).exclude(id=collection.id)
    watches = collection.products.all().order_by('name')

    if request.method == 'POST':
        block_action = request.POST.get('block_action', 'block_watches')
        reassign_col_id = request.POST.get('reassign_collection_id')

        reassigned_count = 0
        blocked_count = 0

        if block_action == 'reassign' and reassign_col_id:
            target_col = Collection.objects.filter(id=reassign_col_id).first()
            if target_col:
                reassigned_count = watches.update(collection=target_col)
        elif block_action == 'block_watches':
            blocked_count = watches.update(is_available=False)
        else:
            watches.update(collection=None)

        collection.is_active = False
        collection.save()

        summary_parts = []
        if reassigned_count:
            summary_parts.append(f"{reassigned_count} watch(es) reassigned")
        if blocked_count:
            summary_parts.append(f"{blocked_count} watch(es) blocked")

        detail = f" ({', '.join(summary_parts)})" if summary_parts else ""
        messages.warning(request, f'Collection "{collection.name}" has been blocked{detail}.')
        return redirect('admin_categories')

    context = {
        'page_title': f'Block Collection: {collection.name}',
        'active_tab': 'categories',
        'collection': collection,
        'other_collections': other_collections,
        'watches': watches,
    }
    return render(request, 'admin_panel/collection_block_review.html', context)


@staff_required
def admin_category_delete_view(request, category_id):
    """Permanently deletes a watch category. Unlinks any assigned watches."""
    category = get_object_or_404(Category, id=category_id)
    if request.method == 'POST':
        name = category.name
        category.delete()
        messages.success(request, f'Category "{name}" has been permanently deleted.')
    return redirect('admin_categories')


@staff_required
def admin_collection_delete_view(request, collection_id):
    """Permanently deletes a designer collection. Unlinks any assigned watches."""
    collection = get_object_or_404(Collection, id=collection_id)
    if request.method == 'POST':
        name = collection.name
        collection.delete()
        messages.success(request, f'Collection "{name}" has been permanently deleted.')
    return redirect('admin_categories')


# ==============================================================================
# 8. COUPONS & OFFERS MANAGEMENT
# ==============================================================================
@staff_required
def admin_offers_view(request):
    """
    List all discount coupons / offer codes.
    Allows managing existing coupons and displays metrics.
    """
    offers = Offer.objects.all().order_by('-created_at')
    total_offers = offers.count()
    active_offers = offers.filter(active=True).count()
    avg_discount = offers.aggregate(Avg('discount_percentage'))['discount_percentage__avg'] or 0

    context = {
        'page_title': 'Coupons & Offer Codes',
        'active_tab': 'offers',
        'offers': offers,
        'total_offers': total_offers,
        'active_offers': active_offers,
        'avg_discount': round(avg_discount, 1),
    }
    return render(request, 'admin_panel/offers_list.html', context)


@staff_required
def admin_offer_add_view(request):
    """Creates a new coupon offer code."""
    if request.method == 'POST':
        code = request.POST.get('code', '').strip().upper()
        title = request.POST.get('title', '').strip()
        description = request.POST.get('description', '').strip()
        discount_percentage = request.POST.get('discount_percentage', '').strip()
        active = request.POST.get('active') == 'on'

        if not code:
            messages.error(request, 'Offer code is required.')
            return redirect('admin_offers')

        if Offer.objects.filter(code__iexact=code).exists():
            messages.error(request, f'Offer code "{code}" already exists. Please choose a unique code.')
            return redirect('admin_offers')

        try:
            discount_pct = int(round(float(discount_percentage)))
            if discount_pct < 1 or discount_pct > 90:
                messages.error(request, 'Discount percentage must be between 1% and 90%.')
                return redirect('admin_offers')
        except (ValueError, TypeError):
            messages.error(request, 'Please enter a valid number for discount percentage.')
            return redirect('admin_offers')

        if not title:
            title = f"{code} - {discount_pct}% Off Promotion"

        Offer.objects.create(
            code=code,
            title=title[:50],
            description=description,
            discount_percentage=discount_pct,
            active=active
        )
        messages.success(request, f'Offer code "{code}" ({discount_pct}% OFF) has been created successfully!')
        return redirect('admin_offers')

    return redirect('admin_offers')


@staff_required
def admin_offer_toggle_view(request, offer_id):
    """Toggles active/inactive status of an offer coupon."""
    offer = get_object_or_404(Offer, id=offer_id)
    if request.method == 'POST':
        offer.active = not offer.active
        offer.save()
        status_label = "activated" if offer.active else "deactivated"
        messages.success(request, f'Offer code "{offer.code}" has been {status_label}.')
    return redirect('admin_offers')


@staff_required
def admin_offer_delete_view(request, offer_id):
    """Deletes an offer code."""
    offer = get_object_or_404(Offer, id=offer_id)
    if request.method == 'POST':
        code = offer.code
        offer.delete()
        messages.success(request, f'Offer code "{code}" has been deleted.')
    return redirect('admin_offers')
