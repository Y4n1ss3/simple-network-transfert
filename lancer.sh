#!/usr/bin/env bash
# Lance (ou relance) le relais en arrière-plan et affiche l'URL à ouvrir.
#   ./lancer.sh          démarre sur le port 443
#   ./lancer.sh stop     arrête le relais
#   PORT=8443 ./lancer.sh  autre port
#   RELAY_TOKEN=monjeton ./lancer.sh   URL stable d'un lancement à l'autre
cd "$(dirname "$(readlink -f "$0")")" || exit 1
PORT="${PORT:-443}"
LOG="$PWD/relay.log"

sudo pkill -f "relay.py $PORT" 2>/dev/null
[ "$1" = "stop" ] && { echo "Relais arrêté."; exit 0; }

SUDO=""; [ "$PORT" -lt 1024 ] && [ "$(id -u)" -ne 0 ] && SUDO="sudo"
$SUDO env RELAY_TOKEN="$RELAY_TOKEN" nohup python3 -u relay.py "$PORT" >"$LOG" 2>&1 &

for _ in $(seq 20); do
  URL=$(grep -o 'http://[^ ]*' "$LOG" 2>/dev/null | head -1)
  [ -n "$URL" ] && { echo "Relais démarré. Ouvrez :"; echo "   $URL"; exit 0; }
  sleep 0.3
done
echo "Échec du démarrage :"; cat "$LOG"; exit 1
