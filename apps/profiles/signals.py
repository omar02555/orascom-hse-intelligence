from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.accounts.models import CustomUser

from .models import EngineerProfile, ManagerProfile


@receiver(post_save, sender=CustomUser)
def ensure_role_profile(sender, instance: CustomUser, created: bool, **kwargs):
    if instance.role == CustomUser.Role.HSE_ENGINEER:
        EngineerProfile.objects.get_or_create(user=instance)
    elif instance.role == CustomUser.Role.HSE_MANAGER:
        ManagerProfile.objects.get_or_create(user=instance)
