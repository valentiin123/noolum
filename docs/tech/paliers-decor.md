# Plantes et village au changement de palier

Avant : le facteur de distance des plantes (0,54 / 0,85 / 1,0), celui du village (0,75 / 0,9 / 1,0) et la part de fleurs sautaient en une image.

Algorithme : trois flottants du planificateur avancent vers le palier, au plus par image : plantes 0,004, village 0,002, fleurs 1/64 de palier. Les passages de niveau existants (motifs complémentaires, bandes de distance) suivent la distance qui glisse. Les fleurs d'un palier s'effacent ou reviennent par le même motif de pixels. Mêmes maillages et matières. Chargement, téléport et « Comparer paliers » prennent les valeurs d'un coup (même règle que l'herbe).

Coût : O(1) par image plus, par plante à fleur, une lecture de table et un produit. Aucune allocation. Pendant la transition (environ 2 s à 60 images/s, 4 s à 30), les listes de plantes sont refaites chaque image, même à l'arrêt : le prix d'une image en marche. Ensuite elles sont gardées.

La portée des plantes attend quand plus de cellules sont dues qu'une image n'en construit (montée seulement) : une cellule en retard montrait ses plantes déjà en place (jusqu'à 0,95 en une image). La montée 0 vers 2 dure ainsi environ 243 images.

Village : le fond des fenêtres et le battant d'une maison groupée prennent la part des autres pièces de la maison au lieu d'apparaître entiers.

Écarté : fondu entre les listes des deux paliers (double les sommets) ; fondu par plante avec état (mémoire et parcours en plus).

Chaleur : elle ne change pas le palier (cadence seulement). Un passage à la main au palier bas atteint son budget de décor en 2 s environ.

## Plantes scannées (02/01)

`NOOLUME_KITS` (`scripts/kits_txt.py`) les ajoute à `core/tests/paliers.rs`, qui mesure aussi la taille des plantes qui partent en rétrécissant. Non tenu avec elles, en rapport seulement dans la CI : des sauts jusqu'à 0,99 en une image, et la montée 0 vers 2 bouge encore à l'image 270 (limite 260).

Cause probable du saut (une plante suivie, lecture de `limits`) : pour les détails scannés, la transition entre les deux derniers niveaux (jusqu'à 0,99 de la portée) recouvre le rétrécissement final. Cette règle n'est pas touchée par les paliers et vaut aussi en marchant. Non corrigé. La durée de la montée n'est pas analysée.
