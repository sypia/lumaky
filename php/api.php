<?php
// Lumaky : serveur des sessions et des photos.
// À envoyer par FTP dans le dossier lumaky de sypia.net, avec le dossier data/.
// Le dossier data/ doit être accessible en écriture par PHP.

// Origines autorisées à appeler l'API depuis un navigateur.
$ORIGINES = [
  'https://sypia.github.io',
  'https://sypia.net',
  'https://www.sypia.net',
];
// Pour les tests locaux, un fichier origines_test.php peut ajouter des origines.
if (is_file(__DIR__ . '/origines_test.php')) { include __DIR__ . '/origines_test.php'; }

const DOSSIER = __DIR__ . '/data/sessions';
const ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'; // sans 0, O, 1, I, L
const TAILLE_MAX = 8 * 1024 * 1024; // 8 Mo par montage
const PHOTOS_MAX = 3000;            // par session
const REGLAGES_DEFAUT = [
  'compte' => 5,     // secondes par compte à rebours (photomatons fixes)
  'resultat' => 30,  // secondes d'affichage du résultat
  'diapo' => 10,     // secondes par montage dans le diaporama
];
const REGLAGES_BORNES = [
  'compte' => [1, 30],
  'resultat' => [5, 600],
  'diapo' => [2, 120],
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

function code_valide($code) {
  return is_string($code) && preg_match('/^[' . ALPHABET . ']{6}$/', $code) === 1;
}
function id_valide($id) {
  return is_string($id) && preg_match('/^[0-9a-f]{20}$/', $id) === 1;
}

function dossier_session($code) { return DOSSIER . '/' . $code; }

function lire_session($code) {
  if (!code_valide($code)) { erreur('code invalide'); }
  $f = dossier_session($code) . '/session.json';
  if (!is_file($f)) { erreur('session introuvable', 404); }
  $s = json_decode(file_get_contents($f), true);
  if (!is_array($s)) { erreur('session illisible', 500); }
  return $s;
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
  return $r;
}

// Liste des photos, triée par date d'arrivée.
function lister_photos($code) {
  $f = dossier_session($code) . '/photos.json';
  if (!is_file($f)) { return []; }
  $l = json_decode(file_get_contents($f), true);
  return is_array($l) ? $l : [];
}

// Miniature 270 × 480 pour la galerie des réglages (si GD est disponible, sinon l'image entière).
function miniature($f) {
  $m = substr($f, 0, -4) . '_m.jpg';
  if (is_file($m)) { return $m; }
  if (!function_exists('imagecreatefromjpeg')) { return $f; }
  $src = @imagecreatefromjpeg($f);
  if (!$src) { return $f; }
  $l = imagesx($src); $h = imagesy($src);
  $ml = 270; $mh = (int) round($h * $ml / $l);
  $dst = imagecreatetruecolor($ml, $mh);
  imagecopyresampled($dst, $src, 0, 0, 0, 0, $ml, $mh, $l, $h);
  imagejpeg($dst, $m, 80);
  imagedestroy($src); imagedestroy($dst);
  return is_file($m) ? $m : $f;
}

$action = $_GET['a'] ?? $_POST['a'] ?? '';

switch ($action) {

  case 'creer': {
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') { erreur('POST attendu', 405); }
    if (!is_dir(DOSSIER) && !mkdir(DOSSIER, 0755, true)) { erreur('dossier data non accessible en écriture', 500); }
    for ($essai = 0; $essai < 20; $essai++) {
      $code = hasard(6, ALPHABET);
      if (@mkdir(dossier_session($code), 0755)) { break; }
      $code = null;
    }
    if (!$code) { erreur('impossible de créer la session', 500); }
    mkdir(dossier_session($code) . '/photos', 0755);
    $admin = hasard(8, ALPHABET);
    $session = [
      'code' => $code,
      'admin' => hash('sha256', 'lumaky:' . $admin),
      'cree' => time(),
      'reglages' => REGLAGES_DEFAUT,
      // vertical : 3 photos 16:9 empilées (1080 × 1920) ; horizontal : 3 photos verticales côte à côte (1920 × 1080)
      'format' => (($_POST['format'] ?? '') === 'horizontal') ? 'horizontal' : 'vertical',
    ];
    ecrire_json(dossier_session($code) . '/session.json', $session);
    ecrire_json(dossier_session($code) . '/photos.json', []);
    repondre(['code' => $code, 'admin' => $admin, 'reglages' => $session['reglages'], 'format' => $session['format']]);
  }

  case 'session': {
    $code = strtoupper($_GET['code'] ?? '');
    $s = lire_session($code);
    repondre([
      'code' => $code,
      'reglages' => $s['reglages'],
      'format' => $s['format'] ?? 'vertical',
      'photos' => count(lister_photos($code)),
    ]);
  }

  case 'admin': {
    // Vérifie un code admin (pour ouvrir les réglages sur un autre appareil).
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') { erreur('POST attendu', 405); }
    $code = strtoupper($_POST['code'] ?? '');
    $s = lire_session($code);
    repondre(['ok' => admin_ok($s, $_POST['admin'] ?? '')]);
  }

  case 'reglages': {
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') { erreur('POST attendu', 405); }
    $code = strtoupper($_POST['code'] ?? '');
    $s = lire_session($code);
    if (!admin_ok($s, $_POST['admin'] ?? '')) { erreur('code admin refusé', 403); }
    $entree = json_decode($_POST['reglages'] ?? '{}', true);
    if (!is_array($entree)) { erreur('réglages illisibles'); }
    $s['reglages'] = nettoyer_reglages($entree, $s['reglages']);
    ecrire_json(dossier_session($code) . '/session.json', $s);
    repondre(['reglages' => $s['reglages']]);
  }

  case 'envoyer': {
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') { erreur('POST attendu', 405); }
    $code = strtoupper($_POST['code'] ?? '');
    lire_session($code);
    if (!isset($_FILES['image']) || $_FILES['image']['error'] !== UPLOAD_ERR_OK) {
      $e = $_FILES['image']['error'] ?? -1;
      erreur('image non reçue (erreur ' . $e . ')', ($e === UPLOAD_ERR_INI_SIZE || $e === UPLOAD_ERR_FORM_SIZE) ? 413 : 400);
    }
    $tmp = $_FILES['image']['tmp_name'];
    if (filesize($tmp) > TAILLE_MAX) { erreur('image trop lourde', 413); }
    $info = @getimagesize($tmp);
    if (!$info || $info[2] !== IMAGETYPE_JPEG) { erreur('JPEG attendu'); }

    $fliste = dossier_session($code) . '/photos.json';
    $verrou = fopen(dossier_session($code) . '/verrou', 'c');
    flock($verrou, LOCK_EX);
    $liste = lister_photos($code);
    if (count($liste) >= PHOTOS_MAX) { flock($verrou, LOCK_UN); erreur('session pleine', 409); }
    $id = bin2hex(random_bytes(10));
    if (!move_uploaded_file($tmp, dossier_session($code) . '/photos/' . $id . '.jpg')) {
      flock($verrou, LOCK_UN);
      erreur('enregistrement impossible', 500);
    }
    $liste[] = ['id' => $id, 't' => time(), 'l' => $info[0], 'h' => $info[1]];
    ecrire_json($fliste, $liste);
    flock($verrou, LOCK_UN);
    repondre(['id' => $id, 'n' => count($liste)]);
  }

  case 'supprimer': {
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') { erreur('POST attendu', 405); }
    $code = strtoupper($_POST['code'] ?? '');
    $s = lire_session($code);
    if (!admin_ok($s, $_POST['admin'] ?? '')) { erreur('code admin refusé', 403); }
    $id = $_POST['id'] ?? '';
    if (!id_valide($id)) { erreur('identifiant invalide'); }
    $verrou = fopen(dossier_session($code) . '/verrou', 'c');
    flock($verrou, LOCK_EX);
    $liste = array_values(array_filter(lister_photos($code), function ($p) use ($id) { return $p['id'] !== $id; }));
    ecrire_json(dossier_session($code) . '/photos.json', $liste);
    flock($verrou, LOCK_UN);
    $base = dossier_session($code) . '/photos/' . $id;
    @unlink($base . '.jpg'); @unlink($base . '_m.jpg');
    repondre(['ok' => true, 'n' => count($liste)]);
  }

  case 'cloturer': {
    // Clôture la session : efface définitivement toutes les photos et la session elle-même.
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') { erreur('POST attendu', 405); }
    $code = strtoupper($_POST['code'] ?? '');
    $s = lire_session($code);
    if (!admin_ok($s, $_POST['admin'] ?? '')) { erreur('code admin refusé', 403); }
    $d = dossier_session($code);
    foreach ([$d . '/photos', $d] as $dossier) {
      foreach (@scandir($dossier) ?: [] as $n) {
        if ($n !== '.' && $n !== '..' && is_file($dossier . '/' . $n)) { @unlink($dossier . '/' . $n); }
      }
      @rmdir($dossier);
    }
    if (is_dir($d)) { erreur('effacement incomplet', 500); }
    repondre(['ok' => true]);
  }

  case 'liste': {
    $code = strtoupper($_GET['code'] ?? '');
    $s = lire_session($code);
    repondre(['reglages' => $s['reglages'], 'format' => $s['format'] ?? 'vertical', 'photos' => lister_photos($code)]);
  }

  case 'image': {
    $code = strtoupper($_GET['code'] ?? '');
    $id = $_GET['id'] ?? '';
    if (!code_valide($code) || !id_valide($id)) { erreur('paramètres invalides'); }
    $f = dossier_session($code) . '/photos/' . $id . '.jpg';
    if (!is_file($f)) { erreur('image introuvable', 404); }
    // Les images sont lisibles par n'importe quel site qui connaît leur adresse (aucun cookie en jeu).
    // Toujours le même en-tête : une image gardée en cache reste utilisable par fetch().
    header_remove('Vary');
    header('Access-Control-Allow-Origin: *');
    if (isset($_GET['mini'])) { $f = miniature($f); }
    header('Content-Type: image/jpeg');
    header('Content-Length: ' . filesize($f));
    header('Cache-Control: public, max-age=31536000, immutable');
    if (isset($_GET['dl'])) {
      header('Content-Disposition: attachment; filename="lumaky-' . $code . '-' . substr($id, 0, 6) . '.jpg"');
    }
    readfile($f);
    exit;
  }

  default:
    erreur('action inconnue');
}
