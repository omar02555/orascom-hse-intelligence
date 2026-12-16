from django.http import JsonResponse
from django.shortcuts import render

from apps.accounts.permissions import manager_required

from .services import compute_corporate_kpis, compute_ten_charts_payload


@manager_required
def analytics_index_view(request):
    kpis = compute_corporate_kpis(request.GET)
    return render(request, "analytics/index.html", {"kpis": kpis})


@manager_required
def charts_data_json_view(request):
    return JsonResponse(compute_ten_charts_payload(request.GET))
