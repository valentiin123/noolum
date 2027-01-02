# Arbres et rochers solides (code/collisions, 01/01/2027)

## Avant
- Troncs : seuls ceux du bois (`forest::Trunks`) repoussaient le héros.
- Arbres épars, grand arbre, rochers : traversés.
- Arbres et rochers cuits dans le village au-delà du carré : traversés.

## Algorithme (`core/src/world/solids.rs`)
- Formes tirées du même semis que le dessin (`scatter`), donc aux mêmes places.
- Tronc : cercle infranchissable (on ne saute pas par-dessus). Rayon par unité d'échelle : feuillu 0,36, sapin 0,5, bouleau 0,28 ; grand arbre 1,55.
- Rocher : dôme. Bas, on monte dessus ; flanc au-dessus d'une marche (0,3 m), c'est un mur ; on peut sauter dessus et s'y tenir. Cailloux ignorés.
- Déplacement : on vise ; si la place est prise, on tourne le pas (±30, ±60, ±80°) ; sinon on reste. Une place libre n'est quittée que pour une place libre : ni enfoncement ni piège.
- Coût : un carré de 64 m est semé à la première approche (calcul et allocation à ce moment-là seulement), les 9 derniers sont gardés. Une requête lit au plus 4 carrés, rejet sur un axe avant la racine. Aucune allocation en dehors de ce semis. Non mesuré sur iPhone.
- Écartés : collision contre les triangles (mémoire, temps) ; une grille construite au démarrage pour tout le monde (chargement) ; pousser hors des cercles après coup (coincé entre deux troncs).

## Lointain du village
`art/village/build.py` note désormais les arbres et rochers du lointain (`far_tree`, source) dans la section `CIRC` ; le cœur sépare les cercles à plus de 2 m du carré et les traite comme des troncs. **Il faut recuire le village** : avec un `village.nvil` ancien, ces arbres-là restent traversables.

## Préparé pour la grimpe aux arbres
Rien n'est grimpable pour l'instant ; les murs ne le seront pas.
- `solids::trees(world, x0, z0, côté)` : espèce, pied du tronc, lacet, échelle (largeur, hauteur), rayon du tronc.
- `Tree::limbs()` : branches porteuses dans le monde (départ, arrivée, rayon), la première moitié de chaque branche maîtresse, de la fourche vers les feuilles. Feuillus, bouleaux et grand arbre (17 branches) ; aucune pour les sapins.
- Source : `flora::limbs`, le même tracé que le maillage procédural. Les modèles scannés qui remplacent les petits arbres à l'écran ont d'autres branches : pour eux ces données ne collent pas à l'image. Le grand arbre, lui, garde son maillage.
- `limbs()` alloue : à appeler une fois à l'agrippement, pas à chaque image.

## Limites
- Les formes suivent le semis procédural, pas chaque modèle scanné : un rocher scanné peut dépasser ou rester en deçà de son dôme.
- Branches basses des sapins : le corps peut les frôler au-delà de 0,5 m × échelle.
- Souches et bois mort (petits détails) non solides.
- La caméra ne tient pas compte des troncs ni des rochers (inchangé).

## Mesures (01/01, VPS ARM, village cuit de la 0.27.0)
- Arbres et rochers (`trees_and_rocks_are_solid`) : 256 formes, 1922 approches (1688 troncs, 234 rochers), 0 entrée dans une forme, 0 coincé.
- Robot de marche (`ROBOT_MOVES=1`) : 33 pièces sur 33, 0 coincé, piégé, traversée, chute.
- Village cuit (6 tests) et caméra en intérieur : réussis.
- Non fait : robot caméra complet, aperçu avant/après, recuisson du village, essai iPhone, relecture par un second agent.
