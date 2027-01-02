# noolum

Un jeu 3D à la troisième personne pour iPhone et iPad. On y incarne Pompli, un petit animal à fourrure blanche, dans un village au crépuscule et ses alentours.

Projet personnel en cours de développement (version 0.27.0).

[Le jeu](#le-jeu-aujourdhui) · [Feuille de route](#feuille-de-route) · [Sous le capot](#sous-le-capot) · [Licence](#licence)

**Tous droits réservés.** Ce dépôt n'est ni libre ni open source : voir [Licence](#licence).

## Le jeu aujourd'hui

On se promène librement : pour l'instant, le jeu n'a pas d'objectif.

- **Pompli** marche, court, sprinte, saute et patauge dans l'eau peu profonde. Son pelage se mouille et sèche.
- **Le village** a des ruelles, un pont, et des maisons où l'on entre, certaines avec des étages.
- **Neuf habitants**, des Pomplis de couleur, vaquent chacun à leur métier : boulangerie, pêche, jardin, courrier, moulin, etc.
- **Des animaux** : un chat, un chien et un canard au village, des lapins et des chevreuils dans la forêt.
- **Le son** : musique et ambiances selon le lieu, bruits de pas selon le sol. Les fichiers audio ne font pas partie du dépôt.

Le jeu se joue en mode paysage :

| Geste | Effet |
|---|---|
| Pouce sur la partie gauche | Se déplacer ; tirer plus loin pour sprinter |
| Glisser sur la partie droite | Tourner la caméra |
| Toucher ou maintenir à droite | Sauter |

## Feuille de route

Rien de cette section n'est encore garanti dans le jeu. L'ordre n'est pas un calendrier.

**Corriger et polir**
- Démarche de Pompli, couleurs des habitants, murs et intérieurs des maisons, herbe, eau, collisions avec les arbres et les rochers.

**Nouveaux mouvements**
- Grimper aux arbres, se hisser sur les tables, nager en surface et sous l'eau, dormir dans un lit.
- Trouver un arc et tirer, prendre et reposer des outils, casser certains objets.
- Un tank pilotable, à part du village.

**Agrandir le monde**
- Une grande île : le village dans une vallée, des montagnes, une rivière, des mines qui se creusent.
- Un château et ses habitants, un grand lac avec bateaux et sports nautiques, un aéroport, des avions, des îles au large.

**Lumière et performance**
- Un temps qui avance, avec toutes les périodes de la journée, et un plus beau ciel.
- Chargement selon ce que voit la caméra, optimisation continue sans perte de qualité.

## Sous le capot

| Dossier | Contenu |
|---|---|
| `core/` | Cœur en Rust : monde, déplacements, collisions, caméra, habitants, animaux, eau, règles |
| `engine/` | Moteur de rendu maison en Swift et Metal |
| `app/` | Application iOS (UIKit, audio), projet généré avec XcodeGen |
| `art/` | Scripts qui fabriquent les personnages, le village et la nature |
| `scripts/` | Préparation des données, vérifications et outils de build |
| `game/`, `bridge/` | Ancien prototype sous Godot et son lien avec Rust |
| `docs/` | Conception et notes techniques ; la [feuille de route détaillée](docs/02-feuille-de-route.md) fait foi |

L'application vise iOS et iPadOS 16 ou plus récent. La construction passe par GitHub Actions sur macOS ; un clone seul ne contient pas tout ce qu'il faut pour la reproduire, notamment les sons.

## Licence

Les musiques sont jouées avec la banque d'instruments MuseScore_General (licence MIT) ; notices dans [`app/LICENCES-SONS.txt`](app/LICENCES-SONS.txt), embarquées dans l'application.

Copyright (c) 2026 valentiin123. Tous droits réservés.

Aucune licence n'est accordée sur le contenu de ce dépôt : ni copie, ni modification, ni distribution, ni réutilisation, ni entraînement de modèles d'IA sans autorisation écrite préalable. La consultation et le fork prévus par les conditions de GitHub restent permis. Les éléments de tiers gardent leurs propres licences. Le texte complet est dans [`LICENSE`](LICENSE).

*All rights reserved. This repository is public but not open source.*
