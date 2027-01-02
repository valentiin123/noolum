# Veille rendu et optimisation pour noolum (24/12/2026)

Cible : iPhone 13 (A15, Apple8, 4 Go), 60 i/s, chauffe. Demandes : ne plus voir les triangles, obtenir un rendu proche d'une photo.

**Rien ici n'a été exécuté ni mesuré. Tous les coûts, gains et efforts sont estimés.** Les sources ont été ouvertes le 24/12, souvent en partie (extraits). Effort : S ≈ 1 j, M ≈ 2 à 5 j, L > 1 semaine.

## Ce que le code dit déjà
- Seule mesure GPU (0.8.0, à chaud) : 25,4 / 24,8 / 26,3 ms pour 954 / 1439 / 1717 k triangles (`perf.md`). Le temps suit peu les triangles : il y a probablement de la marge pour arrondir le proche. Mesure sous bridage, à confirmer.
- Facettes probables (lu, non vu sur appareil) : `art/village/mesh.py` donne à `lathe` des normales plates par bande de profil ; `houses.py` appelle des boules 3×6/3×7, des tubes à 3 côtés, des révolutions à 8–12 côtés. Le terrain le plus fin a une maille de 1 m (`meadow.rs`, nœud de 32 m, 32 quads).
- Déjà là, à ne pas refaire : MetalFX temporel, biais de mip `log2(échelle) − 0,5` borné à −1,3, couverture alpha dans les mips, alpha affiné par `fwidth`, lumière des lampes cuite en volume (coût fixe), ombres gardées en cache.
- Non trouvé par recherche dans le shader : anticrénelage spéculaire géométrique.

## Ce que l'A15 permet
Source : https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf

| Fonction | A15 (Apple8) |
|---|---|
| Tessellation Metal (API Metal 3) | oui |
| Mesh shaders | oui (Apple7+) |
| Arguments indirects et ICB pour mesh draws | **non** (Apple9+) |
| MetalFX temporel / interpolation d'images | oui / oui |
| MetalFX débruiteur | non (Apple9+) |
| Taux de rastérisation variable, textures sparse | oui |

## Les 5 à essayer en premier

### 1. Supprimer les facettes à la cuisson (géométrie et normales)
- Sources : PN triangles https://alex.vlachos.com/graphics/CurvedPNTriangles.pdf ; meshoptimizer (MIT) https://meshoptimizer.org/v1.html
- Principe : côtés choisis selon la taille à l'écran (objet rond proche : 16 à 32) ; normales lissées avec angle de cassure, y compris le long du profil des `lathe` ; biseaux sur les arêtes vives ; rochers, troncs et toits subdivisés hors ligne (Blender ou courbe PN appliquée au cook) ; LOD simplifiés avec normales et UV prises en compte.
- Coût/gain (estimé) : +100 à 250 k triangles proches, +0 à 1 ms GPU, +5 à 15 Mo ; aucun calcul nouveau par pixel. Gain direct sur la plainte « triangles ».
- A15 : oui. Effort : M. Risques : ombres (biais à revoir), mémoire, saut de LOD.
- Vérifier : vue fil de fer + paires de captures à 1 m sur lanternes, pots, rochers, troncs, rive ; compteur de triangles ; « Comparer paliers ».

### 2. Stabiliser les détails fins (aliasing spéculaire, fils, feuilles)
- Sources : Tokuyoshi et Kaplanyan https://jcgt.org/published/0010/02/02/ et https://www.jp.square-enix.com/tech/library/pdf/ImprovedGeometricSpecularAA.pdf ; MetalFX https://developer.apple.com/videos/play/wwdc2022/10103/ ; masque réactif https://developer.apple.com/documentation/metalfx/mtlfxtemporalscalerbase/reactivemasktexture
- Principe : élargir la rugosité selon la variation de la normale entre pixels voisins (dérivées) ; épaisseur minimale d'environ 1 pixel pour cordes et tiges ; essayer un masque réactif sur particules et eau ; comparer le biais de mip actuel à −1,58 (valeur d'Apple à l'échelle 0,67, qui prévient aussi du scintillement).
- Coût/gain (estimé) : +0,1 à 0,4 ms ; moins de points brillants qui grouillent, rendu plus « photo ».
- A15 : oui. Effort : S. Risques : matières trop mates, flou.
- Vérifier : vidéo d'un travelling lent sur iPhone (la CI n'a pas MetalFX temporel), avec/sans.

### 3. Alléger le coût par pixel (chauffe)
- Sources : https://developer.apple.com/videos/play/wwdc2020/10632/ ; https://developer.apple.com/documentation/metal/improving-your-games-graphics-performance-and-settings
- Principe : lire `PassTimer` sur l'iPhone, puis traiter la passe dominante avec `audit-perf.md` §3, 4, 7, 8 (séparer l'opaque du `discard`, cuire l'herbe par brin, `half`, sauter les matières de poids nul). Vérifier d'abord ce que 0.9.0/0.10.0 ont déjà fait.
- Coût/gain (estimé) : 2 à 4 ms GPU cumulées, sans retirer de qualité. Probablement le plus gros levier thermique sans latence ajoutée.
- A15 : oui. Effort : M. Risques : bandes ou bruit en `half`.
- Vérifier : temps par passe, même lieu et même état thermique ; images de référence.

### 4. Cuire la lumière fine et l'usure
- Sources : Frostbite, lightmaps https://media.contentapi.ea.com/content/dam/eacom/frostbite/files/gdc2018-precomputedgiobalilluminationinfrostbite.pdf ; Ghost of Tsushima https://advances.realtimerendering.com/s2021/jpatry_advances2021/index.html ; principe du shadowmask https://docs.unity3d.com/Manual/lighting-mode.html
- Principe : le soleil est fixe. Cuire par sommet (puis en lightmap si nécessaire) l'occlusion au pied des murs et sous les débords, la visibilité du soleil du bâti et des teintes d'usure (coulures, mousse, terre éclaboussée). Ghost of Tsushima stocke la visibilité du ciel en sondes SH ; noolum a déjà un volume de sondes, trop grossier pour ces contacts.
- Coût/gain (estimé) : ≈ 0 à +0,2 ms, +5 à 30 Mo ; si la visibilité cuite remplace des lectures d'ombre sur le statique lointain, −0,3 à −1 ms. Très fort gain « photo » (objets posés, murs non neufs).
- A15 : oui. Effort : L (cuisson sur Modal, plafond du projet). Risques : fuites de lumière, UV, figer le soleil si un cycle jour/nuit arrive.
- Vérifier : vues `square` et `village` avant/après ; vue de diagnostic « occlusion seule ».

### 5. Essai « 30 rendues, 60 affichées » (interpolation MetalFX)
- Sources : https://developer.apple.com/videos/play/wwdc2025/211/ ; https://developer.apple.com/documentation/metalfx/mtlfxframeinterpolator (iOS 26+)
- Principe : rendre à 30 et intercaler une image à partir de la couleur, de la profondeur et du mouvement ; interface composée proprement ; cadence régulière.
- Coût/gain (estimé) : passe de 1 à 3 ms par image rendue ; GPU occupé −30 à −45 % par rapport au vrai 60. C'est de la fluidité affichée, **pas** 60 i/s calculés.
- A15 : oui ; repli sous iOS 26. Effort : M à L. Risques : latence, halos autour des feuilles et du héros ; peut contredire la règle « pas de gain en retirant de la qualité » : à faire juger par Valentin.
- Vérifier : bouton A/B, banc de 10 min (chaleur, batterie), vidéo 240 i/s pour la latence.

## Classement complet, par gain réel attendu

| Rang | Méthode | Plainte visée | Gain estimé | Effort | Verdict |
|---|---|---|---|---|---|
| 1–5 | ci-dessus | | | | essayer |
| 6 | Végétation : silhouettes découpées, imposteurs octaédriques, mips | photo, lointain | fort visuel, coût variable | M | ensuite |
| 7 | Matières anti-répétition (hex-tiling) | photo | moyen ; +0,3 à 1 ms | S | sol proche seulement |
| 8 | Sustained Execution Mode | chauffe | mesures stables, moins de pics | S | si la signature le permet |
| 9 | LOD continu par grappes (CPU/compute) | facettes, sauts | moyen à terme | L | après le 1 |
| 10 | Tessellation de Phong ou PN à l'exécution | facettes | moyen, très local | M | seulement si la cuisson coûte trop de mémoire |
| 11 | Taux de rastérisation variable (bords de l'écran) | chauffe | 5 à 15 % du pixel | M | dernier recours : baisse la qualité en bordure |

### 6. Végétation
- Sources : mips à couverture http://www.ludicon.com/castano/blog/articles/computing-alpha-mipmaps/ et https://lisyarus.github.io/blog/posts/exploring-ways-to-mipmap-alpha-tested-textures.html ; alpha haché https://cwyman.org/papers/i3d17_hashedAlpha.pdf ; alpha-to-coverage https://bgolus.medium.com/anti-aliased-alpha-test-the-esoteric-alpha-to-coverage-8b177335ae4f ; imposteurs https://shaderbits.com/blog/octahedral-impostors
- Principe : cartes de feuilles plus petites et découpées au plus près ; imposteurs au loin ; vérifier la couverture sur les textures « nature » comme sur le village. Alpha-to-coverage demande du MSAA, absent en mode temporel. L'alpha haché ajoute du bruit : à n'essayer que si les feuillages lointains maigrissent.
- A15 : oui. Risques : surdessin, atlas lourds. Vérifier : surdessin, temps `scène`, lisière en marche.

### 7. Hex-tiling (MIT)
- https://jcgt.org/published/0011/03/05/paper-lowres.pdf ; code https://github.com/mmikk/hextile-demo
- Trois lectures par texture au lieu d'une : le limiter à l'albédo du sol et des grands murs proches. Vérifier : vue rasante, temps de la passe.

### 8. Thermique iOS
- https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.sustained-execution ; https://developer.apple.com/videos/play/wwdc2025/209/ ; https://developer.apple.com/videos/play/meet-with-apple/242/ ; https://developer.apple.com/documentation/foundation/processinfo/thermalstate-swift.enum
- Le droit (iOS 17+) limite les pointes « sur les appareils concernés » : prise en charge de l'iPhone 13 **non vérifiée**, signature de notre IPA non signée **non vérifiée**. Il ne réduit pas le travail à faire.
- Aussi : tester le mode économie d'énergie, garder 30 i/s à l'arrêt. Vérifier : essai de 10 min avec/sans.

### 9. LOD continu par grappes
- https://meshoptimizer.org/demo/clusterlod.h (MIT) ; https://meshoptimizer.org/
- Principe : hiérarchie de grappes simplifiées à bords verrouillés ; choix par erreur à l'écran. Sur A15 : choix sur CPU ou compute, puis tirages indexés ; pas besoin de mesh shaders.
- Ne rend pas une forme plus ronde que sa source. Risques : FFI C++, streaming, ombres. Vérifier : triangles par pixel, aucun trou en marche.

### 10. Tessellation
- https://developer.apple.com/library/archive/documentation/Miscellaneous/Conceptual/MetalProgrammingGuide/Tessellation/Tessellation.html (documentation archivée)
- Compute pour les facteurs, puis fonction post-tessellation. Risques : fissures aux normales dures, coût répété à chaque image et dans les ombres.

### 11. Rastérisation variable
- https://developer.apple.com/documentation/metal/mtlrasterizationratemap

## Nombreuses lumières au crépuscule
Garder le volume cuit : son coût ne dépend pas du nombre de lampes. Pour le net (lanternes proches), ajouter des halos émissifs et quelques lampes analytiques (≤ 4) pour le spéculaire. Ne passer au clustered ou au forward+ que si beaucoup de lampes **mobiles** apparaissent.
- Clustered (Olsson et al.) : https://www.cse.chalmers.se/~uffe/clustered_shading_preprint.pdf
- Tuiles Apple : https://developer.apple.com/videos/play/wwdc2019/601/
- HypeHype 2025, éclairage stochastique mobile : https://advances.realtimerendering.com/s2025/content/s2025_stb_lighting_v1.1_notes.pdf. Coût annoncé par les auteurs : +0,66 ms (1 échantillon) sur Adreno 610, dans leur scène. Écarté : bruit, historique, complexité sans besoin.

## Écarté
| Méthode | Raison |
|---|---|
| Nanite ou rastérisation logicielle | effort XL ; mesh draws indirects absents ; chauffe |
| Mesh shaders maintenant | pas d'indirect sur A15 ; runner CI sans mesh shaders (`moteur-metal.md` §6) ; rien ne montre que les sommets saturent |
| GI dynamique, ombres ou reflets par rayons | chauffe ; soleil et décor fixes ; débruiteur MetalFX absent |
| GTAO en temps réel (code MIT : https://github.com/GameTechDev/XeGTAO) | coût continu ; la cuisson d'abord |
| Arm ASR à la place de MetalFX (https://github.com/arm/accuracy-super-resolution) | portage Metal à notre charge, gain non démontré ; licence non vérifiée |
| Baisser résolution, effets ou contenu à chaud | contraire à la décision du 24/12 (`perf.md`) |

## Non vérifié
- Herbe de Ghost of Tsushima (GDC 2021) : seul le dernier écran du PDF a été extrait ; rien n'en est tiré.
- Épaississement des fils fins (Persson, humus.name) : page refusée (403). La piste du rang 2 est notre proposition.
- SIGGRAPH 2026 et HPG 2026 : parcourus par la recherche et le sommaire seulement ; aucune méthode retenue n'en vient.
- Les causes des facettes viennent du code, pas d'une capture annotée : commencer l'essai 1 par là.
