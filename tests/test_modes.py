"""Plusieurs modes dans une même session.
Lancer tests/serveurs.sh d'abord. python3 tests/test_modes.py [dossier_captures]"""
import io, json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__)); import outils
from playwright.sync_api import sync_playwright
from PIL import Image
SORTIE = sys.argv[1] if len(sys.argv) > 1 else '/tmp'
res, err = [], []
def ok(c, q): res.append(('OK ' if c else 'ÉCHEC ') + q)
with sync_playwright() as pw:
    nav = pw.chromium.launch(args=['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'])
    def page(**o):
        c = nav.new_context(**o); c.add_init_script(f"localStorage.setItem('lumaky.api.v1','{outils.API}');localStorage.setItem('lumaky.validation.v1','1')"); c.grant_permissions(['camera'])
        p = c.new_page(); p.on('pageerror', lambda e: err.append(str(e))); return p
    p = page(viewport={'width': 1280, 'height': 900})
    p.goto(outils.SITE); p.wait_for_selector('#modes-creation input')
    ok(p.evaluate("[...document.querySelectorAll('#modes-creation input')].map(i => i.value + ':' + i.checked).join(',')") == 'vertical:true,horizontal:false,cadavre:false,scanner:false', 'accueil : 4 modes, « Vertical » coché par défaut')
    p.evaluate("document.querySelectorAll('#modes-creation input').forEach(i => i.checked = false)"); p.click('#b-creer'); time.sleep(0.3)
    ok('au moins un mode' in p.inner_text('#m-creer'), 'aucun mode coché : création refusée')
    p.screenshot(path=f'{SORTIE}/m-01-accueil.png', full_page=True)
    code, admin = outils.creer_par_le_site(p, ['vertical', 'horizontal', 'scanner'])
    ok(outils.api('session', code)['modes'] == ['vertical', 'horizontal', 'scanner'], 'session créée avec 3 modes')
    p.wait_for_function("document.getElementById('t-format').textContent.indexOf('Modes : Vertical, Horizontal, Scanner') >= 0"); ok(True, 'modes affichés sur la session')
    outils.api('reglages', code, admin=admin, reglages='{"compte":1,"scan":3,"resultat":5}')
    # Photomaton posé : écran d'attente sans caméra, un bouton par mode
    i = page(viewport={'width': 1180, 'height': 820})
    i.goto(f'{outils.SITE}#s={code}&r=photomaton'); i.wait_for_selector('#attente-pm:not([hidden])'); time.sleep(0.5)
    ok(i.evaluate("[...document.querySelectorAll('#boutons-modes button')].map(b => b.dataset.mode).join(',')") == 'vertical,horizontal,scanner', 'attente : un gros bouton par mode')
    ok(i.evaluate("!document.getElementById('video-pm').srcObject"), 'attente : caméra éteinte')
    i.screenshot(path=f'{SORTIE}/m-02-attente.png')
    i.click('#boutons-modes [data-mode=vertical]'); time.sleep(1.2)
    ok(i.inner_text('#etape-pm') == 'Placez-vous dans le cadre' and i.is_hidden('#chiffre-pm'), 'préparation avant le 1er compte à rebours')
    i.wait_for_selector('#chiffre-pm:not([hidden])', timeout=5000)
    ok(True, 'compte à rebours après la préparation')
    i.wait_for_selector('#qr-resultat svg', timeout=25000); i.click('#b-fini'); i.wait_for_selector('#attente-pm:not([hidden])', timeout=10000)
    outils_avant = len(outils.api('liste', code)['photos'])
    tailles = []
    for mode, taille in [('horizontal', (1920, 1080)), ('scanner', (1080, 1920)), ('vertical', (1250, 2000))]:
        i.click(f'#boutons-modes [data-mode={mode}]')
        i.wait_for_function("!!document.getElementById('video-pm').srcObject", timeout=5000)
        i.wait_for_selector('#qr-resultat svg', timeout=25000)
        ph = outils.api('liste', code)['photos'][-1]
        tailles.append((mode, Image.open(io.BytesIO(outils.image(code, ph['id'])[1])).size == taille))
        i.click('#b-fini'); i.wait_for_selector('#attente-pm:not([hidden])', timeout=10000)
    ok(all(t for _, t in tailles), f'trois montages dans trois modes ({tailles})')
    ok(i.evaluate("!document.getElementById('video-pm').srcObject"), 'retour à l\'attente : caméra éteinte')
    # Réglages : modifier les modes acceptés
    p.goto(f'{outils.SITE}#s={code}&r=reglages'); p.reload(); p.wait_for_selector('#modes-reglages input')
    ok(p.is_visible('#reglage-scan'), 'réglages : durée du scan visible (scanner coché)')
    p.evaluate("document.querySelector('#modes-reglages input[value=scanner]').click()")
    ok(not p.is_visible('#reglage-scan'), 'réglages : durée du scan cachée quand on décoche le scanner')
    p.evaluate("document.querySelector('#modes-reglages input[value=cadavre]').click()")
    p.click('#b-enregistrer-r'); time.sleep(0.6)
    ok(outils.api('session', code)['modes'] == ['vertical', 'horizontal', 'cadavre'], 'réglages : modes acceptés modifiés')
    p.screenshot(path=f'{SORTIE}/m-03-reglages.png', full_page=True)
    i.goto(f'{outils.SITE}#s={code}&r=photomaton'); i.reload(); i.wait_for_selector('#attente-pm:not([hidden])'); time.sleep(0.5)
    ok(i.evaluate("[...document.querySelectorAll('#boutons-modes button')].map(b => b.dataset.mode).join(',')") == 'vertical,horizontal,cadavre', 'photomaton : nouveaux modes proposés')
    # Téléphone : choix du mode
    t = page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
    t.goto(f'{outils.SITE}#s={code}&r=telephone'); t.wait_for_selector('#v-tel:not([hidden])')
    ok(t.evaluate("document.querySelectorAll('#modes-tel button').length") == 3, 'téléphone : 3 modes à choisir')
    t.click('#modes-tel [data-mode=cadavre]')
    ok('4 morceaux' in t.inner_text('#t-manuel') and 'verticale' in t.inner_text('#t-sens-tel'), 'téléphone : textes adaptés au cadavre exquis')
    t.screenshot(path=f'{SORTIE}/m-04-tel.png', full_page=True)
    t.click('#b-mode-manuel'); t.wait_for_function("document.getElementById('video-man').videoWidth > 0"); time.sleep(0.3)
    for k in range(4): t.click('#b-declencher'); time.sleep(0.25)
    t.wait_for_function("location.hash.indexOf('#p=') === 0", timeout=15000)
    ok(len(outils.api('liste', code)['photos']) == 5, 'téléphone : montage cadavre exquis envoyé')
    # Diaporama : mélange vertical et horizontal
    d = page(viewport={'width': 1920, 'height': 1080})
    d.goto(f'{outils.SITE}#s={code}&r=diaporama'); d.wait_for_selector('#diapo-coin:not([hidden])', timeout=10000)
    ok(d.evaluate('window.__diapo().photos') == 5, 'diaporama : les 5 montages, tous modes confondus')
    # Ancienne session (un seul « format ») encore lisible
    vieux, _ = outils.creer(); f = os.path.join(os.environ.get('TMPDIR', '/tmp'), 'lumaky-php/data/sessions', outils.sid(vieux), 'session.json')
    dd = json.load(open(f)); dd.pop('modes'); dd['format'] = 'horizontal'; json.dump(dd, open(f, 'w'))
    ok(outils.api('session', vieux)['modes'] == ['horizontal'], 'ancienne session à format unique : convertie en mode')
    nav.close()
print('\n'.join(res)); print('Erreurs JS :', err or 'aucune')
e = [x for x in res if x.startswith('ÉCHEC')]; print(f'{len(res) - len(e)} / {len(res)} OK'); sys.exit(1 if e or err else 0)
