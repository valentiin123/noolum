# Bogues vus sur iPhone (noolum 0.9.0) : textures qui glissent, couleurs qui changent

Diagnostic par lecture du code au commit 8eb160d (24/12). Rien n'a été exécuté ni essayé sur appareil.
« Vérifié » = le code le fait, lu ligne à ligne. « Supposé » = le lien avec ce que voit le joueur n'est pas prouvé.
`S` = `engine/Shaders/Scene.metal`. La 0.9.0 (4560a22) contient A1 à A3, B1 à B3 (lignes différentes) ; B4 et B5 concernent le kit scanné de la 0.10.0.

## A. Textures qui glissent

### A1. Bruit en espace monde sur des plantes qui bougent au vent (cause principale probable)
- `S:628` `q = in.world` : position **après** `sway` (`S:599`). Il sert à la pierre (631-636), à l'écorce (639-643) et aux feuillages (646-651). La surface bouge, le motif reste dans le monde : il glisse dessus.
- `S:1007-1011` (feuilles du village, lierre, buissons) : `q` tiré de `in.world`, après `flutter` (`S:809`). Bruit de 21 cm pour des déplacements de quelques cm.
- Code vérifié ; effet à l'écran supposé. La pierre et le tronc immobiles (`extra.x == 0`) ne glissent pas.
- Correction : passer un varying `rest` (= `base`, avant vent) dans `PlantOut` et `VillageOut`, et l'utiliser pour **tous** les bruits de matière. `in.world` reste pour l'éclairage et les ombres.

### A2. Découpe des feuillages qui dépend de l'œil
- `S:648-649` : `rim = 1 - |dot(n, vue)|`, puis `discard` si `rim + (leaf - 0.5)*1.6 > 0.80`. Les trous changent dès que la caméra bouge, même sans vent. Vérifié ; c'est très probablement le défaut signalé (textures qui bougent avec la caméra).
- Correction : seuil indépendant de la vue (`leaf` calculé sur `rest`, seuil à régler), ou masque cuit dans le maillage.

### A3. Motifs projetés à plat
- `S:646-647`, `1007` : projections 2D de coordonnées monde, étirées selon l'orientation. `S:1013` plaque la couleur du pré vue de dessus sur les plantes basses. Fixe une fois A1 corrigé, mais laid. Correction durable : UV ou couleur cuite par sommet.

### A4. Imposteurs (0.10.0)
- `S:1233` : une seule vue parmi 8x8, choisie par `floor`, sans mélange. L'image saute quand on tourne autour. Vérifié. Correction : mélanger les 3 vues voisines, ou repousser l'imposteur.

### Pistes écartées ou secondaires
- Vecteurs de mouvement de la végétation : présents, avec le vent de l'image précédente (`S:600`, `824`, `1110`, herbe `S:468-481`). Sens et échelle cohérents (`Targets.swift:87-88`, précédent - courant). Lu, non mesuré.
- Signe du jitter : la matrice et la valeur transmise concordent (`core/src/game.rs:340-341`, test `jitter_moves_the_image_by_the_announced_pixels`). La convention attendue par MetalFX **n'est pas vérifiée** ; une erreur ferait trembler ou flouter, pas glisser. Essai iPhone : `jitter_sign_x/y = -1` (`settings.rs:173`).
- L'eau (`S:682-757`) ne renvoie pas de mouvement : traînées possibles sur l'eau seulement (supposé).
- Portes et autres objets déplacés par le CPU : `previous` reprend la position courante (`S:824`), d'où un mouvement faux pendant l'animation (supposé mineur).
- Biais de mip (`core/src/game.rs:427`, `log2(échelle) - 0.5`) : peut faire scintiller les feuilles, pas les faire glisser.
- Fondus tramés (`S:83-92`) : motif fixe à l'écran, visible dans la bande de transition seulement (`planner.rs:341-359`).

## B. Couleurs qui changent en s'approchant

### B1. Couleur et détail pilotés par la distance (vérifié)
| Ligne | Effet |
|---|---|
| `S:71` | fleurs du pré absentes à moins de 20 m, pleines après 40 m |
| `S:294`, `309` | le sol vire vers la couleur du pré (14-55 m, 8-42 m) |
| `S:261`, `300-308` | matières scannées (40-70 m), paille et assombrissement (6-18 m) |
| `S:541-548` | brins : part du pré de 22 % à 85 % entre 22 et 62 m, normale et brillance changées |
| `S:881` | pelouse du village : x0,66 près, x1 loin |

Correction : même albédo moyen à toute distance ; seul le grain s'efface, vers la **moyenne** de ce qu'il remplace (les mips le font pour les textures). Commencer par `881`, `541-543`, `309`, `71`.

### B2. Niveaux de détail des plantes procédurales
- `core/src/world/flora.rs:247-262` : 1500 petites feuilles, puis 330 grandes, puis une masse teintée x0,8 plus 70 feuilles, puis une seule masse x0,95. Différence vérifiée dans le code, écart de couleur à l'écran supposé. Les masses reçoivent en plus le bruit d'A1/A2 (selon leur attribut `fray`, non vérifié maillage par maillage).
- Correction : calibrer la teinte de chaque niveau sur la moyenne rendue du niveau 0 (occlusion et trous compris).

### B3. Maisons lointaines
- `core/src/village.rs:661-668` impose le niveau lointain au-delà d'un nombre de maisons. Matières de ce niveau (`scripts/cook_village.py`) **non comparées**.

### B4. Imposteurs contre maillages (0.10.0, vérifié)
- `impostor_fragment` (`S:1256-1268`) : `light()`, couleur x0,85, soleil x0,8, occlusion fixe 0,8, sans teinte par plante (`S:1120`) ni translucidité.
- `nature_leaf_fragment` : `light_in` avec indirect, translucidité, occlusion par sommet. La passation notait déjà « imposteurs pâles ».
- Correction : même fonction d'éclairage, même teinte (`info.y`), cuisson d'albédo sans éclairage.

### B5. Rocher scanné remplacé par le procédural à 140 m (0.10.0, vérifié)
- `planner.rs:322-325`, `543-548` : autre maillage, autre matière. Correction : garder le scanné simplifié ou accorder la couleur du substitut.

## Contrôles
CI (rendu macOS, `engine/Tests`, `forceTemporalPath`) :
1. **Collé à la surface** : une plante seule, caméra fixe, deux instants de vent, sortie de debug « albédo ». Reprojeter la seconde image avec la texture de mouvement ; écart moyen sur le feuillage sous un seuil. Doit échouer avant A1.
2. **Silhouette indépendante de l'œil** : même plante sans vent, deux caméras proches ; les texels conservés (position `rest` en sortie de debug) doivent être les mêmes. Couvre A2.
3. **Niveaux** : chaque espèce rendue à la même distance avec chaque niveau forcé ; couleur moyenne et couverture dans le masque à moins de 3 % (seuil proposé) du niveau 0. Couvre B2, B4, B5.
4. **Distance** : couleur moyenne d'un même carré de sol et d'herbe vu à 5, 15, 30, 60 m, brume coupée.

iPhone :
- Vent à 0 (`wind`) : si le glissement reste, c'est A2 ; s'il disparaît, A1.
- Filmer en avançant droit vers un arbre, puis vers la pelouse du village ; comparer les images tous les 5 m.
- MetalFX temporel contre mode MSAA : un défaut présent dans les deux ne vient pas de l'accumulation temporelle.

## Ordre conseillé
A2, A1, B1 (`881`, brins, sol), B4, B2, puis le reste.
