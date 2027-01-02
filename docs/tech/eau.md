# Eau et mouillage

25/12/2026. Répond à « Eau et reflets (très important) » (cahier des charges, fin) et précise le §2 de `plan-rendu-suivant.md`.
**Tous les coûts GPU sont des estimations non mesurées (A15, 1696×782), fiables au mieux à un facteur 2.**

**État : `core/` testé sur le VPS. Swift et Metal non compilés, jamais vus à l’écran. Relecture par un autre agent (règle 4) non faite.** L’eau, les traces et les gouttes sont dans la passe « scène » : pas de chronomètre séparé.

## 1. Où vit quoi

- `core/src/water.rs` : tout l'état (mouillage, gouttes, traces, ondes, lampes proches). Tableaux fixes, aucune allocation par image, aléa déterministe. Testé sur le VPS.
- `engine/Shaders/Scene.metal` (un seul fichier, celui que la CI compile) : lecture seule de cet état.
- Indépendance du maillage : le corps est **16 tranches de hauteur normalisée** (0 aux pieds, 1 au sommet). Tout maillage lit son mouillage à la hauteur du sommet en pose de repos. Héros provisoire ou Pompli : seule la hauteur en mètres change.

## 2. Simulation (CPU, 60 Hz avec l'image)

Par tranche : `film` (eau libre, qui coule) et `soak` (eau tenue par les poils).

| Phénomène | Algorithme | Coût |
|---|---|---|
| Immersion | part de la tranche sous la surface : `film = soak = part` ; rien ne coule ni ne sèche sous l'eau | O(16) |
| Ruissellement | débit vers la tranche du dessous `q = k·film³` : forme du film mince visqueux (lubrification [E1]). Un film seul décroît alors en t^-1/2, comme la solution de Jeffreys `h = √(μ·x/(ρ·g·t))` [E2] (testé) | O(16) |
| Absorption | le film qui passe sur du poil sec l’imbibe jusqu’à sa rétention ; au-delà il continue de couler | O(16) |
| Égouttage | au-dessus d'une rétention, `soak` rend lentement de l'eau au film ; le bas du corps la perd en gouttes et recharge les pieds | O(16) |
| Séchage | film d'abord, puis poil : vitesse constante, puis ralentie sous une teneur critique [E3]. Haut plus exposé, course et lampe proche accélèrent | O(16) |
| Gouttes et éclaboussures | 96 particules balistiques, sol = niveau des pieds à l'émission (aucune lecture du relief) ; une goutte qui touche l'eau fait un petit rond | O(96) |
| Traces | 48 en anneau, une par foulée. Chacune prend 18 % de l'eau des pieds : suite géométrique, taille `∝ 0,45 + 0,55·√eau`, jamais plus grande que la précédente ; puis elle sèche et se rétracte | O(48) |
| Ondes | 16 ronds en anneau (entrée, pas, repos, gouttes) | O(16) |
| Lampes | les 6 plus proches, recalculées quand le joueur a bougé de 1,5 m | O(6·L), rare |

CPU estimé < 0,02 ms. Octets envoyés : uniformes ≈ 0,5 Ko, traces ≤ 1,5 Ko, gouttes ≤ 3 Ko.

**Durées (choix de jeu, pas de la physique** : un pelage réel met bien plus longtemps) : après un bain, gouttes pendant quelques dizaines de secondes, sec en ≈ 2 min 45 à l’arrêt et ≈ 2 min en courant (mesuré par le test, bain à mi-corps), encore plus près d'une lampe ; une trace tient ≤ 45 s. Les valeurs exactes sont celles des tests et de `Tuning`.

**Marche dans l'eau** : jusqu'à 0,5 m de fond (avant : bord interdit), ralentie jusqu'à 45 %. Le ruisseau du village reste infranchissable hors du pont (règle de `village.rs`, non touchée).

## 3. Rendu

### Eau (fragment, remplace l'ancien)
- **Absorption** de Beer-Lambert sur le trajet descendant puis montant : `T = exp(-σ·d·(1 + 1/cosθ))`. Mélange prémultiplié `rgb = F·R + (1-F)(1-T)·corps`, `a = 1-(1-F)·T` : le **vrai fond** dessiné dessous se voit, sans copie d'écran.
- **Réflexion** : Fresnel (approximation de Schlick), ciel, ligne de berges, et **reflets des 6 lampes proches** allongés verticalement par les rides : la direction réfléchie est comparée à la direction de chaque lampe.
- **Ondes** : pente analytique d'un train de vagues `sin(k·(d - c·t))` enveloppé, ajoutée à la normale. 16 itérations, rejet par distance.
- **Rive** : écume en dentelle existante, conservée ; sable mouillé et sombre juste au-dessus de l'eau ; **caustiques** faibles sur le fond (deux bruits qui se croisent).
- Coût ajouté estimé quand l'eau couvre un tiers de l'écran : **+0,4 à +0,9 ms** (ondes et lampes surtout) ; sol : +0,1 ms.

### Traces, gouttes
Quads instanciés, mélange prémultiplié, test de profondeur sans écriture. Trace : sol assombri + reflet du ciel en incidence rasante (l'eau comble la rugosité, le matériau paraît plus sombre et plus brillant [E4], [E5]). Goutte : petite bille étirée selon sa vitesse, bord brillant, ciel retourné. ≤ 144 quads minuscules : **< 0,1 ms**.

### Poils mouillés (fonctions prêtes dans `Scene.metal`, **non branchées : aucun héros dans le moteur**)
- **Mèches** : la pointe de chaque brin est tirée vers la pointe d'un brin guide (`∝ eau·t²`), longueur du segment conservée. Guide choisi **au cook** (cellules de Voronoï), donc une lecture par sommet. Même idée de mèches à centre et rayon que Silva et al. [E6].
- **Matière** : albédo assombri et un peu plus saturé, lobe brillant étroit le long du brin, gouttelettes par hachage sur les pointes les plus chargées [E4]. La saturation et l'exposant sont nos réglages, pas des mesures.
- Coût estimé pour 23 000 mèches (`POMPLI-FOURRURE.md`) : +0,1 à +0,3 ms.

### Pompli mouillé, passe 3 (écrit avant le code)
Demande du 26/12 : le poil v10 ne change pas de forme ; le mouillé n'est que de l'ombrage et de l'eau posée dessus, là où l'eau a touché.

| Effet | Algorithme | Coût (mouillé seulement ; à sec une branche uniforme) |
|---|---|---|
| Zone | hauteur au repos de la racine / 0,482 + bruit fixe ±0,05 (bord irrégulier), mouillage interpolé entre les 16 tranches ; 8 taches d'éclaboussure (direction, hauteur ≤ 0,58, eau) qui rétrécissent en séchant | O(1) + 8 par sommet |
| Reflets | lobe le long du brin (soleil ombré, 3 lampes), ciel en incidence rasante, éclats sur 1 brin sur 7 ; seulement ajoutés : l'albédo n'est pas touché (ni brun, ni assombri) | par sommet ; une addition par pixel |
| Translucidité | lumière intérieure +10 % vers la pointe | par sommet |
| Ruissellement | 24 couloirs autour du corps, un passage clair qui descend (phase intégrée sur le CPU) ; 1 bille sur 7 glisse sur le profil du corps (8 points de largeur et profondeur) | par sommet |
| Gouttes | 1 brin sur 24 porte une bille à sa pointe (≈ 900 quads, ≈ 3 700 sommets, profondeur sans écriture) ; 1 sur 4 s'en détache et tombe tant que le film coule ; rien sous la surface | quelques milliers de pixels |
| Séchage | la simulation existante (haut d'abord) ; tous les termes sont continus en l'eau | O(16) CPU |

**Vu seulement dans l'aperçu GLSL (pas du Metal ; Swift et Metal non compilés).** Test `scripts/check_pompli_wet.py` : 60 rendus mouillés identiques au sec, bit pour bit (positions et albédo). Faible : poil très blanc, les reflets peuvent lire comme du givre ; billes uniformes ; le visuel paraît sec vers 90 s après un bain complet ; en jeu (0,5 m de fond) la tête reste sèche.

GPU estimé +0,1 à +0,4 ms (non mesuré). Aucune allocation par image. Écartés : amincissement, mèches collées, teinte (refusés) ; texture de mouillage (UV, une passe de plus) ; gouttes par pixel dans le shader du poil (coût sur tout le personnage).

### Passe 5 : « un peu plus marqué » (écrit avant le code)
Un seul réglage, `Tuning::look` (`WaterFx.flow.z`, 0 = rien, 1 = livré, 1,5 = fort) : reflets, gouttes, contraste. À sec inchangé ; mèches, positions et albédo intacts.

| Effet | Algorithme | Coût (mouillé) |
|---|---|---|
| Reflets continus | lobes sur la normale de la peau (soleil, lampes) et bande d'horizon froide : voisins éclairés ensemble, plus de brin brillant au hasard | par sommet, un `pow` de plus |
| Limite | transition entre deux tranches resserrée (40 % d'une tranche) ; pas de liseré (il voilait tout le bas au séchage) | par sommet |
| Zone et creux | lumière propre × jusqu'à (0,64 ; 0,72 ; 0,84), surtout vers les racines : neutre froid | une multiplication |
| Gouttes | rayon 0,45 à 2 (cube : peu de grosses), pendues sous la pointe, corps plus transparent | inchangé en nombre |

### Pompli mouillé, coût réduit à aspect identique (écrit avant le code)
On ne saute que des termes exactement nuls, ou déjà calculés.

| Où | Avant | Après |
|---|---|---|
| Sommet, soleil, lampes, horizon | toujours | rien si l'eau retenue est nulle (passe 5 : la racine n'est plus nulle) ; saut des lampes éteintes retiré (1 pixel à 1/255 dans l'aperçu) |
| Sommet, ruissellement (`atan2`, 2 `sin`) | toujours | seulement si l'eau court et sous la hauteur 0,36 (au-dessus, facteur nul) |
| Pixel, ombre du soleil (`sun_through`) | 2 fois sur un brin mouillé éclairé | 1 fois : la valeur de l'éclairage direct est reprise |

Coût restant : même ordre (O(1) + 8 taches par sommet). Gain **estimé**, non mesuré : surtout la lecture d'ombre par pixel mouillé. CPU : la passe 3 ajoute O(16 + 8) par image, gain possible négligeable, rien changé. Écartés : reflet du ciel par sommet, seuil sur l'éclat (changent l'image).

La bande grise de `passe4/1_mi_corps.png` est le disque d'eau de l'aperçu (disparaît sans lui), pas le shader. Reste à sec : 3 sorties de sommet de plus et 656 o envoyés par liaison. L'aperçu (GLSL) n'exécute pas la lecture d'ombre : son identité vient de la relecture seule.

## 4. Variantes écartées

| Variante | Raison |
|---|---|
| Fluide par particules (SPH) ou grille 3D sur le corps | chauffe ; invisible à l'échelle d'un personnage de 0,9 m à l'écran |
| Carte de mouillage en texture UV du héros | dépend du maillage et de ses UV ; une passe de calcul de plus. À reconsidérer si les 16 tranches se voient (mouillage latéral d'une éclaboussure) |
| Simulation de chaque poil dans l'eau (Lin et al. [E7]) | plusieurs secondes par image d'après leur article : hors temps réel |
| Grille de hauteur pour les ondes | passe de calcul et texture à chaque image pour ≤ 16 sources |
| FFT de Tessendorf | faite pour la mer |
| Réfraction par copie d'écran | coupe la passe en deux sur GPU à tuiles (bande passante). Conséquence : le fond n'est **pas déformé** par les rides |
| Reflet planaire | redessine la scène |
| Reflet en espace écran | instable en bord d'écran, copie de l'image |
| Cube 256² cuit par plan d'eau (`plan-rendu-suivant.md` §2) | **reporté**, pas écarté : c'est ce qui manque pour refléter berges et maisons à leur place |
| Décalques de traces dans le shader du sol | boucle sur 48 traces pour chaque pixel de sol ; les quads ne paient que leurs pixels |
| Ébrouement (secousse) | demande le squelette du héros |

## 5. Manques connus

- Le héros n'existe pas dans le moteur : ni son reflet, ni ses poils mouillés, ni son intersection avec la surface.
- Berges et maisons ne se reflètent pas réellement (ligne de berges simulée).
- Le mouillage est le même tout autour du corps à hauteur égale.
- Ruisseau du village : pas d'immersion, pas de courant.

## 6. Sources

Ouvertes le 25/12/2026, en partie seulement. Les modèles chiffrés ci-dessus restent nos choix.

- [E1] Théorie de la lubrification (films à surface libre) : https://en.wikipedia.org/wiki/Lubrication_theory
- [E2] Xue, Pack, Stone, J. Fluid Mech. 886, 2020, qui reprend la solution de Jeffreys (1930) : https://par.nsf.gov/servlets/purl/10197861
- [E3] Earle, Unit Operations, ch. 7 « Drying » : https://fenix.isa.ulisboa.pt/downloadFile/281547991168288/UnitopsCh7-drying-Earle.pdf
- [E4] Lagarde, Water drop 3a, surfaces mouillées : https://seblagarde.wordpress.com/2013/03/19/water-drop-3a-physically-based-wet-surfaces/
- [E5] Jensen, Legakis, Dorsey, Rendering of Wet Materials (résumé) : https://graphics.ucsd.edu/~henrik/papers/rendering_wet_materials/
- [E6] Silva et al., Curling and Clumping Fur : https://web.media.mit.edu/~bandy/fur/CGI10fur.pdf
- [E7] Lin, Liao, Animating Wet Hair (extrait de recherche, article non ouvert : **non vérifié**) : https://dl.acm.org/doi/pdf/10.1145/2542302.2542342
- Vagues et normales : GPU Gems ch. 1 : https://developer.nvidia.com/gpugems/gpugems/part-i-natural-effects/chapter-1-effective-water-simulation-physical-models

## Roue, mécanisme et courant (01/01/2027)
Écrit avant le code.
- **Rotation** : au vertex shader, sans CPU ni uniforme. Identifiant de pièce par sommet (`extra[3]`, 1 roue, 2 rouet, 3 arbre vertical, 4 meule, 5 ailes du moulin à vent, non affichées : la campagne lointaine qui les porte n'est pas cuite pour le moteur), pivots et vitesses constants (`spin_part`, `Scene.metal`). Angle = temps × ω modulo 2π. O(1) par sommet de `village_vertex` : un test ; sinus et cosinus pour les seules pièces tournantes. Même calcul à l'instant précédent pour les vecteurs de mouvement. Aucun dessin ajouté.
- Écarté : modules séparés (dessins et éclairage intérieur à refaire), animation cuite (mémoire).
- **Courant** : flux à deux phases (période 3 s, déphasage bruité) sur les deux bruits fins, le long de la tangente du ruisseau cuite dans la tangente du sommet (0 octet de plus) ; dérive commune ailleurs (lac, rivières lointaines : vent, pas de courant calculé). +2 lectures de bruit par pixel d'eau.
- **Écume de roue** : analytique, eau du village seule, à moins de 4 m de la roue, sans lecture de texture en plus.
- Coût GPU : **non mesuré** (pas d'iPhone).
