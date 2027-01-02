# Ombres : contacts recollés et mobiles (01/01/2027, non compilé Metal)

Étude `rendu-02-ombres`, n° 2 puis n° 1. La troisième cascade n'est pas faite : aucune mesure ne la justifie encore.

## Biais (n° 2)
- Seuls le sol et l'herbe changent : leur maillage récepteur est exactement le projeteur (même morphage).
  Proche : biais constant 22 cm → 3 cm, décalage normal 7 → 2 cm, plan récepteur pour les 5 lectures PCF.
- Maillages (village, plantes, rochers) : inchangés, leurs projeteurs sont des maillages simplifiés.
- Cascade lointaine et `setDepthBias` : inchangés. Coût : 2 produits scalaires x 3 par pixel de sol proche.

## Mobiles (n° 1)
- Une texture Depth16 1536 x 1024 (3 Mo), redessinée chaque image, décor et ses caches intacts :
  1024² pour habitants et animaux (±15 m, texel 2,9 cm), 512² serrée sur Pompli (±1,2 m, 4,7 mm).
- Boîtes prises dans le plan de la lumière : l'ombre entière d'un corps y tient quelle que soit sa longueur.
- Pompli et habitants : peau lointaine gonflée de la longueur du poil, plus accessoires ; ni mèches ni visage.
  Animaux : maillage squelettique du niveau affiché.
- Reçoivent : sol, herbe, plantes, village, nature. Les mobiles ne la reçoivent pas (peau gonflée = auto-ombre).
- Coût : O(sommets des mobiles) + au plus 2 x 5 lectures par pixel dans une boîte. Aucune allocation par image.
  Un mobile hors champ dont l'ombre (6 m) entre dans l'image est posé : Pompli habitants non redessinés
  dans la scène, animaux idem (drapeau « ombre seule »).
- Pastille : 0,55 → 0,30-0,35 dehors, 0,55 dedans (pas de soleil).
- Écarté : copier la carte proche chaque image (26 Mo) ; capsules (silhouette moins fidèle).
- Direction du soleil : lue chaque image dans `game::sun()` ; rien n'est figé pour le cycle du jour.

## Non mesuré
Temps GPU (passe « ombres mobiles » dans le panneau), tout rendu Metal.

## Vérifié le 01/01
Tests Rust ciblés : cœur (7 filtrés), `cast` et `villagers` (1 + 7), tailles FFI (2) : verts ; `test_baseline_shaders.py` : ok.
La suite complète n'a pas fini (interrompue). Swift et Metal non compilés.

## Reste à faire
Relecture (règle 4), images CI avant/après (les images de référence peuvent différer : ne pas les assouplir sans les regarder), temps sur iPhone.
