<?php
// Lumaky : serveur des sessions et des photos.
// À envoyer par FTP dans le dossier lumaky de sypia.net, avec le dossier data/.
// Le dossier data/ doit être accessible en écriture par PHP.
//
// Chiffrement : le serveur ne connaît jamais le code de la session.
// Le navigateur en tire (PBKDF2) un identifiant de 64 caractères, qui nomme le dossier de la session,
// et une clé AES qui chiffre chaque montage avant l'envoi. Les fichiers stockés sont illisibles sans le code.

// Origines autorisées à appeler l'API depuis un navigateur.
$ORIGINES = [
  'https://sypia.github.io',
  'https://sypia.net',
  'https://www.sypia.net',
];
// Pour les tests locaux, un fichier origines_test.php peut ajouter des origines.
if (is_file(__DIR__ . '/origines_test.php')) { include __DIR__ . '/origines_test.php'; }

const DOSSIER = __DIR__ . '/data/sessions';
const ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'; // codes admin : sans 0, O, 1, I, L
const TAILLE_MAX = 8 * 1024 * 1024;  // 8 Mo par montage chiffré
const MINI_MAX = 1024 * 1024;        // 1 Mo par miniature chiffrée
const PHOTOS_MAX = 3000;             // par session
const DUREE_VIE = 48 * 3600;         // une session et ses photos sont effacées 48 h après la création
const NETTOYAGE_INTERVALLE = 600;    // on cherche les sessions expirées au plus toutes les 10 minutes
const ENTETE = 'LMK1';               // début de chaque fichier chiffré (puis 12 octets d'IV, puis AES-GCM)
const REGLAGES_DEFAUT = [
  'compte' => 5,     // secondes par compte à rebours (photomatons fixes)
  'resultat' => 30,  // secondes d'affichage du résultat
  'diapo' => 10,     // secondes par montage dans le diaporama
  'scan' => 10,      // secondes de descente de la ligne (mode scanner)
  'theme' => 'blanc', // thème des montages (couleur du fond et du logo)
];
// Thèmes de la version gratuite (les couleurs sont dans index.html)
const THEMES = ['blanc', 'creme', 'noir', 'nuit', 'orange', 'turquoise'];
// Modes de prise : vertical (3 photos empilées, 1250 × 2000), horizontal (3 photos verticales, 1920 × 1080),
// cadavre (cadavre exquis, 4 bandes, 1080 × 1920), scanner (ligne qui descend, 1080 × 1920)
const MODES = ['vertical', 'horizontal', 'cadavre', 'scanner'];
const REGLAGES_BORNES = [
  'compte' => [1, 30],
  'resultat' => [5, 600],
  'diapo' => [2, 120],
  'scan' => [3, 60],
];

$origine = $_SERVER['HTTP_ORIGIN'] ?? '';
if ($origine !== '' && in_array($origine, $ORIGINES, true)) {
  header('Access-Control-Allow-Origin: ' . $origine);
  header('Vary: Origin');
}
if (($_SERVER['REQUEST_METHOD'] ?? '') === 'OPTIONS') { http_response_code(204); exit; }

function repondre($donnees, $statut = 200) {
  http_response_code($statut);
  header('Content-Type: application/json; charset=utf-8');
  header('Cache-Control: no-store');
  echo json_encode($donnees, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
  exit;
}
function erreur($message, $statut = 400) { repondre(['erreur' => $message], $statut); }

function hasard($longueur, $alphabet) {
  $s = '';
  $n = strlen($alphabet);
  for ($i = 0; $i < $longueur; $i++) { $s .= $alphabet[random_int(0, $n - 1)]; }
  return $s;
}

function session_valide($s) { return is_string($s) && preg_match('/^[0-9a-f]{64}$/', $s) === 1; }
function id_valide($id) { return is_string($id) && preg_match('/^[0-9a-f]{20}$/', $id) === 1; }

function dossier_session($s) { return DOSSIER . '/' . $s; }
function param_session() {
  $s = strtolower($_GET['s'] ?? $_POST['s'] ?? '');
  if (!session_valide($s)) { erreur('session invalide'); }
  return $s;
}

// Modes acceptés par une session (les sessions plus anciennes n'avaient qu'un « format »)
function modes_session($d) {
  $m = $d['modes'] ?? [$d['format'] ?? 'vertical'];
  return array_values(array_intersect(MODES, $m));
}
function lire_modes($texte) {
  $m = array_values(array_intersect(MODES, explode(',', (string) $texte)));
  if (!$m) { erreur('au moins un mode attendu'); }
  return $m;
}

function expiration($d) { return (int) ($d['expire'] ?? (($d['cree'] ?? 0) + DUREE_VIE)); }

function lire_session($s) {
  $f = dossier_session($s) . '/session.json';
  if (!is_file($f)) { erreur('session introuvable', 404); }
  $d = json_decode(file_get_contents($f), true);
  if (!is_array($d)) { erreur('session illisible', 500); }
  if (expiration($d) <= time()) { effacer_session($s); erreur('session introuvable', 404); }
  return $d;
}

// Efface une session et toutes ses photos
function effacer_session($s) {
  $dos = dossier_session($s);
  foreach ([$dos . '/photos', $dos] as $dossier) {
    foreach (@scandir($dossier) ?: [] as $n) {
      if ($n !== '.' && $n !== '..' && is_file($dossier . '/' . $n)) { @unlink($dossier . '/' . $n); }
    }
    @rmdir($dossier);
  }
  return !is_dir($dos);
}

// Efface les sessions expirées (appelé à chaque requête, mais travaille au plus toutes les 10 minutes)
function nettoyer_sessions() {
  if (!is_dir(DOSSIER)) { return; }
  $marque = DOSSIER . '/.nettoyage';
  if (is_file($marque) && filemtime($marque) > time() - NETTOYAGE_INTERVALLE) { return; }
  @touch($marque);
  foreach (@scandir(DOSSIER) ?: [] as $n) {
    if (!session_valide($n)) { continue; }
    $f = DOSSIER . '/' . $n . '/session.json';
    if (is_file($f)) {
      $d = json_decode(@file_get_contents($f), true);
      if (is_array($d) && expiration($d) <= time()) { effacer_session($n); }
    } elseif (@filemtime(DOSSIER . '/' . $n) < time() - 86400) {
      effacer_session($n);   // création interrompue
    }
  }
}

function ecrire_json($fichier, $donnees) {
  $tmp = $fichier . '.' . bin2hex(random_bytes(4)) . '.tmp';
  file_put_contents($tmp, json_encode($donnees, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT));
  rename($tmp, $fichier);
}

function admin_ok($session, $admin) {
  if (!is_string($admin) || $admin === '') { return false; }
  return hash_equals($session['admin'], hash('sha256', 'lumaky:' . strtoupper(trim($admin))));
}

function nettoyer_reglages($entree, $actuels) {
  $r = $actuels;
  foreach (REGLAGES_BORNES as $cle => $bornes) {
    if (isset($entree[$cle]) && is_numeric($entree[$cle])) {
      $v = (int) round($entree[$cle]);
      $r[$cle] = max($bornes[0], min($bornes[1], $v));
    }
  }
  if (isset($entree['theme']) && in_array($entree['theme'], THEMES, true)) { $r['theme'] = $entree['theme']; }
  return $r;
}

// Liste des photos, triée par date d'arrivée.
function lister_photos($s) {
  $f = dossier_session($s) . '/photos.json';
  if (!is_file($f)) { return []; }
  $l = json_decode(file_get_contents($f), true);
  return is_array($l) ? $l : [];
}

// Vérifie qu'un fichier envoyé est bien un fichier chiffré Lumaky (le contenu lui-même est illisible ici).
function fichier_chiffre($champ, $max, $obligatoire) {
  if (!isset($_FILES[$champ]) || $_FILES[$champ]['error'] === UPLOAD_ERR_NO_FILE) {
    if ($obligatoire) { erreur('image non reçue'); }
    return null;
  }
  $e = $_FILES[$champ]['error'];
  if ($e !== UPLOAD_ERR_OK) { erreur('image non reçue (erreur ' . $e . ')', ($e === UPLOAD_ERR_INI_SIZE || $e === UPLOAD_ERR_FORM_SIZE) ? 413 : 400); }
  $tmp = $_FILES[$champ]['tmp_name'];
  $taille = filesize($tmp);
  if ($taille > $max) { erreur('image trop lourde', 413); }
  if ($taille < 4 + 12 + 16 || file_get_contents($tmp, false, null, 0, 4) !== ENTETE) { erreur('fichier chiffré attendu'); }
  return $tmp;
}

$action = $_GET['a'] ?? $_POST['a'] ?? '';
nettoyer_sessions();

switch ($action) {

  case 'creer': {
    // Le navigateur choisit le code, et n'envoie que l'identifiant qu'il en tire.
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') { erreur('POST attendu', 405); }
    $s = param_session();
    if (!is_dir(DOSSIER) && !mkdir(DOSSIER, 0755, true)) { erreur('dossier data non accessible en écriture', 500); }
    if (!@mkdir(dossier_session($s), 0755)) { erreur('session déjà existante', 409); }
    mkdir(dossier_session($s) . '/photos', 0755);
    $admin = hasard(8, ALPHABET);
    $session = [
      'admin' => hash('sha256', 'lumaky:' . $admin),
      'cree' => time(),
      'expire' => time() + DUREE_VIE,
      'reglages' => REGLAGES_DEFAUT,
      // vertical : 3 photos 16:9 empilées (1080 × 1920) ; horizontal : 3 photos verticales côte à côte (1920 × 1080)
      'modes' => lire_modes($_POST['modes'] ?? ($_POST['format'] ?? 'vertical')),
    ];
    ecrire_json(dossier_session($s) . '/session.json', $session);
    ecrire_json(dossier_session($s) . '/photos.json', []);
    repondre(['admin' => $admin, 'reglages' => $session['reglages'], 'modes' => $session['modes'], 'expire' => $session['expire']]);
  }

  case 'session': {
    $s = param_session();
    $d = lire_session($s);
    repondre([
      'reglages' => $d['reglages'] + REGLAGES_DEFAUT,
      'modes' => modes_session($d),
      'expire' => expiration($d),
      'photos' => count(lister_photos($s)),
    ]);
  }

  case 'admin': {
    // Vérifie un code admin (pour ouvrir les réglages sur un autre appareil).
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') { erreur('POST attendu', 405); }
    $s = param_session();
    $d = lire_session($s);
    repondre(['ok' => admin_ok($d, $_POST['admin'] ?? '')]);
  }

  case 'reglages': {
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') { erreur('POST attendu', 405); }
    $s = param_session();
    $d = lire_session($s);
    if (!admin_ok($d, $_POST['admin'] ?? '')) { erreur('code admin refusé', 403); }
    $entree = json_decode($_POST['reglages'] ?? '{}', true);
    if (!is_array($entree)) { erreur('réglages illisibles'); }
    $d['reglages'] = nettoyer_reglages($entree, $d['reglages'] + REGLAGES_DEFAUT);
    if (isset($_POST['modes'])) { $d['modes'] = lire_modes($_POST['modes']); unset($d['format']); }
    ecrire_json(dossier_session($s) . '/session.json', $d);
    repondre(['reglages' => $d['reglages'], 'modes' => modes_session($d)]);
  }

  case 'envoyer': {
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') { erreur('POST attendu', 405); }
    $s = param_session();
    lire_session($s);
    $image = fichier_chiffre('image', TAILLE_MAX, true);
    $mini = fichier_chiffre('mini', MINI_MAX, false);
    $l = (int) ($_POST['l'] ?? 0); $h = (int) ($_POST['h'] ?? 0);
    if ($l < 1 || $h < 1 || $l > 10000 || $h > 10000) { erreur('dimensions invalides'); }

    $verrou = fopen(dossier_session($s) . '/verrou', 'c');
    flock($verrou, LOCK_EX);
    $liste = lister_photos($s);
    if (count($liste) >= PHOTOS_MAX) { flock($verrou, LOCK_UN); erreur('session pleine', 409); }
    $id = bin2hex(random_bytes(10));
    $base = dossier_session($s) . '/photos/' . $id;
    if (!move_uploaded_file($image, $base . '.bin')) { flock($verrou, LOCK_UN); erreur('enregistrement impossible', 500); }
    if ($mini) { move_uploaded_file($mini, $base . '_m.bin'); }
    $liste[] = ['id' => $id, 't' => time(), 'l' => $l, 'h' => $h];
    ecrire_json(dossier_session($s) . '/photos.json', $liste);
    flock($verrou, LOCK_UN);
    repondre(['id' => $id, 'n' => count($liste)]);
  }

  case 'supprimer': {
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') { erreur('POST attendu', 405); }
    $s = param_session();
    $d = lire_session($s);
    if (!admin_ok($d, $_POST['admin'] ?? '')) { erreur('code admin refusé', 403); }
    $id = $_POST['id'] ?? '';
    if (!id_valide($id)) { erreur('identifiant invalide'); }
    $verrou = fopen(dossier_session($s) . '/verrou', 'c');
    flock($verrou, LOCK_EX);
    $liste = array_values(array_filter(lister_photos($s), function ($p) use ($id) { return $p['id'] !== $id; }));
    ecrire_json(dossier_session($s) . '/photos.json', $liste);
    flock($verrou, LOCK_UN);
    $base = dossier_session($s) . '/photos/' . $id;
    @unlink($base . '.bin'); @unlink($base . '_m.bin');
    repondre(['ok' => true, 'n' => count($liste)]);
  }

  case 'cloturer': {
    // Clôture la session : efface définitivement toutes les photos et la session elle-même.
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') { erreur('POST attendu', 405); }
    $s = param_session();
    $d = lire_session($s);
    if (!admin_ok($d, $_POST['admin'] ?? '')) { erreur('code admin refusé', 403); }
    if (!effacer_session($s)) { erreur('effacement incomplet', 500); }
    repondre(['ok' => true]);
  }

  case 'liste': {
    $s = param_session();
    $d = lire_session($s);
    repondre(['reglages' => $d['reglages'] + REGLAGES_DEFAUT, 'modes' => modes_session($d), 'expire' => expiration($d), 'photos' => lister_photos($s)]);
  }

  case 'image': {
    // Renvoie le fichier chiffré tel quel : le navigateur le déchiffre avec la clé tirée du code.
    $s = param_session();
    $id = $_GET['id'] ?? '';
    if (!id_valide($id)) { erreur('paramètres invalides'); }
    $base = dossier_session($s) . '/photos/' . $id;
    $f = (isset($_GET['mini']) && is_file($base . '_m.bin')) ? $base . '_m.bin' : $base . '.bin';
    if (!is_file($f)) { erreur('image introuvable', 404); }
    header_remove('Vary');
    header('Access-Control-Allow-Origin: *');
    header('Content-Type: application/octet-stream');
    header('Content-Length: ' . filesize($f));
    header('Cache-Control: public, max-age=31536000, immutable');
    readfile($f);
    exit;
  }

  default:
    erreur('action inconnue');
}
