"""Test complet de Lumaky avec une fausse caméra.
Lancer d'abord tests/serveurs.sh, puis : python3 tests/test_parcours.py [dossier_captures]
"""
import json, sys, os, time, zipfile, io, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(__file__))
import outils
from playwright.sync_api import sync_playwright

SITE = 'http://127.0.0.1:8098/'
API = 'http://127.0.0.1:8099/api.php'
SORTIE = sys.argv[1] if len(sys.argv) > 1 else '/tmp'
ARGS = ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream']
INIT = "localStorage.setItem('lumaky.api.v1', '%s');localStorage.setItem('lumaky.validation.v1','1');" % API
erreurs = []
resultats = []

def ok(cond, quoi):
    resultats.append(('OK ' if cond else 'ÉCHEC ') + quoi)
    if not cond:
        print('ÉCHEC', quoi)

api = outils.api

def page_neuve(nav, **opts):
    ctx = nav.new_context(**opts)
    ctx.add_init_script(INIT)
    ctx.grant_permissions(['camera'])
    p = ctx.new_page()
    p.on('pageerror', lambda e: erreurs.append(str(e)))
    p.on('console', lambda m: m.type == 'error' and erreurs.append('console: ' + m.text))
    return ctx, p

with sync_playwright() as pw:
    nav = pw.chromium.launch(args=ARGS)

    # 1. Accueil et création de session (ordinateur)
    ctx, p = page_neuve(nav, viewport={'width': 1280, 'height': 800}, accept_downloads=True)
    p.goto(SITE)
    p.wait_for_selector('#v-accueil:not([hidden])')
    p.screenshot(path=f'{SORTIE}/01-accueil.png')
    p.click('#b-creer')
    p.wait_for_selector('#v-session:not([hidden])')
    code = p.inner_text('#t-code').strip()
    admin = p.inner_text('#t-admin').strip()
    ok(len(code) == 6, f'session créée ({code})')
    ok(len(admin) == 8 and p.is_visible('#nouvel-admin'), 'code admin affiché à la création')
    ok(p.is_visible('#b-reglages'), 'bouton Réglages visible pour le créateur')
    ok(not p.is_visible('[data-role=telephone]') and p.is_visible('[data-role=photomaton]') and p.is_visible('[data-role=diaporama]'), 'ordinateur : pas de rôle « Mon téléphone »')
    p.screenshot(path=f'{SORTIE}/02-session.png')

    # Compte à rebours court pour aller vite
    api('reglages', code, admin=admin, reglages=json.dumps({'compte': 1, 'resultat': 8, 'diapo': 3}))

    # 2. Photomaton posé
    p.click('[data-role=photomaton]')
    p.wait_for_selector('#v-photomaton:not([hidden])')
    p.wait_for_selector('#attente-pm:not([hidden])')
    ok(p.evaluate("!document.getElementById('video-pm').srcObject"), 'au repos : pas de caméra allumée')
    ok(p.evaluate("document.querySelectorAll('#boutons-modes button').length") == 1 and "C'est parti" in p.inner_text('#boutons-modes'), 'un seul mode : un seul gros bouton « C\'est parti ! »')
    p.screenshot(path=f'{SORTIE}/03-photomaton.png')
    p.click('#boutons-modes button')
    p.wait_for_selector('#chiffre-pm:not([hidden])', timeout=5000)
    p.screenshot(path=f'{SORTIE}/04-compte.png')
    p.wait_for_selector('#v-resultat:not([hidden])', timeout=20000)
    p.wait_for_selector('#qr-resultat svg', timeout=10000)
    time.sleep(0.3)
    p.screenshot(path=f'{SORTIE}/05-resultat.png')
    taille = p.evaluate("(() => { const i = document.getElementById('img-resultat'); return [i.naturalWidth, i.naturalHeight]; })()")
    ok(taille == [1250, 2000], f'montage vertical 1250x2000 ({taille})')
    liste = api('liste', code)
    ok(len(liste['photos']) == 1, 'photo enregistrée sur le serveur')
    # Chiffrement : ce qui est stocké sur le serveur est illisible sans le code
    dossier = os.path.join(os.environ.get('TMPDIR', '/tmp'), 'lumaky-php/data/sessions')
    ok(os.path.isdir(os.path.join(dossier, outils.sid(code))) and not os.path.exists(os.path.join(dossier, code)), 'dossier nommé par l\'identifiant, pas par le code')
    contenu = b''.join(open(os.path.join(r, f), 'rb').read() for r, _, fs in os.walk(os.path.join(dossier, outils.sid(code))) for f in fs)
    ok(code.encode() not in contenu, 'le code de la session n\'apparaît nulle part sur le serveur')
    fichiers = os.listdir(os.path.join(dossier, outils.sid(code), 'photos'))
    ok(len(fichiers) == 2 and sum(f.endswith('_m.bin') for f in fichiers) == 1 and all(f.endswith('.bin') for f in fichiers), f'photo et miniature chiffrées ({fichiers})')
    brut, clair = outils.image(code, liste['photos'][0]['id'])
    from PIL import Image as _I
    ok(brut[:4] == b'LMK1' and b'JFIF' not in brut[:200] and _I.open(io.BytesIO(clair)).size == (1250, 2000), 'fichier stocké chiffré, déchiffrable avec le code')
    try:
        outils._cache['ZZZZZZ'] = (outils.sid(code), outils.secrets('ZZZZZZ')[1]); outils.dechiffrer('ZZZZZZ', brut); ok(False, 'mauvais code : déchiffrement refusé')
    except Exception:
        ok(True, 'mauvais code : déchiffrement refusé')
    outils._cache.pop('ZZZZZZ', None)
    # retour automatique après 8 s
    p.wait_for_selector('#attente-pm:not([hidden])', timeout=15000)
    ok(p.evaluate("!document.getElementById('video-pm').srcObject"), 'retour automatique à l\'écran d\'attente, caméra éteinte')

    # 3. Page ouverte par le QR code (téléphone, portrait)
    pid = liste['photos'][0]['id']
    ctx2, t = page_neuve(nav, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
    t.goto(f'{SITE}#p={code}.{pid}')
    t.wait_for_selector('#v-photo:not([hidden])')
    t.wait_for_function("document.getElementById('img-photo').naturalWidth > 0", timeout=10000)
    t.screenshot(path=f'{SORTIE}/06-page-qr.png')
    ok(t.is_visible('#b-a-ton-tour'), 'invitation à devenir photomaton')
    t.context.grant_permissions(['clipboard-read', 'clipboard-write'], origin=SITE.rstrip('/'))
    t.evaluate("delete navigator.__proto__.share; navigator.share = undefined")
    t.click('#b-partager-photo'); time.sleep(0.4)
    lien = t.input_value('#i-lien-photo')
    ok(lien.endswith(f'#p={code}.{pid}') and 'copié' in t.inner_text('#m-photo'), f'partager : lien de la photo copié ({lien[-30:]})')
    t2 = t.context.new_page(); t2.goto(lien); t2.wait_for_function("document.getElementById('img-photo').naturalWidth > 0", timeout=10000)
    ok(t2.is_visible('#b-a-ton-tour'), 'lien partagé : la photo et l\'invitation à rejoindre la session')
    t2.close()
    t.click('#b-a-ton-tour')
    t.wait_for_selector('#v-tel:not([hidden])')
    ok(True, 'invitation mène au choix du mode téléphone')

    # 4. Téléphone mode manuel, d'abord en portrait (message pour tourner)
    t.click('#b-mode-manuel')
    t.wait_for_selector('#v-manuel:not([hidden])')
    time.sleep(0.5)
    ok(t.is_visible('#v-manuel .tourner'), 'portrait : message « Tourne ton téléphone »')
    t.screenshot(path=f'{SORTIE}/07-tourner.png')
    t.set_viewport_size({'width': 844, 'height': 390})
    time.sleep(0.5)
    ok(not t.is_visible('#v-manuel .tourner'), 'paysage : message caché')
    t.wait_for_function("document.getElementById('video-man').videoWidth > 0", timeout=10000)
    t.screenshot(path=f'{SORTIE}/08-manuel.png')
    t.click('#b-camera-man'); time.sleep(0.5)
    for i in range(3):
        t.click('#b-declencher'); time.sleep(0.3)
    t.wait_for_selector('#v-photo:not([hidden])', timeout=15000)
    t.wait_for_function("document.getElementById('m-photo').textContent.indexOf('écran') >= 0 && location.hash.indexOf('#p=') === 0", timeout=15000)
    t.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.3)
    t.screenshot(path=f'{SORTIE}/09-fin-telephone.png')
    ok(len(api('liste', code)['photos']) == 2, 'photo du téléphone (manuel) envoyée')

    # 5. Téléphone mode posé
    t.click('#b-recommencer')
    t.wait_for_selector('#v-tel:not([hidden])')
    t.set_viewport_size({'width': 844, 'height': 390})
    t.click('#b-mode-pose')
    t.wait_for_function("document.getElementById('video-pm').videoWidth > 0", timeout=10000)
    ok(t.is_visible('#b-camera-pm'), 'mode posé : bouton caméra visible')
    t.click('#b-go')
    t.wait_for_selector('#v-photo:not([hidden])', timeout=30000)
    t.wait_for_function("location.hash.indexOf('#p=') === 0", timeout=15000)
    ok(len(api('liste', code)['photos']) == 3, 'photo du téléphone (posé, 3 x 5 s) envoyée')

    # 6. Diaporama (TV)
    ctx3, d = page_neuve(nav, viewport={'width': 1920, 'height': 1080})
    d.goto(f'{SITE}#s={code}&r=diaporama')
    d.wait_for_selector('#diapo-coin:not([hidden])', timeout=10000)
    time.sleep(1.2)
    d.screenshot(path=f'{SORTIE}/10-diaporama.png')
    e1 = d.evaluate('window.__diapo()')
    ok(e1['photos'] == 3, f'diaporama : 3 photos ({e1})')
    ok(not d.is_visible('#b-reglages'), 'diaporama sans réglages')
    d.mouse.move(400, 300); time.sleep(0.4)
    ok(d.is_visible('#b-plein-diapo') and d.evaluate("getComputedStyle(document.querySelector('.commandes-diapo')).opacity") == '1', 'souris : boutons Quitter et Plein écran visibles')
    d.click('#b-plein-diapo'); time.sleep(0.5)
    ok(d.evaluate('!!document.fullscreenElement') and 'Quitter le plein' in d.inner_text('#b-plein-diapo'), 'plein écran activé')
    d.keyboard.press('f'); time.sleep(0.5)
    ok(not d.evaluate('!!document.fullscreenElement'), 'touche F : sortie du plein écran')
    time.sleep(3)
    ok(d.evaluate("getComputedStyle(document.querySelector('.commandes-diapo')).opacity") == '0', 'boutons cachés quand la souris ne bouge plus')
    e1 = d.evaluate('window.__diapo()')
    time.sleep(3.5)
    e2 = d.evaluate('window.__diapo()')
    ok(e2['id'] != e1['id'], 'diaporama : passe à la suivante (3 s)')
    # nouvelle photo : apparaît tout de suite
    p.click('#boutons-modes button')
    p.wait_for_selector('#v-resultat:not([hidden])', timeout=20000)
    p.wait_for_selector('#qr-resultat svg', timeout=10000)
    nouvel = api('liste', code)['photos'][-1]['id']
    d.wait_for_function(f"window.__diapo().id === '{nouvel}'", timeout=12000)
    ok(True, 'diaporama : nouvelle photo affichée en direct')
    i0 = d.evaluate('window.__diapo()')['index']
    d.keyboard.press('ArrowRight'); time.sleep(0.8)
    i1 = d.evaluate('window.__diapo()')['index']
    ok(i1 == (i0 + 1) % 4, f'flèche droite : image suivante ({i0} -> {i1})')
    d.keyboard.press('ArrowLeft'); time.sleep(0.8)
    ok(d.evaluate('window.__diapo()')['index'] == i0, 'flèche gauche : image précédente')
    d.mouse.move(1200, 500); d.mouse.down(); d.mouse.move(700, 520, steps=5); d.mouse.up(); time.sleep(0.8)
    ok(d.evaluate('window.__diapo()')['index'] == i1, 'glisser vers la gauche : image suivante')
    d.mouse.move(700, 500); d.mouse.down(); d.mouse.move(1200, 480, steps=5); d.mouse.up(); time.sleep(0.8)
    ok(d.evaluate('window.__diapo()')['index'] == i0, 'glisser vers la droite : image précédente')

    # 7. Invité : pas d'accès aux réglages sans code admin
    ctx4, g = page_neuve(nav, viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    g.goto(f'{SITE}#s={code}')
    g.wait_for_selector('#v-session:not([hidden])')
    ok(not g.is_visible('#b-reglages') and g.is_visible('#b-reglages-admin'), 'invité : réglages cachés, accès par code admin')
    ok(g.evaluate("[...document.querySelectorAll('#roles button')].filter(b => !b.hidden).map(b => b.dataset.role).join(',')") == 'photomaton,telephone,diaporama' and 'principal' in g.get_attribute('[data-role=telephone]', 'class'), 'téléphone : « Mon téléphone » entre Photomaton et Diaporama, mis en avant')
    g.screenshot(path=f'{SORTIE}/11-invite.png')
    g.goto(f'{SITE}#s={code}&r=reglages'); time.sleep(0.3)
    ok(g.is_visible('#v-session'), 'invité : lien direct vers réglages refusé')
    g.click('#b-reglages-admin'); g.fill('#i-admin', 'XXXXXXXX'); g.click('#b-admin'); time.sleep(0.5)
    ok('incorrect' in g.inner_text('#m-admin'), 'mauvais code admin refusé')
    g.fill('#i-admin', admin.lower()); g.click('#b-admin')
    g.wait_for_selector('#v-reglages:not([hidden])')
    ok(True, 'bon code admin ouvre les réglages sur un autre appareil')

    # 8. Réglages et ZIP (ordinateur)
    p.goto(f'{SITE}#s={code}&r=reglages')
    p.wait_for_function("document.getElementById('r-compte').value !== ''")
    p.fill('#r-diapo', '12'); p.click('#b-enregistrer-r'); time.sleep(0.6)
    ok(api('session', code)['reglages']['diapo'] == 12, 'réglage enregistré')
    p.wait_for_function("document.querySelectorAll('#galerie img').length === 4")
    p.wait_for_function("[...document.querySelectorAll('#galerie img')].every(i => i.complete && i.naturalWidth > 0)")
    ok(p.evaluate("document.querySelector('#galerie img').naturalWidth") in (270, 300), 'galerie : 4 miniatures (480 px sur le grand côté)')
    p.screenshot(path=f'{SORTIE}/12-reglages.png', full_page=True)
    # Voir une photo en grand (elle passe dans le cache du navigateur), puis ZIP : ne doit pas casser
    p.click('#galerie button:nth-child(2)')
    p.wait_for_function("document.getElementById('img-vision').naturalWidth > 0")
    p.screenshot(path=f'{SORTIE}/13-visionneuse.png')
    p.click('#b-vision-fermer')
    with p.expect_download(timeout=20000) as dl:
        p.click('#b-zip')
    chemin = dl.value.path()
    z = zipfile.ZipFile(chemin)
    ok(z.testzip() is None and len(z.namelist()) == 4, f'ZIP valide avec 4 photos, même après affichage en grand ({z.namelist()})')
    # Supprimer une photo (en deux temps)
    avant = d.evaluate('window.__diapo()')['photos']
    p.click('#galerie button:first-child'); p.wait_for_selector('#visionneuse:not([hidden])')
    p.click('#b-vision-suppr'); time.sleep(0.3)
    ok(len(api('liste', code)['photos']) == 4, 'suppression : rien avant confirmation')
    p.click('#b-vision-suppr'); p.wait_for_selector('#visionneuse', state='hidden')
    ok(len(api('liste', code)['photos']) == 3 and p.evaluate("document.querySelectorAll('#galerie img').length") == 3, 'photo supprimée (serveur et galerie)')
    d.wait_for_function("window.__diapo().photos === 3", timeout=10000)
    ok(avant == 4, 'diaporama : la photo supprimée disparaît')

    # 8 bis. Clôturer une session de test (avec photo) : tout est effacé, le diaporama revient à l'accueil
    c2, a2 = outils.creer()
    outils.envoyer(c2, outils.jpeg_blanc())
    ok(len(api('liste', c2)['photos']) == 1, 'clôture : session de test avec une photo')
    p.evaluate(f"localStorage.setItem('lumaky.v1', JSON.stringify({{admins: {{'{c2}': '{a2}'}}}}))")
    ctx5, d2 = page_neuve(nav, viewport={'width': 1280, 'height': 720})
    d2.goto(f'{SITE}#s={c2}&r=diaporama'); d2.wait_for_selector('#v-diaporama:not([hidden])')
    p.goto(f'{SITE}#s={c2}&r=reglages'); p.reload(); p.wait_for_selector('#v-reglages:not([hidden])')
    p.click('#b-cloturer'); time.sleep(0.3)
    ok('reglages' in api('session', c2), 'clôture : rien avant confirmation')
    p.click('#b-cloturer'); p.wait_for_selector('#v-accueil:not([hidden])', timeout=10000)
    ok('clôturée' in p.inner_text('#m-accueil'), 'clôture : retour à l\'accueil avec message')
    try:
        api('session', c2); ok(False, 'clôture : session effacée sur le serveur')
    except urllib.error.HTTPError as e:
        ok(e.code == 404, 'clôture : session effacée sur le serveur')
    import os
    ok(not os.path.exists(os.path.join(os.environ.get('TMPDIR', '/tmp'), 'lumaky-php/data/sessions', outils.sid(c2))), 'clôture : dossier de la session supprimé')
    d2.wait_for_selector('#v-accueil:not([hidden])', timeout=10000)
    ok(True, 'clôture : le diaporama revient à l\'accueil')

    # 9. Rejoindre avec le code tapé, code inconnu
    p.goto(SITE); p.fill('#i-code', 'ZZZZZZ'); p.click('#b-rejoindre'); time.sleep(0.5)
    ok('introuvable' in p.inner_text('#m-accueil'), 'code inconnu signalé')
    p.fill('#i-code', code.lower()); p.click('#b-rejoindre')
    p.wait_for_selector('#v-session:not([hidden])')
    ok(True, 'rejoindre avec le code tapé à la main')

    nav.close()

print('\n'.join(resultats))
print('Erreurs JS :', erreurs if erreurs else 'aucune')
echecs = [r for r in resultats if r.startswith('ÉCHEC')]
print(f'{len(resultats) - len(echecs)} / {len(resultats)} OK')
sys.exit(1 if echecs or erreurs else 0)
