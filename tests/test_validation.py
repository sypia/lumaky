"""Validation après la prise : « Envoyer » (avec envoi automatique au bout de la barre) ou « Recommencer ».
Lancer tests/serveurs.sh d'abord. python3 tests/test_validation.py [dossier_captures]"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__)); import outils
from playwright.sync_api import sync_playwright
SORTIE = sys.argv[1] if len(sys.argv) > 1 else '/tmp'
res, err = [], []
def ok(c, q): res.append(('OK ' if c else 'ÉCHEC ') + q)
def nb(code): return len(outils.api('liste', code)['photos'])
LARGEUR = "(() => { const r = document.querySelector('#%s .remplissage'); return r.getBoundingClientRect().width / r.parentNode.getBoundingClientRect().width; })()"
with sync_playwright() as pw:
    nav = pw.chromium.launch(args=['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'])
    def page(**o):
        c = nav.new_context(**o); c.grant_permissions(['camera'])
        c.add_init_script(f"localStorage.setItem('lumaky.api.v1','{outils.API}');localStorage.setItem('lumaky.validation.v1','4')")
        p = c.new_page(); p.on('pageerror', lambda e: err.append(str(e))); return p
    code, admin = outils.creer('vertical')
    outils.api('reglages', code, admin=admin, reglages='{"compte":1}')
    i = page(viewport={'width': 1180, 'height': 820})
    def seance():
        i.goto(f'{outils.SITE}#s={code}&r=photomaton'); i.reload(); i.wait_for_selector('#attente-pm:not([hidden])')
        i.click('#boutons-modes button'); i.wait_for_selector('#validation-pm:not([hidden])', timeout=20000)
    # 1. Recommencer : rien n'est envoyé, retour à l'attente
    seance(); time.sleep(1.5)
    l = i.evaluate(LARGEUR % 'b-envoyer-pm')
    ok(0.15 < l < 0.7 and i.is_hidden('#envoi-pm'), f'posé : la barre se remplit sur « Envoyer » ({l:.0%} après 1,5 s), pas encore de QR code')
    i.screenshot(path=f'{SORTIE}/v-01-validation.png')
    i.click('#b-recommencer-pm'); i.wait_for_selector('#attente-pm:not([hidden])', timeout=5000); time.sleep(4)
    ok(nb(code) == 0, 'posé : « Recommencer » jette le montage et revient à l\'attente')
    # 2. Envoyer tout de suite
    seance(); i.click('#b-envoyer-pm'); i.wait_for_selector('#qr-resultat svg', timeout=10000)
    ok(nb(code) == 1, 'posé : « Envoyer » envoie le montage et affiche le QR code')
    # 3. Sans interaction : envoi automatique au bout de la barre
    seance(); t0 = time.time(); i.wait_for_selector('#qr-resultat svg', timeout=15000); d = time.time() - t0
    ok(nb(code) == 2 and 3 < d < 8, f'posé : envoi automatique au bout de la barre ({d:.1f} s)')
    # 4. Téléphone, mode manuel
    t = page(viewport={'width': 844, 'height': 390}, is_mobile=True, has_touch=True)
    t.goto(f'{outils.SITE}#s={code}&r=telephone'); t.wait_for_selector('#v-tel:not([hidden])')
    def prendre():
        t.wait_for_function("document.getElementById('video-man').videoWidth > 0"); time.sleep(0.3)
        for k in range(3): t.click('#b-declencher'); time.sleep(0.25)
        t.wait_for_selector('#validation-photo:not([hidden])', timeout=10000)
    t.click('#b-mode-manuel'); prendre()
    ok(t.is_hidden('#apres-envoi'), 'téléphone : « Envoyer sur l\'écran » et « Recommencer », le reste attend l\'envoi')
    t.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.3); t.screenshot(path=f'{SORTIE}/v-02-tel.png')
    t.set_viewport_size({'width': 844, 'height': 390})
    t.click('#b-recommencer-photo'); t.wait_for_selector('#v-manuel:not([hidden])', timeout=5000)
    ok(nb(code) == 2, 'téléphone : « Recommencer » revient à la prise de vue sans rien envoyer')
    prendre(); t.click('#b-envoyer-photo')
    t.wait_for_function("location.hash.indexOf('#p=') === 0", timeout=10000)
    ok(nb(code) == 3 and t.is_visible('#b-enregistrer-photo'), 'téléphone : « Envoyer » envoie, puis propose d\'enregistrer et de partager')
    ok(t.is_hidden('#invitation') and t.is_visible('#b-recommencer'), 'téléphone : pas de « À ton tour ! » quand on est déjà en mode photo')
    nav.close()
print('\n'.join(res)); print('Erreurs JS :', err or 'aucune')
e = [x for x in res if x.startswith('ÉCHEC')]; print(f'{len(res) - len(e)} / {len(res)} OK'); sys.exit(1 if e or err else 0)
