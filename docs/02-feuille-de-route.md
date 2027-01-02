# Feuille de route noolum (01/01/2027)

Ce document prime sur le cahier des charges quand ils se contredisent.

## Nom
- Le jeu s'appelle noolum, sans aucune majuscule, partout : sous l'icône, dans l'app, les notices, les documents et le dépôt, y compris en début de phrase ou de titre. Les identifiants techniques (code, identifiant d'app) ne changent pas.

## Cap
- Objectif d'apprentissage : abandonné.
- Aucun objectif de jeu pour l'instant : retirer les lueurs, les veilleuses et toute collecte.
- Un monde construit au fil des demandes, en versions bien finies.

## Corrections
- Pompli en marche et en course : c'est le milieu du corps qui tire vers l'avant, le haut traîne un peu vers l'arrière (aujourd'hui la tête plonge en avant). Le reste du personnage est conservé.
- Habitants : mêmes couleurs, plus lumineux.
- Maisons : des côtés de briques sont restés sans mur derrière (mur décalé), notamment la 2e ou 3e à droite depuis le départ. Vérifier toutes les maisons.
- Détails et intérieurs à retravailler en profondeur.
- Caméra : suit bien, Pompli toujours visible.
- Arbres et rochers : on ne les traverse plus.
- Herbe plus réaliste.
- Eau : elle bouge partout. La roue du moulin tourne et entraîne un vrai mécanisme à l'intérieur. Tout reste cohérent à l'œil.

## Mouvements et actions (chacune avec son animation)
- Arbres : sauter en avançant vers un arbre pour s'agripper, grimper, s'y amuser. Les murs ne se grimpent pas.
- Tables : s'accrocher avec les bras puis se hisser.
- Eau : entrer sans limite invisible, nager en surface et en profondeur (3D), voir sous l'eau, commandes intuitives, effet mouillé.
- Lit : s'approcher, le toucher, se coucher sous la couette et dormir.
- Arc : à trouver dans le monde, puis tirer des flèches.
- Outils rangés dans des pièces : prendre, reposer, position sauvegardée, casser certains objets. Maisons et village indestructibles.

## Tank (à part, jamais posé dans le village)
- Assez grand, très soigné, toutes ses animations.
- Écoutille ronde en haut : Pompli s'y tient et reste visible quand il le conduit.
- Tir, explosions, logique de destruction (seule exception : il peut détruire des bâtiments).

## Monde
- Grande île, pas ronde. Le village est dans une vallée entourée de montagnes et de collines, qu'on ne gravit pas toutes. Rivière franchissable à la nage.
- Tout ce qui entoure le village est à refaire et à bien agencer.
- Plusieurs mines vers la montagne : profondeur, éléments aléatoires, galeries qui s'agrandissent quand on creuse.
- Grand château avec intérieur, roi et personnages, assez loin du village, même style.
- Grand lac : surf, paddle, bateaux, jet-ski pilotables ; des gens s'en servent.
- Aéroport : avions de ligne à départs réguliers, voyageurs ; un petit avion pilotable avec cinématique.
- Au-delà des collines : la mer et de petites îles, accessibles en avion.
- Habitants qui utilisent les objets ; animaux bien modélisés dans les prairies.

## Lumière, ciel, temps
- Le temps avance : toutes les périodes de la journée, chacune avec de belles couleurs (le crépuscule actuel plaît).
- Lumière et ombres partout, rendu réaliste. Étudier la lumière précalculée par moment de la journée.
- Ciel de grande qualité (sources externes permises si la licence le permet).

## Performance
- Charger et dessiner seulement ce que la caméra voit, chargement dynamique.
- Chercher des sources fiables sur l'optimisation 3D et les appliquer avec mesures.
- Optimisation continue, sans perte de qualité.

## GitHub
- README soigné, projet bien décrit, icônes une fois la marque choisie.
- Historique : retirer l'adresse e-mail personnelle et les messages recopiés.

## Démarrage
- Écran de démarrage à intégrer après le choix parmi les propositions de marque.

## Plus tard
- Parler aux personnages, missions, noyade.

## Ajouts du 01/01 (soir)
- Couleurs : exploiter réellement toute la gamme Display P3 ; bien prendre en charge le HDR (HDR10).
- Mixage : les pas (herbe comprise) et les autres bruitages sont bien trop forts par rapport à la musique.
- Grimpe (accord du 01/01) : les bras peuvent s’étirer jusqu’à environ 1,7 fois, seulement pendant la grimpe.
