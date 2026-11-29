"""OAuth of the channel owner for the YouTube Analytics and Reporting APIs: the installed-app loopback flow with PKCE,
standard library only.

The API key reads public data only; Analytics (retention, watch time) and Reporting (impressions, CTR) need the
owner's consent. The OAuth client (type "Desktop app", in the Cloud project of the API key) is shared in
``secrets.env`` (``YOUTUBE_OAUTH_CLIENT_ID``, ``YOUTUBE_OAUTH_CLIENT_SECRET``). ``login`` listens on
``127.0.0.1:<port>``, opens Google's consent page for ``SCOPES``, takes the code from the redirect (checking
``state``), exchanges it with the PKCE verifier, reads the channel the token belongs to and writes the refresh
token and that channel id into the person's own token file (``env.yt_token_path``: ``youtube-oauth-<CF_PERSON>.env``
next to ``secrets.env``, mode 600). ``access_token`` refreshes an access token from it, cached for its lifetime in
this process. ``status`` checks the token works. Tokens are never printed or logged; errors name the endpoint and
Google's error code only.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import asdict, dataclass, field
from typing import Callable

from cf.research import env, quota
from cf.research.store import Store

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels"
# reports.query needs youtube.readonly next to yt-analytics.readonly (Google, 2026); Reporting needs the latter.
SCOPES = ("https://www.googleapis.com/auth/yt-analytics.readonly",
          "https://www.googleapis.com/auth/youtube.readonly")
REFRESH_VAR = "YOUTUBE_OAUTH_REFRESH_TOKEN"
CHANNEL_VAR = "YOUTUBE_OAUTH_CHANNEL_ID"
LOGIN_HELP = ("run `python -m cf.research yt-auth` and log in as the channel owner "
              "(docs/shared-setup.md, YouTube Analytics)")
TIMEOUT_S = 30
LOGIN_TIMEOUT_S = 300

Post = Callable[[str, dict], dict]
WhoAmI = Callable[[Store, str], dict]

_cache: dict[str, tuple[str, float]] = {}  # refresh token -> (access token, expiry epoch)


class AuthError(Exception):
    """No OAuth client or token, a refused login or a failed token call; the message says what to do."""


@dataclass(frozen=True)
class LoginResult:
    path: str
    channel_id: str
    channel_title: str | None
    scopes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class TokenStatus:
    path: str
    present: bool
    valid: bool
    channel_id: str | None = None
    channel_title: str | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def reset_cache() -> None:
    _cache.clear()


def http_post(url: str, form: dict) -> dict:
    """POST ``form`` url-encoded; the JSON answer. An HTTP error keeps only Google's error code and text."""
    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
            msg = str(body.get("error")) + (f": {body['error_description']}" if body.get("error_description") else "")
        except (ValueError, AttributeError):
            msg = str(exc.reason)
        raise AuthError(f"token endpoint: HTTP {exc.code}: {msg}") from None
    except urllib.error.URLError as exc:
        raise AuthError(f"cannot reach the Google token endpoint: {exc.reason}") from None


def whoami_http(store: Store, token: str) -> dict:
    """``channels.list?mine=true`` with the access token (1 unit of the Data API quota)."""
    quota.charge(store, "channels.list")
    req = urllib.request.Request(f"{CHANNELS_URL}?part=snippet&mine=true",
                                 headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise AuthError(f"channels.list (mine): HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        raise AuthError(f"cannot reach the YouTube API: {exc.reason}") from None


def client() -> tuple[str, str]:
    cid, secret = env.value(env.YT_CLIENT_ID_VAR), env.value(env.YT_CLIENT_SECRET_VAR)
    if not cid or not secret:
        raise AuthError(env.YT_CLIENT_HELP)
    return cid, secret


def pkce_pair() -> tuple[str, str]:
    """A PKCE ``(code_verifier, code_challenge)`` pair, S256."""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def auth_url(client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    """Google's consent page for ``SCOPES`` with offline access (a refresh token) and the PKCE challenge."""
    return AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": " ".join(SCOPES),
        "access_type": "offline", "prompt": "consent", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})


def _wait_for_redirect(server: http.server.HTTPServer, got: dict, timeout_s: float) -> None:
    deadline = time.monotonic() + timeout_s
    server.timeout = 0.5
    while not got and time.monotonic() < deadline:
        server.handle_request()


def login(store: Store, *, port: int = 0, open_url: Callable[[str], object] | None = None,
          show: Callable[[str], None] | None = None, post: Post | None = None, whoami: WhoAmI | None = None,
          timeout_s: float = LOGIN_TIMEOUT_S) -> LoginResult:
    """The loopback login (module docstring). ``show`` gets the consent URL (default: stderr) before ``open_url``
    (default: the browser) opens it; ``post`` and ``whoami`` replace the token endpoint and ``channels.list``."""
    post = post or http_post
    whoami = whoami or whoami_http
    show = show or (lambda u: print(f"Open this link if the browser did not: {u}", file=sys.stderr))
    open_url = open_url or webbrowser.open
    cid, secret = client()
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(16)
    got: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (http.server's name)
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" not in q and "error" not in q:
                self.send_response(404)
                self.end_headers()
                return
            got.update({k: v[0] for k, v in q.items()})
            body = "<html><body><p>Done: close this tab and go back to the terminal.</p></body></html>".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # the query holds the code: never log it
            pass

    server = http.server.HTTPServer(("127.0.0.1", port), Handler)
    try:
        redirect = f"http://127.0.0.1:{server.server_address[1]}/"
        url = auth_url(cid, redirect, state, challenge)
        show(url)
        open_url(url)
        _wait_for_redirect(server, got, timeout_s)
    finally:
        server.server_close()
    if not got:
        raise AuthError(f"no answer from the browser within {int(timeout_s)} s; run yt-auth again")
    if "error" in got:
        raise AuthError(f"Google refused the login: {got['error']}")
    if got.get("state") != state:
        raise AuthError("the answer's state does not match this login (another tab or an old link); "
                        "run yt-auth again")
    tok = post(TOKEN_URL, {"code": got["code"], "client_id": cid, "client_secret": secret,
                           "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier})
    refresh = tok.get("refresh_token")
    if not refresh:
        raise AuthError("Google returned no refresh token (the account had granted access before); remove the app "
                        "at https://myaccount.google.com/permissions and run yt-auth again")
    granted = (tok.get("scope") or "").split()
    missing = [s for s in SCOPES if s not in granted]
    if missing:
        raise AuthError(f"the login did not grant {', '.join(missing)}; run yt-auth again and tick every permission")
    items = (whoami(store, tok["access_token"]) or {}).get("items") or []
    if not items:
        raise AuthError("this Google account has no YouTube channel; log in as the channel owner (on a Brand "
                        "account, pick the channel when Google asks)")
    ch = items[0]
    path = env.yt_token_path()
    env.set_value(REFRESH_VAR, refresh, path)
    env.set_value(CHANNEL_VAR, ch["id"], path)
    reset_cache()
    if tok.get("access_token"):
        _cache[refresh] = (tok["access_token"], time.time() + float(tok.get("expires_in") or 0))
    return LoginResult(str(path), ch["id"], (ch.get("snippet") or {}).get("title"), granted)


def refresh_token() -> str | None:
    """The shell's ``YOUTUBE_OAUTH_REFRESH_TOKEN``, else the person's token file's; None when absent."""
    return os.environ.get(REFRESH_VAR) or env.read_file(env.yt_token_path()).get(REFRESH_VAR) or None


def access_token(*, post: Post | None = None) -> str:
    """A valid access token from the refresh token (cached until a minute before it expires)."""
    rt = refresh_token()
    if not rt:
        raise AuthError(f"no YouTube OAuth token in {env.yt_token_path()}; {LOGIN_HELP}")
    hit = _cache.get(rt)
    if hit and hit[1] > time.time() + 60:
        return hit[0]
    cid, secret = client()
    try:
        tok = (post or http_post)(TOKEN_URL, {"grant_type": "refresh_token", "refresh_token": rt,
                                              "client_id": cid, "client_secret": secret})
    except AuthError as exc:
        raise AuthError(f"{exc}; the token is revoked or expired: {LOGIN_HELP}") from None
    if not tok.get("access_token"):
        raise AuthError(f"the token endpoint gave no access token; {LOGIN_HELP}")
    _cache[rt] = (tok["access_token"], time.time() + float(tok.get("expires_in") or 0))
    return tok["access_token"]


def status(store: Store, *, post: Post | None = None, whoami: WhoAmI | None = None) -> TokenStatus:
    """Whether the person's token gives an access token, and the channel it belongs to."""
    path = str(env.yt_token_path())
    if not refresh_token():
        return TokenStatus(path, False, False, error=f"no token; {LOGIN_HELP}")
    try:
        token = access_token(post=post or http_post)
        items = ((whoami or whoami_http)(store, token) or {}).get("items") or []
    except (AuthError, quota.QuotaExceeded) as exc:
        return TokenStatus(path, True, False, error=str(exc))
    ch = items[0] if items else {}
    return TokenStatus(path, True, bool(items), ch.get("id"), (ch.get("snippet") or {}).get("title"),
                       None if items else "the token works but the account has no channel")
