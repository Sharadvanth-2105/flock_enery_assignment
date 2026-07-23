from __future__ import annotations

import hashlib
import hmac
import logging
import time
from threading import Lock
from typing import Any, Optional

import httpx

from .config import (
    HTTP_TIMEOUT,
    PORTAL_BASE_URL,
    PORTAL_EMAIL,
    PORTAL_PASSWORD,
)

logger = logging.getLogger(__name__)


class PortalError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


class UrjaPortalClient:
    def __init__(
        self,
        base_url: str = PORTAL_BASE_URL,
        email: str = PORTAL_EMAIL,
        password: str = PORTAL_PASSWORD,
        timeout: float = HTTP_TIMEOUT,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.email = email
        self.password = password
        self._lock = Lock()
        self._authenticated = False
        self._signing_secret: Optional[str] = None

        self._client = httpx.Client(
            timeout=timeout,
            follow_redirects=False,
            headers={"User-Agent": "UrjaOpsAPIService/1.0"},
        )

    def _login(self) -> None:
        url = f"{self.base_url}/login"
        resp = self._client.post(
            url,
            data={"email": self.email, "password": self.password},
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": self.base_url,
                "Referer": url,
            },
        )
        if resp.status_code not in (200, 302, 303):
            raise PortalError(resp.status_code, f"Login failed: {resp.text[:200]}")

        has_session = any(
            "session_token" in c.name for c in self._client.cookies.jar
        )
        if not has_session:
            raise PortalError(401, "Login succeeded but no session cookie was set.")

        self._authenticated = True
        self._signing_secret = None
        logger.info("Logged in to Urja portal successfully.")

    def _ensure_authenticated(self) -> None:
        if not self._authenticated:
            self._login()

    def _is_login_redirect(self, resp: httpx.Response) -> bool:
        if resp.status_code in (301, 302, 303, 307, 308):
            return "/login" in resp.headers.get("location", "")
        return False

    def _get(self, path: str, **kwargs) -> httpx.Response:
        with self._lock:
            self._ensure_authenticated()
            url = f"{self.base_url}{path}"
            resp = self._client.get(url, **kwargs)

            if resp.status_code == 401 or self._is_login_redirect(resp):
                logger.warning("Session expired, logging in again...")
                self._authenticated = False
                self._login()
                resp = self._client.get(url, **kwargs)

            if resp.status_code not in (200, 201):
                raise PortalError(resp.status_code, f"Portal returned error on GET {path}: {resp.text[:200]}")

            return resp

    def _get_signing_secret(self) -> str:
        if self._signing_secret:
            return self._signing_secret
        resp = self._get("/portal/keys")
        self._signing_secret = resp.json()["data"]["signingSecret"]
        return self._signing_secret

    @staticmethod
    def _sign_request(method: str, path: str, query_string: str, secret: str) -> tuple[str, str]:
        timestamp = str(int(time.time()))
        message = "\n".join([method, path, query_string, timestamp]).encode("utf-8")
        signature = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
        return timestamp, signature

    def search_meters(self, q: str = "", page: int = 1) -> dict[str, Any]:
        import urllib.parse
        qs = f"q={urllib.parse.quote(q)}&page={page}"
        return self._get(f"/portal/meters/search?{qs}").json()

    def get_meter_detail(self, meter_id: str) -> dict[str, Any]:
        resp = self._get(
            f"/meters/{meter_id}/__data.json",
            headers={"x-sveltekit-invalidated": "01"},
        )
        return self._parse_svelte_data(resp.json(), meter_id)

    def _parse_svelte_data(self, envelope: dict, meter_id: str) -> dict[str, Any]:
        try:
            nodes = envelope.get("nodes", [])
            node2 = nodes[2] if len(nodes) > 2 else None
            if not node2 or node2.get("type") != "data":
                return {"meterId": meter_id}

            raw = node2["data"]
            top_map: dict = raw[0]
            values: list = raw

            def val(idx):
                return values[idx] if isinstance(idx, int) and idx < len(values) else idx

            detail_idx = top_map.get("detail")
            hierarchy_idx = top_map.get("hierarchy")
            hierarchy_map: dict = val(hierarchy_idx) if hierarchy_idx is not None else {}

            result = {"meterId": val(top_map.get("meterId", meter_id)), "detail": {}, "hierarchy": {}}

            if detail_idx is not None:
                detail_obj = val(detail_idx)
                data_list_idx = detail_obj.get("data") if isinstance(detail_obj, dict) else None
                if data_list_idx is not None:
                    params = val(data_list_idx)
                    for param_idx in (params if isinstance(params, list) else []):
                        p = val(param_idx)
                        if isinstance(p, dict):
                            pname_idx = p.get("parameterName")
                            pval_idx = p.get("parameterValue")
                            if pname_idx is not None:
                                result["detail"][val(pname_idx)] = val(pval_idx)

            if isinstance(hierarchy_map, dict):
                for k, v_idx in hierarchy_map.items():
                    result["hierarchy"][k] = val(v_idx)

            return result
        except Exception as exc:
            logger.warning("Couldn't parse SvelteKit data for %s: %s", meter_id, exc)
            return {"meterId": meter_id}

    def get_meter_energy(self, meter_id: str) -> dict[str, Any]:
        return self._get(f"/portal/meters/{meter_id}/energy").json()

    def get_meter_geo(self, meter_id: str) -> dict[str, Any]:
        return self._get(f"/portal/meters/{meter_id}/geo").json()

    def list_transformers(self, page: int = 1) -> dict[str, Any]:
        return self._get(f"/portal/dts?page={page}").json()

    def bulk_export(self) -> dict[str, Any]:
        secret = self._get_signing_secret()
        path = "/portal/export"
        query_string = "page=1"
        timestamp, signature = self._sign_request("GET", path, query_string, secret)

        return self._get(
            f"{path}?{query_string}",
            headers={"x-timestamp": timestamp, "x-signature": signature},
        ).json()

    def close(self) -> None:
        self._client.close()
