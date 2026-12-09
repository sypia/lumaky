"""Outils communs aux tests : identifiant et clé tirés du code, appels à l'API, envoi chiffré."""
import hashlib, io, json, os, random, urllib.request, urllib.parse
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

API = 'http://127.0.0.1:8099/api.php'
SITE = 'http://127.0.0.1:8098/'
ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
_cache = {}

def secrets(code):
    if code not in _cache:
        o = hashlib.pbkdf2_hmac('sha256', code.encode(), b'lumaky-v1', 200000, 64)
        _cache[code] = (o[:32].hex(), o[32:])
    return _cache[code]

def sid(code): return secrets(code)[0]

def api(action, code, **form):
    url = f'{API}?a={action}&s={sid(code)}'
    data = urllib.parse.urlencode(form).encode() if form else None
    return json.load(urllib.request.urlopen(url, data))

def creer(modes='vertical'):
    code = ''.join(random.choice(ALPHABET) for _ in range(6))
    r = api('creer', code, modes=modes)
    return code, r['admin']

def chiffrer(code, donnees):
    iv = os.urandom(12)
    return b'LMK1' + iv + AESGCM(secrets(code)[1]).encrypt(iv, donnees, None)

def dechiffrer(code, donnees):
    assert donnees[:4] == b'LMK1'
    return AESGCM(secrets(code)[1]).decrypt(donnees[4:16], donnees[16:], None)

def envoyer(code, jpeg, l=1080, h=1920):
    bd = 'zzLumaky'
    def champ(n, v): return f'--{bd}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n'.encode()
    corps = champ('l', l) + champ('h', h) + (f'--{bd}\r\nContent-Disposition: form-data; name="image"; filename="a.bin"\r\n'
             'Content-Type: application/octet-stream\r\n\r\n').encode() + chiffrer(code, jpeg) + f'\r\n--{bd}--\r\n'.encode()
    req = urllib.request.Request(f'{API}?a=envoyer&s={sid(code)}', corps, {'Content-Type': 'multipart/form-data; boundary=' + bd})
    return json.load(urllib.request.urlopen(req))['id']

def creer_par_le_site(p, modes):
    """Crée une session depuis l'accueil en cochant les modes voulus ; renvoie (code, admin)."""
    p.goto(SITE); p.wait_for_selector('#modes-creation input')
    p.evaluate("(m) => document.querySelectorAll('#modes-creation input').forEach(i => i.checked = m.includes(i.value))", modes)
    p.click('#b-creer'); p.wait_for_selector('#v-session:not([hidden])')
    return p.inner_text('#t-code').strip(), p.inner_text('#t-admin').strip()

def jpeg_blanc(l=1080, h=1920):
    from PIL import Image
    b = io.BytesIO(); Image.new('RGB', (l, h), 'white').save(b, 'JPEG'); return b.getvalue()

def image(code, pid, mini=False):
    brut = urllib.request.urlopen(f'{API}?a=image&s={sid(code)}&id={pid}' + ('&mini=1' if mini else '')).read()
    return brut, dechiffrer(code, brut)
