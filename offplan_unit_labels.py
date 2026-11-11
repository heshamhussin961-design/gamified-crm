"""Translate descriptive unit captions without changing source unit references."""
import re


def unit_caption(value):
    if not isinstance(value, str):
        return None
    text = value.strip()
    match = re.fullmatch(r'(\d+(?:[.,]\d+)?)\s*BR(?:\s+(Typical(?:\s+Unit)?|Type\s+([A-Z0-9][A-Z0-9 .-]*)))?', text, re.I)
    if match:
        number, suffix, kind = match.groups()
        label = number + (' غرفة نوم' if number == '1' else ' غرف نوم')
        if suffix:
            label += ' — ' + ('وحدة نموذجية' if suffix.lower().startswith('typical') else 'النوع ' + kind)
        return label
    match = re.fullmatch(r'Studio(?:\s+(Typical(?:\s+Unit)?|Type\s+([A-Z0-9][A-Z0-9 .-]*)))?', text, re.I)
    if match:
        suffix, kind = match.groups()
        return 'استوديو' + ((' — وحدة نموذجية' if suffix.lower().startswith('typical') else ' — النوع ' + kind) if suffix else '')
    match = re.fullmatch(r'(Office|Shop|Retail|Unit|Sky Villa)\s*-?\s*(\d+)(\s+Typical(?:\s+Unit)?)?', text, re.I)
    if match:
        label, number, typical = match.groups()
        return {'office':'مكتب','shop':'محل','retail':'وحدة تجارية','unit':'وحدة','sky villa':'سكاي فيلا'}[label.lower()] + ' ' + number + (' — وحدة نموذجية' if typical else '')
    return None
