#!/bin/bash
# Lance le site (port 8098) et une copie du PHP (port 8099) pour les tests.
RACINE="$(cd "$(dirname "$0")/.." && pwd)"
COPIE="${TMPDIR:-/tmp}/lumaky-php"
pkill -f "php -S 127.0.0.1:8099" 2>/dev/null; pkill -f "http.server 8098" 2>/dev/null
rm -rf "$COPIE"; mkdir -p "$COPIE"; cp -r "$RACINE/php/." "$COPIE/"
echo '<?php $ORIGINES[] = "http://127.0.0.1:8098";' > "$COPIE/origines_test.php"
(cd "$COPIE" && nohup php -S 127.0.0.1:8099 >/dev/null 2>&1 &)
(cd "$RACINE" && nohup python3 -m http.server 8098 --bind 127.0.0.1 >/dev/null 2>&1 &)
sleep 1
