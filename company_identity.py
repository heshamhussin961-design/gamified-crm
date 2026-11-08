"""Deployment-scoped public identity and original brand assets.

Each installation owns its database, configuration and uploads. A configured
new company never falls back to the legacy installation's name, origin or logo.
"""
import os
from pathlib import Path
from urllib.parse import urlsplit


def legacy_installation():
    name=os.getenv('COMPANY_NAME', '').strip().casefold()
    return name in ('', 'al saeb', 'alsaeb', 'الصائب', 'الصائب العقارية', 'al saeb real estate') or os.getenv('COMPANY_LEGACY_SAEB', '') == '1'


def public_identity():
    legacy = legacy_installation()
    name = os.getenv('COMPANY_NAME', '').strip() or 'الصائب'
    coordinator = os.getenv('COMPANY_COORDINATOR_NAME', '').strip() or ('الصائب' if legacy else 'منسق الفريق')
    name_en = os.getenv('COMPANY_NAME_EN', '').strip() or ('AL SAEB' if legacy else name)
    coordinator_en = os.getenv('COMPANY_COORDINATOR_NAME_EN', '').strip() or ('Saeb' if legacy else 'Team coordinator')
    return {'company_name': name[:160], 'coordinator_name': coordinator[:80],
            'company_name_en': name_en[:160], 'coordinator_name_en': coordinator_en[:80],
            'industry': os.getenv('COMPANY_INDUSTRY', '').strip() or 'Real estate brokerage',
            'currency': os.getenv('COMPANY_CURRENCY', '').strip() or 'AED',
            'logo_url': '/api/company/brand-logo' if brand_file() else None}


def public_origin():
    value = os.getenv('PUBLIC_URL', '').strip().rstrip('/')
    if not value and legacy_installation():
        return 'https://al-saeb-crm.online'
    parsed = urlsplit(value)
    local = parsed.hostname in ('localhost', '127.0.0.1', '::1')
    if (parsed.scheme != 'https' and not (parsed.scheme == 'http' and local)) or not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        raise ValueError('Company public URL is not configured safely')
    return value


def brand_attachment_name():
    return 'saeb-logo.png' if legacy_installation() else 'company-logo.png'


def brand_file():
    configured = os.getenv('COMPANY_LOGO_PATH', '').strip()
    if configured:
        root = (Path(os.getenv('FILE_STORAGE_PATH', '/app/uploads')) / 'branding').resolve()
        candidate = Path(configured).resolve()
        if not candidate.is_relative_to(root) or candidate.suffix.lower() != '.png':
            raise ValueError('Company logo must be a PNG inside its own branding directory')
        if not candidate.is_file() or not 0 < candidate.stat().st_size <= 5_000_000:
            return None
        return candidate
    if legacy_installation():
        candidate = Path(__file__).parent / 'static/logo.png'
        return candidate if candidate.is_file() else None
    return None
