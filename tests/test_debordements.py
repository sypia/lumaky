"""Vérifie qu'aucun élément ne sort de l'écran sur téléphone (portrait et paysage).
Lancer tests/serveurs.sh d'abord. python3 tests/test_debordements.py [dossier_captures]"""
import json, sys, time, urllib.request, urllib.parse
from playwright.sync_api import sync_playwright
SITE = 'http://127.0.0.1:8098/'; API = 'http://127.0.0.1:8099/api.php'
SORTIE = sys.argv[1] if len(sys.argv) > 1 else '/tmp'
r = json.load(urllib.request.urlopen(API + '?a=creer', b'x=1'))
rh = json.load(urllib.request.urlopen(API + '?a=creer', b'format=horizontal'))
codeh = rh['code']
code, admin = r['code'], r['admin']
# une photo pour la page photo et le diaporama
from PIL import Image; import io
b = io.BytesIO(); Image.new('RGB', (1080, 1920), 'white').save(b, 'JPEG')
bord = '----x'; corps = (f'--{bord}\r\nContent-Disposition: form-data; name="code"\r\n\r\n{code}\r\n--{bord}\r\n'
  f'Content-Disposition: form-data; name="image"; filename="a.jpg"\r\nContent-Type: image/jpeg\r\n\r\n').encode() + b.getvalue() + f'\r\n--{bord}--\r\n'.encode()
req = urllib.request.Request(API + '?a=envoyer', corps, {'Content-Type': 'multipart/form-data; boundary=' + bord})
pid = json.load(urllib.request.urlopen(req))['id']

MESURE = """([W, H]) => {
  const mauvais = [];
  document.querySelectorAll('body *').forEach(el => {
    if (el.closest('[hidden]') || el.classList.contains('cadre169')) return;
    const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') return;
    const r = el.getBoundingClientRect(); if (!r.width || !r.height) return;
    const fixe = el.closest('.ecran, .diapo, .resultat, .tourner');
    if (r.right > W + 1 || r.left < -1 || (fixe && (r.bottom > H + 1 || r.top < -1)))
      mauvais.push((el.id || el.className || el.tagName) + ' [' + Math.round(r.left) + ',' + Math.round(r.top) + ',' + Math.round(r.right) + ',' + Math.round(r.bottom) + ']');
    if (el.scrollWidth > el.clientWidth + 1 && cs.overflowX === 'visible' && el.children.length === 0 && el.textContent.trim())
      mauvais.push('texte coupé : ' + (el.id || el.className || el.tagName));
  });
  if (document.documentElement.scrollWidth > W + 1 || innerWidth > W + 1) mauvais.push('page plus large que l\\'écran');
  return mauvais;
}"""
VUES_PORTRAIT = [('accueil', ''), ('session', f'#s={code}'), ('telephone', f'#s={code}&r=telephone'),
  ('reglages', f'#s={code}&r=reglages'), ('photo', f'#p={code}.{pid}'), ('diaporama', f'#s={code}&r=diaporama')]
VUES_PORTRAIT_H = [('manuel', 'manuel'), ('pose', 'pose')]
VUES_PAYSAGE = [('manuel', 'manuel'), ('pose', 'pose'), ('diaporama', f'#s={code}&r=diaporama'), ('photo', f'#p={code}.{pid}')]
total = 0; problemes = []
with sync_playwright() as pw:
    nav = pw.chromium.launch(args=['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'])
    for (l, h) in [(390, 844), (360, 740), (320, 568), (430, 932)]:
        for orient, vues, cs in [('portrait', VUES_PORTRAIT, code), ('paysage', VUES_PAYSAGE, code), ('portrait', VUES_PORTRAIT_H, codeh)]:
            vp = {'width': l, 'height': h} if orient == 'portrait' else {'width': h, 'height': l}
            ctx = nav.new_context(viewport=vp, is_mobile=True, has_touch=True, device_scale_factor=2)
            ctx.add_init_script(f"localStorage.setItem('lumaky.api.v1','{API}');localStorage.setItem('lumaky.v1', JSON.stringify({{admins: {{'{code}': '{admin}'}}, nouvelle: '{code}'}}))")
            p = ctx.new_page()
            for nom, cible in vues:
                if cible in ('manuel', 'pose'):
                    p.goto(f'{SITE}#s={cs}&r=telephone'); p.reload(); p.wait_for_selector('#v-tel:not([hidden])')
                    p.click('#b-mode-manuel' if cible == 'manuel' else '#b-mode-pose')
                    p.wait_for_function("[...document.querySelectorAll('video')].some(v => v.videoWidth > 0)")
                else:
                    p.goto(SITE + cible); p.reload()
                time.sleep(1.2)
                m = p.evaluate(MESURE, [vp['width'], vp['height']]); total += 1
                if m:
                    problemes.append(f'{l}x{h} {orient} {nom}' + (' (horizontal)' if cs != code else '') + ': ' + '; '.join(m[:6]))
                    p.screenshot(path=f'{SORTIE}/debord-{l}-{orient}-{nom}.png')
            ctx.close()
    nav.close()
print('\n'.join(problemes) if problemes else 'aucun débordement')
print(f'{total - len(problemes)} / {total} écrans OK')
sys.exit(1 if problemes else 0)
