"""Effacement automatique des sessions 48 h après leur création.
Lancer tests/serveurs.sh d'abord. python3 tests/test_expiration.py"""
import json, os, sys, time, urllib.error
sys.path.insert(0, os.path.dirname(__file__)); import outils
from playwright.sync_api import sync_playwright
DOSSIER = os.path.join(os.environ.get('TMPDIR', '/tmp'), 'lumaky-php/data/sessions')
res = []
def ok(c, q): res.append(('OK ' if c else 'ÉCHEC ') + q)
def vieillir(code):
    f = os.path.join(DOSSIER, outils.sid(code), 'session.json'); d = json.load(open(f))
    d['expire'] = int(time.time()) - 5; json.dump(d, open(f, 'w'))
def existe(code): return os.path.isdir(os.path.join(DOSSIER, outils.sid(code)))
def introuvable(code):
    try: outils.api('session', code); return False
    except urllib.error.HTTPError as e: return e.code == 404

a, _ = outils.creer(); outils.envoyer(a, outils.jpeg_blanc())
s = outils.api('session', a)
ok(abs(s['expire'] - time.time() - 48 * 3600) < 60, 'expiration prévue 48 h après la création')
# 1. Une session expirée est effacée dès qu'on la demande
vieillir(a)
ok(introuvable(a) and not existe(a), 'session expirée : introuvable et effacée (photos comprises)')
# 2. Les autres sessions expirées sont effacées par le nettoyage périodique
b, _ = outils.creer(); outils.envoyer(b, outils.jpeg_blanc()); c, _ = outils.creer()
vieillir(b)
os.utime(os.path.join(DOSSIER, '.nettoyage'), (time.time() - 3600, time.time() - 3600))
outils.api('session', c)
ok(not existe(b) and existe(c), 'nettoyage : session expirée effacée, session active gardée')
# 3. Le nettoyage ne tourne pas à chaque requête
d, _ = outils.creer(); vieillir(d); outils.api('session', c)
ok(existe(d), 'nettoyage limité à une fois toutes les 10 minutes')
ok(introuvable(d) and not existe(d), '… mais la session expirée reste inaccessible')
# 4. Affichage de la date sur le site
with sync_playwright() as pw:
    nav = pw.chromium.launch(); p = nav.new_page()
    p.add_init_script(f"localStorage.setItem('lumaky.api.v1','{outils.API}');localStorage.setItem('lumaky.validation.v1','1')")
    p.goto(f'{outils.SITE}#s={c}'); p.wait_for_function("document.getElementById('t-expire').textContent.length > 0")
    t = p.inner_text('#t-expire'); ok('Effacement automatique le' in t, f'date affichée sur la session ({t})')
    nav.close()
print('\n'.join(res)); e = [x for x in res if x.startswith('ÉCHEC')]
print(f'{len(res) - len(e)} / {len(res)} OK'); sys.exit(1 if e else 0)
