# UploadPeer

Petit serveur de dépôt de fichiers pour un réseau local, utilisable depuis n'importe quel navigateur.
Sans installation ni dépendance : **Python 3 (bibliothèque standard)** côté serveur, un navigateur côté client.

Pensé pour un Raspberry Pi qui sert de point d'échange entre plusieurs appareils, y compris un PC d'entreprise qui ne peut utiliser que certains ports sortants (le port **443** par défaut).

## Contenu du dossier

| Fichier | Rôle |
|---|---|
| `relay.py` | Serveur HTTP + page web intégrée. |
| `lancer.sh` | Démarre / arrête le serveur en arrière-plan. |
| `shared/` | Dossier où sont stockés les fichiers reçus. |
| `relay.log` | Journal du serveur (créé par `lancer.sh`). |

## Démarrer et arrêter

Sur le Raspberry Pi, depuis le dossier du projet :

```bash
./lancer.sh          # démarre (ou redémarre) et affiche l'URL à ouvrir
./lancer.sh stop     # arrête
```

Le script affiche une adresse du type :

```
http://192.168.1.6:443/?t=AbCdEf123456
```

Ouvrez **cette adresse complète** (le jeton `?t=…` en fait partie) dans le navigateur de chaque appareil, en gardant `http://` (pas `https://`).

Raccourci facultatif pour taper `relais` / `relais stop` de partout :

```bash
echo "alias relais='$HOME/Documents/Travail/uploadPeer/lancer.sh'" >> ~/.bashrc && source ~/.bashrc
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

## Fonctionnement technique

`relay.py` est un serveur HTTP multi-thread (`ThreadingHTTPServer`) qui sert une page unique (HTML/CSS/JS intégrés) et une petite interface. La page est servie sans jeton ; toutes les autres routes exigent le jeton, en en-tête `X-Token` ou en paramètre `?t=`.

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
| Port | `PORT=8443 ./lancer.sh` | Autre port (par défaut **443**). Les ports < 1024 demandent `sudo` (géré par le script). |
| Jeton fixe | `RELAY_TOKEN=monjeton ./lancer.sh` | URL identique à chaque démarrage (sinon le jeton change à chaque lancement). |
| Lancement manuel | `python3 relay.py 8443 /chemin/dossier` | Port et dossier de stockage au choix, sans `lancer.sh`. |

> Le port 443 a été choisi parce qu'il est autorisé en sortie sur le PC d'entreprise concerné. Sur un autre réseau, n'importe quel port libre convient.

## Sécurité

- L'accès est protégé **uniquement par le jeton** de l'URL : partagez-la seulement avec les appareils concernés, et choisissez un jeton difficile à deviner si vous le fixez.
- Le trafic est du **HTTP en clair** (pas de chiffrement) : n'utilisez le serveur que sur un réseau de confiance.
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
| `Address already in use` au lancement | Le port est déjà pris (ancien serveur oublié). `sudo ss -ltnp \| grep ':443'` puis `sudo kill <pid>`, ou `pkill -f http.server`. |
| La page ne s'ouvre pas depuis un appareil | Vérifiez l'URL complète (avec `?t=…`), `http://`, et que `./lancer.sh` est actif. Test réseau Windows : `Test-NetConnection IP -Port 443`. |
| Bannière rouge « ⚠ Jeton invalide ou absent » (la zone de dépôt disparaît) | L'URL n'a pas le bon `?t=…`, ou le serveur a été relancé et le jeton a changé. Utilisez l'URL affichée par `./lancer.sh`, ou fixez `RELAY_TOKEN`. Un téléchargement direct avec un mauvais jeton affiche une page « ⚠ Jeton invalide ». |
| Bannière rouge « ⚠ Serveur injoignable » | Le serveur est arrêté ou le réseau est coupé. Relancez `./lancer.sh` ; la bannière disparaît toute seule quand la connexion revient. |
| « Échec de la suppression (500) » | Fichier appartenant à root (créé avant le correctif des droits) : `sudo chown -R $USER: shared`. |
| L'affichage ne correspond pas à la dernière version (icônes, boutons manquants) | Le navigateur garde l'ancienne page en cache après une mise à jour de `relay.py` : relancez `./lancer.sh`, puis rechargez avec Ctrl+F5. |
| `erreur réseau` lors de l'envoi | Connexion coupée, ou fichier illisible côté navigateur. Réessayez ; consultez `relay.log`. |

## Pistes d'amélioration

- Démarrage automatique au boot (service `systemd` avec jeton fixe).
- HTTPS (certificat auto-signé) pour chiffrer le trafic.
- Nettoyage automatique des anciens fichiers, limite d'espace disque.
