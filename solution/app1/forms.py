from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.models import User
from .models import Profile, Transaction

class SignUpForm(UserCreationForm):
    email = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"placeholder": "example@gmail.com"}),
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
    username = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"placeholder": "example@gmail.com"}),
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


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ("nickname", "currency")
        widgets = {
            "nickname": forms.TextInput(attrs={"placeholder": "Optional"}),
        }
        labels = {"currency": "Main currency"}
