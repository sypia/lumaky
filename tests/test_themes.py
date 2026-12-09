"""Thèmes des montages (couleur du fond et du logo).
Lancer tests/serveurs.sh d'abord. python3 tests/test_themes.py [dossier_captures]"""
import io, os, sys, time
sys.path.insert(0, os.path.dirname(__file__)); import outils
from playwright.sync_api import sync_playwright
from PIL import Image
SORTIE = sys.argv[1] if len(sys.argv) > 1 else '/tmp'
res, err = [], []
def ok(c, q): res.append(('OK ' if c else 'ÉCHEC ') + q)
def montage(code): ph = outils.api('liste', code)['photos'][-1]; return Image.open(io.BytesIO(outils.image(code, ph['id'])[1])).convert('RGB')
def proche(a, b, t=12): return all(abs(x - y) <= t for x, y in zip(a, b))
with sync_playwright() as pw:
    nav = pw.chromium.launch(args=['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'])
    def page(**o):
        c = nav.new_context(**o); c.add_init_script(f"localStorage.setItem('lumaky.api.v1','{outils.API}');localStorage.setItem('lumaky.validation.v1','1')"); c.grant_permissions(['camera'])
        p = c.new_page(); p.on('pageerror', lambda e: err.append(str(e))); return p
    p = page(viewport={'width': 1280, 'height': 900})
    code, admin = outils.creer_par_le_site(p, ['vertical', 'horizontal'])
    ok(outils.api('session', code)['reglages']['theme'] == 'blanc', 'thème « Blanc » par défaut')
    outils.api('reglages', code, admin=admin, reglages='{"theme":"pirate"}')
    ok(outils.api('session', code)['reglages']['theme'] == 'blanc', 'thème inconnu refusé')
    p.goto(f'{outils.SITE}#s={code}&r=reglages'); p.reload(); p.wait_for_selector('#themes-reglages button.choisi')
    ok(p.evaluate("document.querySelectorAll('#themes-reglages button').length") == 6 and 'choisi' in p.get_attribute('[data-theme=blanc]', 'class'), 'réglages : 6 thèmes, Blanc sélectionné')
    p.click('[data-theme=nuit]'); p.fill('#r-compte', '1'); p.click('#b-enregistrer-r'); time.sleep(0.6)
    ok(outils.api('session', code)['reglages']['theme'] == 'nuit', 'thème « Bleu nuit » enregistré')
    p.screenshot(path=f'{SORTIE}/t-01-reglages.png', full_page=True)
    # Photomaton posé : montage vertical sur fond bleu nuit, logo blanc
    i = page(viewport={'width': 1180, 'height': 820})
    i.goto(f'{outils.SITE}#s={code}&r=photomaton'); i.wait_for_selector('#attente-pm:not([hidden])')
    i.click('#boutons-modes [data-mode=vertical]'); i.wait_for_selector('#qr-resultat svg', timeout=25000)
    im = montage(code)
    ok(im.size == (1250, 2000) and proche(im.getpixel((20, 20)), (0x16, 0x21, 0x3e)), f'montage vertical sur fond bleu nuit ({im.getpixel((20, 20))})')
    bande = im.crop((400, 1860, 850, 1990)); blancs = sum(1 for px in bande.getdata() if min(px) > 225)
    ok(blancs > 300, f'logo blanc dans la bande du bas ({blancs} points blancs)')
    im.resize((625, 1000)).save(f'{SORTIE}/t-montage-nuit.png')
    # Changement de thème pris en compte au montage suivant
    outils.api('reglages', code, admin=admin, reglages='{"theme":"creme"}')
    i.click('#b-fini'); i.wait_for_selector('#attente-pm:not([hidden])', timeout=10000)
    i.click('#boutons-modes [data-mode=horizontal]'); i.wait_for_selector('#qr-resultat svg', timeout=25000)
    im = montage(code)
    ok(im.size == (1920, 1080) and proche(im.getpixel((20, 20)), (0xf3, 0xea, 0xd9)), f'montage suivant en crème ({im.getpixel((20, 20))})')
    # Téléphone : suit aussi le thème de la session
    outils.api('reglages', code, admin=admin, reglages='{"theme":"orange"}')
    t = page(viewport={'width': 844, 'height': 390}, is_mobile=True, has_touch=True)
    t.goto(f'{outils.SITE}#s={code}&r=telephone'); t.wait_for_selector('#v-tel:not([hidden])')
    t.click('#modes-tel [data-mode=vertical]'); t.click('#b-mode-manuel'); t.wait_for_function("document.getElementById('video-man').videoWidth > 0"); time.sleep(0.3)
    for k in range(3): t.click('#b-declencher'); time.sleep(0.25)
    t.wait_for_function("location.hash.indexOf('#p=') === 0", timeout=15000)
    im = montage(code)
    ok(proche(im.getpixel((20, 20)), (0xe8, 0x83, 0x3a)), f'téléphone : montage en orange ({im.getpixel((20, 20))})')
    nav.close()
print('\n'.join(res)); print('Erreurs JS :', err or 'aucune')
e = [x for x in res if x.startswith('ÉCHEC')]; print(f'{len(res) - len(e)} / {len(res)} OK'); sys.exit(1 if e or err else 0)
