"""Sign in with ChatGPT for the local Magnesium client. No provider cookies or API keys."""
import base64
import contextlib
import fcntl
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import tempfile
import time
from urllib import error, parse, request
import uuid

ISSUER = 'https://auth.openai.com'
API = 'https://api.openai.com/v1'
REGISTER = 'dynamic_agent_client'
PLAN = 'chatgpt.tokens.use.direct'
SCOPES = 'openid profile email offline_access resource.invoke ' + PLAN
TOKEN = ISSUER + '/api/accounts/oauth/token'
RECONNECT = 'Open Account in the ChatGPT bar and reconnect this account.'
LIMIT = 'ChatGPT plan usage is unavailable or at its limit. Check usage in ChatGPT Settings.'


class Problem(ValueError):
    """Only messages safe to display to the user."""


class Reauthorize(Problem):
    pass


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def failure(code, status=0):
    if code in ('invalid_grant', 'invalid_token', 'token_expired') or status == 401:
        raise Reauthorize(RECONNECT)
    if code in ('subscription_sharing_usage_limit_exceeded', 'subscription_sharing_usage_unavailable',
                'insufficient_quota') or status == 429:
        raise Problem(LIMIT)
    if status == 403:
        raise Problem('Check ChatGPT plan access for this workspace and reconnect in Account.')
    if status == 400:
        raise Problem('ChatGPT declined this request. Check the selected account, model and attachment.')
    raise Problem('ChatGPT could not finish this request. Check your connection and try again.')


def fetch(url, bearer=None, form=None, body=None):
    headers = {'User-Agent': 'OS2121-Magnesium/0.3.0'}
    data = None
    if bearer:
        headers['Authorization'] = 'Bearer ' + bearer
    if form is not None:
        data = parse.urlencode(form).encode()
    if body is not None:
        data = json.dumps(body).encode()
        headers.update({'Content-Type': 'application/json', 'Accept': 'text/event-stream'})
    try:
        return request.build_opener(NoRedirect()).open(request.Request(url, data, headers), timeout=90)
    except error.HTTPError as e:
        code = ''
        with e, contextlib.suppress(Exception):
            details = json.loads(e.read(16384)).get('error')
            code = details.get('code') if isinstance(details, dict) else details
        failure(code, e.code)
    except (OSError, TimeoutError):
        raise Problem('OpenAI is unreachable. Check your internet connection and system clock.') from None


def document(*args, **kwargs):
    with fetch(*args, **kwargs) as response:
        return json.loads(response.read(4_000_000))


def directory():
    d = Path.home()/'.config/os2121/chatgpt'
    d.mkdir(parents=True, mode=0o700, exist_ok=True)
    if d.is_symlink() or d.stat().st_uid != os.getuid():
        raise Problem('Check ownership of your OS2121 ChatGPT account directory.')
    d.chmod(0o700)
    return d


@contextlib.contextmanager
def transaction():
    with os.fdopen(os.open(directory()/'lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), 'r+') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Problem('Finish the other ChatGPT account operation first.') from None
        yield read()


def read():
    try:
        fd = os.open(directory()/'accounts.json', os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return {'host': 'urn:uuid:' + str(uuid.uuid4()), 'profiles': {}, 'active': ''}
    with os.fdopen(fd) as f:
        return json.load(f)


def save(data):
    d = directory()
    with tempfile.NamedTemporaryFile(dir=d, mode='w', delete=False) as f:
        try:
            json.dump(data, f)
            f.flush()
            os.fsync(f.fileno())
            os.replace(f.name, d/'accounts.json')
        finally:
            Path(f.name).unlink(missing_ok=True)


def status(data=None):
    db = read() if data is None else data
    active = db['active']
    profile = db['profiles'].get(active, {})
    accounts = [{'key': k, 'name': p['label'], 'connected': bool(p.get('tokens'))}
                for k, p in db['profiles'].items()]
    return dict(installed=True, connected=bool(profile.get('tokens')), account=active,
                label=profile.get('label', ''), accounts=accounts)


def identity(token, client, nonce):
    import jwt
    try:
        header = jwt.get_unverified_header(token)
        keys = document(ISSUER + '/.well-known/jwks.json')['keys']
        key = next(k for k in keys if k['kid'] == header['kid'] and k['kty'] == 'RSA'
                   and k.get('use', 'sig') == 'sig')
        claims = jwt.decode(token, jwt.PyJWK.from_dict(key).key, algorithms=['RS256'],
                            issuer=ISSUER, audience=client, options={
                                'require': ['iss', 'sub', 'aud', 'exp', 'iat', 'nonce']})
        if (not claims['sub'] or not secrets.compare_digest(claims['nonce'], nonce)
                or claims.get('azp', client) != client):
            raise ValueError()
        return claims
    except Problem:
        raise
    except Exception:
        raise Problem('Could not verify the ChatGPT identity. Check the date and sign in again.') from None


def token_set(result, old=None):
    old = old or {}
    scopes = result.get('scope', old.get('scope', ''))
    if not {PLAN, 'resource.invoke'} <= set(scopes.split()):
        raise Reauthorize('ChatGPT plan use is not authorized. Sign in with an eligible account and allow plan usage.')
    refresh = result.get('refresh_token') or old.get('refresh_token')
    if (not refresh or not result.get('access_token') or
            result.get('token_type', 'Bearer').lower() != 'bearer' or int(result['expires_in']) <= 0):
        raise Reauthorize('A reusable ChatGPT session was not issued. Please reconnect.')
    return dict(scope=scopes, access_token=result['access_token'], refresh_token=refresh,
                id_token=old.get('id_token') or result['id_token'], expires=time.time()+int(result['expires_in']))


def authorize(db, key, launch):
    previous = db['profiles'].get(key, {})
    client = previous.get('client', REGISTER)
    state, nonce, verifier = (secrets.token_urlsafe(48) for _ in range(3))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Do not log credentials, callbacks or request paths.

        def do_GET(self):
            uri = parse.urlsplit(self.path)
            if self.headers.get('Host') != authority or uri.path != '/auth/callback' or uri.netloc:
                self.send_error(404)
                return
            try:
                values = parse.parse_qs(uri.query, max_num_fields=24)
                valid = all(len(v) == 1 for v in values.values()) and secrets.compare_digest(
                    values.get('state', [''])[0], state)
            except (ValueError, TypeError):
                valid = False
            if not valid:
                self.send_error(400)
                return
            result.update({k: v[0] for k, v in values.items()})
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'nonce-" + nonce + "'")
            self.end_headers()
            page = ('<title>OS2121</title><p>Return to the OS2121 bar to finish. You can close this window.</p>'
                    '<script nonce="' + nonce + '">history.replaceState(null,"","/");window.close()</script>')
            self.wfile.write(page.encode())

    class Listener(HTTPServer):
        def get_request(self):
            conn, addr = super().get_request()
            conn.settimeout(3)
            return conn, addr

        def handle_error(self, *args):
            pass

    with Listener(('127.0.0.1', 0), Callback) as server:
        authority = '127.0.0.1:' + str(server.server_port)
        redirect = 'http://' + authority + '/auth/callback'
        params = dict(client_id=client, ext_agent_host_id=db['host'], redirect_uri=redirect,
                      response_type='code', scope=SCOPES, resource=API, nonce=nonce, state=state,
                      code_challenge_method='S256', code_challenge=challenge)
        if client == REGISTER:
            params['agent_name_hint'] = 'OS2121 Magnesium'
        launch(ISSUER + '/api/accounts/authorize?' + parse.urlencode(params))
        server.timeout = 1
        end = time.monotonic() + 300
        while not result and time.monotonic() < end:
            server.handle_request()
    if not result:
        raise Problem('Sign-in timed out. Choose Continue with ChatGPT to try again.')
    issued = result.get('client_id', client)
    if 'error' in result or not result.get('code'):
        raise Problem('Sign-in cancelled or access denied. Check your ChatGPT account and plan permissions.')
    if issued == REGISTER or not issued or (client != REGISTER and issued != client):
        raise Problem('ChatGPT returned an unexpected registration. Please reconnect.')
    response = document(TOKEN, form=dict(grant_type='authorization_code', client_id=issued,
                        code=result['code'], code_verifier=verifier, redirect_uri=redirect, resource=API))
    claims = identity(response['id_token'], issued, nonce)
    if not key:
        key = next((k for k, p in db['profiles'].items() if p['client'] == issued), uuid.uuid4().hex)
        previous = db['profiles'].get(key, {})
    if previous and previous['subject'] != claims['sub']:
        raise Problem('This registration belongs to a different ChatGPT account.')
    tokens = token_set(response)
    label = previous.get('label') or (claims.get('email') or 'ChatGPT') + ' · ' + key[:6]
    db['profiles'][key] = dict(subject=claims['sub'], client=issued, label=label, tokens=tokens)
    db['active'] = key
    save(db)


def revoke(profile):
    refresh = profile.get('tokens', {}).get('refresh_token')
    if not refresh:
        return True
    for wait in (0, 1):
        time.sleep(wait)
        try:
            with fetch(ISSUER + '/api/accounts/oauth/revoke', form=dict(token=refresh,
                       token_type_hint='refresh_token', client_id=profile['client'])) as resp:
                if resp.status == 200:
                    return True
        except Problem:
            pass
    return False


def manage(action, key, launch):
    with transaction() as db:
        if key and key not in db['profiles']:
            raise Problem('Select an existing ChatGPT account.')
        if action == 'login':
            save(db)  # Persist the opaque host identifier before starting registration.
            authorize(db, key, launch)
        elif action == 'select' and key and db['profiles'][key].get('tokens'):
            db['active'] = key
            save(db)
        elif action == 'logout' and key and key == db['active']:
            profile = db['profiles'][key]
            confirmed = revoke(profile)
            profile.pop('tokens', None)
            save(db)
            if not confirmed:
                return 'Signed out locally. Disconnect OS2121 in ChatGPT Settings to confirm remote sign-out.'
            return 'Signed out of ChatGPT on this desktop.'
        else:
            raise Problem('Choose a valid account operation.')
        return 'Connected to ChatGPT. Send a message to begin.'


def access(key, force=False):
    with transaction() as db:
        profile = db['profiles'].get(key, {})
        tokens = profile.get('tokens')
        if not key or key != db['active'] or not tokens:
            raise Reauthorize('Continue with ChatGPT to connect this desktop.')
        if force or time.time() + 90 >= tokens['expires']:
            try:
                result = document(TOKEN, form=dict(grant_type='refresh_token', resource=API,
                                  client_id=profile['client'], refresh_token=tokens['refresh_token']))
                tokens = token_set(result, tokens)
            except Reauthorize:
                profile.pop('tokens', None)
                save(db)
                raise
            profile['tokens'] = tokens
            save(db)
        return tokens['access_token']
