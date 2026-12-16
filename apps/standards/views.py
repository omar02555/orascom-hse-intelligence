from django.shortcuts import render

from apps.accounts.permissions import manager_required

from .models import StandardsReference


@manager_required
def standards_index_view(request):
    authority = request.GET.get("authority", "").strip()
    refs = StandardsReference.objects.prefetch_related("clauses").all()
    if authority:
        refs = refs.filter(authority=authority)
    return render(
        request,
        "standards/index.html",
        {
            "standards": refs,
            "authorities": StandardsReference.Authority.choices,
            "selected_authority": authority,
        },
    )
