from django.shortcuts import render

from apps.accounts.permissions import leadership_required

from .models import StandardsReference


@leadership_required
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
