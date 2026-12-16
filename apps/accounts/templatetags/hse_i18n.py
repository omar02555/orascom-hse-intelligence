"""Bilingual template tags for EN/AR rendering."""

from __future__ import annotations

from django import template

from apps.accounts.i18n import get_request_language, translate_text

register = template.Library()


@register.simple_tag(takes_context=True)
def tr(context, text: str) -> str:
    lang = context.get("current_lang")
    if not lang:
        lang = get_request_language(context.get("request"))
    return translate_text(str(text), lang)


@register.filter
def tr_val(value, lang: str = "en") -> str:
    return translate_text(str(value), lang)
