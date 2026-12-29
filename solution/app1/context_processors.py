from .models import Profile


def profile(request):
    if not request.user.is_authenticated:
        return {}
    user_profile = Profile.for_user(request.user)
    return {"profile": user_profile, "currency": user_profile.currency_symbol}
