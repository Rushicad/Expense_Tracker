"""Django Forms for authentication, password recovery, profile, and security settings."""
from __future__ import annotations

from django import forms
from django.conf import settings


CURRENCY_CHOICES = [
    (code, info["name"]) for code, info in settings.SUPPORTED_CURRENCIES.items()
]

AVATAR_COLORS = [
    ("#4f46e5", "Indigo"),
    ("#059669", "Emerald"),
    ("#0284c7", "Sky Blue"),
    ("#7c3aed", "Violet"),
    ("#db2777", "Rose"),
    ("#d97706", "Amber"),
    ("#0f172a", "Slate"),
]


class RegisterForm(forms.Form):
    full_name = forms.CharField(
        max_length=100,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "e.g. Alex Morgan", "autocomplete": "name"}
        ),
    )
    username = forms.CharField(
        min_length=3,
        max_length=32,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "e.g. alex_morgan", "autocomplete": "username"}
        ),
    )
    email = forms.EmailField(
        max_length=120,
        widget=forms.EmailInput(
            attrs={"class": "form-control", "placeholder": "alex@example.com", "autocomplete": "email"}
        ),
    )
    currency = forms.ChoiceField(
        choices=CURRENCY_CHOICES,
        initial=settings.DEFAULT_CURRENCY,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(
            attrs={"class": "form-control", "placeholder": "Minimum 8 chars (A-z, 0-9)", "autocomplete": "new-password"}
        ),
    )
    confirm_password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(
            attrs={"class": "form-control", "placeholder": "Re-enter password", "autocomplete": "new-password"}
        ),
    )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password") != cleaned.get("confirm_password"):
            self.add_error("confirm_password", "Passwords do not match.")
        return cleaned


class LoginForm(forms.Form):
    identifier = forms.CharField(
        label="Email or Username",
        max_length=120,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Enter email or username",
                "autocomplete": "username",
            }
        ),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Enter your password",
                "autocomplete": "current-password",
            }
        ),
    )


class ForgotPasswordForm(forms.Form):
    email = forms.EmailField(
        max_length=120,
        widget=forms.EmailInput(
            attrs={
                "class": "form-control",
                "placeholder": "Enter your registered email address",
                "autocomplete": "email",
            }
        ),
    )


class ResetPasswordForm(forms.Form):
    new_password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(
            attrs={"class": "form-control", "placeholder": "New strong password", "autocomplete": "new-password"}
        ),
    )
    confirm_password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(
            attrs={"class": "form-control", "placeholder": "Confirm new password", "autocomplete": "new-password"}
        ),
    )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("new_password") != cleaned.get("confirm_password"):
            self.add_error("confirm_password", "Passwords do not match.")
        return cleaned


class ProfileForm(forms.Form):
    full_name = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    email = forms.EmailField(
        max_length=120,
        widget=forms.EmailInput(attrs={"class": "form-control"}),
    )
    currency = forms.ChoiceField(
        choices=CURRENCY_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    monthly_savings_target = forms.FloatField(
        min_value=0,
        required=False,
        initial=0.0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0"}),
    )
    phone = forms.CharField(
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "+1 555-0100"}),
    )
    bio = forms.CharField(
        max_length=300,
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2, "placeholder": "Short personal finance note or goal"}),
    )
    avatar_color = forms.ChoiceField(
        choices=AVATAR_COLORS,
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )


class ChangePasswordForm(forms.Form):
    current_password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-control", "autocomplete": "current-password"}),
    )
    new_password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(attrs={"class": "form-control", "autocomplete": "new-password"}),
    )
    confirm_password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(attrs={"class": "form-control", "autocomplete": "new-password"}),
    )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("new_password") != cleaned.get("confirm_password"):
            self.add_error("confirm_password", "New passwords do not match.")
        return cleaned
