"""One-user login. The password lives only as a scrypt hash in <data>/auth.json (never in the repo); a login sets a
signed HttpOnly cookie. With no auth file every request is refused, so a missing file fails closed.

Set or change the password (signs every session out): `python -m app.auth set-password`
"""
import getpass, hashlib, hmac, json, os, secrets, sys, time

FILE = os.path.join(os.environ.get('MENTOR_DATA', '/data'), 'auth.json')
COOKIE, DAYS = 'mentor_session', 30
MAX_FAILS, LOCK_S = 5, 15 * 60
_fails: dict[str, list[float]] = {}


def _hash(password, salt): return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


def _load():
    try: return json.load(open(FILE))
    except (FileNotFoundError, ValueError): return None


def set_password(password):
    salt = secrets.token_bytes(16)
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    fd = os.open(FILE + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump({'salt': salt.hex(), 'hash': _hash(password, salt).hex(), 'secret': secrets.token_hex(32)}, f)
    os.replace(FILE + '.tmp', FILE)


def _sign(a, exp): return hmac.new(bytes.fromhex(a['secret']), str(exp).encode(), hashlib.sha256).hexdigest()


def login(password, ip):
    """a cookie value, or None (wrong password, no password set, or the address is locked out)"""
    now = time.time()
    recent = _fails[ip] = [t for t in _fails.get(ip, []) if now - t < LOCK_S]
    a = _load()
    if not a or len(recent) >= MAX_FAILS: return None
    if not hmac.compare_digest(_hash(password, bytes.fromhex(a['salt'])).hex(), a['hash']):
        recent.append(now); return None
    exp = int(now) + DAYS * 86400
    return f'{exp}.{_sign(a, exp)}'


def valid(cookie):
    a = _load()
    if not a or not cookie or '.' not in cookie: return False
    exp, sig = cookie.split('.', 1)
    return exp.isdigit() and int(exp) > time.time() and hmac.compare_digest(sig, _sign(a, exp))


if __name__ == '__main__':
    if sys.argv[1:] != ['set-password']: sys.exit('usage: python -m app.auth set-password')
    p = getpass.getpass('New password: ')
    if len(p) < 10 or p != getpass.getpass('Again: '): sys.exit('passwords differ or shorter than 10 characters')
    set_password(p); print('password set')
