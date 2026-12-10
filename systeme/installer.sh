#!/bin/sh
# Installe (ou, avec « desinstaller », retire) la vérification automatique du nom transfert.local.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
if [ "$1" = "desinstaller" ]; then
  sudo rm -f /usr/local/sbin/transfert-nom-mdns /etc/NetworkManager/dispatcher.d/90-transfert-nom-mdns
  echo "Retiré."; exit 0
fi
sudo install -m 755 -o root -g root transfert-nom-mdns /usr/local/sbin/transfert-nom-mdns
sudo install -m 755 -o root -g root 90-transfert-nom-mdns /etc/NetworkManager/dispatcher.d/90-transfert-nom-mdns
echo "Installé : le nom est vérifié à chaque changement de réseau."
