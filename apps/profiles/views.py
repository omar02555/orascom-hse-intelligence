from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from apps.accounts.models import CustomUser
from apps.audit.services import log_audit_event

from .forms import ProfileUpdateForm
from .models import EngineerProfile, ManagerProfile


def _get_role_profile(user: CustomUser):
    if user.role == CustomUser.Role.HSE_ENGINEER:
        profile, _ = EngineerProfile.objects.get_or_create(user=user)
        return profile
    profile, _ = ManagerProfile.objects.get_or_create(user=user)
    return profile


@login_required
def my_profile_view(request):
    user = request.user
    profile = _get_role_profile(user)

    if request.method == "POST":
        form = ProfileUpdateForm(request.POST, request.FILES)
        if form.is_valid():
            user.full_name = form.cleaned_data["full_name"]
            user.save(update_fields=["full_name", "updated_at"])
            new_avatar = form.cleaned_data.get("profile_picture")
            if new_avatar is not None:
                profile.profile_picture.save(new_avatar.name, new_avatar, save=True)
            log_audit_event(
                action="PROFILE_UPDATED",
                actor=user,
                target_type="profile",
                target_id=str(user.id),
                request=request,
            )
            messages.success(request, "Your profile information has been updated.")
            return redirect("profiles:my_profile")
    else:
        form = ProfileUpdateForm(initial={"full_name": user.full_name})

    return render(
        request,
        "profiles/my_profile.html",
        {
            "profile_user": user,
            "profile": profile,
            "form": form,
        },
    )


@login_required
def private_avatar_view(request, user_id):
    """Serve private profile pictures strictly to the owner or an HSE Manager."""
    if not request.user.is_hse_manager and str(request.user.id) != str(user_id):
        log_audit_event(
            action="UNAUTHORIZED_AVATAR_ACCESS_DENIED",
            actor=request.user,
            target_type="user_avatar",
            target_id=str(user_id),
            request=request,
        )
        return HttpResponseForbidden("Access denied: you cannot access another user's private profile image.")

    target_user = get_object_or_404(CustomUser, id=user_id)
    profile = _get_role_profile(target_user)
    if not profile.profile_picture:
        raise Http404("Profile picture not found.")

    file_handle = profile.profile_picture.open("rb")
    return FileResponse(file_handle, content_type="image/jpeg")
