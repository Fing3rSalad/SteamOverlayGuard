# SteamOverlayGuard

**Statut expérimental · v0.1.0-alpha.4.** Le projet reste en alpha pendant les prochains essais sur la Legion Go 2. La compatibilité dépend des versions de Bazzite, de Gamescope, d’InputPlumber et du client Steam.

SteamOverlayGuard isole le jeu des commandes de la DualSense virtuelle quand un menu Steam prend le focus. Il transmet la croix, le stick gauche, Valider, Retour et les boutons de tranche L1/R1 à la navigation manette de Steam pour garder les glyphes PlayStation.

## Installation

- Dans les réglages de Decky, active le mode développeur puis utilise l’installation depuis un fichier ZIP.
- Decky charge le service avec les droits root pour que Polkit autorise la modification du mode InputPlumber. Le focus Gamescope est lu avec le compte de la session Steam.
- Ouvre SteamOverlayGuard dans le menu Decky et active **Activer le relais** pour la session en cours.
- Active **Lancer au démarrage** pour démarrer automatiquement le relais au prochain chargement de Decky. Ce réglage est désactivé par défaut et conservé après redémarrage.
- Coupe **Activer le relais** pour arrêter le service. À la fermeture du menu ou à l’arrêt du relais, le plugin rétablit le mode précédent d’InputPlumber.
- Si le relais est activé, il libère la manette avant la veille et retrouve automatiquement InputPlumber et Steam au réveil.
- Le relais écoute les changements de focus Gamescope et d’état de la fenêtre Steam. Une vérification toutes les deux secondes permet de retrouver la session si un observateur s’arrête.

Cette alpha cible la session de jeu Gamescope sous Bazzite avec Decky et une seule DualSense ou DualSense Edge virtuelle gérée par InputPlumber. Le relais utilise l’interface privée de navigation de Steam et le point de débogage local déjà utilisé par Decky. Il attend que la navigation manette de Steam soit disponible avant d’intercepter les commandes.

## Construire le plugin

Installe Node.js et pnpm, puis exécute les commandes suivantes à la racine du dépôt.

```sh
pnpm install
pnpm run check
pnpm run build
```

Pour produire le ZIP installable de la version enregistrée dans Git, exécute cette commande depuis la racine du dépôt. Le dossier `SteamOverlayGuard/` sera à la racine de l’archive.

```sh
git archive --format=zip --prefix=SteamOverlayGuard/ -o SteamOverlayGuard-v0.1.0-alpha.4.zip HEAD
```

## Développement et validation

Le projet a été conçu et testé sous la direction de son mainteneur. **Codex (OpenAI)** a participé au diagnostic, écrit le prototype et le plugin Decky, revu le code et préparé les archives alpha. Le mainteneur a réalisé les essais manuels sur sa Legion Go 2 et a piloté les choix de comportement, notamment la conservation des glyphes manette.

Les essais ont couvert Wind Waker HD et TOTK Recomp, les deux menus Steam et la reprise après veille. Le démarrage automatique a été testé en rechargeant le service dans un environnement isolé. Sa validation après un redémarrage complet de la console reste à faire.

L’interface compilée inclut une partie de `@decky/api` 1.1.3. La licence de cette dépendance figure dans `LICENSE.DECKY`.
