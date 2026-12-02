# UploadPeer

Petit serveur de dépôt de fichiers pour un réseau local, utilisable depuis n'importe quel navigateur.
Sans installation ni dépendance : **Python 3 (bibliothèque standard)** côté serveur, un navigateur côté client.

Pensé pour un Raspberry Pi qui sert de point d'échange entre plusieurs appareils, y compris un PC d'entreprise qui ne peut utiliser que certains ports sortants. Le serveur utilise **HTTPS sur le port 443** par défaut, donc l'adresse n'a pas de port : `https://transfert.local`.

## Contenu du dossier

| Fichier | Rôle |
|---|---|
| `relay.py` | Serveur HTTPS + page web intégrée. |
| `lancer.sh` | Démarre / arrête le serveur en arrière-plan. |
| `shared/` | Dossier où sont stockés les fichiers reçus. |
| `cert/` | Certificat auto-signé et clé privée, générés au premier lancement (non versionnés). |
| `relay.log` | Journal du serveur (créé par `lancer.sh`). |

## Démarrer et arrêter

Sur le Raspberry Pi, depuis le dossier du projet :

```bash
./lancer.sh          # démarre (ou redémarre) et affiche l'URL à ouvrir
./lancer.sh stop     # arrête
```

Le script affiche l'adresse à ouvrir :

```
https://transfert.local/
```

Ouvrez-la dans le navigateur de chaque appareil. Le port 443 étant celui d'HTTPS par défaut, il n'apparaît pas dans l'adresse. Un second serveur sur le port 80 redirige `http://transfert.local` vers HTTPS, donc taper simplement `transfert.local` fonctionne aussi.

**Premier accès : avertissement du navigateur.** Le certificat est auto-signé (généré par le serveur, aucune autorité ne l'a signé), donc le navigateur affiche « Connexion non sécurisée ». C'est attendu : cliquez sur « Avancé » puis « Accepter le risque et continuer » (Firefox) ou « Continuer vers le site » (Chrome/Edge). Le trafic est bien chiffré ; l'avertissement signifie seulement que le navigateur ne peut pas vérifier l'identité du serveur.

Raccourci facultatif pour taper `transfert` / `transfert stop` de partout :

```bash
echo "alias transfert='$HOME/Documents/Travail/uploadPeer/lancer.sh'" >> ~/.bashrc && source ~/.bashrc
```

## Utilisation de la page

- **Envoyer** : glissez des fichiers **ou des dossiers** dans la zone en pointillés, ou cliquez pour choisir des fichiers, ou utilisez « Choisir un dossier… ». L'arborescence des dossiers est conservée.
- **Parcourir** : la liste « Disponibles » affiche les dossiers, **repliés par défaut** ; cliquez sur un dossier pour le déplier ou le replier (les sous-dossiers fonctionnent de même). Les fichiers placés à la racine s'affichent sous les dossiers. L'état déplié/replié est conservé pendant l'actualisation automatique, mais pas au rechargement de la page.
- **Télécharger un fichier** : cliquez sur son nom.
- **Télécharger un dossier** : bouton **⬇ ZIP** sur la ligne du dossier ; il contient tout son contenu, sous-dossiers compris. Le ZIP est généré à la volée (sans fichier temporaire, non compressé), donc un gros dossier démarre tout de suite, mais la taille totale n'est pas connue à l'avance : le navigateur n'affiche pas de pourcentage.
- **Supprimer un fichier** : bouton 🗑 à droite du fichier (confirmation demandée, suppression définitive). Un dossier devenu vide est supprimé automatiquement.
- **Supprimer un dossier** : bouton 🗑 sur la ligne du dossier. La confirmation indique le nom, le nombre de fichiers et la taille totale ; la suppression est **définitive** et emporte tout le contenu, sous-dossiers et fichiers cachés compris. Les liens symboliques ne sont jamais suivis ni supprimés.
- La liste se met à jour toute seule toutes les 3 secondes, sur tous les appareils. Jusqu'à 3 envois se font en parallèle.
- **Thème** : la page suit le thème clair ou sombre du système. Les icônes (dossier, chevrons, téléchargement, poubelle) sont des SVG qui reprennent la couleur du texte, donc restent lisibles dans les deux thèmes ; la poubelle passe en rouge au survol.
- **Erreurs** : une bannière rouge s'affiche en haut si le jeton est invalide ou si le serveur est injoignable (voir « Dépannage »).

Les fichiers sont stockés sur le Pi dans `shared/`, avec les droits de votre utilisateur : vous pouvez les lire, déplacer ou supprimer directement depuis le Pi, sans `sudo`.

## Accès par un nom (ex. `transfert.local`)

L'adresse IP du Pi peut changer d'un réseau à l'autre. Raspberry Pi OS publie déjà son nom d'hôte sur le réseau local (mDNS, service `avahi-daemon`) : le Pi est donc joignable en `<nom d'hôte>.local`, sans rien installer. Il suffit de lui donner le nom voulu :

```bash
sudo raspi-config nonint do_hostname transfert  # change le nom d'hôte (et /etc/hosts)
sudo systemctl restart avahi-daemon             # republie le nom sur le réseau
```

Le relais est alors accessible sur `https://transfert.local/` (ajoutez `?t=…` si un jeton est défini).

- Le serveur écoute en **IPv4 et IPv6** : un nom `.local` se résout souvent en IPv6 en premier (c'est le cas sous Windows, où `ping transfert.local` renvoie une adresse IPv6). Au démarrage, `lancer.sh` affiche à la fois l'URL par IP et l'URL par nom.
- Le nom d'hôte du Pi change aussi pour SSH et le reste du système (`ssh raspberry@transfert.local`).
- Sous Windows, la résolution `.local` est intégrée (Windows 10 et suivants) ; testez avec `ping transfert.local`. Si le nom ne se résout pas (mDNS bloqué par un pare-feu ou le routeur), utilisez l'IP.
- Certains navigateurs transforment `transfert.local` en recherche : tapez l'adresse complète avec `https://`.
- Le certificat est généré pour `transfert.local`, le nom d'hôte, `localhost` et l'IP du Pi au moment de la génération ; il est **régénéré automatiquement** si le nom d'hôte ou l'IP changent (le navigateur redemandera alors d'accepter l'exception).

## Fonctionnement technique

`relay.py` est un serveur HTTP multi-thread (`ThreadingHTTPServer`) qui sert une page unique (HTML/CSS/JS intégrés) et une petite interface. Si un jeton est défini (voir « Options »), la page est servie sans jeton et toutes les autres routes l'exigent, en en-tête `X-Token` ou en paramètre `?t=` ; sinon aucune route n'en demande.

| Route | Rôle |
|---|---|
| `GET /` | La page web. |
| `GET /list` | Liste JSON `[{"name": "dossier/fichier.ext", "size": octets}]` de tous les fichiers. |
| `GET /f/<chemin>` | Télécharge un fichier. |
| `GET /zip/<dossier>` | Télécharge un dossier en ZIP (flux, sans compression ni fichier temporaire). |
| `POST /up?name=<chemin>` | Reçoit un fichier (corps de la requête) ; crée les sous-dossiers nécessaires. Écrit d'abord dans un fichier temporaire `.nom.part`, renommé à la fin : un envoi interrompu ne laisse pas de fichier tronqué. |
| `POST /del?name=<chemin>` | Supprime un fichier ou un dossier (récursif), puis les dossiers parents devenus vides. |

La page construit l'arborescence côté navigateur à partir de la liste à plat (`/list`). Elle ne se redessine que si la liste a changé, ce qui conserve les dossiers dépliés.

## Options

| Option | Exemple | Effet |
|---|---|---|
| Port | `PORT=8443 ./lancer.sh` | Autre port (par défaut **443**). Les ports < 1024 demandent `sudo` (géré par le script). L'adresse contient alors le port (`https://transfert.local:8443/`). |
| Jeton | `RELAY_TOKEN=monjeton ./lancer.sh` | **Par défaut, aucun jeton.** Cette option exige un jeton : l'adresse devient `https://transfert.local/?t=monjeton`. |
| HTTP simple | `PORT=80 HTTPS=0 ./lancer.sh` | Désactive HTTPS (pas de certificat, pas d'avertissement, mais trafic en clair). Adresse : `http://transfert.local/`. |
| Lancement manuel | `python3 relay.py 8443 /chemin/dossier` | Port et dossier de stockage au choix, sans `lancer.sh`. |

> Le port 443 a été choisi parce qu'il est autorisé en sortie sur le PC d'entreprise concerné ; le port 80 (redirection) l'est aussi. Sur un autre réseau, n'importe quel port libre convient.
>
> Le certificat est généré avec la commande `openssl` (présente par défaut sur Raspberry Pi OS). Sans elle, lancez avec `HTTPS=0`.

## Sécurité

- **Par défaut, aucun jeton** : n'importe quel appareil qui atteint le Pi (invités, objets connectés, PC infecté) peut lire, envoyer et supprimer des fichiers, et une page web malveillante ouverte dans un navigateur du réseau peut envoyer des requêtes au relais. Un nom prévisible comme `transfert.local` facilite ces tentatives. Réservez ce mode à un réseau de confiance ; sur un Wi-Fi partagé, lancez avec `RELAY_TOKEN=...` (protection légère : seul celui qui connaît l'adresse complète peut agir).
- Le trafic est **chiffré en HTTPS**, mais avec un certificat auto-signé : le chiffrement protège contre l'écoute du réseau, pas contre un appareil qui se ferait passer pour le relais (acceptez l'avertissement seulement sur votre propre réseau). Avec `HTTPS=0`, le trafic est en clair.
- La clé privée du certificat est dans `cert/key.pem` (droits 600, non versionnée) : ne la partagez pas.
- Les noms de fichiers sont filtrés : `..`, les chemins absolus et les noms cachés (commençant par `.`) sont refusés ; rien ne peut être écrit ou supprimé hors de `shared/`.
- Lancé via `sudo` (port 443), le serveur **abandonne les droits root** juste après l'ouverture du port.
- Un fichier envoyé sous un nom déjà présent **remplace** l'ancien sans avertissement.
- La suppression d'un dossier est récursive et définitive ; les liens symboliques ne sont jamais suivis ni supprimés, et la racine `shared/` elle-même ne peut pas être supprimée.

## Limites

- Aucune limite de taille ni de format dans le code : la limite est l'espace disque du Pi (`df -h /home`). Les fichiers sont écrits par morceaux de 1 Mo, donc la mémoire n'est pas un problème. Seul un fichier de 3 Mo a été testé en local.
- Pas de suppression automatique des anciens fichiers.
- Pas de reprise d'un transfert interrompu (le fichier partiel est supprimé).
- Un dossier vide créé à la main dans `shared/` n'apparaît pas dans la liste, et les noms cachés (commençant par `.`) sont ignorés, y compris dans les ZIP.
- Pas de démarrage automatique au boot.

## Dépannage

| Symptôme | Cause probable / action |
|---|---|
| `Address already in use` au lancement | Le port est déjà pris (ancien serveur oublié). `sudo ss -ltnp \| grep ':443'` puis `sudo kill <pid>`, ou `pkill -f http.server`. Si seul le port 80 est pris, le relais démarre quand même, sans la redirection HTTP. |
| La page ne s'ouvre pas depuis un appareil | Vérifiez l'adresse (`https://`, et `?t=…` si un jeton est défini) et que `./lancer.sh` est actif. Test réseau Windows : `Test-NetConnection IP -Port 443` (utilisez l'IP : cette commande ne résout pas toujours les noms `.local`). |
| Firefox : `SSL_ERROR_RX_RECORD_TOO_LONG` | Le navigateur parle HTTPS à un serveur en HTTP, ou l'inverse : le serveur a été lancé avec `HTTPS=0`, ou vous avez tapé `https://` sur un serveur HTTP. Utilisez l'adresse affichée par `./lancer.sh`. |
| Avertissement « Connexion non sécurisée » / « Votre connexion n'est pas privée » | Normal avec un certificat auto-signé : acceptez l'exception (voir « Démarrer et arrêter »). Il réapparaît si le nom d'hôte ou l'IP du Pi change (le certificat est régénéré). |
| Impossible de générer le certificat | `openssl` est absent ou en erreur : installez-le (`sudo apt install openssl`) ou lancez avec `HTTPS=0`. |
| Bannière rouge « ⚠ Jeton invalide ou absent » (la zone de dépôt disparaît) | Un jeton est défini (`RELAY_TOKEN`) et l'adresse n'a pas le bon `?t=…`. Utilisez l'adresse affichée par `./lancer.sh`. Un téléchargement direct avec un mauvais jeton affiche une page « ⚠ Jeton invalide ». Sans `RELAY_TOKEN`, cette bannière n'apparaît pas. |
| Bannière rouge « ⚠ Serveur injoignable » | Le serveur est arrêté ou le réseau est coupé. Relancez `./lancer.sh` ; la bannière disparaît toute seule quand la connexion revient. |
| « Échec de la suppression (500) » | Fichier appartenant à root (créé avant le correctif des droits) : `sudo chown -R $USER: shared`. |
| L'affichage ne correspond pas à la dernière version (icônes, boutons manquants) | Le navigateur garde l'ancienne page en cache après une mise à jour de `relay.py` : relancez `./lancer.sh`, puis rechargez avec Ctrl+F5. |
| `erreur réseau` lors de l'envoi | Connexion coupée, ou fichier illisible côté navigateur. Réessayez ; consultez `relay.log`. |

## Pistes d'amélioration

- Démarrage automatique au boot (service `systemd` avec jeton fixe).
- HTTPS (certificat auto-signé) pour chiffrer le trafic.
- Nettoyage automatique des anciens fichiers, limite d'espace disque.
