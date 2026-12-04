#!/usr/bin/env bash
# Lance (ou relance) le relais en arrière-plan et affiche l'URL à ouvrir.
#   ./lancer.sh          démarre sur le port 443
#   ./lancer.sh stop     arrête le relais
#   PORT=8443 ./lancer.sh  autre port
#   TRANSFERT_TOKEN=monjeton ./lancer.sh   exige un jeton (par défaut : aucun)
#   HTTPS=0 ./lancer.sh  HTTP simple au lieu d'HTTPS (port 80 conseillé : PORT=80 HTTPS=0)
cd "$(dirname "$(readlink -f "$0")")" || exit 1
PORT="${PORT:-443}"
LOG="$PWD/relay.log"

sudo pkill -f "relay.py $PORT" 2>/dev/null
[ "$1" = "stop" ] && { echo "Transfert arrêté."; exit 0; }

SUDO=""; [ "$PORT" -lt 1024 ] && [ "$(id -u)" -ne 0 ] && SUDO="sudo"
TOK="${TRANSFERT_TOKEN:-$RELAY_TOKEN}"
ENVV=(); [ -n "$TOK" ] && ENVV+=("TRANSFERT_TOKEN=$TOK"); [ -n "$HTTPS" ] && ENVV+=("HTTPS=$HTTPS")
$SUDO env "${ENVV[@]}" nohup python3 -u relay.py "$PORT" >"$LOG" 2>&1 &

for _ in $(seq 20); do
  URL=$(grep -o 'https\?://[^ ]*' "$LOG" 2>/dev/null | head -1)
  [ -n "$URL" ] && { echo "Transfert démarré. Ouvrez :"; echo "   $URL"; exit 0; }
  sleep 0.3
done
echo "Échec du démarrage :"; cat "$LOG"; exit 1
