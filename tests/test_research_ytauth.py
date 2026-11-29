"""``yt-auth``: the installed-app loopback OAuth flow with PKCE, the per-person token file, the access token
refresh and the status, with a fake browser (a local GET to the loopback server) and a fake token endpoint.
No call leaves this Mac."""

import contextlib
import io
import os
import stat
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

from cf.research import cli, env, ytauth
from cf.research import store as st

SECRET_REFRESH = "1//refresh-SECRET-value"
SECRET_ACCESS = "ya29.access-SECRET-value"


class FakeToken:
    def __init__(self, refresh=SECRET_REFRESH):
        self.refresh = refresh
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, url, form):
        self.calls.append((url, dict(form)))
        out = {"access_token": SECRET_ACCESS, "expires_in": 3599, "token_type": "Bearer",
               "scope": " ".join(ytauth.SCOPES)}
        if form["grant_type"] == "authorization_code" and self.refresh:
            out["refresh_token"] = self.refresh
        return out


def whoami(store, token):
    assert token == SECRET_ACCESS
    return {"items": [{"id": "UCown", "snippet": {"title": "Own channel"}}]}


def browser(state_override=None, error=None):
    """Open the auth URL like a browser that the user already approved: GET the redirect with a code."""
    def open_url(url):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        redirect = q["redirect_uri"][0]
        params = {"error": error} if error else {"code": "4/auth-code", "state": state_override or q["state"][0]}

        def go():
            with contextlib.suppress(Exception):
                urllib.request.urlopen(f"{redirect}?{urllib.parse.urlencode(params)}", timeout=5).read()
        threading.Thread(target=go, daemon=True).start()
        return True
    return open_url


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.token_file = Path(self.tmp.name) / "youtube-oauth-tester.env"
        self.env = mock.patch.dict(os.environ, {
            "CF_YT_TOKEN_FILE": str(self.token_file), "CF_PERSON": "tester",
            env.YT_CLIENT_ID_VAR: "123-abc.apps.googleusercontent.com", env.YT_CLIENT_SECRET_VAR: "GOCSPX-secret"})
        self.env.start()
        os.environ.pop(ytauth.REFRESH_VAR, None)
        ytauth.reset_cache()
        self.store = st.open_store(Path(self.tmp.name) / "factory.db", create=True)

    def tearDown(self):
        self.store.close()
        self.env.stop()
        ytauth.reset_cache()
        self.tmp.cleanup()


class UrlTest(Base):
    def test_auth_url_asks_offline_access_with_pkce_on_a_loopback_redirect(self):
        url = ytauth.auth_url("cid", "http://127.0.0.1:5555/", "st8", "chal")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        self.assertTrue(url.startswith(ytauth.AUTH_URL))
        self.assertEqual(q["scope"][0].split(), list(ytauth.SCOPES))
        self.assertEqual((q["access_type"][0], q["prompt"][0], q["code_challenge_method"][0], q["response_type"][0]),
                         ("offline", "consent", "S256", "code"))
        self.assertEqual(q["redirect_uri"][0], "http://127.0.0.1:5555/")

    def test_pkce_challenge_is_the_s256_of_the_verifier(self):
        import base64
        import hashlib
        v, c = ytauth.pkce_pair()
        self.assertGreaterEqual(len(v), 43)
        want = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(c, want)

    def test_the_token_file_is_per_person_next_to_secrets_env(self):
        with mock.patch.dict(os.environ, {"CF_SECRETS_FILE": "/srv/share/secrets.env", "CF_PERSON": "nastya"}):
            os.environ.pop("CF_YT_TOKEN_FILE")
            self.assertEqual(env.yt_token_path(), Path("/srv/share/youtube-oauth-nastya.env"))


class LoginTest(Base):
    def test_login_writes_the_refresh_token_file_mode_600(self):
        post = FakeToken()
        shown = []
        r = ytauth.login(self.store, open_url=browser(), show=shown.append, post=post, whoami=whoami, timeout_s=10)
        self.assertEqual((r.channel_id, r.channel_title, Path(r.path)), ("UCown", "Own channel", self.token_file))
        text = self.token_file.read_text()
        self.assertIn(f"{ytauth.REFRESH_VAR}={SECRET_REFRESH}", text)
        self.assertIn("YOUTUBE_OAUTH_CHANNEL_ID=UCown", text)
        self.assertEqual(stat.S_IMODE(self.token_file.stat().st_mode), 0o600)
        exchange = post.calls[0][1]
        self.assertEqual((exchange["grant_type"], exchange["code"]), ("authorization_code", "4/auth-code"))
        self.assertTrue(exchange["code_verifier"])
        self.assertEqual(len(shown), 1)  # the URL, for a browser that does not open by itself

    def test_a_wrong_state_is_refused(self):
        with self.assertRaises(ytauth.AuthError) as cm:
            ytauth.login(self.store, open_url=browser(state_override="forged"), show=lambda u: None,
                         post=FakeToken(), whoami=whoami, timeout_s=10)
        self.assertIn("state", str(cm.exception))
        self.assertFalse(self.token_file.exists())

    def test_a_denied_consent_is_refused(self):
        with self.assertRaises(ytauth.AuthError) as cm:
            ytauth.login(self.store, open_url=browser(error="access_denied"), show=lambda u: None,
                         post=FakeToken(), whoami=whoami, timeout_s=10)
        self.assertIn("access_denied", str(cm.exception))

    def test_no_refresh_token_says_how_to_get_one(self):
        with self.assertRaises(ytauth.AuthError) as cm:
            ytauth.login(self.store, open_url=browser(), show=lambda u: None, post=FakeToken(refresh=None),
                         whoami=whoami, timeout_s=10)
        self.assertIn("permissions", str(cm.exception))

    def test_no_client_says_where_to_put_it(self):
        os.environ.pop(env.YT_CLIENT_ID_VAR)
        with self.assertRaises(ytauth.AuthError) as cm:
            ytauth.login(self.store, open_url=browser(), show=lambda u: None, post=FakeToken(), whoami=whoami)
        self.assertIn(env.YT_CLIENT_ID_VAR, str(cm.exception))
        self.assertIn("shared-setup", str(cm.exception))


class RefreshTest(Base):
    def setUp(self):
        super().setUp()
        self.token_file.write_text(f"{ytauth.REFRESH_VAR}={SECRET_REFRESH}\nYOUTUBE_OAUTH_CHANNEL_ID=UCown\n")

    def test_access_token_refreshes_once_and_caches(self):
        post = FakeToken()
        self.assertEqual(ytauth.access_token(post=post), SECRET_ACCESS)
        self.assertEqual(ytauth.access_token(post=post), SECRET_ACCESS)
        self.assertEqual(len(post.calls), 1)
        form = post.calls[0][1]
        self.assertEqual((form["grant_type"], form["refresh_token"]), ("refresh_token", SECRET_REFRESH))

    def test_a_revoked_token_says_run_yt_auth(self):
        def post(url, form):
            raise ytauth.AuthError("token endpoint: HTTP 400: invalid_grant")
        with self.assertRaises(ytauth.AuthError) as cm:
            ytauth.access_token(post=post)
        self.assertIn("yt-auth", str(cm.exception))

    def test_status_cli_never_prints_a_secret(self):
        out = io.StringIO()
        with mock.patch.object(ytauth, "http_post", FakeToken()), mock.patch.object(ytauth, "whoami_http", whoami), \
                contextlib.redirect_stdout(out):
            code = cli.main(["yt-auth", "--status", "--db", str(self.store.path)])
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn("UCown", text)
        for secret in (SECRET_REFRESH, SECRET_ACCESS, "GOCSPX-secret"):
            self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
