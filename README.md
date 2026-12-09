# Lumaky

Photomaton à partager : 3 photos montées dans une image, récupérables par QR code et affichées en direct dans un diaporama.

Quatre modes. À la création de la session, on coche ceux que les invités pourront choisir (modifiable ensuite dans les réglages) :
- vertical : 1250 × 2000 (format 5:8 du photomaton d'origine), bords de 90 px, 3 photos de 1070 × 570 (un peu plus larges que du 16:9) et bande de 150 px en bas ;
- horizontal : 1920 × 1080, 3 photos verticales (584 × 880, environ 2:3) côte à côte. Les téléphones se tiennent à la verticale ; l'iPad peut être dans les deux sens.
- cadavre exquis : 1080 × 1920, 4 morceaux empilés sans séparation dans une zone de 960 × 1670. Chaque morceau garde la même hauteur de l'image de la caméra (tête, buste, jambes, pieds) ; pendant la prise, les morceaux déjà pris restent figés à l'écran.
- scanner : 1080 × 1920, une ligne descend sur la zone de 960 × 1670 et fige l'image ligne par ligne (effet « slit-scan »). Durée de la descente réglable (10 s par défaut, de 3 à 60 s) pour les photomatons posés ; 10 s fixes sur téléphone, où la ligne part dès qu'on appuie.

Marges de 60 px, bande blanche en bas avec le logo, façon Polaroid (environ 190 px en vertical, 140 px en horizontal).

Thèmes (réglages de la session) : Blanc, Crème, Noir, Bleu nuit, Orange, Turquoise. Ils changent la couleur du fond et du logo (blanc sur les fonds foncés ou colorés). Version payante prévue : retirer le logo et importer ses propres images de fond et de premier plan.

## Organisation

- `index.html` : tout le site (accueil, session, photomaton posé, téléphone, diaporama, réglages, page photo). Publié par GitHub Pages.
- `lib/qrcode.js` : générateur de QR code de Kazuhiko Arase (licence MIT), version 1.4.4.
- `php/` : le serveur, à envoyer sur sypia.net dans le dossier `lumaky`.
- `tests/` : tests automatiques (Playwright, fausse caméra).

## Mise en ligne du serveur (FTP)

Envoyer le **contenu** du dossier `php/` dans le dossier `lumaky` de sypia.net :

```
lumaky/api.php
lumaky/data/.htaccess
lumaky/data/index.html
```

Le dossier `data/` doit être accessible en écriture par PHP (droits 755 en général, 775 si l'hébergeur l'exige). Les sessions et les photos y sont créées automatiquement (`data/sessions/`). Ne pas envoyer `origines_test.php` (tests seulement).

Les origines autorisées à appeler l'API sont en tête de `api.php`.

## Chiffrement

Le serveur ne connaît jamais le code de la session. Le navigateur en tire avec PBKDF2-SHA256 (200 000 itérations, sel `lumaky-v1`, 64 octets) :
- les 32 premiers octets, en hexadécimal : l'identifiant de la session, qui nomme son dossier sur le serveur ;
- les 32 suivants : une clé AES-GCM qui chiffre chaque montage et sa miniature avant l'envoi.

Fichier stocké : `LMK1` + 12 octets d'IV + données AES-GCM (`.bin`). Par FTP, on ne voit que des dossiers aux noms illisibles et des fichiers chiffrés. Limite : le code ne fait que 6 caractères, quelqu'un qui copierait les fichiers et y mettrait beaucoup de calcul pourrait le retrouver en essayant toutes les combinaisons.

## Fonctionnement

- Photomaton posé : au repos, pas de caméra ; un gros bouton par mode accepté (ou un seul « C'est parti ! »). La caméra s'allume au choix du mode, et s'éteint au retour à l'attente.
- Téléphone : l'invité choisit le mode parmi ceux acceptés, puis « Je déclenche » ou « Je pose le téléphone ».

- Une session et toutes ses photos sont effacées automatiquement 48 h après sa création (`DUREE_VIE` dans `api.php`, réglable plus tard dans la version pro). Le serveur fait le ménage au fil des requêtes, au plus toutes les 10 minutes : pas besoin de tâche planifiée.

- Une session a un code de 6 caractères (QR code `#s=CODE`) et un code admin de 8 caractères, gardé sur l'appareil qui l'a créée.
- Après la prise, sur tous les appareils : « Envoyer » (vers le diaporama) ou « Recommencer » (le montage est jeté, rien n'est envoyé). Sans réponse, une barre se remplit sur « Envoyer » et l'envoi part tout seul au bout de 10 s (clé `lumaky.validation.v1` pour changer ce délai dans les tests).
- Réglages de session (photomatons posés seulement) : compte à rebours (5 s), affichage du résultat (30 s), durée par montage dans le diaporama (10 s).
- Le diaporama demande les nouvelles photos toutes les 4 s. On change d'image avec les flèches gauche et droite, ou en glissant du doigt.
- Le ZIP de toutes les photos est fabriqué dans le navigateur (sans compression).

## Tests

```
tests/serveurs.sh                 # site sur :8098, copie du PHP sur :8099
python3 tests/test_parcours.py /tmp
python3 tests/test_horizontal.py /tmp
python3 tests/test_cadavre.py /tmp
python3 tests/test_scanner.py /tmp
python3 tests/test_modes.py /tmp
python3 tests/test_themes.py /tmp
python3 tests/test_validation.py /tmp
python3 tests/test_expiration.py
python3 tests/test_debordements.py /tmp   # rien ne sort de l'écran sur téléphone
```

## Publication

```
./commit.sh "message"
```
