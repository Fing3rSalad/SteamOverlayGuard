# Steam Overlay Guard

[English](README.md) · **Français**

**Plugin Decky expérimental pour la Lenovo Legion Go 2 sous Bazzite en mode Jeu.**

Quand Steam Input est désactivé, certains jeux reçoivent aussi les commandes utilisées dans le menu Steam et le menu d’accès rapide (QAM). On peut ainsi déplacer un personnage ou valider une action en parcourant les réglages de Decky. Steam Overlay Guard intercepte les commandes de la manette pendant la navigation et les transmet à Steam avec les glyphes de la cible active.

Ce comportement est particulièrement utile pour les émulateurs et les jeux console recompilés sur PC qui ont besoin d’un accès direct au gyroscope de la DualSense Edge. Steam Overlay Guard fonctionne de manière autonome.

**Utilisez un seul relais à la fois.** [Legion Go 2 Controller](https://github.com/Fing3rSalad/legion-go-2-controller) propose une protection par profil de jeu depuis la version 1.4.0. Si vous utilisez cette fonction, désinstallez le plugin autonome. Si vous préférez une protection automatique sans installer le plugin complet, choisissez cette version autonome.

[ Télécharger la dernière version pour Decky ](https://github.com/Fing3rSalad/SteamOverlayGuard/releases/latest)

## Nouveautés de la version 0.2.6

- Les boutons Steam et QAM suivent le chemin natif. Un second appui sur le même bouton doit fermer le menu sans le rouvrir.
- Dans les dix secondes qui suivent le réveil, le relais peut rétablir la protection après deux retours en mode `Pass` si le jeu, le menu, la manette et le routage restent identiques. Un changement de cible ou un appui sur Steam ou QAM annule cette récupération.

## Compatibilité

| Cible virtuelle InputPlumber | Comportement |
| --- | --- |
| DualSense Edge (`ds5-edge`) | Protection automatique et glyphes PlayStation |
| Xbox Elite (`xbox-elite`) | Protection automatique et glyphes Xbox |
| Steam Deck (`deck-uhid`) | Toujours exclue, même lors d’un changement en jeu. Steam Input doit rester activé pour cette cible. |
| Autres cibles, manettes externes ou plusieurs contrôleurs | Hors du périmètre pris en charge |

La version 0.2.6 suit **la cible virtuelle active**, quel que soit le réglage Steam Input du jeu. La protection s’applique à tous les jeux sans interrupteur par profil. Elle ne change ni la cible, ni les profils, ni les options de lancement utilisées notamment par OptiMako.

Lancez les jeux depuis Steam comme d’habitude. Les raccourcis non-Steam, les émulateurs et les jeux Proton peuvent bénéficier du même mécanisme. Aucune bibliothèque à placer dans les jeux. Les essais sur Legion Go 2 ont notamment couvert Faceship, Super Mario Odyssey et Super Mario Galaxy. La compatibilité de chaque jeu reste à vérifier.

## Installer et vérifier

1. Avec Decky Loader installé, téléchargez **SteamOverlayGuard-v0.2.6.zip** dans les [fichiers de la version](https://github.com/Fing3rSalad/SteamOverlayGuard/releases/tag/v0.2.6). Les archives automatiques « Source code » servent au développement.
2. Dans les réglages de Decky, activez le mode développeur et utilisez l’installation depuis un fichier ZIP. Sélectionnez l’archive intacte.
3. Lancez un jeu avec une des deux cibles prises en charge. Le relais démarre automatiquement au chargement du plugin. Ouvrez le QAM puis Decky → Steam Overlay Guard pour consulter son état.
4. Dans un endroit sans risque pour votre partie, essayez la croix, le stick gauche, Valider, Retour et L1/R1 dans les deux menus. Vérifiez que le jeu reste immobile et que les commandes reviennent à la fermeture. Avec une DualSense Edge, vérifiez aussi le gyro avant et après.

Pour retirer le plugin, fermez le jeu puis désinstallez Steam Overlay Guard dans Decky.

## Fonctionnement et limites

Le relais écoute les événements X11 de Big Picture et Gamescope, ainsi que les changements de cible et les entrées D-Bus d’InputPlumber. Il vérifie le jeu au premier plan et la manette reconnue par Steam. Quand un menu prend le focus, le composite passe de `Pass` à `GamepadOnly`. Le relais envoie la navigation à Steam sous forme de commandes manette, sans simuler de clavier. Il rend le mode `Pass` à la fermeture. Aucun sondage continu ni limite de durée du menu.

- L’interception affecte tous les lecteurs du composite. Évitez les autres logiciels qui modifient simultanément son mode. Le relais s’abstient si le routage est ambigu, si plusieurs jeux sont actifs ou si les glyphes ne correspondent pas.
- La pression qui ouvre le QAM peut déjà avoir atteint le jeu. Sur Faceship, elle peut faire sauter le personnage. Une commande peut aussi passer au réveil, à la sortie de la cible Steam Deck ou pendant une relance. Le gyroscope peut rester actif derrière le menu.
- En cas de panne du relais, un processus de secours tente de restituer les commandes. Decky autorise deux relances automatiques sur 60 secondes glissantes. Après une troisième panne rapprochée, utilisez **Relancer le relais** dans Decky. Pendant l’arrêt, le jeu peut recevoir les commandes des menus. Le secours dépend de la disponibilité d’InputPlumber et ne couvre pas une panne simultanée des deux processus.
- Le plugin dépend d’interfaces internes de Steam susceptibles de changer. Il utilise le débogueur local de Steam sur `127.0.0.1:8080`, Xwayland sur `:0`, Gamescope, InputPlumber et une unité systemd utilisateur transitoire. Le compte doit déjà pouvoir modifier le mode d’interception. Aucune règle Polkit ni unité permanente n’est installée.

## Adapter un fork à une autre console

Je maintiens cette version pour la Legion Go 2 uniquement. Je ne prendrai pas en charge les autres modèles, faute de pouvoir les tester sur du matériel réel. Les forks sont bienvenus. Le portage peut être relativement simple si la console expose le même routage InputPlumber et le même environnement Steam. Aucune variante de ROG Ally n’a été validée ici.

1. Sur la console cible, inspectez `GamepadOrder` du gestionnaire D-Bus `org.shadowblip.InputPlumber`. Relevez le nom exact du composite intégré, son mode, ses `TargetDevices` et ses `DbusDevices`. Vérifiez la présence d’une seule manette virtuelle et d’une seule route qui émet les signaux `InputEvent`.
2. Dans [guard.py](guard.py), adaptez le test du nom `Lenovo Legion Go 2` dans `detect()` avec une liste explicite de modèles vérifiés. Conservez les contrôles du mode, du propriétaire D-Bus et du routage. Gardez `deck-uhid` exclu. Pour les deux mêmes cibles virtuelles, commencez avec la table `TYPES` existante.
3. Vérifiez le nom de la fenêtre Big Picture, l’affichage X11, la correspondance des boutons et les glyphes. En mode Jeu avec un jeu actif et le relais arrêté, lancez `/usr/bin/python3 -IBu guard.py --check`. Ce diagnostic en lecture seule doit aboutir à `ready` avant un essai d’interception.
4. Vérifiez que la console transmet les appuis Steam et QAM lors du retour en mode `Pass`. Le relais ignore `ui_guide` et `ui_quick` pour éviter un double déclenchement. Si la console ne les transmet pas, adaptez `Guard.event()` et les tests associés.
5. Testez sur matériel réel les deux menus, les boutons maintenus, le gyro, les changements de cible, la veille, le redémarrage et la reprise après panne. Vérifiez le retour en mode `Pass` avec `inputplumber device 0 intercept get` si le composite concerné est le numéro 0.

Une manette USB ou Bluetooth qui contourne InputPlumber demande un autre mécanisme d’interception. Ajouter son nom à la liste ne suffit pas.

## Construire et tester

Utilisez Node.js avec npm et Python 3. Le relais Linux requiert aussi python-xlib, dbus-python, PyGObject, Soup 3, xwininfo et busctl.

```sh
npm ci
npx tsc --noEmit
npm run build
python3 -B -m unittest test_guard test_startup test_recovery
python3 package_release.py
```

Le ZIP installable se trouve dans `build/`. Les tests du secours utilisent des processus jetables sous Linux et sont ignorés sur les autres systèmes.

## Licence

Le code original du plugin est sous [licence 0BSD](LICENSE). Vous pouvez le copier, le modifier, le redistribuer et l’intégrer à votre propre projet, y compris commercialement.

L’interface compilée inclut une partie de [@decky/api 1.1.3](https://github.com/SteamDeckHomebrew/loader-api) sous [LGPL 2.1](LICENSE.DECKY). Les dépendances conservent leurs licences respectives. Le ZIP contient les sources de cette bibliothèque dans `source/decky-api/`. Pour reconstruire avec une version modifiée, remplacez la bibliothèque dans `node_modules/@decky/api` après `npm ci`, puis relancez la compilation et la création du ZIP.

Le mainteneur a défini le comportement et réalisé les essais sur sa Legion Go 2. Codex (OpenAI) a contribué au diagnostic, au développement et aux tests.
