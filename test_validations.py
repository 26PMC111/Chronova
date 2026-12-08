import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'chronova.settings')
django.setup()

from django.test import Client
from accounts.forms import RegistrationForm, LoginForm
from accounts.models import EmailOTP, UserProfile
from django.contrib.auth.models import User

print("--- 1. Testing RegistrationForm Validations ---")

# Test 1: Empty or whitespace
f1 = RegistrationForm(data={
    'full_name': '   ',
    'email': '   ',
    'phone_number': '   ',
    'password': '   ',
    'confirm_password': '   '
})
assert not f1.is_valid(), "Empty form should be invalid"
print("[PASS] Empty/whitespace test passed")

# Test 2: Full Name with numbers
f2 = RegistrationForm(data={
    'full_name': 'Aman 123',
    'email': 'valid@chronova.luxury',
    'phone_number': '9876543210',
    'password': 'Password@123',
    'confirm_password': 'Password@123'
})
assert not f2.is_valid()
assert 'Full Name must contain only letters.' in f2.errors['full_name'], f2.errors
print("[PASS] Name with numbers rejected")

# Test 3: Email format
f3 = RegistrationForm(data={
    'full_name': 'Aman Sharma',
    'email': 'invalid-email',
    'phone_number': '9876543210',
    'password': 'Password@123',
    'confirm_password': 'Password@123'
})
assert not f3.is_valid()
print("[PASS] Invalid email rejected")

# Test 4: Phone number not 10 digits
f4 = RegistrationForm(data={
    'full_name': 'Aman Sharma',
    'email': 'aman.test1@chronova.luxury',
    'phone_number': '98765abcde',
    'password': 'Password@123',
    'confirm_password': 'Password@123'
})
assert not f4.is_valid()
assert 'Phone Number must contain exactly 10 digits only' in f4.errors['phone_number'][0]

f4_short = RegistrationForm(data={
    'full_name': 'Aman Sharma',
    'email': 'aman.test1@chronova.luxury',
    'phone_number': '987654321',  # 9 digits
    'password': 'Password@123',
    'confirm_password': 'Password@123'
})
assert not f4_short.is_valid()
print("[PASS] Invalid phone numbers (non-digit, <10 digits) rejected")

# Test 5: Password rules
# 5a: < 8 chars
f5a = RegistrationForm(data={'full_name': 'Aman', 'email': 'a@b.com', 'phone_number': '1234567890', 'password': 'Pass1!', 'confirm_password': 'Pass1!'})
assert not f5a.is_valid()
assert 'at least 8 characters' in f5a.errors['password'][0]

# 5b: No digit
f5b = RegistrationForm(data={'full_name': 'Aman', 'email': 'a@b.com', 'phone_number': '1234567890', 'password': 'Password!', 'confirm_password': 'Password!'})
assert not f5b.is_valid()
assert 'at least one digit' in f5b.errors['password'][0]

# 5c: No special symbol
f5c = RegistrationForm(data={'full_name': 'Aman', 'email': 'a@b.com', 'phone_number': '1234567890', 'password': 'Password123', 'confirm_password': 'Password123'})
assert not f5c.is_valid()
assert 'at least one special symbol' in f5c.errors['password'][0]
print("[PASS] Password requirements (8+ chars, letters, digit, symbol) verified")

# Test 6: Passwords mismatch
f6 = RegistrationForm(data={'full_name': 'Aman', 'email': 'a@b.com', 'phone_number': '1234567890', 'password': 'Password@123', 'confirm_password': 'Password@456'})
assert not f6.is_valid()
assert 'Passwords do not match.' in f6.errors['confirm_password'][0]
print("[PASS] Password mismatch rejected")

print("\n--- 2. Testing OTP Dispatch & Registration Flow via Test Client ---")
client = Client()

# Clean previous test user if exists
User.objects.filter(email='horology.test@chronova.luxury').delete()
EmailOTP.objects.filter(email='horology.test@chronova.luxury').delete()

# Send OTP
resp_otp = client.post('/send-otp/', data={
    'full_name': 'Horology Patron',
    'email': 'horology.test@chronova.luxury',
    'phone_number': '9876543210',
    'password': 'Password@123',
    'confirm_password': 'Password@123'
}, content_type='application/json')

assert resp_otp.status_code == 200
otp_json = resp_otp.json()
assert otp_json['success'] == True
generated_otp = EmailOTP.objects.get(email='horology.test@chronova.luxury', is_verified=False).otp
print(f"[PASS] OTP successfully generated and dispatched: {generated_otp}")

# Attempt registration with wrong OTP
resp_wrong_otp = client.post('/register/', data={
    'full_name': 'Horology Patron',
    'email': 'horology.test@chronova.luxury',
    'phone_number': '9876543210',
    'password': 'Password@123',
    'confirm_password': 'Password@123',
    'otp': '000000'
}, content_type='application/json')

assert resp_wrong_otp.status_code == 200
assert resp_wrong_otp.json()['success'] == False
assert 'Invalid or expired' in resp_wrong_otp.json()['error']
print("[PASS] Invalid OTP correctly rejected")

# Attempt registration with correct OTP
resp_reg = client.post('/register/', data={
    'full_name': 'Horology Patron',
    'email': 'horology.test@chronova.luxury',
    'phone_number': '9876543210',
    'password': 'Password@123',
    'confirm_password': 'Password@123',
    'otp': generated_otp
}, content_type='application/json')

assert resp_reg.status_code == 200
assert resp_reg.json()['success'] == True
created_user = User.objects.get(email='horology.test@chronova.luxury')
assert created_user.profile.phone_number == '9876543210'
print(f"[PASS] User {created_user.username} created and verified with phone {created_user.profile.phone_number}")

print("\n--- 3. Testing Login with New User ---")
client.logout()

login_resp = client.post('/login/', data={
    'username_or_email': 'horology.test@chronova.luxury',
    'password': 'Password@123'
}, content_type='application/json')

assert login_resp.status_code == 200
assert login_resp.json()['success'] == True
print("[PASS] Login successful with newly verified user!")

print("\nALL BACKEND & LOGICAL VALIDATION TESTS PASSED 100%!")
