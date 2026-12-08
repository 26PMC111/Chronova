import random
import json
import re
import subprocess
import shutil
import os
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.cache import never_cache
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib import messages
from django.http import JsonResponse
from django.conf import settings
from django.utils import timezone
from .models import UserProfile, EmailOTP, Address
from django.core.mail import EmailMultiAlternatives
from store.models import Order, WishlistItem, CartItem
from .forms import RegistrationForm, LoginForm


def send_otp_via_smtp_ssl(email, otp_code, full_name='Horology Patron'):
    """Fast, direct in-process Python SMTP dispatch over Port 465 (SSL).
    Delivers directly to Gmail SMTP in ~1-2s with zero subprocess overhead.
    """
    smtp_user = getattr(settings, 'EMAIL_HOST_USER', '')
    smtp_pass = getattr(settings, 'EMAIL_HOST_PASSWORD', '')
    subject = f"{otp_code} is your Chronova Verification Code"

    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From'] = f"Chronova Luxury Timepieces <{smtp_user}>"
    msg['To'] = email

    text_content = (
        f"Greetings {full_name},\n\n"
        f"Your Chronova verification code is: {otp_code}\n\n"
        f"This code will expire in 10 minutes. Please do not share this code with anyone.\n\n"
        f"If you did not request this code, you can safely ignore this email.\n\n"
        f"Regards,\n"
        f"Chronova Luxury Timepieces"
    )

    html_content = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: Arial, sans-serif; font-size: 15px; color: #222222; line-height: 1.6; margin: 0; padding: 16px;">
  <p>Greetings {full_name},</p>
  <p>Your Chronova verification code is: <b style="font-size: 22px; letter-spacing: 2px; color: #000000;">{otp_code}</b></p>
  <p>This code will expire in 10 minutes. Please do not share this code with anyone.</p>
  <p>If you did not request this code, you can safely ignore this email.</p>
  <br>
  <p>Regards,<br>Chronova Luxury Timepieces</p>
</body>
</html>"""
    msg.attach(MIMEText(text_content, 'plain', 'utf-8'))
    msg.attach(MIMEText(html_content, 'html', 'utf-8'))

    # 1. Primary: Port 587 STARTTLS (standard mail submission port, reliable across ISPs)
    try:
        context = ssl.create_default_context()
        with smtplib.SMTP('smtp.gmail.com', 587, timeout=12) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, [email], msg.as_string())
        return {'success': True, 'message': f"A 6-digit verification code has been dispatched to {email}."}
    except Exception as exc_587:
        pass

    # 2. Secondary fallback: Port 465 SSL
    try:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL('smtp.gmail.com', 465, context=context, timeout=12) as server:
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, [email], msg.as_string())
        return {'success': True, 'message': f"A 6-digit verification code has been dispatched to {email}."}
    except Exception as exc_465:
        return {'success': False, 'error': f"Python SMTP error: 587 ({exc_587}); 465 ({exc_465})"}



def send_otp_via_php(email, otp_code, full_name='Horology Patron'):
    """Executes PHPMailer using the available PHP executable."""
    script_path = os.path.join(settings.BASE_DIR, 'php_mailer', 'send_otp.php')

    # Use XAMPP PHP on Windows; locate PHP through PATH on Linux.
    if os.name == 'nt':
        php_exe = r'C:\xampp\php\php.exe'
    else:
        php_exe = shutil.which('php')

    if not php_exe:
        return {'success': False, 'error': 'PHP executable not found.'}

    if not os.path.exists(script_path):
        return {'success': False, 'error': f'PHPMailer script not found at {script_path}'}

    try:
        proc = subprocess.run(
            [php_exe, script_path, email, otp_code, full_name],
            capture_output=True,
            text=True,
            timeout=15
        )
        raw_output = proc.stdout.strip().lstrip('\ufeff')

        if not raw_output:
            return {'success': False, 'error': f'Empty response from PHP. Stderr: {proc.stderr}'}

        return json.loads(raw_output)

    except subprocess.TimeoutExpired:
        return {'success': False, 'error': 'PHPMailer connection timed out.'}
    except Exception as exc:
        return {'success': False, 'error': str(exc)}


def send_otp_email(email, otp_code, full_name='Horology Patron'):
    """Dispatches 6-digit OTP email using multi-tier delivery:
    1. Primary: Fast direct in-process Python SMTP_SSL on Port 465 (1-2s).
    2. Secondary: PHPMailer script on Port 465 SSL.
    3. Tertiary: Native Django EmailMultiAlternatives on Port 465 SSL.
    """
    # 1. Primary fast direct Python SMTP_SSL
    py_res = send_otp_via_smtp_ssl(email, otp_code, full_name)
    if py_res.get('success'):
        return py_res

    # 2. Secondary PHPMailer (Port 465 SSL)
    php_res = send_otp_via_php(email, otp_code, full_name)
    if php_res.get('success'):
        return php_res

    # 3. Tertiary fallback to Django EmailMultiAlternatives (using settings.py Port 465 SSL)
    try:
        subject = f"{otp_code} is your Chronova Verification Code"
        from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'Chronova Luxury Timepieces <chronovawatches1@gmail.com>')
        text_content = (
            f"Greetings {full_name},\n\n"
            f"Your Chronova verification code is: {otp_code}\n\n"
            f"This code will expire in 10 minutes. Please do not share this code with anyone.\n\n"
            f"If you did not request this code, you can safely ignore this email.\n\n"
            f"Regards,\n"
            f"Chronova Luxury Timepieces"
        )
        html_content = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: Arial, sans-serif; font-size: 15px; color: #222222; line-height: 1.6; margin: 0; padding: 16px;">
  <p>Greetings {full_name},</p>
  <p>Your Chronova verification code is: <b style="font-size: 22px; letter-spacing: 2px; color: #000000;">{otp_code}</b></p>
  <p>This code will expire in 10 minutes. Please do not share this code with anyone.</p>
  <p>If you did not request this code, you can safely ignore this email.</p>
  <br>
  <p>Regards,<br>Chronova Luxury Timepieces</p>
</body>
</html>"""
        msg = EmailMultiAlternatives(subject, text_content, from_email, [email])
        msg.attach_alternative(html_content, "text/html")
        msg.send(fail_silently=False)
        return {'success': True, 'message': f"A 6-digit verification code has been dispatched to {email}."}
    except Exception as exc:
        err_msg = py_res.get('error') or php_res.get('error') or str(exc)
        return {'success': False, 'error': f"Failed to dispatch email: {err_msg}"}


def send_otp_view(request):
    """Generates a 6-digit OTP code and dispatches it via reliable SMTP with rate-limiting."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request method.'}, status=405)

    try:
        if request.content_type == 'application/json':
            data = json.loads(request.body)
        else:
            data = request.POST

        form = RegistrationForm(data)
        if not form.is_valid():
            first_error = None
            for field, errors in form.errors.items():
                if field != 'otp' and errors:
                    first_error = errors[0]
                    break
            if first_error:
                return JsonResponse({'success': False, 'error': first_error})

        email = data.get('email', '').strip().lower()
        full_name = data.get('full_name', 'Horology Patron').strip()
        if not email:
            return JsonResponse({'success': False, 'error': 'Email address cannot be empty.'})

        if User.objects.filter(email=email).exists():
            return JsonResponse({'success': False, 'error': 'An account with this email address already exists.'})

        # Anti-spam & Double-click Prevention: Cooldown of 30 seconds
        recent_otp = EmailOTP.objects.filter(email=email, is_verified=False).order_by('-created_at').first()
        if recent_otp:
            elapsed = (timezone.now() - recent_otp.created_at).total_seconds()
            if elapsed < 30:
                wait_sec = int(30 - elapsed)
                return JsonResponse({
                    'success': False,
                    'error': f'Please wait {wait_sec}s before requesting another verification code.'
                })

        # Generate 6-digit OTP
        otp_code = f"{random.randint(100000, 999999):06d}"

        # Clean old unverified OTPs for this email and save new one
        EmailOTP.objects.filter(email=email, is_verified=False).delete()
        EmailOTP.objects.create(email=email, otp=otp_code)

        print("\n" + "="*60)
        print(f" [CHRONOVA OTP DISPATCH] Target: {email}")
        print(f" [CHRONOVA OTP CODE]     *** {otp_code} ***")
        print("="*60 + "\n")

        # Dispatch real email
        dispatch_response = send_otp_email(email, otp_code, full_name)

        if not dispatch_response.get('success'):
            error_details = dispatch_response.get('error', 'Failed to dispatch email.')
            print(f"[SMTP NOTICE] Live dispatch issue: {error_details}")
            EmailOTP.objects.filter(email=email, is_verified=False).delete()
            return JsonResponse({
                'success': False,
                'error': 'Unable to deliver verification code to your email. Please check your internet connection and try again.'
            })

        # Real SMTP delivery succeeded!
        resp_data = {
            'success': True,
            'message': f"A 6-digit verification code has been dispatched to {email}."
        }
        if settings.DEBUG:
            resp_data['otp'] = otp_code
        return JsonResponse(resp_data)

    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)

@never_cache
def register_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.content_type == 'application/json'

    if request.method == 'POST':
        if request.content_type == 'application/json':
            data = json.loads(request.body)
        else:
            data = request.POST

        form = RegistrationForm(data)
        if form.is_valid():
            full_name = form.cleaned_data['full_name']
            email = form.cleaned_data['email']
            phone_number = form.cleaned_data['phone_number']
            password = form.cleaned_data['password']
            submitted_otp = data.get('otp', '').strip()

            if not submitted_otp:
                error_msg = "Please enter the 6-digit verification code sent to your email."
                if is_ajax:
                    return JsonResponse({'success': False, 'error': error_msg})
                messages.error(request, error_msg)
                return render(request, 'register.html', {'form': form})

            otp_record = EmailOTP.objects.filter(
                email=email,
                otp=submitted_otp,
                is_verified=False
            ).order_by('-created_at').first()

            if not otp_record or not otp_record.is_valid():
                error_msg = "Invalid or expired verification code. Please check your inbox and try again."
                if is_ajax:
                    return JsonResponse({'success': False, 'error': error_msg})
                messages.error(request, error_msg)
                return render(request, 'register.html', {'form': form})

            # Mark OTP as verified
            otp_record.is_verified = True
            otp_record.save()

            base_username = email.split('@')[0]
            username = base_username
            counter = 1
            while User.objects.filter(username=username).exists():
                username = f"{base_username}{counter}"
                counter += 1

            name_parts = full_name.strip().split(' ', 1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else ''

            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name
            )

            UserProfile.objects.create(
                user=user,
                phone_number=phone_number,
                role='customer'
            )

            login(request, user)
            welcome_msg = f"Welcome to Chronova, {first_name}! Your account has been verified and created."
            messages.success(request, welcome_msg)

            if is_ajax:
                return JsonResponse({'success': True, 'redirect_url': '/'})
            return redirect('home')
        else:
            first_err = "Please correct the highlighted errors."
            for field, errors in form.errors.items():
                if errors:
                    first_err = errors[0]
                    break
            if is_ajax:
                return JsonResponse({'success': False, 'error': first_err})
            messages.error(request, first_err)
    else:
        form = RegistrationForm()

    return render(request, 'register.html', {'form': form})


@never_cache
def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.content_type == 'application/json'

    if request.method == 'POST':
        if request.content_type == 'application/json':
            data = json.loads(request.body)
        else:
            data = request.POST

        form = LoginForm(data)
        if form.is_valid():
            identifier = form.cleaned_data['username_or_email']
            password = form.cleaned_data['password']
            remember_me = form.cleaned_data.get('remember_me', False)

            user = None
            if '@' in identifier:
                try:
                    user_obj = User.objects.get(email__iexact=identifier)
                    user = authenticate(request, username=user_obj.username, password=password)
                except User.DoesNotExist:
                    user = None
            else:
                user = authenticate(request, username=identifier, password=password)

            if user is not None:
                login(request, user)
                if not remember_me:
                    request.session.set_expiry(0)
                else:
                    request.session.set_expiry(1209600)

                messages.success(request, f"Welcome back, {user.first_name or user.username}!")
                if is_ajax:
                    return JsonResponse({'success': True, 'redirect_url': '/'})
                return redirect('home')
            else:
                error_msg = "Invalid username/email or password. Please try again."
                if is_ajax:
                    return JsonResponse({'success': False, 'error': error_msg})
                messages.error(request, error_msg)
        else:
            first_err = "Please enter both your identifier and password."
            for field, errors in form.errors.items():
                if errors:
                    first_err = errors[0]
                    break
            if is_ajax:
                return JsonResponse({'success': False, 'error': first_err})
            messages.error(request, first_err)
    else:
        form = LoginForm()

    return render(request, 'login.html', {'form': form})


@never_cache
def logout_view(request):
    logout(request)
    request.session.flush()
    messages.info(request, "You have been logged out of Chronova.")
    response = redirect('login')
    response['Cache-Control'] = 'no-cache, no-store, must-revalidate, max-age=0, private'
    response['Pragma'] = 'no-cache'
    response['Expires'] = '0'
    return response


def home_view(request):
    return render(request, 'home.html', {'user': request.user})


@login_required(login_url='login')
@never_cache
def profile_view(request):
    """
    User Account Profile & Address Book Concierge.
    Allows viewing/updating personal information and managing saved delivery addresses.
    """
    user = request.user
    profile, _ = UserProfile.objects.get_or_create(user=user)

    if request.method == 'POST':
        action = request.POST.get('action', 'update_profile')

        if action == 'update_profile':
            first_name = request.POST.get('first_name', '').strip()
            last_name = request.POST.get('last_name', '').strip()

            if not first_name or not re.match(r'^[a-zA-Z\s]+$', first_name):
                messages.error(request, 'First name must contain only letters and spaces and cannot be empty.')
                return redirect('profile')
            if last_name and not re.match(r'^[a-zA-Z\s]+$', last_name):
                messages.error(request, 'Last name must contain only letters and spaces.')
                return redirect('profile')

            # Email and Phone Number are permanently locked credentials and cannot be modified
            user.first_name = first_name
            user.last_name = last_name
            user.save(update_fields=['first_name', 'last_name'])

            messages.success(request, 'Your personal details have been updated successfully.')
            return redirect('profile')

    addresses = Address.objects.filter(user=user)
    recent_orders = Order.objects.filter(customer=user).prefetch_related('items').order_by('-created_at')[:5]
    total_orders = Order.objects.filter(customer=user).count()
    wishlist_count = WishlistItem.objects.filter(user=user).count()
    cart_count = sum(item.quantity for item in CartItem.objects.filter(cart__user=user))

    context = {
        'profile': profile,
        'addresses': addresses,
        'recent_orders': recent_orders,
        'total_orders': total_orders,
        'wishlist_count': wishlist_count,
        'cart_count': cart_count,
    }
    return render(request, 'profile.html', context)


@login_required(login_url='login')
def add_address_view(request):
    """Adds a new delivery address for the authenticated user."""
    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        phone_number = request.POST.get('phone_number', '').strip()
        street_address = request.POST.get('street_address', '').strip()
        city = request.POST.get('city', '').strip()
        state = request.POST.get('state', '').strip()
        postal_code = request.POST.get('postal_code', '').strip()
        address_type = request.POST.get('address_type', 'home')
        is_default = (request.POST.get('is_default') == 'on') or not Address.objects.filter(user=request.user).exists()

        if not full_name or not re.match(r'^[a-zA-Z\s]+$', full_name):
            messages.error(request, 'Full Name must contain only letters and spaces and cannot be empty.')
            return redirect('profile')
        if not phone_number or not re.match(r'^\d{10}$', phone_number):
            messages.error(request, 'Phone Number must contain exactly 10 digits.')
            return redirect('profile')
        if not street_address or len(street_address) < 5:
            messages.error(request, 'Street address must be at least 5 characters long and cannot be only spaces.')
            return redirect('profile')
        if not city or not re.match(r'^[a-zA-Z\s]+$', city):
            messages.error(request, 'City must contain only letters and spaces and cannot be empty.')
            return redirect('profile')
        if state and not re.match(r'^[a-zA-Z\s]+$', state):
            messages.error(request, 'State must contain only letters and spaces.')
            return redirect('profile')
        if not postal_code or not re.match(r'^\d{6}$', postal_code):
            messages.error(request, 'PIN / Postal Code must contain exactly 6 digits.')
            return redirect('profile')

        # Check for duplicate address: don't save twice if name, phone, address, city, postal code are identical
        existing_duplicate = Address.objects.filter(
            user=request.user,
            full_name__iexact=full_name,
            phone_number=phone_number,
            street_address__iexact=street_address,
            city__iexact=city,
            postal_code__iexact=postal_code
        ).first()

        if existing_duplicate:
            messages.warning(request, 'This identical address already exists in your address book.')
            return redirect('profile')

        Address.objects.create(
            user=request.user,
            address_type=address_type,
            full_name=full_name,
            phone_number=phone_number,
            street_address=street_address,
            city=city,
            state=state,
            postal_code=postal_code,
            is_default=is_default
        )
        messages.success(request, 'New address added to your address book.')
    return redirect('profile')


@login_required(login_url='login')
def edit_address_view(request, address_id):
    """Edits an existing delivery address."""
    address = get_object_or_404(Address, id=address_id, user=request.user)
    if request.method == 'POST':
        full_name = request.POST.get('full_name', '').strip()
        phone_number = request.POST.get('phone_number', '').strip()
        street_address = request.POST.get('street_address', '').strip()
        city = request.POST.get('city', '').strip()
        state = request.POST.get('state', '').strip()
        postal_code = request.POST.get('postal_code', '').strip()
        address_type = request.POST.get('address_type', 'home')
        is_default = (request.POST.get('is_default') == 'on')

        if not full_name or not re.match(r'^[a-zA-Z\s]+$', full_name):
            messages.error(request, 'Full Name must contain only letters and spaces and cannot be empty.')
            return redirect('profile')
        if not phone_number or not re.match(r'^\d{10}$', phone_number):
            messages.error(request, 'Phone Number must contain exactly 10 digits.')
            return redirect('profile')
        if not street_address or len(street_address) < 5:
            messages.error(request, 'Street address must be at least 5 characters long and cannot be only spaces.')
            return redirect('profile')
        if not city or not re.match(r'^[a-zA-Z\s]+$', city):
            messages.error(request, 'City must contain only letters and spaces and cannot be empty.')
            return redirect('profile')
        if state and not re.match(r'^[a-zA-Z\s]+$', state):
            messages.error(request, 'State must contain only letters and spaces.')
            return redirect('profile')
        if not postal_code or not re.match(r'^\d{6}$', postal_code):
            messages.error(request, 'PIN / Postal Code must contain exactly 6 digits.')
            return redirect('profile')

        # Check for duplicate address against other saved addresses
        duplicate = Address.objects.filter(
            user=request.user,
            full_name__iexact=full_name,
            phone_number=phone_number,
            street_address__iexact=street_address,
            city__iexact=city,
            postal_code__iexact=postal_code
        ).exclude(id=address.id).first()

        if duplicate:
            messages.warning(request, 'An identical address already exists in your address book.')
            return redirect('profile')

        address.full_name = full_name
        address.phone_number = phone_number
        address.street_address = street_address
        address.city = city
        address.state = state
        address.postal_code = postal_code
        address.address_type = address_type
        if is_default:
            address.is_default = True
        address.save()
        messages.success(request, 'Address updated successfully.')
    return redirect('profile')


@login_required(login_url='login')
def set_default_address_view(request, address_id):
    """Sets a specified address as the default delivery address."""
    address = get_object_or_404(Address, id=address_id, user=request.user)
    address.is_default = True
    address.save()
    messages.success(request, f'Default delivery address set to "{address.full_name} ({address.get_address_type_display()})".')
    return redirect('profile')


@login_required(login_url='login')
def delete_address_view(request, address_id):
    """Removes a saved delivery address."""
    address = get_object_or_404(Address, id=address_id, user=request.user)
    was_default = address.is_default
    address.delete()

    if was_default:
        next_addr = Address.objects.filter(user=request.user).first()
        if next_addr:
            next_addr.is_default = True
            next_addr.save()

    messages.success(request, 'Address removed successfully.')
    return redirect('profile')
