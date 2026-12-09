"""Mode cadavre exquis : 4 morceaux empilés (1080 × 1920).
Lancer tests/serveurs.sh d'abord. python3 tests/test_cadavre.py [dossier_captures]"""
import io, os, sys, time
sys.path.insert(0, os.path.dirname(__file__)); import outils
from playwright.sync_api import sync_playwright
from PIL import Image
SORTIE = sys.argv[1] if len(sys.argv) > 1 else '/tmp'
res, err = [], []
def ok(c, q): res.append(('OK ' if c else 'ÉCHEC ') + q)
ETATS = "[...document.querySelectorAll('#%s > div')].map(d => d.className)"
with sync_playwright() as pw:
    nav = pw.chromium.launch(args=['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'])
    def page(**o):
        c = nav.new_context(**o); c.add_init_script(f"localStorage.setItem('lumaky.api.v1','{outils.API}')"); c.grant_permissions(['camera'])
        p = c.new_page(); p.on('pageerror', lambda e: err.append(str(e))); return p
    p = page(viewport={'width': 1280, 'height': 800})
    p.goto(outils.SITE); p.click('#b-creer-c'); p.wait_for_selector('#v-session:not([hidden])')
    code = p.inner_text('#t-code').strip(); admin = p.inner_text('#t-admin').strip()
    ok(outils.api('session', code)['format'] == 'cadavre', 'session créée en cadavre exquis')
    p.wait_for_function("document.getElementById('t-format').textContent.indexOf('Cadavre') >= 0"); ok(True, 'format affiché')
    outils.api('reglages', code, admin=admin, reglages='{"compte":1}')
    # Photomaton posé (iPad en portrait)
    i = page(viewport={'width': 820, 'height': 1180}, has_touch=True)
    i.goto(f'{outils.SITE}#s={code}&r=photomaton'); i.wait_for_function("document.getElementById('video-pm').videoWidth > 0"); time.sleep(0.4)
    ok(i.evaluate(ETATS % 'quarts-pm') == ['q-actif', 'q-attente', 'q-attente', 'q-attente'], 'avant : 1er quart encadré, les autres assombris')
    r = i.evaluate("(() => { const q = document.getElementById('quarts-pm'); return parseFloat(q.style.width) / parseFloat(q.style.height); })()")
    ok(abs(r - 960 / 1670) < 0.01, f'zone de prise au rapport 960:1670 ({r:.3f})')
    i.screenshot(path=f'{SORTIE}/c-01-avant.png')
    i.click('#b-go')
    i.wait_for_function("document.querySelectorAll('#quarts-pm > div.q-fige').length === 2", timeout=10000); time.sleep(0.2)
    ok(i.evaluate(ETATS % 'quarts-pm') == ['q-fige', 'q-fige', 'q-actif', 'q-attente'], 'pendant : quarts pris figés, le suivant encadré')
    i.wait_for_function("document.getElementById('etape-pm').textContent === 'Morceau 3 / 4'", timeout=3000); ok(True, 'étape « Morceau 3 / 4 »')
    i.screenshot(path=f'{SORTIE}/c-02-pendant.png')
    i.wait_for_selector('#qr-resultat svg', timeout=20000); time.sleep(0.3)
    i.screenshot(path=f'{SORTIE}/c-03-resultat.png')
    ph = outils.api('liste', code)['photos']
    im = Image.open(io.BytesIO(outils.image(code, ph[0]['id'])[1]))
    ok(im.size == (1080, 1920), 'montage 1080 x 1920')
    im.resize((540, 960)).save(f'{SORTIE}/c-montage.png')
    # pas de séparation blanche entre les bandes
    blancs = [y for y in range(60, 1730) if all(im.getpixel((x, y))[0] > 245 and im.getpixel((x, y))[1] > 245 for x in range(100, 1000, 50))]
    ok(not blancs, f'aucune ligne blanche entre les morceaux ({len(blancs)})')
    # Téléphone, mode manuel
    t = page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
    t.goto(f'{outils.SITE}#s={code}&r=telephone'); t.wait_for_selector('#v-tel:not([hidden])')
    t.click('#b-mode-manuel'); t.wait_for_function("document.getElementById('video-man').videoWidth > 0"); time.sleep(0.4)
    ok(not t.is_visible('#v-manuel .tourner') and t.is_visible('#quarts-man'), 'téléphone en portrait : 4 quarts affichés')
    for k in range(3): t.click('#b-declencher'); time.sleep(0.25)
    ok(t.evaluate(ETATS % 'quarts-man') == ['q-fige', 'q-fige', 'q-fige', 'q-actif'] and t.evaluate("document.querySelectorAll('#vignettes canvas').length") == 0, 'manuel : 3 figés, le 4e encadré, pas de vignettes')
    t.screenshot(path=f'{SORTIE}/c-04-manuel.png')
    t.click('#b-declencher'); t.wait_for_function("location.hash.indexOf('#p=') === 0", timeout=15000)
    ok(len(outils.api('liste', code)['photos']) == 2, 'montage du téléphone envoyé')
    nav.close()
print('\n'.join(res)); print('Erreurs JS :', err or 'aucune')
e = [x for x in res if x.startswith('ÉCHEC')]; print(f'{len(res) - len(e)} / {len(res)} OK'); sys.exit(1 if e or err else 0)
