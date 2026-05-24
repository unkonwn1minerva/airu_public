"""OAuth/OIDC helpers for AIRU web login."""

from __future__ import annotations

import base64
import json
import os
import secrets
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

GOOGLE_DISCOVERY_URL = "https://accounts.google.com/.well-known/openid-configuration"
MICROSOFT_DISCOVERY_URL_TEMPLATE = "https://login.microsoftonline.com/{tenant}/v2.0/.well-known/openid-configuration"
GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_USER_URL = "https://api.github.com/user"
GITHUB_EMAILS_URL = "https://api.github.com/user/emails"
APPLE_AUTHORIZE_URL = "https://appleid.apple.com/auth/authorize"
APPLE_TOKEN_URL = "https://appleid.apple.com/auth/token"

STATE_TTL_SECONDS = max(300, int(os.getenv("AIRU_OAUTH_STATE_TTL_SECONDS", "900")))
HTTP_TIMEOUT_SECONDS = max(5, int(os.getenv("AIRU_OAUTH_HTTP_TIMEOUT_SECONDS", "15")))

_DISCOVERY_CACHE: Dict[str, Dict[str, Any]] = {}
_OAUTH_STATE_STORE: Dict[str, Dict[str, Any]] = {}


def _public_base_url(request) -> str:
    explicit = os.getenv("AIRU_PUBLIC_BASE_URL", "").strip()
    if explicit:
        return explicit.rstrip("/")
    domain = os.getenv("AIRU_DOMAIN", "").strip()
    if domain:
        if domain.startswith("http://") or domain.startswith("https://"):
            return domain.rstrip("/")
        return f"https://{domain}"
    return str(request.base_url).rstrip("/")


def _provider_env(prefix: str, name: str) -> str:
    return os.getenv(f"AIRU_{prefix}_{name}", "").strip()


def _provider_config(provider: str) -> Optional[Dict[str, Any]]:
    if provider == "google":
        client_id = _provider_env("GOOGLE", "CLIENT_ID")
        client_secret = _provider_env("GOOGLE", "CLIENT_SECRET")
        if not client_id or not client_secret:
            return None
        return {
            "id": "google",
            "label": "Google",
            "kind": "oidc",
            "discovery_url": GOOGLE_DISCOVERY_URL,
            "client_id": client_id,
            "client_secret": client_secret,
            "scopes": ["openid", "email", "profile"],
        }
    if provider == "microsoft":
        client_id = _provider_env("MICROSOFT", "CLIENT_ID")
        client_secret = _provider_env("MICROSOFT", "CLIENT_SECRET")
        if not client_id or not client_secret:
            return None
        tenant = _provider_env("MICROSOFT", "TENANT") or "common"
        return {
            "id": "microsoft",
            "label": "Microsoft",
            "kind": "oidc",
            "discovery_url": MICROSOFT_DISCOVERY_URL_TEMPLATE.format(tenant=tenant),
            "client_id": client_id,
            "client_secret": client_secret,
            "scopes": ["openid", "email", "profile"],
        }
    if provider == "github":
        client_id = _provider_env("GITHUB", "CLIENT_ID")
        client_secret = _provider_env("GITHUB", "CLIENT_SECRET")
        if not client_id or not client_secret:
            return None
        return {
            "id": "github",
            "label": "GitHub",
            "kind": "oauth2",
            "authorize_url": GITHUB_AUTHORIZE_URL,
            "token_url": GITHUB_TOKEN_URL,
            "user_url": GITHUB_USER_URL,
            "emails_url": GITHUB_EMAILS_URL,
            "client_id": client_id,
            "client_secret": client_secret,
            "scopes": ["read:user", "user:email"],
        }
    if provider == "apple":
        client_id = _provider_env("APPLE", "CLIENT_ID")
        team_id = _provider_env("APPLE", "TEAM_ID")
        key_id = _provider_env("APPLE", "KEY_ID")
        private_key = _provider_env("APPLE", "PRIVATE_KEY").replace("\\n", "\n")
        if not client_id or not team_id or not key_id or not private_key:
            return None
        return {
            "id": "apple",
            "label": "Apple",
            "kind": "apple",
            "authorize_url": APPLE_AUTHORIZE_URL,
            "token_url": APPLE_TOKEN_URL,
            "client_id": client_id,
            "team_id": team_id,
            "key_id": key_id,
            "private_key": private_key,
            "scopes": ["name", "email"],
        }
    return None


def enabled_providers() -> list[Dict[str, str]]:
    items = []
    for provider in ("google", "apple", "microsoft", "github"):
        config = _provider_config(provider)
        if config:
            items.append({"id": config["id"], "label": config["label"]})
    return items


def _generate_apple_client_secret(config: Dict[str, Any]) -> str:
    """Apple client secret은 ES256 JWT로 동적 생성한다."""
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    except ImportError as exc:
        raise RuntimeError("Apple OAuth requires the 'cryptography' package: pip install cryptography") from exc

    now = int(time.time())

    def _b64url(data: dict) -> str:
        return base64.urlsafe_b64encode(
            json.dumps(data, separators=(",", ":")).encode()
        ).rstrip(b"=").decode()

    header = {"alg": "ES256", "kid": config["key_id"]}
    payload = {
        "iss": config["team_id"],
        "iat": now,
        "exp": now + 15_777_000,
        "aud": "https://appleid.apple.com",
        "sub": config["client_id"],
    }
    unsigned = f"{_b64url(header)}.{_b64url(payload)}"
    private_key = serialization.load_pem_private_key(config["private_key"].encode(), password=None)
    signature = private_key.sign(unsigned.encode(), ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(signature)
    raw_sig = base64.urlsafe_b64encode(r.to_bytes(32, "big") + s.to_bytes(32, "big")).rstrip(b"=").decode()
    return f"{unsigned}.{raw_sig}"


def _decode_jwt_payload(token: str) -> Dict[str, Any]:
    """검증 없이 JWT payload만 디코딩한다 (Apple token endpoint에서 받은 직후 사용)."""
    try:
        parts = token.split(".")
        padded = parts[1] + "=" * (4 - len(parts[1]) % 4)
        return json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
    except Exception:
        return {}


def _http_json(url: str, *, method: str = "GET", headers: Optional[Dict[str, str]] = None, data: bytes | None = None) -> Dict[str, Any]:
    req = urllib.request.Request(url, method=method, headers=headers or {}, data=data)
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SECONDS) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _discovery_doc(url: str) -> Dict[str, Any]:
    cache = _DISCOVERY_CACHE.get(url)
    if cache and time.time() - float(cache.get("fetched_at", 0)) < 3600:
        return dict(cache["doc"])
    doc = _http_json(url)
    _DISCOVERY_CACHE[url] = {"doc": doc, "fetched_at": time.time()}
    return dict(doc)


def _callback_url(request, provider: str) -> str:
    return f"{_public_base_url(request)}/api/auth/oauth/{provider}/callback"


def _cleanup_state_store() -> None:
    now = time.time()
    for key, payload in list(_OAUTH_STATE_STORE.items()):
        if now - float(payload.get("created_at", 0)) > STATE_TTL_SECONDS:
            _OAUTH_STATE_STORE.pop(key, None)


def create_oauth_state(provider: str, request, *, return_to: str = "/") -> str:
    _cleanup_state_store()
    token = secrets.token_urlsafe(24)
    _OAUTH_STATE_STORE[token] = {
        "provider": provider,
        "created_at": time.time(),
        "return_to": return_to if return_to.startswith("/") else "/",
    }
    return token


def pop_oauth_state(state: str, provider: str) -> Dict[str, Any]:
    _cleanup_state_store()
    payload = _OAUTH_STATE_STORE.pop(state, None)
    if not payload or payload.get("provider") != provider:
        raise ValueError("invalid oauth state")
    return payload


def build_authorize_url(provider: str, request, *, return_to: str = "/") -> str:
    config = _provider_config(provider)
    if not config:
        raise ValueError("provider not configured")
    state = create_oauth_state(provider, request, return_to=return_to)
    redirect_uri = _callback_url(request, provider)

    if config["kind"] == "apple":
        params = {
            "client_id": config["client_id"],
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "response_mode": "query",
            "scope": " ".join(config["scopes"]),
            "state": state,
        }
        return f"{config['authorize_url']}?{urllib.parse.urlencode(params)}"

    if config["kind"] == "oidc":
        discovery = _discovery_doc(config["discovery_url"])
        params = {
            "client_id": config["client_id"],
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(config["scopes"]),
            "state": state,
            "prompt": "select_account",
        }
        return f"{discovery['authorization_endpoint']}?{urllib.parse.urlencode(params)}"

    params = {
        "client_id": config["client_id"],
        "redirect_uri": redirect_uri,
        "scope": " ".join(config["scopes"]),
        "state": state,
        "allow_signup": "true",
    }
    return f"{config['authorize_url']}?{urllib.parse.urlencode(params)}"


def _post_form(url: str, payload: Dict[str, str], *, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    data = urllib.parse.urlencode(payload).encode("utf-8")
    final_headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if headers:
        final_headers.update(headers)
    return _http_json(url, method="POST", headers=final_headers, data=data)


def _get_json(url: str, access_token: str, *, headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    final_headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    }
    if headers:
        final_headers.update(headers)
    return _http_json(url, headers=final_headers)


def _github_profile(config: Dict[str, Any], access_token: str) -> Dict[str, Any]:
    profile = _get_json(
        config["user_url"],
        access_token,
        headers={"X-GitHub-Api-Version": "2022-11-28"},
    )
    emails = _get_json(
        config["emails_url"],
        access_token,
        headers={"X-GitHub-Api-Version": "2022-11-28"},
    )
    email = ""
    verified = False
    if isinstance(emails, list):
        primary = None
        for item in emails:
            if isinstance(item, dict) and item.get("primary") and item.get("verified"):
                primary = item
                break
        if not primary:
            for item in emails:
                if isinstance(item, dict) and item.get("verified"):
                    primary = item
                    break
        if isinstance(primary, dict):
            email = str(primary.get("email") or "").strip()
            verified = bool(primary.get("verified"))
    return {
        "provider": "github",
        "subject": str(profile.get("id") or ""),
        "email": email,
        "email_verified": verified,
        "display_name": str(profile.get("name") or profile.get("login") or "GitHub User").strip(),
        "raw": profile,
    }


def _oidc_profile(provider: str, config: Dict[str, Any], access_token: str) -> Dict[str, Any]:
    discovery = _discovery_doc(config["discovery_url"])
    info = _get_json(discovery["userinfo_endpoint"], access_token)
    email = str(info.get("email") or info.get("preferred_username") or "").strip()
    verified = bool(info.get("email_verified")) if "email_verified" in info else ("@" in email)
    display_name = str(info.get("name") or info.get("given_name") or email or config["label"]).strip()
    return {
        "provider": provider,
        "subject": str(info.get("sub") or ""),
        "email": email,
        "email_verified": verified,
        "display_name": display_name,
        "raw": info,
    }


def finish_oauth_login(provider: str, request) -> Dict[str, Any]:
    config = _provider_config(provider)
    if not config:
        raise ValueError("provider not configured")

    query = request.query_params
    state = str(query.get("state") or "")
    code = str(query.get("code") or "")
    oauth_error = str(query.get("error") or "").strip()
    if oauth_error:
        raise ValueError(oauth_error)
    if not state or not code:
        raise ValueError("missing oauth code or state")

    state_payload = pop_oauth_state(state, provider)
    redirect_uri = _callback_url(request, provider)

    if config["kind"] == "apple":
        client_secret = _generate_apple_client_secret(config)
        token = _post_form(
            config["token_url"],
            {
                "client_id": config["client_id"],
                "client_secret": client_secret,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            },
        )
        id_token = str(token.get("id_token") or "")
        if not id_token:
            raise ValueError("missing id_token from Apple")
        claims = _decode_jwt_payload(id_token)
        email = str(claims.get("email") or "").strip()
        sub = str(claims.get("sub") or "").strip()
        email_verified = bool(claims.get("email_verified", True))
        profile = {
            "provider": "apple",
            "subject": sub,
            "email": email,
            "email_verified": email_verified,
            "display_name": email.split("@")[0] if email else "Apple User",
            "raw": claims,
        }
    elif config["kind"] == "oidc":
        discovery = _discovery_doc(config["discovery_url"])
        token = _post_form(
            discovery["token_endpoint"],
            {
                "client_id": config["client_id"],
                "client_secret": config["client_secret"],
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
            },
        )
        access_token = str(token.get("access_token") or "")
        if not access_token:
            raise ValueError("missing access token from provider")
        profile = _oidc_profile(provider, config, access_token)
    else:
        token = _post_form(
            config["token_url"],
            {
                "client_id": config["client_id"],
                "client_secret": config["client_secret"],
                "code": code,
                "redirect_uri": redirect_uri,
            },
            headers={"Accept": "application/json"},
        )
        access_token = str(token.get("access_token") or "")
        if not access_token:
            raise ValueError("missing access token from provider")
        profile = _github_profile(config, access_token)

    profile["return_to"] = state_payload.get("return_to", "/")
    return profile
