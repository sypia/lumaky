#!/bin/bash
# Publie une nouvelle version : ./commit.sh "message"
set -e
cd "$(dirname "$0")"
[ -n "$1" ] || { echo 'Usage : ./commit.sh "message"'; exit 1; }
N=$(( $(git rev-list --count HEAD 2>/dev/null || echo 0) + 1 ))
V="1.$N"
echo "$V" > version.txt
sed -i -E "s/(<meta name=\"lumaky-version\" content=\")[^\"]*\"/\1$V\"/" index.html
sed -i -E "s#(lib/[a-z0-9_.-]+\.js)\?v=[^\"]*\"#\1?v=$V\"#g" index.html
git add -A
git commit -q -m "$1"
git push -q origin HEAD
echo "Publié : version $V"
