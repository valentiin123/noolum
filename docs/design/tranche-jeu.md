> Abandonné le 01/01/2027 : aucun objectif de jeu (`docs/02-feuille-de-route.md`). Gardé pour l'historique.

# Première tranche de jeu : les lueurs du soir

> **Périmé en partie (01/01/2027).** L'objectif d'apprentissage est abandonné : les passages qui s'y rapportent ne s'appliquent plus. Voir la [feuille de route](../02-feuille-de-route.md). Texte conservé pour l'historique.

Écrit avant le code. Proposition, jamais essayée sur iPhone. Revue après le retour du 27/12 : `jeu-v2.md` prime (récompense, première minute, dessin).

## But et boucle
Au crépuscule, les veilleuses du village sont presque éteintes. 24 lueurs flânent dans les rues. Pompli en porte jusqu'à 3 à la fois et les confie aux veilleuses (8, trois lueurs chacune).
Boucle (1 à 2 min) : repérer une lueur, l'attraper (elle tourne autour de Pompli), rejoindre une veilleuse, la voir s'éclairer. Les 8 allumées : les 24 lueurs ressortent et dansent au-dessus de la place, pour de bon.
Aucun menu, texte, bouton, score ni échec. Les habitants ne réagissent à rien.

## Ce que fait le joueur
| Lueur | Geste |
|---|---|
| basse | passer dessus |
| haute (1,6 m) | **sauter** |
| farouche | elle recule quand on arrive vite ; s'arrêter près d'elle, ou la **toucher** à l'écran, partie droite (moins de 12 m), et elle vient |

Le toucher qui appelle une lueur fait aussi sauter Pompli (la partie droite reste « sauter ») : aucune règle de commande ne change.
Première minute : sur la ruelle d'entrée, une basse, une haute, une farouche, puis la première veilleuse.

## Récompense visible
La veilleuse passe d'une braise à un halo d'un tiers par lueur confiée ; les lueurs portées suivent Pompli ; à la fin, la ronde sur la place. Tout est continu : rien n'apparaît ni ne disparaît d'un coup (vol, fondu, montée de lumière). Les halos n'éclairent pas les murs (la lumière des lampes est cuite).

## Sauvegarde
Un seul entier 64 bits : lueurs confiées (24 bits), lueurs portées (24), niveau des 8 veilleuses (2 bits chacune). La version est dans la clé `glows.v1` de `UserDefaults` ; écrit quand il change (quelques dizaines de fois par partie). Une valeur incohérente est ignorée. Relancé, le jeu reprend au départ de la ruelle avec ses lueurs.

## Algorithme et coût
- Données fixes : 8 veilleuses et 24 lueurs, posées sur des points des trajets des habitants (déjà vérifiés sans mur). Hauteur du sol lue une fois à la création.
- Par image, `O(24 + 8)` : une distance au héros et un lissage exponentiel par lueur, un niveau par veilleuse. Tableaux fixes, aucune allocation. Estimé < 0,01 ms CPU (non mesuré).
- Toucher : projection des 24 positions, seulement à l'image du toucher.
- Dessin : un appel instancié, au plus 32 carrés additifs (32 octets chacun, 1 Ko par `setVertexBytes`), test de profondeur sans écriture, pas de texture. Taille limitée à 8 % de la distance pour borner le surdessin. GPU non mesuré.
- Pendant un essai de mesure : ni mise à jour ni dessin, les mesures restent comparables.
- Écarté : vraies lumières dynamiques (coût par pixel), recuisson du volume des lampes, particules GPU, visée sur les maillages, recherche de chemin.

## État et limites
Relu avant la 0.23. Une lueur farouche ne bouge plus à travers un mur : chaque pas, et la droite depuis sa place, doivent être libres (`Site::clear`), sinon elle attend (≈ 0,15 ms sur le VPS par image où elle bouge) ; elle ne vient pas à un héros d'un autre niveau (plus de 0,6 m). Haute abaissée de 1,85 à 1,6 m : une tape ne monte que de 0,36 m. Les 32 places sont dehors, hors des murs et atteignables à pied (test sur le village cuit). La ronde finale vole en ligne droite et peut traverser des maisons. Rien n'est essayé sur iPhone ; aucun son.

## Où l'apprentissage s'accrochera (non codé)
Au moment où une veilleuse accepte une lueur : activé, elle deviendrait un ouvrage (`apprentissage-tranche1.md`) et ne prendrait la lumière qu'après un rappel réussi. Lueurs, sauvegarde et rendu restent les mêmes ; les événements (prise, don, veilleuse pleine, fin) serviront aussi au son.

## À valider par Valentin
1. Ce but (ramener la lumière au village), à la place des souffles et Grands Vents du GDD.
2. Porter 3 lueurs au plus.
3. Après la fin, la ronde reste et rien ne recommence (autre option : un nouveau soir le lendemain).
4. Aucun texte ni indication : on découvre en jouant.
