# Les habitants de noolum

Retour du 25/12 : des PNJ non humains, tous différents, à leurs occupations, sans se préoccuper du joueur. Créatures originales, aucun personnage existant repris. Ils remplacent les quatre humains et les Mimos immobiles posés dans les rues ; ceux des étals et des intérieurs sont retirés aussi.

## Règles de vie
- Aucun salut, aucun regard, aucune rotation vers le joueur. Le joueur ne change rien à leur routine ; s'il est sur leur chemin, ils le poussent doucement (personne ne traverse personne).
- Routine en boucle : marcher jusqu'à un poste, s'y tourner, travailler, repartir. La routine continue hors champ : personne n'apparaît, ne disparaît ni ne saute.
- Chacun a son territoire : les trajets sont calculés pour ne jamais se croiser (pas d'évitement à l'image, pas d'interblocage).

## Qui
| Nom | Créature | Silhouette | Occupation, lieu, trajet | Objet tenu |
|---|---|---|---|---|
| Brioche | taupe | boule basse, museau rose, grosses mains | boulangère : établi et porte de la boulangerie, ruelle ouest | pelle à pain |
| Sillage | héron | très haut, échasses, long bec | pêcheur : deux coins de la rive nord | canne et ligne |
| Falot | phalène | élancée, antennes en plumes, ailes en cape | allumeuse : de lampadaire en lampadaire, autour de la place | perche à flamme |
| Mousse | tortue | dôme large et lent, mousse et fleurs sur le dos | jardinière : rangs du potager | arrosoir |
| Pli | lièvre | fin, oreilles immenses, pattes longues | facteur : boîtes et portes, ruelle est et pont | sacoche et lettre |
| Brosse | hérisson | dos en piquants, nez pointu | balayeur : devant le grand arbre | balai |
| Clapotis | grenouille | large, yeux sur la tête, peau lisse | lavandière : rive ouest et fil à linge | linge |
| Farine | castor | trapu, queue plate, dents | meunier : du moulin au tas de bois | sac de farine |
| Tic-Tac | chouette | ronde, aigrettes, plumes, lunettes | horlogère : pied de la tour, sur la terrasse | grande clé |

Le chat, le chien et le canard restent, à leurs affaires (assis, à l'arrêt, picorant), sans réaction au joueur.

## Construction
`art/characters/residents.py` : corps implicite (capsules), pelage, plumage ou piquants en mèches opaques, peau lisse pour la grenouille, squelette commun (bassin, torse, tête, bras et jambes à deux segments, os propres à l'espèce), jambes et bras résolus par cinématique inverse. Clips `idle`, `walk`, `work`, `tend`. Habitants : six niveaux, tous dérivés du proche (`art/characters/lod.py`), qui entrent à 2,2, 3,5, 6, 10 et 18 m, chacun relayé par la trame sur 8 % de sa distance ; un seul pelage, aminci avec la distance. Animaux : deux niveaux, relais de 7 à 10 m.

## Marche sans glissement
Le clip est construit pour une vitesse `v_ref` : le pied d'appui recule exactement à `v_ref`. La cadence est `vitesse réelle / v_ref`, donc la phase avance avec la distance parcourue. Reste un léger glissement pendant le fondu de 0,15 s au départ et à l'arrivée.

## Coût par image (écrit avant le code ; estimé, non mesuré sur iPhone)
| Poste | Travail | Estimation |
|---|---|---|
| Routine | 12 acteurs, O(1) chacun : avancer sur une ligne brisée, un échantillon de hauteur | < 0,01 ms CPU |
| Pose | 13 squelettes au plus (≤ 24 os, ≤ 3 clips), seulement ceux dans le champ | < 0,1 ms CPU |
| Poussée du héros | 12 distances | négligeable |
| Palette | 2 × os × 48 octets, ≤ 30 Ko | négligeable |
| Sommets | proche ≤ 14 k triangles, lointain ≤ 3 k. Vue courante 3 proches + 6 lointains ≈ 60 k ; les 9 proches ≈ 125 k | 0,5 à 1,5 ms GPU |
| Appels | ≤ 5 par acteur visible, ≤ 65 | < 0,3 ms CPU |

Avant (humains) : 4 × 32 k + 3 animaux à 16-32 k, sans niveau lointain, soit ≈ 200 k au pire.

- Trajets : calculés **hors ligne** (`scripts/bake_routines.py`, A* sur la géométrie réelle du village) et écrits dans `core/src/routines.rs`. Rien à chercher à l'exécution, aucune allocation par image.
- Écarté : A* ou évitement à l'image (chaleur, interblocages) ; pose à fréquence réduite (saccades) ; imposteurs (changement visible) ; physique pour les objets tenus (ils sont liés à la main).

## Vérifié (25/12, VPS)
- `scripts/check_characters.py` : poses du jeu contre le glTF, écart maximal 0,81 mm ; `bake_routines.py --check` à jour.
- Tests Rust : routes jamais proches, dix minutes sans saut, cadence égale au sol parcouru, aucune allocation par image.
- `cast_timing` : 66 µs CPU par image sur le VPS ARM. GPU non mesuré.

## v3 (25/12) : mesures sur VPS, iPhone non mesuré
- Vêtements taillés dans la peau (mêmes poids), bras construits séparés du tronc, mains à doigts, objets tenus ; les Mimos des étals et des intérieurs sont retirés.
- Triangles, 9 habitants au proche : 93 884 -> 117 885 (108 000 à 5 m, 98 600 à 7 m, les poils s'amincissant mèche par mèche) ; lointain 27 762 -> 28 883. Le budget « proche <= 14 k » ci-dessus est dépassé par farine (15,6 k) et brioche (14,1 k).
- `characters.nchr` : 2,98 -> 3,12 Mo. Palette : 20 832 -> 22 560 octets, 53 appels inchangés. `cast_timing` : 13,5 -> 15,1 µs par image.

## Reste faible (planches `02-art/rendus/habitants-v3/`, aperçu OpenGL)
- Rendu encore stylisé, pas photographique.
- Doigts en boudins ; bords de vêtements crénelés ; linge plat.
- Sac de Farine, panier de Sillage et sacoche de Pli : attaches peu lisibles. Tic-Tac : visage encombré par le réveil et les lunettes.
- Poses d'un même geste trop proches en image fixe ; écart proche/lointain encore visible sur certains (chapeau, linge).
- Prises manquées jusqu'à 23 mm pendant la marche ou le balayage (brioche, brosse, pli, sillage).
- Partie Swift et Metal non compilée, jamais vue sur iPhone.

## Optimisations à image égale (écrit avant le code)
| Quoi | Algorithme | Coût | Écarté |
|---|---|---|---|
| Fourrure lointaine | les mèches lointaines sont le premier quart des proches : le cuiseur voit que leurs octets (sommets, indices) sont un préfixe d'une partie déjà écrite et pointe dessus | cuisson O(parties²) sur ~100 parties ; rien à l'image | un champ de plus dans le format |
| Partie commune aux deux niveaux | pendant la bande, si les deux niveaux demandent le même dessin (mêmes décalages, nombre, matière), un seul, opaque | O(parties² d'un modèle ≤ 5²) par acteur dans la bande | tramer deux fois la même géométrie |
| Niveau lointain | bande de 7 à 10 m, part tramée fonction de la distance seule | les deux maillages (hors fourrure) dans la bande | fondu en temps (se voit) ; géomorphose (pas de correspondance entre les sommets) |

Essayé puis retiré : fusion des sommets identiques à la cuisson (50 sommets sur 344 550, gain nul).

Appels de dessin : fusionner peau, fourrure et yeux demanderait la rugosité par sommet (changement Metal) pour ≤ 53 appels : non fait.

### Mesuré après (VPS ; iPhone, Swift et Metal : non compilé, non mesuré)
| Neuf habitants | Avant | Après |
|---|---|---|
| Géométrie en mémoire | 10,06 Mo | 9,03 Mo |
| `characters.nchr` | 3,12 Mo | 3,01 Mo |
| Triangles à 3 / 7 / ≥ 10 m | 117 885 / 98 562 / 28 883 | identiques |
| Triangles à 9 m, tous dans la bande | 28 883 | 121 010 (**plus cher**, prix du relais progressif) |
| Appels (habitants) hors bande / dans la bande | 34 / jusqu'à 2 × 34 pendant 0,25 s | 34 / 61 |

Données dessinées identiques à l'octet (108 parties, 297 853 triangles, ancien et nouveau cuiseur).

Relecture (rendu OpenGL simplifié, pose `idle`, 1170 lignes, champ de 60° supposé ; part des pixels de la créature différant de plus de 16/255) :
- amincissement des poils à 7 m : 0,5 à 6,7 % (pire : Sillage, Tic-Tac) ; continu, mais pas strictement invisible. Le couper coûte 19 300 triangles à 7 m.
- niveau lointain contre niveau proche à 7 m : 15 à 42 % (pire : Tic-Tac). Le relais est progressif, le modèle lointain reste différent.
- à l'arrêt entre 7 et 10 m, la trame reste fixe à l'écran (non vérifié sur iPhone).

## Niveaux dérivés du proche (écrit avant le code)
| Quoi | Algorithme | Coût | Écarté |
|---|---|---|---|
| Niveaux lointains | un seul modèle construit (le proche) ; chaque niveau est une simplification (meshoptimizer, contraction d'arêtes) qui **garde un sous-ensemble des sommets du proche** : mêmes positions, couleurs, normales, poids d'os. Erreur bornée à ½ pixel à la distance où le niveau entre (1170 lignes, champ 52° : ½ px = 0,42 mm par mètre), couleurs, normales et poids comptés dans l'erreur | hors ligne, O(t log t). À l'image : rien de plus | maillage reconstruit à part (l'ancien : 15 à 42 % de pixels différents) ; imposteurs ; géomorphose (changement Metal) |
| Sommets | rangés du niveau le plus grossier au plus fin : chaque niveau est un préfixe du proche, que le cuiseur partage déjà | mémoire : des indices en plus, aucun sommet | un tampon de sommets par niveau |
| Fourrure | une seule, celle du proche, amincie selon la distance (inchangé à l'image) ; les niveaux lointains n'en portent plus | O(1) par partie et par image | la dessiner par niveau |
| Proche | triangles toujours cachés retirés (tout entiers dans un solide convexe du même os) ; simplification sous ½ px à 1 m | hors ligne | baisser la qualité de près |
| Relais | plusieurs niveaux proches les uns des autres, chacun relayé par la trame dans une bande étroite : à un instant, peu d'habitants sont doublés, et avec leur maillage déjà réduit | O(niveaux) par habitant visible ; aucun état, aucune allocation | bande de 3 m entre proche et lointain (121 010 triangles au pire) ; changement net (contraire à la progressivité demandée) |

### Mesuré après les niveaux dérivés (VPS, rendu OpenGL simplifié, 1170 lignes, champ 52° ; iPhone non mesuré, Swift et Metal non compilés)
Pixels de la créature différant de plus de 16/255 du modèle proche, moyenne de 10 vues (%) :

| | Brioche | Sillage | Falot | Mousse | Pli | Brosse | Clapotis | Farine | Tic-Tac |
|---|---|---|---|---|---|---|---|---|---|
| 7 m avant | 25 | 30 | 15 | 35 | 28 | 23 | 28 | 19 | 33 |
| 7 m après | 2,7 | 3,9 | 4,2 | 1,6 | 4,8 | 7,6 | 2,5 | 3,3 | 4,2 |
| 12 m avant | 25 | 30 | 14 | 34 | 28 | 22 | 27 | 18 | 33 |
| 12 m après | 6,0 | 11 | 7,7 | 6,6 | 10 | 14 | 6,6 | 7,0 | 11 |

Proche, ancien contre nouveau à 1,5 m : 0 à 0,1 %.

| Neuf habitants, tous à la même distance | 1,5 m | 3 m | 5 m | 7 m | 9 m | 12-15 m | 25 m |
|---|---|---|---|---|---|---|---|
| Triangles avant | 117 885 | 117 885 | 108 226 | 98 566 | 121 010 | 28 883 | 28 883 |
| Triangles après | 112 777 | 103 988 | 82 658 | 59 274 | 59 274 | 41 612 (**plus cher**) | 26 978 |

Reste :
- Au passage d'un palier, l'écart entre les deux niveaux va de 0,5 à 8 % jusqu'à 6 m, 4 à 10 % à 10 m, 8 à 15 % à 18 m (moyennes). Il est tramé, pas invisible.
- Pire cas théorique, les neuf dans la même bande étroite : 191 000 triangles à 2,2 m (majorant ; avant : 121 010 à 7-10 m).
- Géométrie en mémoire 9,0 -> 10,0 Mo, `characters.nchr` 3,0 -> 3,9 Mo (indices des niveaux ajoutés).
- Suite Rust : 109 réussis, 0 échec, 1 ignoré ; `check_characters.py` : écart maximal 0,78 mm.

### Relecture des niveaux dérivés (25/12, VPS ; iPhone, Swift et Metal non compilés)
Ajout (avant code : algorithme, coût) : `lod.seen_levels` retire des niveaux 1 à 5 les triangles qu'aucune vue ne montre (64 vues, de -55° au ciel, 4 poses par clip, fourrure ignorée ; les fins voisins d'un visible sont gardés). Hors ligne, environ 10 min sur 2 cœurs chargés ; rien à l'image par image. Le cuiseur garde les sommets d'un niveau comme préfixe du proche et écrit d'abord le plus long pelage. La cuisson des habitants demande désormais OpenGL (`xvfb-run`, CI ajustée, non lancée).

| Triangles, neuf habitants | 3 m | 5 m | 7-9 m | 12-15 m | 25 m |
|---|---|---|---|---|---|
| Avant | 103 988 | 82 658 | 59 274 | 41 612 | 26 978 |
| Après | 96 478 | 76 464 | 54 630 | 38 148 | 24 192 |

- Pire relais théorique (2,2 m) : 191 000 -> 183 500. Géométrie 10,0 -> 9,9 Mo ; `characters.nchr` 3,9 Mo, inchangé.
- Niveaux élagués contre non élagués, 32 vues et poses non utilisées par l'élagage : 0,000 % de pixels différents en moyenne, pire vue 0,02 %.
- Revenir à 28 883 triangles à 12-15 m n'a pas été possible sans écart accru (l'ancien lointain différait de 14 à 34 % à 12 m).
- L'erreur d'un demi-pixel vaut par étape : chaque niveau simplifie le précédent, le cumul théorique va jusqu'à 2,3 fois cette borne à 18 m. Les écarts mesurés ci-dessus restent la référence.
- Relais : fonction de la distance seule, trames complémentaires, sans état ; pas d'hystérésis nécessaire.
- Suite Rust : 109 réussis, 0 échec, 1 ignoré ; `check_characters.py` réussi.
