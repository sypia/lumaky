"""Mode scanner : une ligne descend et fige l'image (1080 × 1920).
Lancer tests/serveurs.sh d'abord. python3 tests/test_scanner.py [dossier_captures]"""
import io, os, sys, time
sys.path.insert(0, os.path.dirname(__file__)); import outils
from playwright.sync_api import sync_playwright
from PIL import Image
SORTIE = sys.argv[1] if len(sys.argv) > 1 else '/tmp'
res, err = [], []
def ok(c, q): res.append(('OK ' if c else 'ÉCHEC ') + q)
LIGNE = "parseFloat(document.querySelector('#%s .ligne').style.top)"
with sync_playwright() as pw:
    nav = pw.chromium.launch(args=['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'])
    def page(**o):
        c = nav.new_context(**o); c.add_init_script(f"localStorage.setItem('lumaky.api.v1','{outils.API}')"); c.grant_permissions(['camera'])
        p = c.new_page(); p.on('pageerror', lambda e: err.append(str(e))); return p
    p = page(viewport={'width': 1280, 'height': 800})
    p.goto(outils.SITE); p.click('#b-creer-s'); p.wait_for_selector('#v-session:not([hidden])')
    code = p.inner_text('#t-code').strip(); admin = p.inner_text('#t-admin').strip()
    ok(outils.api('session', code)['format'] == 'scanner', 'session créée en mode scanner')
    s = outils.api('session', code)['reglages']; ok(s.get('scan') == 10, f'durée du scan : 10 s par défaut ({s})')
    # réglage visible et bornes
    p.goto(f'{outils.SITE}#s={code}&r=reglages'); p.reload(); p.wait_for_function("document.getElementById('r-scan').value !== ''")
    ok(p.is_visible('#reglage-scan'), 'réglage « Scanner : durée de la descente » visible')
    p.fill('#r-scan', '99'); p.fill('#r-compte', '1'); p.click('#b-enregistrer-r'); time.sleep(0.6)
    ok(outils.api('session', code)['reglages']['scan'] == 60, 'durée bornée à 60 s')
    p.fill('#r-scan', '3'); p.click('#b-enregistrer-r'); time.sleep(0.6)
    ok(outils.api('session', code)['reglages']['scan'] == 3, 'durée réglée à 3 s')
    # Photomaton posé (iPad portrait)
    i = page(viewport={'width': 820, 'height': 1180}, has_touch=True)
    i.goto(f'{outils.SITE}#s={code}&r=photomaton'); i.wait_for_function("document.getElementById('video-pm').videoWidth > 0"); time.sleep(0.3)
    ok(i.is_visible('#scan-pm') and not i.is_visible('#scan-pm .ligne'), 'avant : zone de scan prête, pas de ligne')
    i.click('#b-go')
    i.wait_for_function("!document.querySelector('#scan-pm .ligne').hidden", timeout=5000)
    time.sleep(0.8); y1 = i.evaluate(LIGNE % 'scan-pm'); i.screenshot(path=f'{SORTIE}/s-01-scan.png')
    time.sleep(0.8); y2 = i.evaluate(LIGNE % 'scan-pm')
    ok(0 < y1 < y2 < 100, f'la ligne descend ({y1:.0f} % puis {y2:.0f} %)')
    ok('bougez' in i.inner_text('#etape-pm'), 'message « Scan en cours… bougez ! »')
    t0 = time.time(); i.wait_for_selector('#qr-resultat svg', timeout=20000)
    ok(True, 'résultat affiché après le scan')
    ph = outils.api('liste', code)['photos']
    im = Image.open(io.BytesIO(outils.image(code, ph[0]['id'])[1]))
    ok(im.size == (1080, 1920), 'montage 1080 x 1920')
    zone = im.crop((60, 60, 1020, 1730)).convert('L')
    blanc = sum(1 for v in zone.resize((96, 167)).getdata() if v > 250)
    ok(blanc < 50, f'zone photo entièrement remplie par le scan ({blanc} points blancs sur 16032)')
    im.resize((540, 960)).save(f'{SORTIE}/s-montage.png')
    # Téléphone manuel : le scan part dès qu'on appuie (10 s, non réglable)
    t = page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
    t.goto(f'{outils.SITE}#s={code}&r=telephone'); t.wait_for_selector('#v-tel:not([hidden])')
    t.click('#b-mode-manuel'); t.wait_for_function("document.getElementById('video-man').videoWidth > 0"); time.sleep(0.3)
    debut = time.time(); t.click('#b-declencher'); time.sleep(1)
    ok(not t.evaluate("document.querySelector('#scan-man .ligne').hidden"), 'téléphone : la ligne part tout de suite')
    t.screenshot(path=f'{SORTIE}/s-02-tel.png')
    t.wait_for_function("location.hash.indexOf('#p=') === 0", timeout=25000)
    d = time.time() - debut
    ok(9 < d < 16, f"téléphone : descente de 10 s ({d:.1f} s jusqu'à l'envoi)")
    ok(len(outils.api('liste', code)['photos']) == 2, 'montage du téléphone envoyé')
    nav.close()
print('\n'.join(res)); print('Erreurs JS :', err or 'aucune')
e = [x for x in res if x.startswith('ÉCHEC')]; print(f'{len(res) - len(e)} / {len(res)} OK'); sys.exit(1 if e or err else 0)
