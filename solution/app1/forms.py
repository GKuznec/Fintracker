from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.models import User
from .models import Currency, Profile, Transaction

class SignUpForm(UserCreationForm):
    email = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={
            "placeholder": "example@gmail.com",
            "autocomplete": "email",
            "autofocus": True,
        }),
    )

    class Meta:
        model = User
        fields = ("email",)

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(username=email).exists():
            raise forms.ValidationError("A user with this email already exists")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data["email"]
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user


class SignInForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Incorrect email or password.",
    }

    username = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={
            "placeholder": "example@gmail.com",
            "autocomplete": "username",
            "autofocus": True,
        }),
    )

    def clean_username(self):
        return self.cleaned_data["username"].lower()

class TransactionForm(forms.ModelForm):
    class Meta:
        model = Transaction
        fields = ("kind", "title", "amount", "currency", "category", "date")
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "e.g. Groceries"}),
            "amount": forms.NumberInput(attrs={"placeholder": "0.00", "step": "0.01", "min": "0.01"}),
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }


class TransactionFilterForm(forms.Form):
    q = forms.CharField(
        label="Title", required=False, max_length=200,
        widget=forms.TextInput(attrs={"placeholder": "Search by title"}),
    )
    kind = forms.ChoiceField(
        label="Type", required=False, choices=[("", "All"), *Transaction.Kind.choices],
    )
    category = forms.ChoiceField(
        label="Category", required=False, choices=[("", "All"), *Transaction.Category.choices],
    )
    currency = forms.ChoiceField(
        label="Currency", required=False, choices=[("", "All"), *Currency.choices],
    )
    date_from = forms.DateField(
        label="From", required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    date_to = forms.DateField(
        label="To", required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )

    def clean(self):
        data = super().clean()
        start, end = data.get("date_from"), data.get("date_to")
        if start and end and start > end:
            self.add_error("date_to", "The end date must not be before the start date")
        return data


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ("nickname", "currency")
        widgets = {
            "nickname": forms.TextInput(attrs={"placeholder": "Optional"}),
        }
        labels = {"currency": "Main currency"}
