"""
db_client.py — Dual-database layer for AlSaeb CRM.

Architecture:
  - Supabase Cloud  → Auth only (JWT verification, user management)
  - Local PostgREST → ALL CRM data (tables + RPCs)

The `db` object exposes `.table()` and `.rpc()` with the exact same API
as the Supabase Python client (both use postgrest-py under the hood),
so the change in app.py is a mechanical find-and-replace.

Usage in app.py:
  from db_client import db, supabase_auth
  # Data queries:       db.table('leads').select('*').eq('id', x).execute()
  # RPC calls:          db.rpc('award_xp_and_coins', {...}).execute()
  # Auth verification:  supabase_auth.auth.get_user(token)
"""

import logging
import os

log = logging.getLogger(__name__)

# ─── Supabase (Auth only) ───────────────────────────────────────────
# We keep the Supabase client solely for auth operations:
#   supabase_auth.auth.get_user(token)
#   supabase_auth.auth.admin.update_user_by_id(...)
#   supabase_auth.auth.admin.create_user(...)

_SUPABASE_URL = os.getenv('SUPABASE_URL', '')
_SUPABASE_KEY = os.getenv('SUPABASE_SERVICE_KEY', '')

supabase_auth = None  # initialized lazily or by init_clients()

# ─── Local PostgREST (all data) ─────────────────────────────────────
_LOCAL_POSTGREST_URL = os.getenv('LOCAL_POSTGREST_URL', 'http://localhost:3000')

db = None  # initialized lazily or by init_clients()


class _LocalDB:
    """Thin wrapper around SyncPostgrestClient that mimics supabase.table() / supabase.rpc()."""

    def __init__(self, base_url: str):
        from postgrest import SyncPostgrestClient
        self._client = SyncPostgrestClient(base_url=base_url)

    def table(self, name: str):
        """Returns a SyncRequestBuilder — same type as supabase.table()."""
        return self._client.from_(name)

    def rpc(self, fn_name: str, params: dict | None = None):
        """Returns a SyncFilterRequestBuilder — same type as supabase.rpc()."""
        return self._client.rpc(fn_name, params or {})


def init_clients():
    """Call once at app startup (after env vars are loaded)."""
    global db, supabase_auth

    # --- Supabase (auth) ---
    if _SUPABASE_URL and _SUPABASE_KEY:
        try:
            from supabase import create_client
            supabase_auth = create_client(_SUPABASE_URL, _SUPABASE_KEY)
            log.info('Supabase auth client initialized (%s)', _SUPABASE_URL)
        except Exception as e:
            log.warning('Failed to init Supabase auth client: %s', e)
    else:
        log.warning('SUPABASE_URL / SUPABASE_SERVICE_KEY not set — auth will fail')

    # --- Local PostgREST (data) ---
    try:
        db = _LocalDB(_LOCAL_POSTGREST_URL)
        log.info('Local DB client initialized (%s)', _LOCAL_POSTGREST_URL)
    except Exception as e:
        log.error('Failed to init local DB client: %s', e)
        raise


# ─── Fallback mode ──────────────────────────────────────────────────
# If LOCAL_POSTGREST_URL is not set (dev without Docker), fall back to
# routing everything through Supabase (original behavior).

class _SupabaseFallback:
    """Wraps the Supabase client so db.table() / db.rpc() still work."""

    def __init__(self, client):
        self._client = client

    def table(self, name: str):
        return self._client.table(name)

    def rpc(self, fn_name: str, params: dict | None = None):
        return self._client.rpc(fn_name, params or {})


def init_fallback_mode():
    """Use Supabase for EVERYTHING (original behavior). For dev without local PG."""
    global db, supabase_auth
    from supabase import create_client
    client = create_client(_SUPABASE_URL, _SUPABASE_KEY)
    supabase_auth = client
    db = _SupabaseFallback(client)
    log.info('Running in FALLBACK mode — all data via Supabase (no local PG)')
