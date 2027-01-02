# Direction artistique

> **Périmé en partie (01/01/2027).** L'objectif d'apprentissage est abandonné et l'ancien nom du projet est périmé : le jeu s'appelle noolum. Voir la [feuille de route](../02-feuille-de-route.md). Texte conservé pour l'historique.

Statut : proposition v3 (24/12/2026), alignée sur les retours 0.6.0 : **monde réaliste et très détaillé, héros mignon**. Technique, coûts et étapes : `../tech/rendu-realiste.md`.

« Lueur » reste seulement le nom du dépôt et des dossiers. Ce n'est pas le titre.

## 1. Noms

Jeu **noolum**, héros **Pompli**, porteurs de savoir : les **Lumis** (`../01-decisions.md`, D1 et D13). Noms doux et inventés. **Aucune recherche d'antériorité des marques** : la faire avant toute diffusion publique.

## 2. Monde : un pays à part

Le monde a sa propre raison d'être et ne dépend d'aucun cours. C'est un grand pays sauvage, d'un seul tenant, qu'on parcourt librement pour le plaisir de s'y déplacer.

**Prémisse (provisoire)** : ce pays vit au rythme de grands vents. Une brise court toujours, mais ses sept Grands Vents se sont assoupis, un par région. Pompli parcourt les terres, rassemble leurs souffles et les réveille ; chaque Grand Vent réveillé ajoute à sa région : herbes qui ondulent, voiles qui se tendent, nouveaux courants pour planer.

| Région | Ce qu'on y voit | Ce qu'on y fait |
|---|---|---|
| Le Creux (départ) | prairie abritée, grand arbre évidé visible de loin | apprendre à courir et bondir |
| Hautes herbes | collines rousses et vertes, vagues de vent | courir, se faufiler |
| Pentes givrées | neige bleu lavande, sapins | glisser |
| Aiguilles | falaises, ponts naturels | planer |
| Marais-miroirs | eau calme, brume, lucioles | sauts précis |
| Bois creux | champignons géants, lumière verte | explorer |
| Côte aux voiles | dunes, mer, épaves | longues glisses |

Cycle jour et nuit lent (durée provisoire : 24 min), crépuscules longs. Jamais d'horreur.

### 2.1 Apprentissage activable
- **Désactivé** : jeu complet. Aucun élément ni texte lié au savoir dans le monde ; seul l'interrupteur existe, dans la pause.
- **Activé** : le même pays, les mêmes régions. La progression passe par le rappel actif, porté par les **Lumis** (petites volutes turquoise) liés à des objets déjà présents : fleurs-carillons, pierres, moulins. Aucune région n'est créée par un cours et rien du monde n'est retiré.
- La façon dont la progression exige d'apprendre relève du game design.

| État du Lumi | Rappel estimé R (provisoire, à aligner avec FSRS) | Couleur | Forme (lisible sans la couleur) |
|---|---|---|---|
| Nouveau | jamais vu | lilas `#B6A2E0` | bourgeon fermé |
| Vif | ≥ 0,90 | turquoise `#6FD3CF` | spirale ouverte, rapide |
| Doux | 0,75–0,90 | turquoise pâle `#A8E0DC` | spirale lente |
| Pâle | 0,55–0,75 | rose `#D99AA8` | demi-spirale |
| Endormi | < 0,55 | bleu `#6F86C9` | anneau posé, respirant |

L'oubli endort un Lumi ; il n'assombrit ni ne dégrade le pays.

## 3. Palette du monde (sRGB)

| Rôle | Jour | Crépuscule / nuit |
|---|---|---|
| Ciel haut | `#6FA8DC` | `#171430` |
| Horizon | `#F6D8B8` | `#4B3566` |
| Brume | `#BFD3E6` | `#6D5A8C` |
| Lumière principale | `#FFE6BF` | `#A9C4FF` |
| Ombres (jamais noires) | `#5B6796` | `#221D42` |
| Herbe | `#8DB36A` | `#2F5A5A` |
| Herbe rousse | `#D29A5B` | `#6E4F62` |
| Roche | `#9A8F9C` | `#6B6C8E` |
| Eau | `#3F9FA8` | `#1F6F78` |
| Neige (jamais blanche) | `#C9D6F2` | `#7C86C0` |

Ces teintes sont des **intentions de couleur à l'écran**, pas des albédos : la lumière vient désormais du ciel et du soleil calculés, les matières de textures photoscannées. L'étalonnage par heure ramène l'image vers elles sans les forcer.

Règle : **le héros reste l'élément proche le plus lisible.** Aucun terrain proche n'est aussi clair et neutre que sa fourrure ; soleil, nuages, neige au soleil et reflets peuvent l'être plus. Le turquoise vif reste réservé au héros (deux petits accents), aux vents et aux Lumis.

## 4. Style : un monde réaliste, un héros mignon

Le modèle est un beau film d'animation en décor naturel : **lumière, matières et ciel crédibles**, formes un peu adoucies et composées, créature attachante au premier plan. Ni peinture mate, ni photo grise.

| Sujet | On veut | On refuse |
|---|---|---|
| Lumière | soleil bas et chaud souvent, ombres teintées par le ciel, rebonds, contre-jour | aplats, ambiance uniforme, ombres noires |
| Ciel | atmosphère qui change avec l'heure, nuages en volume, lointains qui bleuissent | dégradé fixe, nuages plats |
| Matières | photoscans CC0 retouchés : relief, rugosité, usure, mousse, coulures | couleur unie teintée de bruit, motif répété visible |
| Formes | proportions vraies, arêtes usées, bâti légèrement irrégulier et habité | cubes nets, symétrie parfaite, jouet |
| Végétation | plusieurs étages et espèces, vraies feuilles, vent commun | touffes identiques, cartes visibles de chant |
| Eau | transparence près du bord, reflet rasant, rive mouillée | nappe opaque unie |
| Intérieurs | chaque maison a ses habitants, ses objets et sa lumière | pièce générique recopiée, fausse profondeur |

- **Détail à trois échelles** : silhouette (lisible sur 6 pouces), objet (ce que les gens ont posé, réparé, oublié), matière (à moins de 2 m).
- **Civilisation et nature mêlées** : chemins usés, murets envahis, jardins, outils, linge, fumée.
- **Réalisme tempéré** : saturation un peu au-dessus du réel, jamais d'horreur ni de saleté morbide.
- Arbres, herbes et drapeaux indiquent la direction du vent : repère sans carte.
- **Aucune disparition visible** : rien n'apparaît, ne disparaît ni ne change à vue ; le lointain est simplifié, jamais retiré.

## 5. Lumière et effets (moteur Metal)

La recette Godot est abandonnée (`../01-decisions.md`, D2). Choix, coûts, paliers 30 et 60 i/s et limites : `../tech/rendu-realiste.md`.

## 6. Pompli — fiche de modélisation

> **Fiche périmée sur la silhouette.** Le cahier des charges prime : boule de fourrure assez large, debout sur deux pattes, poils longs et stylés, petits yeux mignons. Le quadrupède ci-dessous et la fourrure en coques courtes (§6.4) sont à réécrire après validation de la silhouette ; voir `../tech/moteur-metal.md` §3.3.

### 6.1 Concept
Un petit animal **sauvage** des vents, à quatre pattes, qui sait s'asseoir sur son arrière-train. Fourrure blanche, petits yeux sombres. Silhouette : dos souple en arc, pattes larges comme des raquettes, petites oreilles basses, **queue large en pagaie** (gouvernail et luge) et **voile de fourrure** entre patte avant et hanche, invisible au repos, ouverte pour planer.

Ni ours, ni doudou : pas d'oreilles rondes, pas de ventre rapporté, pas de coutures, pas de station debout permanente, pas de vêtement ni d'emblème, anatomie animale avec des articulations lisibles.

Ressemblances à éviter et à contrôler sur la première maquette : créatures blanches à longues oreilles (Ori), dragons-chiens (Falkor, Appa), renards et mustélidés blancs de jeux connus. Oreilles courtes, aucun halo corporel.

### 6.2 Repère et mesures
Blender, mètres, Z en haut, **face vers −Y**, gauche du personnage = +X = `_L`. Origine au sol, entre les quatre pattes. Pose de repos : debout à quatre pattes. `±` = symétrique.

Repères : garrot 0,43, sommet du crâne 0,68, pointe d'oreille 0,74, nez à y = −0,45, bout de queue à y = +0,80 (longueur totale 1,25).

| Partie | Forme | Centre / points | Dimensions (l × p × h) | Couleur |
|---|---|---|---|---|
| Torse | haricot souple, poitrine → croupe | y de −0,16 à +0,26, axe z 0,30 | ⌀ poitrail 0,26, taille 0,22, hanches 0,28 ; ventre à z ≈ 0,17 | fourrure |
| Cou | court, fondu | (0, −0,16, 0,42) | ⌀ 0,20 | fourrure |
| Tête | ellipsoïde plus large que haute, sommet du crâne aplati | (0, −0,27, 0,54) | 0,34 × 0,30 × 0,28 | fourrure |
| Touffes de joue | 3 pointes douces par côté vers l'arrière et le bas | bout (±0,21, −0,22, 0,47) | longueur 0,07 | fourrure |
| Museau | coin court arrondi | (0, −0,41, 0,50) | 0,11 × 0,08 × 0,075 | fourrure rase |
| Nez | petit triangle arrondi | (0, −0,448, 0,515) | 0,035 × 0,020 × 0,025 | nez |
| Bouche | petit « w » | z 0,475 | largeur 0,05 | bouche |
| Yeux ×2 | **petits**, ovales bombés | (±0,075, −0,40, 0,56), à affleurer sur la surface | 0,038 × 0,020 × 0,046 | œil |
| Reflets | un grand et un petit par œil, même côté (haut, +X) | sur l'œil | ⌀ 0,012 et 0,005 | reflet |
| Oreilles ×2 | triangle arrondi, couché vers l'arrière | base (±0,12, −0,24, 0,65) → bout (±0,17, −0,21, 0,74) | base 0,10, ép. 0,03 | dehors fourrure, dedans rose, pointe turquoise |
| Crête | 5 mèches couchées, du front à la nuque | (0, −0,28, 0,68) → (0, −0,14, 0,54) | 0,05 à 0,09 | fourrure |
| Pattes avant | épaule → coude → poignet | (±0,10, −0,12, 0,28) → (±0,11, −0,10, 0,16) → (±0,11, −0,13, 0,06) | ⌀ 0,10 → 0,07 | fourrure |
| Pieds avant | larges, 3 orteils suggérés | (±0,11, −0,15, 0,03) | 0,11 × 0,13 × 0,06 | fourrure, coussinets dessous |
| Pattes arrière | hanche → genou → jarret | (±0,11, 0,18, 0,30) → (±0,13, 0,11, 0,18) → (±0,12, 0,22, 0,09) | cuisse ⌀ 0,15 → 0,06 | fourrure |
| Pieds arrière | longs, raquettes | (±0,12, 0,18, 0,03) | 0,11 × 0,16 × 0,06 | fourrure, coussinets dessous |
| Voile ×2 | membrane épaisse velue, poignet → hanche | le long du flanc | repliée : 0 ; ouverte : 0,09 de débord, ép. 0,01 | fourrure, dessous gris-lavande |
| Queue | pagaie aplatie duveteuse | (0, 0,26, 0,34) → (0, 0,38, 0,40) → (0, 0,50, 0,44) → (0, 0,62, 0,42) → (0, 0,80, 0,37) | largeur max 0,20, ép. 0,09 | fourrure, bout turquoise |

### 6.3 Palette du héros

| Nom | Hex |
|---|---|
| fourrure | `#F2F3F7` |
| pointes au soleil | `#FBFAF7` |
| ombre de fourrure | `#B9B7D6` |
| creux de fourrure | `#8280AE` |
| œil | `#171326` |
| reflet | `#FFFFFF` |
| nez | `#3B2A45` |
| rose (oreilles, coussinets) | `#E89AA6` |
| bouche | `#C76B7C` |
| accent turquoise (pointes d'oreilles, bout de queue) | `#6FD3CF` |

La fourrure n'est jamais `#FFFFFF` ni émissive. De nuit, elle prend la couleur de la lune avec un liseré pour rester détachée.

### 6.4 Fourrure

**Choix : coques (« shells ») peu nombreuses sur le seul héros, plus des mèches modelées pour la silhouette.** À prouver par prototype sur iPhone 13.

- Base opaque, couleur et dégradés peints : belle même sans coques.
- Coques : copies de la surface velue créées dans Blender et réunies en **un seul maillage** `pompli_fur` (couleur de sommet R = numéro de couche, G = longueur). Le shader `fur` décale chaque sommet le long de la normale et découpe les poils avec une texture de bruit en alpha scissor, avec alpha-to-coverage (MSAA 2×).
- Pas de chaîne `next_pass` : un draw call pour toutes les couches.
- Peignage par une texture de direction ; vent et retard de vitesse courbent les pointes (mouvement secondaire sans os).
- Longueur : 0 sur yeux, nez, coussinets ; 5 mm museau et pieds ; 20 mm corps ; 35 mm joues, crête, queue.
- Les coques ne projettent pas d'ombre (la base le fait). Dessinées après l'opaque : l'alpha scissor pénalise l'élimination des pixels cachés sur GPU à tuiles.
- Alternative si la mesure échoue : cartes-ailettes sur les contours, puis mèches modelées seules.

| Niveau | Quand | Couches | Triangles de coques |
|---|---|---|---|
| F2 | iPhone 13 et plus récent, iPad récent, héros proche | 8 | ≤ 40 000 |
| F1 | héros à plus de 6 m, ou appareil chaud | 4 | ≤ 20 000 |
| F0 | appareils A12/A13, mode économie, ou au-delà de 15 m | 0 | 0 |

Cible : **≤ 1,5 ms GPU** pour tout le héros sur iPhone 13 à la distance de jeu. La distance minimale de caméra est bornée pour limiter le surdessin en gros plan.

### 6.5 Maillage et textures
- `pompli_body` ≤ 12 000 triangles (tête 4 000, corps et pattes 5 500, queue, oreilles, voile 2 500) ; LOD1 5 000. `pompli_fur` : surface source ≤ 5 000 triangles × 8. `pompli_face` (yeux, nez, bouche).
- 3 maillages skinnés sur la même armature, 3 matériaux.
- Albédo 1024², normales 1024², masques 512² (longueur, direction), bruit de poils 256² répétable.
- Boucles d'arêtes aux épaules, coudes, hanches, genoux, jarrets, colonne (≥ 8 anneaux), queue, paupières et bouche.

### 6.6 Rig
37 os avec `root` (non déformant), 4 influences max par sommet.

- `root` → `hips` → `spine` → `chest` → `neck` → `head` → `jaw` (7).
- Sous `head` : `ear_L/R`, `eye_L/R` (4).
- Sous `chest` : `scapula_L/R`, `arm_upper_L/R`, `arm_lower_L/R`, `paw_front_L/R` (8).
- Sous `hips` : `thigh_L/R`, `shin_L/R`, `foot_L/R`, `paw_hind_L/R` (8) ; `tail_01`…`tail_06` (6).
- Voile : `sail_01_L/R` sous `chest`, `sail_02_L/R` sous `hips` (4).

Contrôles non exportés : IK des quatre pattes, courbe de colonne, contrôle de queue, regard. Étirement et écrasement ±12 %. Dans Godot : adaptation des pattes à la pente, inclinaison dans les virages, ressorts sur queue et oreilles.

**Shape keys** (mêmes noms sur les trois maillages concernés) : `blink_L`, `blink_R`, `eyes_happy`, `eyes_wide`, `brow_worry`, `mouth_open`, `mouth_smile`, `cheek_puff`, `fur_flat` (poils plaqués à grande vitesse).

### 6.7 Locomotion

Signature : **« arc et coulée »**. La colonne se ramasse puis se détend, la queue contrebalance toujours en retard, l'élan se conserve d'une figure à l'autre (course → bond → plané → glisse).

30 i/s, sur place. Les noms en `-loop` sont [importés en boucle par Godot](https://docs.godotengine.org/en/4.8/tutorials/assets_pipeline/importing_3d_scenes/node_type_customization.html). Une action par clip en NLA ; export `pompli.glb`. Vitesses provisoires, à régler manette en main.

| Clip | Images | Intention | Poses et détails |
|---|---|---|---|
| `wake` | 75 | premier instant du jeu | en boule sous sa queue → paupières → étirement de chat, arrière-train haut → ébrouement → regard. Interruptible dès 30 |
| `idle-loop` | 120 | calme, vif | debout, souffle au poitrail, queue en S lent, clignement à 50 |
| `idle_sniff` | 60 | curiosité | nez au sol, deux petits reniflements, relevé |
| `idle_sit_up` | 75 | guetteur | se dresse sur l'arrière-train, pattes pendantes, oreilles l'une puis l'autre |
| `idle_shake` | 40 | matière de la fourrure | ébrouement de la tête à la queue |
| `idle_tail_chase` | 90 | malice (rare) | un tour derrière sa queue, abandonne, s'assoit |
| `sleep-loop` | 120 | inactivité longue | roulé, queue sur le nez |
| `walk-loop` | 20 | pas feutré, 0,9 m/s | latéral à 4 temps (AR_L 0, AV_L 5, AR_R 10, AV_R 15), tête stable |
| `trot-loop` | 14 | entrain, 2,0 m/s | diagonales, léger rebond |
| `run-loop` | 12 | joie, 3,8 m/s | demi-bond : ramassé (image 3), extension complète (8), arrières groupés, queue haute |
| `sprint-loop` | 10 | vent, 5,5 m/s | oreilles couchées, `fur_flat`, voile entrouverte |
| `start` / `stop` | 8 / 14 | poids | départ ramassé ; freinage sur les avant, arrière qui chasse |
| `turn_L` / `turn_R` / `turn_180` | 10 / 10 / 16 | agilité | la tête mène, la queue fouette à l'opposé |
| `jump_start` | 4 | élan | écrasement 12 % ; la physique n'attend pas la fin du clip |
| `jump_up-loop` | 10 | élancement | corps étiré, avant pliées |
| `apex` | 8 | suspension | arc du dos, queue relevée |
| `air_twist` | 18 | second saut | vrille complète menée par la queue |
| `fall-loop` | 16 | maîtrisé | pattes ouvertes, voile à moitié |
| `glide-loop` | 40 | liberté | voile ouverte, pattes écartées, queue gouvernail, ondulation |
| `glide_L` / `glide_R` | 1 pose | virage | roulis 25°, mélange additif |
| `slide_start` | 8 | plongeon | bascule sur le ventre |
| `slide-loop` | 20 | grisant | ventre au sol, avant le long du corps, queue à plat qui godille, `eyes_happy` |
| `slide_L` / `slide_R` | 1 pose | virage | corps incurvé, mélange additif |
| `slide_end` | 16 | rétablissement | roulade, retour à quatre pattes, petit ébrouement |
| `land_soft` / `land_roll` | 10 / 18 | souplesse | absorption ; grande hauteur : roulade qui conserve l'élan |
| `climb_up` | 20 | rebord | griffe, hisse, arrière qui suit |
| `discover` | 45 | émerveillement | arrêt, dressé, yeux grands |
| `interact` | 24 | toucher un objet | museau en avant, contact à 12 |
| `joy` | 40 | réussite, vent réveillé | bond, pirouette, atterrissage assis |
| `think-loop` | 60 | chercher (rappel) | assis, tête penchée, queue qui tapote, sans pression |
| `not_yet` | 36 | se tromper est permis | une oreille tombe, secoue la tête, regard encourageant |
| `petted` | 45 | tendresse | joue contre le doigt, `eyes_happy` |

Événements : `footstep` à chaque contact de patte, `whoosh` (glide, air_twist), `land`, `contact`. Enchaînements de 0,08 à 0,2 s ; le joueur garde toujours la main.

## 7. Caméra, écrans, interface

**Caméra** : troisième personne, plongée ≈ 25°, suivi amorti qui s'élargit avec la vitesse (+6° de champ au plus, désactivable). Pas de flou de profondeur. Dans les intérieurs, elle se rapproche et s'abaisse sans traverser les murs ni faire disparaître une paroi à vue.

**Adaptation aux écrans** (paysage, `aspect expand`) : le champ horizontal reste confortable.

| Format | Exemple | FOV vertical | FOV horizontal obtenu |
|---|---|---|---|
| 19,5:9 | iPhone 13 (2532 × 1170) | 45° | ≈ 84° |
| ≈ 3:2 | iPad mini | 52° | ≈ 73° |
| ≈ 1,44 | iPad 11 pouces | 53° | ≈ 71° |
| 4:3 | iPad classique / 13 pouces | 55° | ≈ 70° |

Interface en points, dans les zones sûres, recalculée à chaque redimensionnement de fenêtre sur iPadOS. Joystick et actions ancrés aux bords, à portée des pouces même sur 13 pouces. Manette et clavier possibles plus tard.

**Typographie** (OFL, licences à embarquer) : [Fraunces](https://github.com/google/fonts/tree/main/ofl/fraunces) (titre, régions), [Atkinson Hyperlegible Next](https://github.com/google/fonts/tree/main/ofl/atkinsonhyperlegiblenext) (lecture, réglages), [Noto Sans Math](https://github.com/google/fonts/tree/main/ofl/notosansmath) (symboles). Texte `#F6EEDF` sur `#171430` (contraste 15,4:1 à opacité pleine), corps ≥ 17 pt.

**Interface quasi absente**
- Aucun écran d'accueil, HUD, score ni minuteur. Lancement → `wake`.
- Pouce gauche : joystick sous le doigt. Pouce droit : toucher = sauter, maintenir en l'air = planer, tirer vers le bas (à moins de 45° de la verticale) = glisser ou piquer ; tirer de côté = caméra, horizontale seulement. La direction tranche, jamais la vitesse (`gdd.md` §4). Interaction contextuelle sur l'objet.
- Un seul bouton discret en haut à droite : réglages, apprentissage (activer, importer), confort, pause.
- Confort : mouvements réduits, états lisibles par la forme, mode gaucher.

## 8. Icône
Tête de Pompli de trois quarts, fourrure blanche occupant les deux tiers, petits yeux et nez bien nets, pointes d'oreilles turquoise, queue en arc derrière ; fond `#4B3566` → `#171430`. Rendu depuis le vrai modèle, 1024 × 1024, sans texte, sans alpha, sans coins arrondis dessinés. Variantes sombre et teintée. Lisibilité à vérifier à 40 px ; exigences Apple à revérifier à l'export.

## 9. Budgets

Référence : **iPhone 13**. Les budgets écrits pour Godot sont retirés ; paliers et coûts : `../tech/rendu-realiste.md`, seuils : `../tech/perf.md`. iPad et appareils plus modestes : `../tech/moteur-metal.md`.
