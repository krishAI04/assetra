from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def initials(value):
    parts = [part for part in str(value).split() if part]
    return "".join(part[0].upper() for part in parts[:2]) or "A"


@register.filter
def money(value):
    """Rupees with Indian grouping: 28500000 -> ₹2,85,00,000"""
    rupees = str(abs(round(Decimal(value or 0))))
    head, tail = rupees[:-3], rupees[-3:]
    groups = [tail]
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return f"{'-' if Decimal(value or 0) < 0 else ''}₹{','.join(groups)}"


@register.filter
def status_class(value):
    mapping = {
        "active": "badge-success",
        "deceased": "badge-danger",
        "estate_processing": "badge-warning",
        "closed": "badge-neutral",
        "pending": "badge-warning",
        "approved": "badge-success",
        "rejected": "badge-danger",
        "admin": "badge-primary",
        "lawyer": "badge-info",
        "intern": "badge-neutral",
    }
    return mapping.get(str(value), "badge-neutral")


@register.filter
def yes_no_label(value):
    return "Yes" if value else "No"
