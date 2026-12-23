"""HTTP policy for the per-thread, local PostgREST client only."""
import logging

import httpx
from postgrest import SyncPostgrestClient
from postgrest.utils import SyncClient

log = logging.getLogger(__name__)


class _ReadSession(SyncClient):
    def send(self, request, **kwargs):
        try:
            return super().send(request, **kwargs)
        except httpx.RemoteProtocolError as exc:
            # A dead keep-alive socket can fail before a response arrives.
            # Never replay a mutation, RPC, streamed request or application error.
            if (
                request.method not in ("GET", "HEAD")
                or "/rpc/" in request.url.path
                or kwargs.get("stream")
                or "server disconnected" not in str(exc).lower()
            ):
                raise
            log.warning("PostgREST peer disconnected during a read, retrying once")
        return super().send(request, **kwargs)


class LocalPostgrestClient(SyncPostgrestClient):
    def create_session(self, base_url, headers, timeout, verify=True, proxy=None):
        return _ReadSession(
            base_url=base_url,
            headers=headers,
            timeout=timeout,
            verify=verify,
            proxy=proxy,
            follow_redirects=True,
            http2=True,
        )
