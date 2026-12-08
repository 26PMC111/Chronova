import re
from django import forms
from django.contrib.auth.models import User
from .models import UserProfile

class RegistrationForm(forms.Form):
    full_name = forms.CharField(
        max_length=20,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'Full Name',
            'class': 'auth-input',
            'id': 'fullName',
            'autocomplete': 'name'
        })
    )
    email = forms.EmailField(
        max_length=30,
        required=True,
        widget=forms.EmailInput(attrs={
            'placeholder': 'Email Address',
            'class': 'auth-input',
            'id': 'emailAddress',
            'autocomplete': 'email'
        })
    )
    phone_number = forms.CharField(
        max_length=20,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'Phone Number (10 Digits)',
            'class': 'auth-input',
            'id': 'phoneNumber',
            'autocomplete': 'tel'
        })
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Password',
            'class': 'auth-input',
            'id': 'password',
            'autocomplete': 'new-password'
        })
    )
    confirm_password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Confirm Password',
            'class': 'auth-input',
            'id': 'confirmPassword',
            'autocomplete': 'new-password'
        })
    )
    otp = forms.CharField(
        max_length=10,
        required=False,
        widget=forms.TextInput(attrs={
            'placeholder': 'Enter 6-digit OTP',
            'class': 'auth-input',
            'id': 'otpInput',
            'maxlength': '6'
        })
    )

    def clean_full_name(self):
        full_name = self.cleaned_data.get('full_name', '').strip()
        if not full_name:
            raise forms.ValidationError("Full Name cannot be empty or only spaces.")
        if not re.match(r'^[a-zA-Z\s]+$', full_name):
            raise forms.ValidationError("Full Name must contain only letters.")
        return full_name

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise forms.ValidationError("Email Address cannot be empty or only spaces.")
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, email):
            raise forms.ValidationError("Please enter a valid email address.")
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("An account with this email address already exists.")
        return email

    def clean_phone_number(self):
        phone_number = self.cleaned_data.get('phone_number', '').strip()
        if not phone_number:
            raise forms.ValidationError("Phone Number cannot be empty or only spaces.")
        if not re.match(r'^\d{10}$', phone_number):
            raise forms.ValidationError("Phone Number must contain exactly 10 digits only with no letters or symbols.")
        return phone_number

    def clean_password(self):
        password = self.cleaned_data.get('password', '').strip()
        if not password:
            raise forms.ValidationError("Password cannot be empty or only spaces.")
        if len(password) < 8:
            raise forms.ValidationError("Password must contain at least 8 characters.")
        if not re.search(r'[a-zA-Z]', password):
            raise forms.ValidationError("Password must include at least one letter.")
        if not re.search(r'\d', password):
            raise forms.ValidationError("Password must include at least one digit.")
        if not re.search(r'[!@#$%^&*()_+\-=\[\]{};\':"\\|,.<>\/?`~]', password):
            raise forms.ValidationError("Password must include at least one special symbol.")
        return password

    def clean_confirm_password(self):
        confirm_password = self.cleaned_data.get('confirm_password', '').strip()
        if not confirm_password:
            raise forms.ValidationError("Confirm Password cannot be empty or only spaces.")
        return confirm_password

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', "Passwords do not match.")
        return cleaned_data


class LoginForm(forms.Form):
    username_or_email = forms.CharField(
        widget=forms.TextInput(attrs={
            'placeholder': 'Email or Username',
            'class': 'auth-input',
            'id': 'loginIdentifier',
            'autocomplete': 'username'
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Password',
            'class': 'auth-input',
            'id': 'loginPassword',
            'autocomplete': 'current-password'
        })
    )
    remember_me = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={
            'id': 'rememberMe',
            'class': 'custom-checkbox'
        })
    )

    def clean_username_or_email(self):
        val = self.cleaned_data.get('username_or_email', '').strip()
        if not val:
            raise forms.ValidationError("Email or Username cannot be empty or only spaces.")
        return val

    def clean_password(self):
        val = self.cleaned_data.get('password', '').strip()
        if not val:
            raise forms.ValidationError("Password cannot be empty or only spaces.")
        return val
