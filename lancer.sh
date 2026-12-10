#!/usr/bin/env bash
# Lance le serveur en arrière-plan, affiche l'URL et l'ouvre dans le navigateur.
#   ./lancer.sh          démarre sur le port 443 ; s'il tourne déjà, ouvre seulement la page
#   ./lancer.sh restart  redémarre (efface le texte partagé, coupe les transferts en cours)
#   ./lancer.sh stop     arrête le serveur
#   PORT=8443 ./lancer.sh  autre port
#   TRANSFERT_TOKEN=monjeton ./lancer.sh   exige un jeton (par défaut : aucun)
#   HTTPS=0 ./lancer.sh  HTTP simple au lieu d'HTTPS (port 80 conseillé : PORT=80 HTTPS=0)
cd "$(dirname "$(readlink -f "$0")")" || exit 1
PORT="${PORT:-443}"
LOG="$PWD/relay.log"

stop_server() { sudo pkill -f "relay.py $PORT" 2>/dev/null; }
[ "$1" = "stop" ] && { stop_server; echo "Transfert arrêté."; exit 0; }

show() {   # affiche l'URL et ouvre le navigateur s'il y a un bureau (rien en SSH sans affichage)
  echo "$1"; echo "   $2"
  if [ -n "$DISPLAY$WAYLAND_DISPLAY" ] && command -v xdg-open >/dev/null; then
    setsid xdg-open "$2" >/dev/null 2>&1 &
  fi
}

# Après un conflit (Ethernet + Wi-Fi sur le même réseau), le Pi peut s'annoncer en « nom-2.local » :
# on redémarre alors avahi pour reprendre le bon nom.
mdns_name() { busctl call org.freedesktop.Avahi / org.freedesktop.Avahi.Server GetHostNameFqdn 2>/dev/null | cut -d'"' -f2; }
WANT="$(hostname).local"; NAME="$(mdns_name)"
if [ -n "$NAME" ] && [ "$NAME" != "$WANT" ]; then
  echo "Le Pi s'annonce en $NAME : correction..."
  sudo systemctl restart avahi-daemon; sleep 8
  NAME="$(mdns_name)"
  [ "$NAME" != "$WANT" ] && echo "Attention : toujours $NAME. Utilisez l'adresse IP : https://$(hostname -I | cut -d' ' -f1)/"
fi

# Déjà lancé : on ne redémarre que si demandé, si une option est donnée ou si l'IP a changé
if pgrep -f "^python3 -u relay\.py $PORT\$" >/dev/null; then
  URL=$(grep -o 'https\?://[^ ]*' "$LOG" 2>/dev/null | head -1)
  IP=$(ip route get 192.0.2.1 2>/dev/null | grep -o 'src [0-9.]*' | cut -d' ' -f2)
  NEW_IP=""
  if [[ "$URL" == https://* && "$IP" =~ ^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.) ]]; then
    grep -qE "IP:${IP//./\\.}(,|\$)" cert/san.txt 2>/dev/null || NEW_IP=1
  fi
  if [ "$1" != "restart" ] && [ -z "$TRANSFERT_TOKEN$RELAY_TOKEN$HTTPS$NEW_IP" ] && [ -n "$URL" ]; then
    show "Transfert déjà démarré (« restart » pour redémarrer). Ouvrez :" "$URL"
    exit 0
  fi
  [ -n "$NEW_IP" ] && echo "L'adresse IP a changé : redémarrage."
fi
stop_server

SUDO=""; [ "$PORT" -lt 1024 ] && [ "$(id -u)" -ne 0 ] && SUDO="sudo"
TOK="${TRANSFERT_TOKEN:-$RELAY_TOKEN}"
ENVV=(); [ -n "$TOK" ] && ENVV+=("TRANSFERT_TOKEN=$TOK"); [ -n "$HTTPS" ] && ENVV+=("HTTPS=$HTTPS")
$SUDO env "${ENVV[@]}" nohup python3 -u relay.py "$PORT" >"$LOG" 2>&1 &

for _ in $(seq 20); do
  URL=$(grep -o 'https\?://[^ ]*' "$LOG" 2>/dev/null | head -1)
  [ -n "$URL" ] && { show "Transfert démarré. Ouvrez :" "$URL"; exit 0; }
  sleep 0.3
done
echo "Échec du démarrage :"; cat "$LOG"; exit 1
