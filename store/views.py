from decimal import Decimal
import json
import re
import uuid
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django.db import transaction
from django.db.models import Q, Avg
from django.contrib import messages
from .models import (
    Category, Collection, Tag, Product, ProductVariant,
    Cart, CartItem, WishlistItem, Order, OrderItem, OrderStatusHistory,
    Review, Offer
)
from accounts.models import UserProfile, Address, SavedPaymentMethod

# Backward-compat alias
Watch = Product


def home_view(request):
    """
    Main Chronova Luxury Landing Page.
    Publicly browsable by everyone. Protected actions trigger sign-in modal.
    """
    categories = Category.objects.filter(is_active=True)
    collections = Collection.objects.filter(is_active=True)
    selected_category = request.GET.get('category', 'all')
    selected_collection = request.GET.get('collection', 'all')
    search_query = request.GET.get('search', '').strip()
    sort_by = request.GET.get('sort', 'featured')

    products = Product.objects.filter(is_available=True).filter(
        Q(category__isnull=True) | Q(category__is_active=True)
    ).filter(
        Q(collection__isnull=True) | Q(collection__is_active=True)
    ).select_related('category', 'collection').prefetch_related('tags')

    # Filter by category (by slug or name)
    if selected_category and selected_category != 'all':
        products = products.filter(
            Q(category__slug__iexact=selected_category) | Q(category__name__iexact=selected_category)
        )

    # Filter by collection (by slug or id)
    if selected_collection and selected_collection != 'all':
        if selected_collection.isdigit():
            products = products.filter(collection__id=int(selected_collection))
        else:
            products = products.filter(collection__slug=selected_collection)

    # Search (searches name, description, collection name, category name, movement, model number)
    if search_query:
        products = products.filter(
            Q(name__icontains=search_query) |
            Q(collection__name__icontains=search_query) |
            Q(collection__description__icontains=search_query) |
            Q(category__name__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(tagline__icontains=search_query) |
            Q(model_number__icontains=search_query) |
            Q(movement__icontains=search_query) |
            Q(case_material__icontains=search_query) |
            Q(strap_material__icontains=search_query) |
            Q(tags__name__icontains=search_query)
        ).distinct()

    # Sorting
    if sort_by == 'price_asc':
        products = products.order_by('price')
    elif sort_by == 'price_desc':
        products = products.order_by('-price')
    elif sort_by == 'name':
        products = products.order_by('name')
    else:
        products = products.order_by('-is_featured', '-created_at')

    # Cart & Wishlist counters for logged-in user
    cart_count = 0
    wishlist_ids = []
    if request.user.is_authenticated:
        cart_count = sum(
            item.quantity for item in CartItem.objects.filter(cart__user=request.user)
        )
        wishlist_ids = list(
            WishlistItem.objects.filter(user=request.user).values_list('product_id', flat=True)
        )



    active_collection = None
    if selected_collection and selected_collection != 'all':
        if selected_collection.isdigit():
            active_collection = collections.filter(id=int(selected_collection)).first()
        else:
            active_collection = collections.filter(slug=selected_collection).first()

    context = {
        'watches': products,
        'products': products,
        'categories': categories,
        'collections': collections,
        'selected_category': selected_category,
        'selected_collection': selected_collection,
        'active_collection': active_collection,
        'search_query': search_query,
        'sort_by': sort_by,
        'cart_count': cart_count,
        'wishlist_count': len(wishlist_ids),
        'wishlist_ids': wishlist_ids,
        'total_count': products.count(),
    }
    return render(request, 'index.html', context)


def api_add_to_cart(request, watch_id):
    """
    Adds a specific watch (and selected variant) to user's cart.
    Creates distinct line items for distinct variants of the same watch.
    """
    if not request.user.is_authenticated:
        return JsonResponse({
            'success': False,
            'login_required': True,
            'message': 'Please log in or create an account to add this watch to your cart.'
        }, status=401)

    product = get_object_or_404(Product, id=watch_id)
    cart, _ = Cart.objects.get_or_create(user=request.user)

    # Safely extract variant_id without triggering RawPostDataException.
    # Accessing request.POST (for form-encoded) and then request.body is not allowed
    # by Django (body stream already consumed). Detect content-type first.
    variant_id = None
    raw_qty = None
    content_type = request.content_type or ''
    if 'application/json' in content_type:
        try:
            body = json.loads(request.body)
            variant_id = body.get('variant_id')
            raw_qty = body.get('quantity')
        except Exception:
            pass
    else:
        variant_id = request.POST.get('variant_id') or request.GET.get('variant_id')
        raw_qty = request.POST.get('quantity')

    variant = None
    if variant_id:
        try:
            variant = ProductVariant.objects.get(id=int(variant_id), product=product)
        except (ProductVariant.DoesNotExist, ValueError):
            variant = None
    elif product.variants.filter(is_available=True).exists():
        variant = product.variants.filter(is_available=True).first()

    qty = 1
    if raw_qty:
        try:
            qty = max(1, int(raw_qty))
        except (ValueError, TypeError):
            qty = 1

    # Stock availability and 5-watch maximum purchase limit verification
    MAX_PURCHASE_LIMIT = 5
    max_stock = variant.stock if variant else (product.stock or 0)
    if variant and not variant.is_available:
        max_stock = 0
    elif not product.is_available:
        max_stock = 0

    item_name = f"{product.name} ({variant.name})" if variant else product.name

    if max_stock <= 0:
        return JsonResponse({
            'success': False,
            'out_of_stock': True,
            'available_stock': 0,
            'message': f'"{item_name}" is currently out of stock.'
        }, status=400)

    # Maximum allowed for this item is capped at min(5, available_stock)
    item_limit = min(MAX_PURCHASE_LIMIT, max_stock)

    existing_item = CartItem.objects.filter(cart=cart, product=product, variant=variant).first()
    existing_qty = existing_item.quantity if existing_item else 0
    target_qty = existing_qty + qty

    # Check line item limit (max 5 watches per timepiece if stock is available)
    if target_qty > item_limit:
        remaining = max(0, item_limit - existing_qty)
        if remaining <= 0:
            if max_stock < MAX_PURCHASE_LIMIT:
                warning_msg = f'Cannot add more units. Only {max_stock} unit(s) available in stock.'
            else:
                warning_msg = f'Maximum limit reached. You can add and purchase a maximum of {MAX_PURCHASE_LIMIT} units of this timepiece.'
        else:
            if max_stock < MAX_PURCHASE_LIMIT:
                warning_msg = f'Only {max_stock} unit(s) available in stock. You already have {existing_qty} in your cart and can only add {remaining} more.'
            else:
                warning_msg = f'Maximum purchase limit is {MAX_PURCHASE_LIMIT} watches. You already have {existing_qty} in your cart and can only add {remaining} more.'
        return JsonResponse({
            'success': False,
            'exceeds_stock': True,
            'available_stock': item_limit,
            'cart_quantity': existing_qty,
            'message': warning_msg
        }, status=400)

    # Check total cart limit (maximum 5 watches total in cart and purchase)
    current_cart_total = sum(i.quantity for i in CartItem.objects.filter(cart=cart))
    new_cart_total = current_cart_total - existing_qty + target_qty
    if new_cart_total > MAX_PURCHASE_LIMIT:
        remaining_total = max(0, MAX_PURCHASE_LIMIT - current_cart_total)
        if remaining_total <= 0:
            msg = f'Maximum cart limit reached. You can add and purchase a maximum of {MAX_PURCHASE_LIMIT} watches in total.'
        else:
            msg = f'A maximum of {MAX_PURCHASE_LIMIT} watches in total can be added and purchased. You already have {current_cart_total} watch(es) in your cart and can only add {remaining_total} more.'
        return JsonResponse({
            'success': False,
            'exceeds_limit': True,
            'available_stock': item_limit,
            'message': msg
        }, status=400)

    if existing_item:
        existing_item.quantity = target_qty
        existing_item.save()
        cart_item = existing_item
    else:
        cart_item = CartItem.objects.create(
            cart=cart, product=product, variant=variant,
            quantity=qty
        )

    total_count = sum(item.quantity for item in CartItem.objects.filter(cart__user=request.user))
    cart_total = sum(item.subtotal for item in CartItem.objects.filter(cart__user=request.user))

    variant_label = f" ({variant.name})" if variant else ""
    return JsonResponse({
        'success': True,
        'cart_item_id': cart_item.id,
        'quantity': cart_item.quantity,
        'item_subtotal': float(cart_item.subtotal),
        'cart_count': total_count,
        'cart_total': float(cart_total),
        'variant_id': variant.id if variant else None,
        'variant_name': variant.name if variant else '',
        'message': f'"{product.name}"{variant_label} added to your cart.'
    })


def api_update_cart(request):
    """
    Updates line item quantity in the cart.
    Supports actions: 'increase', 'decrease', 'set', 'remove'.
    """
    if not request.user.is_authenticated:
        return JsonResponse({'success': False, 'login_required': True}, status=401)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'POST method required.'}, status=405)

    content_type = request.content_type or ''
    if 'application/json' in content_type:
        try:
            data = json.loads(request.body)
        except Exception:
            data = {}
    else:
        data = request.POST

    item_id = data.get('item_id')
    watch_id = data.get('watch_id')
    variant_id = data.get('variant_id')
    action = data.get('action', 'set')

    cart, _ = Cart.objects.get_or_create(user=request.user)

    cart_item = None
    if item_id:
        cart_item = CartItem.objects.filter(cart=cart, id=item_id).first()
    elif watch_id:
        q = CartItem.objects.filter(cart=cart, product_id=watch_id)
        if variant_id:
            q = q.filter(variant_id=variant_id)
        else:
            q = q.filter(variant__isnull=True)
        cart_item = q.first()

    if not cart_item and action in ['increase', 'set']:
        if watch_id:
            product = get_object_or_404(Product, id=watch_id)
            variant = None
            if variant_id:
                variant = ProductVariant.objects.filter(id=variant_id, product=product).first()
            qty = 1 if action == 'increase' else int(data.get('quantity', 1))
            cart_item = CartItem.objects.create(cart=cart, product=product, variant=variant, quantity=qty)
        else:
            return JsonResponse({'success': False, 'message': 'Cart item not found.'}, status=404)
    elif not cart_item:
        return JsonResponse({'success': False, 'message': 'Cart item not found.'}, status=404)
    else:
        # Determine maximum available stock and 5-watch purchase limit
        max_stock = cart_item.variant.stock if cart_item.variant else (cart_item.product.stock or 0)
        if cart_item.variant and not cart_item.variant.is_available:
            max_stock = 0
        elif not cart_item.product.is_available:
            max_stock = 0

        MAX_PURCHASE_LIMIT = 5
        item_limit = min(MAX_PURCHASE_LIMIT, max_stock)
        current_cart_total = sum(i.quantity for i in CartItem.objects.filter(cart=cart))

        if action == 'increase':
            if cart_item.quantity + 1 > item_limit:
                if max_stock < MAX_PURCHASE_LIMIT:
                    msg = f'Cannot increase quantity. Only {max_stock} unit(s) available in stock.'
                else:
                    msg = f'Maximum limit reached. A maximum of {MAX_PURCHASE_LIMIT} units of this timepiece can be purchased.'
                return JsonResponse({
                    'success': False,
                    'exceeds_stock': True,
                    'available_stock': item_limit,
                    'message': msg
                }, status=400)

            if current_cart_total + 1 > MAX_PURCHASE_LIMIT:
                return JsonResponse({
                    'success': False,
                    'exceeds_limit': True,
                    'message': f'Maximum order limit reached. A maximum of {MAX_PURCHASE_LIMIT} watches in total can be added and purchased.'
                }, status=400)

            cart_item.quantity += 1
            cart_item.save()
        elif action == 'decrease':
            if cart_item.quantity > 1:
                cart_item.quantity -= 1
                cart_item.save()
            else:
                cart_item.delete()
                cart_item = None
        elif action == 'set':
            new_qty = int(data.get('quantity', 1))
            if new_qty > item_limit:
                if max_stock < MAX_PURCHASE_LIMIT:
                    msg = f'Cannot set quantity to {new_qty}. Only {max_stock} unit(s) available in stock.'
                else:
                    msg = f'Cannot set quantity to {new_qty}. A maximum of {MAX_PURCHASE_LIMIT} units of this timepiece can be purchased.'
                return JsonResponse({
                    'success': False,
                    'exceeds_stock': True,
                    'available_stock': item_limit,
                    'message': msg
                }, status=400)

            projected_total = current_cart_total - cart_item.quantity + new_qty
            if projected_total > MAX_PURCHASE_LIMIT:
                return JsonResponse({
                    'success': False,
                    'exceeds_limit': True,
                    'message': f'Cannot set quantity to {new_qty}. A maximum of {MAX_PURCHASE_LIMIT} watches in total can be purchased.'
                }, status=400)

            if new_qty > 0:
                cart_item.quantity = new_qty
                cart_item.save()
            else:
                cart_item.delete()
                cart_item = None
        elif action == 'remove':
            cart_item.delete()
            cart_item = None

    all_items = CartItem.objects.filter(cart=cart)
    total_count = sum(item.quantity for item in all_items)
    total_amount = sum(item.subtotal for item in all_items)

    return JsonResponse({
        'success': True,
        'item_id': cart_item.id if cart_item else item_id,
        'quantity': cart_item.quantity if cart_item else 0,
        'item_subtotal': float(cart_item.subtotal) if cart_item else 0.0,
        'cart_count': total_count,
        'total_amount': float(total_amount),
        'is_empty': len(all_items) == 0,
    })


def api_remove_from_cart(request, watch_id):
    """
    Removes a line item from the cart.
    First checks if watch_id corresponds to a specific CartItem.id (variant-safe),
    otherwise removes by product_id.
    """
    if not request.user.is_authenticated:
        return JsonResponse({'success': False, 'login_required': True}, status=401)

    cart, _ = Cart.objects.get_or_create(user=request.user)

    specific_item = CartItem.objects.filter(cart=cart, id=watch_id).first()
    if specific_item:
        specific_item.delete()
    else:
        CartItem.objects.filter(cart=cart, product_id=watch_id).delete()

    all_items = CartItem.objects.filter(cart=cart)
    total_count = sum(item.quantity for item in all_items)
    total_amount = sum(item.subtotal for item in all_items)

    return JsonResponse({
        'success': True,
        'cart_count': total_count,
        'total_amount': float(total_amount),
        'is_empty': len(all_items) == 0,
        'message': 'Watch removed from your cart.'
    })


def api_toggle_wishlist(request, watch_id):
    """Toggles wishlist status for a product. Requires authentication."""
    if not request.user.is_authenticated:
        return JsonResponse({
            'success': False,
            'login_required': True,
            'message': 'Please log in or create an account to save watches to your wishlist.'
        }, status=401)

    product = get_object_or_404(Product, id=watch_id)
    existing = WishlistItem.objects.filter(user=request.user, product=product).first()

    if existing:
        existing.delete()
        is_wishlisted = False
        message = f'"{product.name}" removed from your wishlist.'
    else:
        WishlistItem.objects.create(user=request.user, product=product)
        is_wishlisted = True
        message = f'"{product.name}" added to your wishlist.'

    total_wishlist = WishlistItem.objects.filter(user=request.user).count()
    return JsonResponse({
        'success': True,
        'is_wishlisted': is_wishlisted,
        'wishlist_count': total_wishlist,
        'message': message
    })


def api_quick_view(request, watch_id):
    """Returns detailed product data for the quick view."""
    product = get_object_or_404(Product, id=watch_id)
    data = {
        'id': product.id,
        'name': product.name,
        'tagline': product.tagline,
        'category': product.get_category_type_display(),
        'price': f"Rs {product.price:,.2f}",
        'original_price': f"Rs {product.discount_price:,.2f}" if product.discount_price else None,
        'description': product.description,
        'movement': product.movement or product.movement_type,
        'case_material': product.case_material,
        'dial_glass': product.dial_glass or product.glass_type,
        'water_resistance': product.water_resistance,
        'case_diameter': product.case_diameter or (f"{product.dial_size_mm} mm" if product.dial_size_mm else ''),
        'power_reserve': product.power_reserve,
        'strap_material': product.strap_material,
        'gender': product.get_gender_display() if hasattr(product, 'get_gender_display') else product.gender,
        'warranty_years': product.warranty_years,
        'image': product.image_filename,
        'stock': product.stock,
        'model_number': product.model_number,
    }
    return JsonResponse({'success': True, 'watch': data})


def watch_detail_view(request, watch_id):
    """
    Dedicated Product Detail Page (PDP) for a Chronova watch.
    Includes specifications, product variants, marketing tags, and patron reviews.
    """
    product = get_object_or_404(
        Product.objects.select_related('category', 'collection').prefetch_related('tags', 'variants'),
        id=watch_id
    )

    # Blocked check: Only staff can preview blocked watches
    if not product.is_available and not (request.user.is_authenticated and (request.user.is_staff or request.user.is_superuser)):
        from django.http import Http404
        raise Http404("This luxury timepiece is currently unavailable.")

    # Similar products: same category first, then others (only available watches)
    similar_in_category = list(Product.objects.filter(category=product.category, is_available=True).exclude(id=product.id))
    if len(similar_in_category) < 4:
        other_products = list(
            Product.objects.filter(is_available=True).exclude(id=product.id).exclude(category=product.category)[:4 - len(similar_in_category)]
        )
        similar_products = similar_in_category + other_products
    else:
        similar_products = similar_in_category[:4]

    # Wishlist & Cart state
    is_wishlisted = False
    wishlist_ids = []
    cart_count = 0
    user_review = None
    cart_items_data = {}

    if request.user.is_authenticated:
        is_wishlisted = WishlistItem.objects.filter(user=request.user, product=product).exists()
        wishlist_ids = list(
            WishlistItem.objects.filter(user=request.user).values_list('product_id', flat=True)
        )
        cart_count = sum(item.quantity for item in CartItem.objects.filter(cart__user=request.user))
        user_review = Review.objects.filter(product=product, customer=request.user).first()
        cart_items = CartItem.objects.filter(cart__user=request.user, product=product)
        for item in cart_items:
            key = str(item.variant_id) if item.variant_id else 'none'
            cart_items_data[key] = {
                'item_id': item.id,
                'quantity': item.quantity,
                'subtotal': float(item.subtotal),
            }

    # Product Reviews
    reviews = Review.objects.filter(product=product).select_related('customer')
    avg_rating_val = reviews.aggregate(Avg('rating'))['rating__avg']
    avg_rating = round(avg_rating_val, 1) if avg_rating_val else 5.0
    reviews_count = reviews.count()

    # Savings
    savings = None
    if product.discount_price and product.discount_price > product.price:
        savings = product.discount_price - product.price

    context = {
        'watch': product,        # template uses 'watch'
        'product': product,
        'similar_watches': similar_products,
        'similar_products': similar_products,
        'variants': product.variants.filter(is_available=True),
        'tags': product.tags.all(),
        'is_wishlisted': is_wishlisted,
        'wishlist_ids': wishlist_ids,
        'wishlist_count': len(wishlist_ids),
        'cart_count': cart_count,
        'savings': savings,
        'reviews': reviews,
        'avg_rating': avg_rating,
        'reviews_count': reviews_count,
        'user_review': user_review,
        'cart_items_data': cart_items_data,
        'cart_items_data_json': json.dumps(cart_items_data),
    }
    return render(request, 'watch_detail.html', context)


@login_required(login_url='login')
def submit_review(request, watch_id):
    """Handles patron review submission for a product."""
    if request.method == 'POST':
        product = get_object_or_404(Product, id=watch_id)
        rating = int(request.POST.get('rating', 5))
        title = request.POST.get('title', '').strip()
        comment = request.POST.get('comment', '').strip()

        if not title:
            messages.error(request, 'Review title cannot be empty or contain only spaces.')
            return redirect('watch_detail', watch_id=watch_id)
        if not comment:
            messages.error(request, 'Review text cannot be empty or contain only spaces.')
            return redirect('watch_detail', watch_id=watch_id)

        review, created = Review.objects.update_or_create(
            product=product,
            customer=request.user,
            defaults={
                'rating': rating,
                'title': title,
                'comment': comment,
                'is_approved': True,
            }
        )
        messages.success(request, 'Thank you! Your review has been published.')
    return redirect('watch_detail', watch_id=watch_id)


@login_required(login_url='login')
@never_cache
def cart_view(request):
    """User Acquisition Cart Page."""
    cart, _ = Cart.objects.get_or_create(user=request.user)
    cart_items = cart.items.select_related('product', 'variant').order_by('added_at')
    subtotal = sum(item.subtotal for item in cart_items)

    applied_offer = None
    discount_amount = Decimal('0.00')
    offer_code = request.session.get('applied_offer_code')
    if offer_code and subtotal > 0:
        offer = Offer.objects.filter(code__iexact=offer_code, active=True).first()
        if offer:
            applied_offer = offer
            discount_amount = (Decimal(str(subtotal)) * Decimal(str(offer.discount_percentage)) / Decimal('100')).quantize(Decimal('0.01'))
        else:
            request.session.pop('applied_offer_code', None)

    final_total = max(Decimal('0.00'), Decimal(str(subtotal)) - discount_amount)

    return render(request, 'cart.html', {
        'cart_items': cart_items,
        'subtotal': subtotal,
        'total_amount': final_total,
        'applied_offer': applied_offer,
        'discount_amount': discount_amount,
        'cart_count': sum(item.quantity for item in cart_items)
    })


@login_required(login_url='login')
def apply_offer_view(request):
    """Applies a promo offer code to the user's cart session."""
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.META.get('HTTP_ACCEPT', '')
    if request.method == 'POST':
        code = request.POST.get('offer_code', '').strip().upper()
        if not code:
            msg = 'Please enter a promo or offer code.'
            if is_ajax:
                return JsonResponse({'success': False, 'message': msg}, status=400)
            messages.error(request, msg)
            return redirect(request.META.get('HTTP_REFERER') or 'cart_view')

        offer = Offer.objects.filter(code__iexact=code, active=True).first()
        if not offer:
            msg = f'Offer code "{code}" is invalid or inactive.'
            if is_ajax:
                return JsonResponse({'success': False, 'message': msg}, status=400)
            messages.error(request, msg)
            return redirect(request.META.get('HTTP_REFERER') or 'cart_view')

        cart, _ = Cart.objects.get_or_create(user=request.user)
        subtotal = sum(item.subtotal for item in cart.items.all())
        if subtotal <= 0:
            msg = 'Your cart is empty. Add a timepiece before applying an offer code.'
            if is_ajax:
                return JsonResponse({'success': False, 'message': msg}, status=400)
            messages.warning(request, msg)
            return redirect('home')

        request.session['applied_offer_code'] = offer.code
        request.session.modified = True
        success_msg = f'Offer code "{offer.code}" applied! You received {offer.discount_percentage}% off your order.'
        messages.success(request, success_msg)

        if is_ajax:
            discount_amount = (Decimal(str(subtotal)) * Decimal(str(offer.discount_percentage))) / Decimal('100')
            final_total = max(Decimal('0'), Decimal(str(subtotal)) - discount_amount)
            return JsonResponse({
                'success': True,
                'code': offer.code,
                'title': offer.title,
                'discount_percentage': offer.discount_percentage,
                'subtotal': float(subtotal),
                'discount_amount': float(discount_amount),
                'total_amount': float(final_total),
                'message': success_msg
            })
        return redirect(request.META.get('HTTP_REFERER') or 'cart_view')
    return redirect('cart_view')


@login_required(login_url='login')
def remove_offer_view(request):
    """Removes the applied promo offer code from session."""
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.META.get('HTTP_ACCEPT', '')
    if 'applied_offer_code' in request.session:
        request.session.pop('applied_offer_code', None)
        request.session.modified = True
        messages.info(request, 'Offer code has been removed.')
    if is_ajax:
        return JsonResponse({'success': True, 'message': 'Offer code has been removed.'})
    return redirect(request.META.get('HTTP_REFERER') or 'cart_view')


@login_required(login_url='login')
@never_cache
def wishlist_view(request):
    """User Curated Wishlist Page."""
    wishlist_items = WishlistItem.objects.filter(user=request.user).select_related('product')
    return render(request, 'wishlist.html', {
        'wishlist_items': wishlist_items,
        'wishlist_count': wishlist_items.count()
    })


@login_required(login_url='login')
@never_cache
def checkout_view(request):
    """
    Checkout Concierge.
    Protected with session-based idempotency token to prevent duplicate order creation
    on browser back navigation, double submission, or network retries.
    """
    cart, _ = Cart.objects.get_or_create(user=request.user)
    cart_items = cart.items.select_related('product', 'variant').order_by('added_at')
    if not cart_items.exists():
        messages.warning(request, 'Your cart is empty. Please select a watch to purchase.')
        return redirect('home')

    # Purchase limit validation: Maximum 5 watches in total, and each item <= min(5, stock)
    total_cart_qty = sum(item.quantity for item in cart_items)
    if total_cart_qty > 5:
        messages.error(request, f'A maximum of 5 watches can be purchased per order. Your cart currently contains {total_cart_qty} watches. Please adjust your cart quantity.')
        return redirect('cart_view')

    for item in cart_items:
        prod = item.get_product()
        avail_stock = item.variant.stock if item.variant else (prod.stock if prod else 0)
        item_label = f"{prod.name} ({item.variant.name})" if item.variant else (prod.name if prod else "Timepiece")
        if (avail_stock or 0) < item.quantity:
            messages.error(request, f'Insufficient stock for "{item_label}". Only {avail_stock} unit(s) available. Please adjust your cart quantity.')
            return redirect('cart_view')
        if item.quantity > 5:
            messages.error(request, f'Maximum purchase limit is 5 units for "{item_label}". Please adjust your cart quantity.')
            return redirect('cart_view')

    subtotal = sum(item.subtotal for item in cart_items)

    applied_offer = None
    discount_amount = Decimal('0.00')
    offer_code = request.session.get('applied_offer_code')
    if offer_code and subtotal > 0:
        offer = Offer.objects.filter(code__iexact=offer_code, active=True).first()
        if offer:
            applied_offer = offer
            discount_amount = (Decimal(str(subtotal)) * Decimal(str(offer.discount_percentage)) / Decimal('100')).quantize(Decimal('0.01'))
        else:
            request.session.pop('applied_offer_code', None)

    final_total = max(Decimal('0.00'), Decimal(str(subtotal)) - discount_amount)
    total_amount = final_total
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    saved_addresses = Address.objects.filter(user=request.user)
    saved_payments = SavedPaymentMethod.objects.filter(user=request.user)

    if request.method == 'POST':
        # Idempotency token validation
        submitted_token = request.POST.get('checkout_token')
        session_token = request.session.pop('checkout_token', None)

        if not submitted_token or submitted_token != session_token:
            messages.info(request, 'This order has already been processed or your checkout session has expired.')
            last_order_num = request.session.get('last_order_number')
            if last_order_num:
                return redirect('order_confirmation', order_number=last_order_num)
            return redirect('my_orders')

        with transaction.atomic():
            # Refresh cart items inside transaction
            current_cart_items = list(cart.items.select_related('product', 'variant'))
            if not current_cart_items:
                messages.warning(request, 'Your cart is empty.')
                return redirect('home')

            saved_address_id = request.POST.get('saved_address_id')

            if saved_address_id and saved_address_id != 'new':
                chosen_address = Address.objects.filter(id=saved_address_id, user=request.user).first()
                if chosen_address:
                    full_name = chosen_address.full_name
                    phone = chosen_address.phone_number
                    shipping_address = chosen_address.street_address
                    city = chosen_address.city
                    postal_code = chosen_address.postal_code
                    email = request.user.email
                else:
                    full_name = f"{request.user.first_name} {request.user.last_name}".strip() or request.user.username
                    phone = profile.phone_number or ''
                    shipping_address = profile.address or ''
                    city = profile.city or ''
                    postal_code = profile.postal_code or ''
                    email = request.user.email
            else:
                full_name = request.POST.get('full_name', '').strip()
                email = request.POST.get('email', '').strip() or request.user.email
                phone = request.POST.get('phone', '').strip()
                shipping_address = request.POST.get('shipping_address', '').strip()
                city = request.POST.get('city', '').strip()
                postal_code = request.POST.get('postal_code', '').strip()
                address_type = request.POST.get('address_type', 'home')

                if not full_name or not re.match(r'^[a-zA-Z\s]+$', full_name):
                    messages.error(request, 'Full Name must contain only letters and spaces and cannot be empty.')
                    return redirect('checkout')
                if not phone or not re.match(r'^\d{10}$', phone):
                    messages.error(request, 'Phone Number must contain exactly 10 digits.')
                    return redirect('checkout')
                if not shipping_address or len(shipping_address) < 5:
                    messages.error(request, 'Delivery Address must be at least 5 characters long and cannot be only spaces.')
                    return redirect('checkout')
                if not city or not re.match(r'^[a-zA-Z\s]+$', city):
                    messages.error(request, 'City must contain only letters and spaces and cannot be empty.')
                    return redirect('checkout')
                if not postal_code or not re.match(r'^\d{6}$', postal_code):
                    messages.error(request, 'PIN / Postal Code must contain exactly 6 digits.')
                    return redirect('checkout')

                # Save as new address in user's address book if requested or if none saved (deduplicated)
                if shipping_address:
                    exists = Address.objects.filter(
                        user=request.user,
                        full_name__iexact=full_name,
                        phone_number=phone,
                        street_address__iexact=shipping_address,
                        city__iexact=city,
                        postal_code__iexact=postal_code
                    ).exists()
                    if not exists:
                        Address.objects.create(
                            user=request.user,
                            address_type=address_type,
                            full_name=full_name,
                            phone_number=phone,
                            street_address=shipping_address,
                            city=city,
                            postal_code=postal_code,
                            is_default=(not saved_addresses.exists())
                        )

            payment_method = request.POST.get('payment_method', 'cod')
            order_notes = request.POST.get('order_notes', '').strip()

            # Validate & Process Payment Details
            is_paid = False
            milestone_title = 'Order Placed (Cash on Delivery)'
            milestone_desc = 'Payment will be collected at doorstep upon delivery.'
            milestone_loc = 'Chronova Warehouse, Mumbai'
            actual_payment_method = 'cod'

            if payment_method.startswith('saved_'):
                try:
                    sp_id = int(payment_method.split('_')[1])
                except (ValueError, IndexError):
                    messages.error(request, 'Invalid saved payment method selected.')
                    return redirect('checkout')

                saved_sp = SavedPaymentMethod.objects.filter(id=sp_id, user=request.user).first()
                if not saved_sp:
                    messages.error(request, 'Selected saved payment method was not found.')
                    return redirect('checkout')

                actual_payment_method = saved_sp.method_type

                if saved_sp.method_type == 'card':
                    saved_cvv = request.POST.get(f'saved_card_cvv_{sp_id}', '').strip()
                    if not saved_cvv or len(saved_cvv) != 3 or not saved_cvv.isdigit():
                        messages.error(request, f'Please enter the 3-digit CVV security code for your saved {saved_sp.card_brand} card.')
                        return redirect('checkout')

                    # Realistic Mock Gateway CVV Verification
                    expected_cvv = request.session.get(f'mock_card_cvv_{sp_id}', '882')
                    if saved_cvv != expected_cvv:
                        err_msg = f"Bank Authorization Failed: The CVV entered ({saved_cvv}) does not match the card issuer's records for {saved_sp.card_brand} ending in •••• {saved_sp.card_last_four}. Transaction declined. (Demo Note: Enter 882 for approved authorization)."
                        if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.META.get('HTTP_ACCEPT', ''):
                            return JsonResponse({'success': False, 'message': err_msg}, status=400)
                        messages.error(request, err_msg)
                        return redirect('checkout')

                    is_paid = True
                    milestone_title = f'Quick Payment Authorized ({saved_sp.card_brand})'
                    milestone_desc = f'Paid using saved {saved_sp.card_brand} ending in •••• {saved_sp.card_last_four} (Holder: {saved_sp.cardholder_name or request.user.get_full_name() or request.user.username}).'
                    milestone_loc = 'Razorpay Gateway (Tokenized), Mumbai'

                elif saved_sp.method_type == 'upi':
                    is_paid = True
                    milestone_title = 'Quick UPI Settlement'
                    milestone_desc = f'Authorized using saved UPI ID: {saved_sp.upi_id}.'
                    milestone_loc = 'NPCI UPI Gateway, Mumbai'

                elif saved_sp.method_type == 'netbanking':
                    is_paid = True
                    milestone_title = 'Quick Net Banking Transfer'
                    milestone_desc = f'Authorized via saved bank: {saved_sp.bank_name}.'
                    milestone_loc = 'Core Banking Network'

            elif payment_method == 'card':
                actual_payment_method = 'card'
                card_num = request.POST.get('card_number', '').replace(' ', '').replace('-', '')
                cardholder = request.POST.get('cardholder_name', '').strip()
                card_exp = request.POST.get('card_expiry', '').strip()
                card_cvv = request.POST.get('card_cvv', '').strip()
                save_card = request.POST.get('save_card') == 'on'

                if not card_num or len(card_num) != 16 or not card_num.isdigit():
                    messages.error(request, 'Please enter a valid 16-digit card number.')
                    return redirect('checkout')
                if not cardholder:
                    messages.error(request, 'Please enter the cardholder name.')
                    return redirect('checkout')
                if not card_exp or '/' not in card_exp:
                    messages.error(request, 'Please enter the card expiry date in MM/YY format.')
                    return redirect('checkout')
                if not card_cvv or len(card_cvv) != 3 or not card_cvv.isdigit():
                    messages.error(request, 'Please enter a valid 3-digit CVV security code.')
                    return redirect('checkout')

                # Realistic Mock Gateway CVV Verification
                # In testing/demo mode: '882' is the authorized test CVV.
                # If an unauthorized CVV is entered, simulate real bank decline.
                if card_cvv != '882':
                    err_msg = f"Bank Authorization Failed: The CVV code entered ({card_cvv}) does not match your card issuer's records. Transaction declined by bank. (Demo Note: Enter 882 for approved authorization)."
                    if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.META.get('HTTP_ACCEPT', ''):
                        return JsonResponse({'success': False, 'message': err_msg}, status=400)
                    messages.error(request, err_msg)
                    return redirect('checkout')

                is_paid = True
                last_four = card_num[-4:]
                card_brand = 'Visa'
                if card_num.startswith('5') or card_num.startswith('2'):
                    card_brand = 'MasterCard'
                elif card_num.startswith('3'):
                    card_brand = 'Amex'
                elif card_num.startswith('6'):
                    card_brand = 'RuPay'

                milestone_title = f'Payment Authorized ({card_brand})'
                milestone_desc = f'Paid via {card_brand} ending in •••• {last_four} (Holder: {cardholder[:20]}).'
                milestone_loc = 'Razorpay Gateway, Mumbai'

                if save_card:
                    try:
                        exp_parts = card_exp.split('/')
                        exp_m = int(exp_parts[0])
                        exp_y = int('20' + exp_parts[1]) if len(exp_parts[1]) == 2 else int(exp_parts[1])
                        SavedPaymentMethod.objects.get_or_create(
                            user=request.user,
                            method_type='card',
                            card_last_four=last_four[:10],
                            defaults={
                                'card_brand': card_brand[:20],
                                'cardholder_name': cardholder[:20],
                                'expiry_month': exp_m,
                                'expiry_year': exp_y
                            }
                        )
                    except Exception:
                        pass

            elif payment_method == 'upi':
                actual_payment_method = 'upi'
                upi_id = request.POST.get('upi_id', '').strip()
                save_upi = request.POST.get('save_upi') == 'on'

                if not upi_id or '@' not in upi_id:
                    messages.error(request, 'Please enter a valid UPI ID / VPA (e.g. yourname@okhdfcbank).')
                    return redirect('checkout')

                is_paid = True
                milestone_title = 'Instant UPI Settlement'
                milestone_desc = f'Payment authorized via UPI VPA ({upi_id[:20]}).'
                milestone_loc = 'NPCI UPI Gateway, Mumbai'

                if save_upi:
                    try:
                        SavedPaymentMethod.objects.get_or_create(
                            user=request.user,
                            method_type='upi',
                            upi_id=upi_id[:20],
                            defaults={'upi_id': upi_id[:20]}
                        )
                    except Exception:
                        pass

            elif payment_method == 'netbanking':
                actual_payment_method = 'netbanking'
                bank_name = request.POST.get('bank_name', 'HDFC Bank').strip()
                save_bank = request.POST.get('save_bank') == 'on'

                is_paid = True
                milestone_title = 'Net Banking Transfer Confirmed'
                milestone_desc = f'Transferred via {bank_name[:20]} Private Portal.'
                milestone_loc = 'Core Banking Network'

                if save_bank:
                    try:
                        SavedPaymentMethod.objects.get_or_create(
                            user=request.user,
                            method_type='netbanking',
                            bank_name=bank_name[:20],
                            defaults={'bank_name': bank_name[:20]}
                        )
                    except Exception:
                        pass
            else:
                actual_payment_method = 'cod'

            # Create Order with coupon & discount snapshot
            order = Order.objects.create(
                customer=request.user,
                full_name=full_name,
                email=email,
                phone=phone,
                shipping_address=shipping_address,
                city=city,
                postal_code=postal_code,
                order_notes=order_notes,
                total_amount=final_total,
                coupon_code=applied_offer.code if applied_offer else '',
                discount_percentage=Decimal(str(applied_offer.discount_percentage)) if applied_offer else Decimal('0.00'),
                discount_amount=discount_amount if applied_offer else Decimal('0.00'),
                payment_method=actual_payment_method,
                status='processing',
                is_paid=is_paid
            )
            # Clear applied offer code upon completed purchase
            request.session.pop('applied_offer_code', None)

            # Create initial tracking milestone with real payment event
            OrderStatusHistory.objects.create(
                order=order,
                status='processing',
                title=milestone_title,
                description=milestone_desc,
                location=milestone_loc
            )

            # Stock & 5-watch maximum purchase limit check before completing order
            total_order_qty = sum(item.quantity for item in current_cart_items)
            if total_order_qty > 5:
                messages.error(request, f'A maximum of 5 watches can be purchased per order. Your cart contains {total_order_qty} watches. Please adjust your cart.')
                return redirect('cart_view')

            for item in current_cart_items:
                prod = item.get_product()
                avail_stock = item.variant.stock if item.variant else (prod.stock if prod else 0)
                item_label = f"{prod.name} ({item.variant.name})" if item.variant else (prod.name if prod else "Timepiece")
                if (avail_stock or 0) < item.quantity:
                    messages.error(request, f'Insufficient stock for "{item_label}". Only {avail_stock} unit(s) available. Please adjust your cart quantity.')
                    return redirect('cart_view')
                if item.quantity > 5:
                    messages.error(request, f'Maximum purchase limit is 5 units for "{item_label}". Please adjust your cart quantity.')
                    return redirect('cart_view')

            # Create OrderItems from Cart and automatically decrease stock in database
            for item in current_cart_items:
                prod = item.get_product()
                if prod:
                    price = item.variant.get_price() if item.variant else (prod.discount_price or prod.price)
                    OrderItem.objects.create(
                        order=order,
                        product=prod,
                        product_name=prod.name,
                        model_number=prod.model_number or '',
                        variant_name=item.variant.name if item.variant else '',
                        price=price,
                        quantity=item.quantity
                    )
                    # Automatically decrease variant stock
                    if item.variant:
                        item.variant.stock = max(0, (item.variant.stock or 0) - item.quantity)
                        item.variant.save(update_fields=['stock'])
                    # Automatically decrease base product stock
                    if prod.stock is not None:
                        prod.stock = max(0, (prod.stock or 0) - item.quantity)
                        prod.save(update_fields=['stock'])

            # Clear user cart
            cart.items.all().delete()

            # Record latest order in session
            request.session['last_order_number'] = order.order_number
            request.session.modified = True

        from django.urls import reverse
        if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.META.get('HTTP_ACCEPT', ''):
            return JsonResponse({
                'success': True,
                'order_number': order.order_number,
                'redirect_url': reverse('order_confirmation', args=[order.order_number])
            })
        return redirect('order_confirmation', order_number=order.order_number)

    # GET request - generate idempotency token
    checkout_token = uuid.uuid4().hex
    request.session['checkout_token'] = checkout_token
    request.session.modified = True

    context = {
        'cart_items': cart_items,
        'subtotal': subtotal,
        'total_amount': final_total,
        'applied_offer': applied_offer,
        'discount_amount': discount_amount,
        'profile': profile,
        'saved_addresses': saved_addresses,
        'saved_payments': saved_payments,
        'checkout_token': checkout_token,
    }
    return render(request, 'checkout.html', context)


@login_required(login_url='login')
@never_cache
def order_confirmation_view(request, order_number):
    """
    Order Confirmation & Client Authenticity Certificate with live tracking milestone timeline.
    Accessible by the customer who placed the order or staff/admin.
    """
    if request.user.is_staff or request.user.is_superuser:
        order = get_object_or_404(
            Order.objects.prefetch_related('items', 'tracking_history'),
            order_number=order_number
        )
    else:
        order = get_object_or_404(
            Order.objects.prefetch_related('items', 'tracking_history'),
            order_number=order_number,
            customer=request.user
        )
    return render(request, 'order_confirmation.html', {'order': order})


@login_required(login_url='login')
@never_cache
def my_orders_view(request):
    """
    Order History with tracking status timeline.
    """
    orders = Order.objects.filter(customer=request.user).prefetch_related('items', 'tracking_history').order_by('-created_at')
    return render(request, 'my_orders.html', {'orders': orders})


@login_required(login_url='login')
@require_POST
def cancel_order_view(request, order_number):
    """
    Allows authenticated customers to cancel an order if it has not shipped yet.
    Restores inventory stock and logs a cancellation milestone.
    """
    order = get_object_or_404(Order, order_number=order_number, customer=request.user)

    # Only allow cancellation if order is not shipped yet
    if order.status in ['shipped', 'delivered']:
        messages.error(
            request,
            f'Order #{order.order_number} has already been {order.get_status_display().lower()} and cannot be cancelled.'
        )
        next_url = request.POST.get('next')
        return redirect(next_url or 'my_orders')

    if order.status == 'cancelled':
        messages.info(request, f'Order #{order.order_number} is already cancelled.')
        next_url = request.POST.get('next')
        return redirect(next_url or 'my_orders')

    # Allowed to cancel (pending or processing)
    order.status = 'cancelled'
    order.save(update_fields=['status', 'updated_at'])

    # Restore stock for each ordered line item
    for item in order.items.all():
        if item.variant_name and item.product:
            variant = item.product.variants.filter(name=item.variant_name).first()
            if variant:
                variant.stock = (variant.stock or 0) + item.quantity
                variant.save(update_fields=['stock'])
        elif item.product and item.product.stock is not None:
            item.product.stock = (item.product.stock or 0) + item.quantity
            item.product.save(update_fields=['stock'])

    # Log cancellation milestone in tracking history
    OrderStatusHistory.objects.create(
        order=order,
        status='cancelled',
        title='Order Cancelled by Customer',
        description='The customer requested cancellation of this order prior to dispatch.',
        location='Chronova Customer Portal'
    )

    messages.success(request, f'Order #{order.order_number} has been cancelled successfully.')
    next_url = request.POST.get('next')
    return redirect(next_url or 'my_orders')
