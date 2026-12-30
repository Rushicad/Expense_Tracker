"""Forms for transactions, categories, budgets, and savings goals."""
from __future__ import annotations

from django import forms

from apps.finance.services import PAYMENT_METHODS, RECURRING_FREQUENCIES

PAYMENT_CHOICES = [(pm, pm) for pm in PAYMENT_METHODS]
FREQ_CHOICES = [(f, f.capitalize()) for f in RECURRING_FREQUENCIES]

ICON_CHOICES = [
    ("bi-cup-hot", "Food & Coffee"),
    ("bi-basket2", "Groceries"),
    ("bi-house-door", "Housing"),
    ("bi-lightning-charge", "Utilities"),
    ("bi-car-front", "Transport"),
    ("bi-heart-pulse", "Health"),
    ("bi-bag-check", "Shopping"),
    ("bi-film", "Entertainment"),
    ("bi-book", "Education"),
    ("bi-airplane", "Travel"),
    ("bi-briefcase", "Salary / Work"),
    ("bi-laptop", "Freelance"),
    ("bi-graph-up-arrow", "Investments"),
    ("bi-piggy-bank", "Savings"),
    ("bi-gift", "Gifts"),
    ("bi-tag", "General Tag"),
]


class TransactionForm(forms.Form):
    type = forms.ChoiceField(
        choices=[("expense", "Expense"), ("income", "Income")],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    title = forms.CharField(
        max_length=120,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "e.g. Grocery Mart or Monthly Salary"}
        ),
    )
    amount = forms.FloatField(
        min_value=0.01,
        widget=forms.NumberInput(
            attrs={"class": "form-control", "step": "0.01", "min": "0.01", "placeholder": "0.00"}
        ),
    )
    category_id = forms.CharField(
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    payment_method = forms.ChoiceField(
        choices=PAYMENT_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    date = forms.DateField(
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    description = forms.CharField(
        max_length=500,
        required=False,
        widget=forms.Textarea(
            attrs={"class": "form-control", "rows": 2, "placeholder": "Optional notes or receipt details"}
        ),
    )
    tags = forms.CharField(
        max_length=200,
        required=False,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "Comma-separated tags (e.g. weekly, essential)"}
        ),
    )
    recurring_frequency = forms.ChoiceField(
        choices=FREQ_CHOICES,
        required=False,
        initial="none",
        widget=forms.Select(attrs={"class": "form-select"}),
    )


class CategoryForm(forms.Form):
    name = forms.CharField(
        max_length=50,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Pet Care"}),
    )
    type = forms.ChoiceField(
        choices=[("expense", "Expense"), ("income", "Income")],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    icon = forms.ChoiceField(
        choices=ICON_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    color = forms.CharField(
        max_length=20,
        initial="#4f46e5",
        widget=forms.TextInput(attrs={"class": "form-control form-control-color", "type": "color"}),
    )


class BudgetForm(forms.Form):
    month = forms.CharField(
        max_length=7,
        widget=forms.TextInput(attrs={"class": "form-control", "type": "month"}),
    )
    category_id = forms.CharField(
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    amount = forms.FloatField(
        min_value=1,
        widget=forms.NumberInput(
            attrs={"class": "form-control", "step": "0.01", "min": "1", "placeholder": "e.g. 500.00"}
        ),
    )
    alert_threshold = forms.IntegerField(
        min_value=10,
        max_value=100,
        initial=80,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": "10", "max": "100"}),
    )
    notes = forms.CharField(
        max_length=300,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Optional budget note"}),
    )


class SavingsGoalForm(forms.Form):
    title = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Emergency Fund"}),
    )
    target_amount = forms.FloatField(
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "1"}),
    )
    current_amount = forms.FloatField(
        min_value=0,
        required=False,
        initial=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0"}),
    )
    target_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    category_tag = forms.CharField(
        max_length=50,
        required=False,
        initial="Savings",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Safety Net, Travel"}),
    )
