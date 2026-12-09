"""Session au format horizontal : 3 photos verticales côte à côte (1920 × 1080).
Lancer tests/serveurs.sh d'abord. python3 tests/test_horizontal.py [dossier_captures]"""
import json, sys, time, urllib.request
from playwright.sync_api import sync_playwright
SITE = 'http://127.0.0.1:8098/'; API = 'http://127.0.0.1:8099/api.php'
SORTIE = sys.argv[1] if len(sys.argv) > 1 else '/tmp'
ARGS = ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream']
res, err = [], []
def ok(c, q): res.append(('OK ' if c else 'ÉCHEC ') + q)
def api(a): return json.load(urllib.request.urlopen(API + '?a=' + a))
def taille_photo(code, pid):
    from PIL import Image; import io
    return Image.open(io.BytesIO(urllib.request.urlopen(f'{API}?a=image&code={code}&id={pid}').read())).size
with sync_playwright() as pw:
    nav = pw.chromium.launch(args=ARGS)
    def ctx(**o):
        c = nav.new_context(**o); c.add_init_script(f"localStorage.setItem('lumaky.api.v1','{API}')"); c.grant_permissions(['camera'])
        p = c.new_page(); p.on('pageerror', lambda e: err.append(str(e))); return p
    # Création au format horizontal (ordinateur)
    p = ctx(viewport={'width': 1280, 'height': 800})
    p.goto(SITE); p.click('#b-creer-h'); p.wait_for_selector('#v-session:not([hidden])')
    code = p.inner_text('#t-code').strip()
    ok(api('session&code=' + code)['format'] == 'horizontal', 'session créée au format horizontal')
    p.wait_for_function("document.getElementById('t-format').textContent.indexOf('horizontal') >= 0")
    ok(True, 'format affiché sur la page de la session')
    admin = p.inner_text('#t-admin').strip()
    urllib.request.urlopen(API + '?a=reglages', ('code=%s&admin=%s&reglages={"compte":1}' % (code, admin)).encode())
    # Photomaton posé sur iPad en paysage
    i = ctx(viewport={'width': 1180, 'height': 820}, has_touch=True)
    i.goto(f'{SITE}#s={code}&r=photomaton')
    i.wait_for_function("document.getElementById('video-pm').videoWidth > 0"); time.sleep(0.4)
    r = i.evaluate("(() => { const c = document.getElementById('cadre-pm'); return [c.hidden, parseFloat(c.style.width) / parseFloat(c.style.height)]; })()")
    ok(not r[0] and abs(r[1] - 584 / 830) < 0.01, f'iPad paysage : cadre vertical 7:10 affiché ({r})')
    i.screenshot(path=f'{SORTIE}/h-01-ipad.png')
    i.click('#b-go'); i.wait_for_selector('#qr-resultat svg', timeout=20000); time.sleep(0.3)
    i.screenshot(path=f'{SORTIE}/h-02-resultat-ipad.png')
    ph = api('liste&code=' + code)['photos']
    ok(len(ph) == 1 and taille_photo(code, ph[0]['id']) == (1920, 1080), 'montage 1920 x 1080 enregistré')
    # Téléphone : paysage refusé, portrait accepté
    t = ctx(viewport={'width': 844, 'height': 390}, is_mobile=True, has_touch=True, device_scale_factor=2)
    t.goto(f'{SITE}#s={code}&r=telephone'); t.wait_for_selector('#v-tel:not([hidden])')
    ok('verticale' in t.inner_text('#t-sens-tel'), 'téléphone : consigne « à la verticale »')
    t.click('#b-mode-manuel'); t.wait_for_selector('#v-manuel:not([hidden])'); time.sleep(0.5)
    ok(t.is_visible('#v-manuel .tourner'), 'téléphone en paysage : message pour tourner')
    t.screenshot(path=f'{SORTIE}/h-03-tourner.png')
    t.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.5)
    ok(not t.is_visible('#v-manuel .tourner'), 'téléphone en portrait : message caché')
    t.wait_for_function("document.getElementById('video-man').videoWidth > 0"); time.sleep(0.3)
    for k in range(2): t.click('#b-declencher'); time.sleep(0.3)
    t.screenshot(path=f'{SORTIE}/h-04-manuel.png')
    vg = t.evaluate("[...document.querySelectorAll('#vignettes canvas')].map(c => [c.clientWidth, c.clientHeight])")
    ok(len(vg) == 2 and vg[0][1] > vg[0][0], f'vignettes verticales ({vg})')
    t.click('#b-declencher')
    t.wait_for_function("location.hash.indexOf('#p=') === 0", timeout=15000); time.sleep(0.5)
    t.screenshot(path=f'{SORTIE}/h-05-fin-tel.png')
    ok(t.evaluate("document.getElementById('img-photo').classList.contains('paysage')"), 'page photo : montage horizontal en pleine largeur')
    # Diaporama TV : coin compact dans la bande blanche
    d = ctx(viewport={'width': 1920, 'height': 1080})
    d.goto(f'{SITE}#s={code}&r=diaporama'); d.wait_for_selector('#diapo-coin:not([hidden])', timeout=10000); time.sleep(1.2)
    d.screenshot(path=f'{SORTIE}/h-06-diaporama.png')
    haut = d.evaluate("document.getElementById('diapo-coin').getBoundingClientRect().top")
    ok(d.evaluate("document.getElementById('diapo').classList.contains('paysage')") and haut >= 1080 - 190, f'diaporama : QR dans la bande du bas (haut à {haut:.0f} px)')
    # Galerie des réglages
    p.goto(f'{SITE}#s={code}&r=reglages'); p.reload()
    p.wait_for_function("document.querySelectorAll('#galerie img').length === 2")
    ok(p.evaluate("document.getElementById('galerie').classList.contains('paysage')"), 'galerie en vignettes horizontales')
    p.screenshot(path=f'{SORTIE}/h-07-reglages.png', full_page=True)
    nav.close()
print('\n'.join(res)); print('Erreurs JS :', err or 'aucune')
e = [x for x in res if x.startswith('ÉCHEC')]; print(f'{len(res) - len(e)} / {len(res)} OK'); sys.exit(1 if e or err else 0)
