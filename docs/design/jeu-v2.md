> Abandonné le 01/01/2027 : aucun objectif de jeu (`docs/02-feuille-de-route.md`). Gardé pour l'historique.

# Les lueurs du soir, version 2

Retour de Valentin (27/12) sur la 0.23.0 : il ne voit pas l'intérêt des petites choses qui volent, à rehausser, et n'a pas du tout compris le jeu. Écrit avant le code. Rien n'est essayé sur iPhone.

Pourquoi la 0.23 ne se comprend pas (lu dans le code) : une lueur donnée s'éteint en entrant dans la veilleuse ; rien ne dit combien il en faut ; rien ne montre la première veilleuse ; personne ne réagit.

## Les habitants (changement du 27/12)
Ce sont désormais des Pomplis de couleur, chacun avec un métier (`village-pomplis.md`, branche `art/village-pomplis`) ; le héros reste le seul blanc. Chaque veilleuse est à l'un d'eux et brille dans sa couleur : boulangère Mielle (la première), jardinier Ramille, facteur Timbrelin, meunier Épautin, pêcheur Ondelin, balayeur Houpin, allumeur de lampadaires Veillou, horlogère Tinteline. La lavandière Bulline n'en a pas (8 veilleuses pour 9 habitants). Le propriétaire montre et fête la sienne s'il est à moins de 8 m ; sinon le plus proche le fait. Le code les reconnaît à leur routine (`brioche`, `falot`…) : **tant que les nouveaux modèles ne sont pas intégrés, ce sont les anciennes créatures qui jouent ces métiers**.

## Trois boucles comparées

| | A. La veilleuse des habitants | B. La grande lanterne | C. La farandole |
|---|---|---|---|
| Boucle | 3 lueurs remplissent la veilleuse d'un habitant, il fête ça | les 24 remplissent un seul monument sur la place | les lueurs font une traîne qu'on mène à travers des passages |
| Compris en 30 s en voyant | un habitant montre une veilleuse à 3 places vides | un grand objet sombre au loin | une traîne qui grandit, but peu clair |
| En faisant | un premier cycle complet en 10 à 15 s | premier effet faible (1/24) | plaisir immédiat de bouger, pas de fin |
| Récompense visible | les 3 lueurs tournent au-dessus, colonne de lumière visible de loin | une seule montée, lente | spectacle qui ne laisse rien dans le village |
| Habitants | chaque veilleuse est à quelqu'un | indirect | aucun |
| Cours, plus tard | une veilleuse = un ouvrage, rappel avant qu'elle prenne | un seul verrou, trop rare | mal adapté (rappel en courant) |
| Coût | petit : mêmes données, même sauvegarde | moyen (objet à modéliser) | fort (passages, règles) |

**Choix : A.** C'est la seule où le but se voit, se termine en quelques secondes et change le village.

## Ce qui change
1. **Trois places vides** (points pâles) tournent au-dessus de chaque veilleuse. Une lueur donnée y reste, allumée : on compte d'un coup d'œil.
2. **Veilleuse pleine** : le halo gonfle une fois, une colonne de lumière reste au-dessus (on voit de loin ce qui est fait), son propriétaire (ou le plus proche, moins de 8 m) se tourne vers Pompli et fête ça 4 s.
3. **Première minute**, tant qu'aucune veilleuse n'est pleine :
   - la boulangère, propriétaire de la première veilleuse, s'arrête, regarde Pompli, puis montre la veilleuse (il se tourne et tend les bras) ;
   - un filet de points de lumière coule de Pompli vers la lueur à prendre, puis, lueur prise, vers la veilleuse ;
   - la colonne de la veilleuse visée palpite ;
   - les 12 premières secondes, à l'arrêt et sans toucher à la caméra, elle se tourne doucement vers le but.
4. **Ensuite**, le filet revient seulement après 25 s sans rien prendre ni donner.
5. **Lueurs** plus grosses, qui palpitent et ondulent davantage, chacune avec une étincelle qui tourne autour.

Aucun texte, menu ni bouton. Gestes, places et sauvegarde (`glows.v1`) inchangés.

## Algorithme et coût
- Par image : `O(24 + 8)`, tableaux fixes, aucune allocation. Le choix du but parcourt 8 veilleuses et 24 lueurs une fois ; le choix de l'habitant, 12 acteurs, seulement quand un signe commence.
- Dessin : le même appel instancié, 112 carrés au lieu de 32 (3,6 Ko par `setVertexBytes`, limite 4 Ko). Les nouveaux sont petits (rayon 0,05 à 0,5 m, taille toujours bornée à 8 % de la distance). Un carré éteint a un rayon nul : aucun pixel. Surdessin additif en hausse, **GPU non mesuré**.
- Shader, Swift et format de sauvegarde inchangés.
- Écarté : nouveau modèle de veilleuse (cuisson), lumière qui éclaire les murs (cuite), lueurs avec un visage (shader Metal, à juger sur images), animation « montrer du doigt » (cuisson des personnages).

## Limites
- L'habitant montre avec une animation existante (`tend`), pas un doigt tendu.
- Le filet va en ligne droite : derrière un mur il est caché en partie.
- Le premier habitant n'agit que si les personnages sont chargés.
- Essais seulement dans `core/`. Lisibilité, couleurs et mise en scène à juger sur les images de la CI puis sur iPhone.
- À relire par un autre agent (règle 4) : surdessin, `Cast::cue`, `Player::glance`.

## À valider par Valentin
1. La boucle A (veilleuses des habitants) plutôt que B ou C.
2. Trois lueurs par veilleuse (autre option : une seule, plus rapide mais plus répétitif).
3. La caméra qui se tourne seule au début, à l'arrêt.
4. Le filet de lumière qui guide (autre option : seulement l'habitant et la colonne).
5. Aucun texte.
6. Une veilleuse de la couleur de son habitant (autre option : toutes chaudes).
7. Faut-il investir ensuite dans un vrai modèle de veilleuse, des lueurs avec un visage et un geste « montrer » ?
