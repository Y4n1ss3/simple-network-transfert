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
| `cert/` | Autorité de certification locale, certificat du serveur et clés privées, générés au premier lancement (non versionnés). |
| `relay.log` | Journal du serveur (créé par `lancer.sh`). |
| `systeme/` | Option : vérifie le nom `transfert.local` à chaque changement de réseau (voir « Dépannage »). |

## Démarrer et arrêter

Sur le Raspberry Pi, depuis le dossier du projet :

```bash
./lancer.sh          # démarre, affiche l'URL et ouvre le navigateur
./lancer.sh restart  # redémarre
./lancer.sh stop     # arrête
```

S'il tourne déjà, `./lancer.sh` ouvre seulement la page, sans rien interrompre ; il redémarre toutefois si l'IP du Pi a changé ou si une option (`TRANSFERT_TOKEN`, `HTTPS`) est donnée. Après une mise à jour du code, utilisez `restart` (le texte partagé est effacé et les transferts en cours sont coupés).

Si le script est lancé depuis le bureau du Pi, la page s'ouvre dans le navigateur par défaut (pas en SSH sans affichage). Il affiche aussi l'adresse à ouvrir :

```
https://transfert.local/
```

Ouvrez-la dans le navigateur de chaque appareil. Le port 443 étant celui d'HTTPS par défaut, il n'apparaît pas dans l'adresse. Un second serveur sur le port 80 redirige `http://transfert.local` vers HTTPS, donc taper simplement `transfert.local` fonctionne aussi.

**Premier accès : avertissement du navigateur.** Le certificat est signé par une petite autorité de certification créée sur le Pi, que vos appareils ne connaissent pas encore. Installez-la une fois sur chacun (voir « Supprimer l'avertissement du certificat »), ou acceptez simplement l'exception. Avec une exception, la connexion est chiffrée mais le navigateur continue d'afficher « non sécurisé ».

Raccourci facultatif pour taper `transfert` / `transfert stop` de partout :

```bash
echo "alias transfert='$HOME/Documents/Travail/uploadPeer/lancer.sh'" >> ~/.bashrc && source ~/.bashrc
```

## Supprimer l'avertissement du certificat

En bas de la page, la section « Supprimer l'avertissement » propose un bouton **Télécharger le certificat** et rappelle les étapes (un site ne peut pas installer un certificat lui-même). Téléchargez-le ainsi, ou via `https://transfert.local/ca.crt`, sur l'appareil (en acceptant l'avertissement cette fois-là), puis :

- **Windows (Edge, Chrome)**, sans droits administrateur, dans une invite de commandes :
  ```
  certutil -user -addstore Root "%USERPROFILE%\Downloads\transfert-ca.crt"
  ```
  Windows demande confirmation et affiche une empreinte (SHA1). Elle doit être identique à celle donnée sur le Pi par `openssl x509 -in cert/ca.pem -noout -fingerprint -sha1`.
- **Firefox** (Windows ou Linux) : Paramètres → Vie privée et sécurité → Certificats → Afficher les certificats → onglet **Autorités** (pas « Serveurs ») → Importer, puis cocher « identifier des sites web ». Supprimez l'exception éventuellement créée pour ce site dans l'onglet « Serveurs ». Firefox a son propre magasin de certificats.
- **Chromium sur le Raspberry Pi** : inutile de télécharger quoi que ce soit, le certificat est dans `cert/ca.pem`. La commande `certutil` de Linux n'est pas celle de Windows ; elle vient du paquet `libnss3-tools` :
  ```bash
  sudo apt install libnss3-tools
  certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n "Transfert" -i ~/Documents/Travail/uploadPeer/cert/ca.pem
  certutil -d sql:$HOME/.pki/nssdb -L              # vérifie qu'il est dans la liste
  certutil -d sql:$HOME/.pki/nssdb -D -n "Transfert"   # pour le retirer
  ```
- **Android / iOS** : installez le fichier comme certificat d'autorité dans les réglages de sécurité (sur iOS, activez ensuite la confiance dans Réglages → Général → Informations → Réglages de confiance des certificats).

Redémarrez ensuite le navigateur. Sur un ordinateur d'entreprise, vérifiez que l'ajout d'un certificat est autorisé ; la stratégie du poste peut aussi l'interdire.

L'autorité est limitée à `transfert`, `transfert.local`, `localhost` et aux adresses privées (`10.x`, `172.16-31.x`, `192.168.x`, `127.x`) : elle ne peut pas servir à imiter d'autres sites. Elle n'est recréée (et à réinstaller) que si le nom d'hôte change ou si `cert/` est supprimé. Pour la retirer de Windows : `certmgr.msc` → Autorités de certification racines de confiance.

## Utilisation de la page

- **Envoyer** : glissez des fichiers **ou des dossiers** n'importe où sur la page (un cadre bleu indique où déposer), ou cliquez pour choisir des fichiers, ou utilisez « Choisir un dossier… ». L'arborescence des dossiers est conservée.
- **Parcourir** : la liste « Disponibles » affiche les dossiers, **repliés par défaut** ; cliquez sur un dossier pour le déplier ou le replier (les sous-dossiers fonctionnent de même). Dossiers et fichiers sont triés **du plus récent au plus ancien** (date de dépôt ; pour un dossier, celle de son fichier le plus récent), et la date s'affiche à côté de la taille (l'heure si c'est aujourd'hui). L'état déplié/replié est conservé pendant l'actualisation automatique, mais pas au rechargement de la page.
- **Texte partagé** : écrivez ou collez un texte dans la zone « Texte partagé ». Il est **envoyé automatiquement** moins d'une seconde après la dernière frappe, et seulement s'il a changé (Ctrl+Entrée l'envoie tout de suite) ; les autres appareils le reçoivent en 3 secondes environ. **Copier** le met dans le presse-papiers, **Effacer** le vide pour tout le monde. Le texte est gardé **uniquement en mémoire** par le serveur (aucun fichier) : il est effacé quand le serveur s'arrête ou redémarre. Il n'y a qu'un seul texte commun : si deux appareils écrivent en même temps, le dernier envoi l'emporte. Une saisie en cours n'est jamais écrasée par l'actualisation. Limite : **1 Go** ; au-delà de 2 Mo, le texte n'est plus affiché mais proposé en téléchargement. Un navigateur peine avec un champ de plusieurs dizaines de Mo : pour de gros contenus, déposez plutôt un fichier.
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

Le serveur est alors accessible sur `https://transfert.local/` (ajoutez `?t=…` si un jeton est défini).

- Le serveur écoute en **IPv4 et IPv6** : un nom `.local` se résout souvent en IPv6 en premier (c'est le cas sous Windows, où `ping transfert.local` renvoie une adresse IPv6). Au démarrage, `lancer.sh` affiche à la fois l'URL par IP et l'URL par nom.
- Le nom d'hôte du Pi change aussi pour SSH et le reste du système (`ssh raspberry@transfert.local`).
- Sous Windows, la résolution `.local` est intégrée (Windows 10 et suivants) ; testez avec `ping transfert.local`. Si le nom ne se résout pas (mDNS bloqué par un pare-feu ou le routeur), utilisez l'IP.
- Certains navigateurs transforment `transfert.local` en recherche : tapez l'adresse complète avec `https://`.
- Le certificat est généré pour `transfert.local`, le nom d'hôte, `localhost` et l'IP du Pi au moment de la génération ; il est **régénéré automatiquement** si le nom d'hôte ou l'IP changent (rien à réinstaller si seule l'IP change).

## Fonctionnement technique

`relay.py` est un serveur HTTP multi-thread (`ThreadingHTTPServer`) qui sert une page unique (HTML/CSS/JS intégrés) et une petite interface. Si un jeton est défini (voir « Options »), la page est servie sans jeton et toutes les autres routes l'exigent, en en-tête `X-Token` ou en paramètre `?t=` ; sinon aucune route n'en demande.

| Route | Rôle |
|---|---|
| `GET /` | La page web. |
| `GET /ca.crt` | Certificat public de l'autorité locale (sans jeton). |
| `GET /text` | Le texte partagé (réponse 304 si inchangé, grâce à `ETag` ; `?dl=1` le télécharge). |
| `POST /text` | Remplace le texte partagé (1 Go maximum), gardé en mémoire. |
| `GET /list` | Liste JSON `[{"name": "dossier/fichier.ext", "size": octets, "mtime": secondes}]` de tous les fichiers. |
| `GET /f/<chemin>` | Télécharge un fichier. |
| `GET /zip/<dossier>` | Télécharge un dossier en ZIP (flux, sans compression ni fichier temporaire). |
| `POST /up?name=<chemin>` | Reçoit un fichier (corps de la requête) ; crée les sous-dossiers nécessaires. Écrit d'abord dans un fichier temporaire `.nom.part`, renommé à la fin : un envoi interrompu ne laisse pas de fichier tronqué. |
| `POST /del?name=<chemin>` | Supprime un fichier ou un dossier (récursif), puis les dossiers parents devenus vides. |

La page construit l'arborescence côté navigateur à partir de la liste à plat (`/list`). Elle ne se redessine que si la liste a changé, ce qui conserve les dossiers dépliés.

## Options

| Option | Exemple | Effet |
|---|---|---|
| Port | `PORT=8443 ./lancer.sh` | Autre port (par défaut **443**). Les ports < 1024 demandent `sudo` (géré par le script). L'adresse contient alors le port (`https://transfert.local:8443/`). |
| Jeton | `TRANSFERT_TOKEN=monjeton ./lancer.sh` | **Par défaut, aucun jeton.** Cette option exige un jeton : l'adresse devient `https://transfert.local/?t=monjeton`. |
| HTTP simple | `PORT=80 HTTPS=0 ./lancer.sh` | Désactive HTTPS (pas de certificat, pas d'avertissement, mais trafic en clair). Adresse : `http://transfert.local/`. |
| Lancement manuel | `python3 relay.py 8443 /chemin/dossier` | Port et dossier de stockage au choix, sans `lancer.sh`. |

> Le port 443 a été choisi parce qu'il est autorisé en sortie sur le PC d'entreprise concerné ; le port 80 (redirection) l'est aussi. Sur un autre réseau, n'importe quel port libre convient.
>
> Le certificat est généré avec la commande `openssl` (présente par défaut sur Raspberry Pi OS). Sans elle, lancez avec `HTTPS=0`.

## Sécurité

- **Par défaut, aucun jeton** : n'importe quel appareil qui atteint le Pi (invités, objets connectés, PC infecté) peut lire, envoyer et supprimer des fichiers, et une page web malveillante ouverte dans un navigateur du réseau peut envoyer des requêtes au serveur. Un nom prévisible comme `transfert.local` facilite ces tentatives. Réservez ce mode à un réseau de confiance ; sur un Wi-Fi partagé, lancez avec `TRANSFERT_TOKEN=...` (protection légère : seul celui qui connaît l'adresse complète peut agir).
- Le trafic est **chiffré en HTTPS**, avec une autorité locale : tant qu'elle n'est pas installée, rien ne garantit l'identité du serveur (acceptez l'avertissement seulement sur votre propre réseau). Avec `HTTPS=0`, le trafic est en clair.
- Le texte partagé reste en mémoire sur le Pi jusqu'à l'arrêt du serveur, et il est lisible par tout appareil qui y accède : effacez un mot de passe après usage. Un texte très volumineux occupe d'autant la mémoire du Pi.
- Les clés privées sont dans `cert/` (`ca.key`, `key.pem`, droits 600, non versionnées) : ne les partagez pas. Qui détient `ca.key` peut se faire passer pour le serveur auprès des appareils qui ont installé l'autorité.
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
| `Address already in use` au lancement | Le port est déjà pris (ancien serveur oublié). `sudo ss -ltnp \| grep ':443'` puis `sudo kill <pid>`, ou `pkill -f http.server`. Si seul le port 80 est pris, le serveur démarre quand même, sans la redirection HTTP. |
| `transfert.local` introuvable, alors que l'adresse IP fonctionne | Le Pi s'annonce peut-être en `transfert-2.local` après un conflit de nom (observé avec Ethernet et Wi-Fi actifs sur le même réseau). Lancez `./lancer.sh`, qui le détecte et redémarre `avahi-daemon`. Pour que ce soit automatique à chaque changement de réseau, installez la vérification fournie : `./systeme/installer.sh` (retrait : `./systeme/installer.sh desinstaller`). |
| La page ne s'ouvre pas depuis un appareil | Vérifiez l'adresse (`https://`, et `?t=…` si un jeton est défini) et que `./lancer.sh` est actif. Test réseau Windows : `Test-NetConnection IP -Port 443` (utilisez l'IP : cette commande ne résout pas toujours les noms `.local`). |
| Firefox : `SSL_ERROR_RX_RECORD_TOO_LONG` | Le navigateur parle HTTPS à un serveur en HTTP, ou l'inverse : le serveur a été lancé avec `HTTPS=0`, ou vous avez tapé `https://` sur un serveur HTTP. Utilisez l'adresse affichée par `./lancer.sh`. |
| Avertissement « Connexion non sécurisée » / « Votre connexion n'est pas privée » | L'autorité locale n'est pas installée sur l'appareil (voir « Supprimer l'avertissement du certificat »), le navigateur n'a pas été redémarré, ou vous utilisez une adresse absente du certificat (relancez le serveur après un changement d'IP). |
| Chromium / Chrome / Edge : « Vérifiez votre connexion Internet » en téléchargeant le certificat | Cause probable : le navigateur refuse un téléchargement depuis un site dont il ne reconnaît pas encore le certificat. Utilisez le bouton **Télécharger le certificat** en bas de la page (après Ctrl+F5), ou Firefox ; sur le Pi, prenez directement `cert/ca.pem`. |
| `certutil : commande introuvable` (Linux) | `sudo apt install libnss3-tools`. La syntaxe `certutil -user -addstore Root` ne vaut que sous Windows. |
| Impossible de générer le certificat | `openssl` est absent ou en erreur : installez-le (`sudo apt install openssl`) ou lancez avec `HTTPS=0`. |
| Bannière rouge « ⚠ Jeton invalide ou absent » (la zone de dépôt disparaît) | Un jeton est défini (`TRANSFERT_TOKEN`) et l'adresse n'a pas le bon `?t=…`. Utilisez l'adresse affichée par `./lancer.sh`. Un téléchargement direct avec un mauvais jeton affiche une page « ⚠ Jeton invalide ». Sans `TRANSFERT_TOKEN`, cette bannière n'apparaît pas. |
| Bannière rouge « ⚠ Serveur injoignable » | Le serveur est arrêté ou le réseau est coupé. Relancez `./lancer.sh` ; la bannière disparaît toute seule quand la connexion revient. |
| « Échec de la suppression (500) » | Fichier appartenant à root (créé avant le correctif des droits) : `sudo chown -R $USER: shared`. |
| L'affichage ne correspond pas à la dernière version (icônes, boutons manquants) | Le navigateur garde l'ancienne page en cache après une mise à jour de `relay.py` : lancez `./lancer.sh restart`, puis rechargez avec Ctrl+F5. |
| `erreur réseau` lors de l'envoi | Connexion coupée, ou fichier illisible côté navigateur. Réessayez ; consultez `relay.log`. |

## Pistes d'amélioration

- Démarrage automatique au boot (service `systemd` avec jeton fixe).
- Nettoyage automatique des anciens fichiers, limite d'espace disque.
