# Moteur Metal maison de noolum

> **Périmé en partie (01/01/2027).** L'objectif d'apprentissage est abandonné (jalon J5) ; l'ancien nom du projet est périmé : le jeu s'appelle noolum. Les identifiants `noolume_*` et `NoolumeEngine` sont des noms de code. Voir la [feuille de route](../02-feuille-de-route.md). Texte conservé pour l'historique.

État au 24/12/2026. **J1a est écrit (0.5.0) mais n'est pas mesuré sur appareil** ; l'état réel et les écarts avec ce document sont dans `build-ios.md`. Les budgets sont des cibles, les tailles d'effort (S < M < L < XL) sont relatives et estimées. Sources ouvertes ce jour (§10). Suite de D2 ; reprend `lecons-godot.md`.

## 1. Choix de départ

| Sujet | Choix | Pourquoi |
|---|---|---|
| Plateforme et rendu | Swift + MSL, Metal direct (API Metal 3 ; Metal 4 plus tard) | accès au rendu par tuiles, à MetalFX, à l'audio, au tactile |
| Cœur | Rust (`core/`), cible `aarch64-apple-ios`, tier 2 [R1] | testable sur le VPS |
| Frontière | ABI C étroite, en-têtes générés ; tampons plats par image et par tuile, jamais un appel par objet | coût CPU prévisible |
| Système | iOS/iPadOS 17 minimum (`CAMetalDisplayLink` [A10]) | remplace le minimum 16 de l'IPA Godot |
| Appareils | référence iPhone 13 (A15, famille Apple8 [A1]) ; A14+ et M1+ visés ; A12/A13 au mieux, palier réduit, non testé | [A1] |
| Écartés | wgpu, moteurs tiers, C++ (hors bibliothèque d'outil) | D2 ; une langue de plus à brancher |

## 2. Architecture

```
core/     Rust : monde, choix des tuiles et LOD, collisions, héros, animation,
          gestes, règles du jeu, sauvegarde, FSRS
ffi/      Rust : ABI C (remplace bridge/)
cooker/   Rust : glTF + PNG -> paquets (maillages, ASTC, animations, collisions)
engine/   Swift + MSL : rendu, streaming, compilable iOS ET macOS
app/      Swift : UIKit, tactile, audio, haptique, SwiftUI, mesures
art/      scripts Blender (Colab) ; assets CC0
```

- **Fils** : principal (entrées), rendu (cadencé par `CAMetalDisplayLink`), travailleurs Rust (tuiles), chargement, audio temps réel. 2 à 3 images en vol, à régler sur la latence (< 100 ms doigt → mouvement, GDD §3).
- **Simulation** à pas fixe 60 Hz, interpolée ; entrées enregistrables et rejouables.
- **Capacités** (`supportsFamily`, ASTC, ICB, MetalFX) interrogées au démarrage, avec un repli par fonction : nécessaire pour les vieux iPad et pour la CI.
- **Paquets** : format versionné, petit-boutiste, lisible sans conversion à l'exécution.

### Image (ordre des passes)
1. Calcul : animation (skinning), tri des instances, herbe, particules.
2. Ombres.
3. Une passe 3D « forward » : opaque, puis alpha-test, puis transparent (ordre qui préserve l'élimination des pixels cachés [A3]). Tampons transitoires `memoryless` quand rien ne les relit [A3].
4. MetalFX (mise à l'échelle), tonemap, interface en résolution native.

## 3. Techniques

« Coût » : effort de développement, puis coût à l'exécution (calculé ou cible).

### 3.1 Rendu

| Technique | Verdict | Coût et raison |
|---|---|---|
| Forward sur GPU à tuiles : passes fusionnées, `memoryless`, actions load/store minimales [A2][A3] | **retenu J1** | M. Économise bande passante et mémoire |
| Différé en imageblocks / tile shaders [A2] | écarté | L. Un soleil et peu de lampes ne le justifient pas |
| Tri GPU (distance, champ, LOD) par compute → tirages indirects ou ICB [A4][A5] | **retenu J1** | L. ICB et arguments indirects dès Apple3 [A1]. Un tri CPU de référence reste, pour les tests |
| Occlusion Hi-Z (profondeur de l'image précédente) [A5] | plus tard (J3), sur mesure | M. Sous Godot : gain nul en terrain ouvert, 9 % des triangles en forêt ; à remesurer au village |
| Mesh shaders [A6] | plus tard | L. L'A15 les a (Apple7+), mais **ni arguments indirects ni ICB de mesh draws (Apple9+)** [A1], et la CI virtualisée ne les aurait pas (§6). Essai sur herbe et poils seulement si les sommets saturent |
| LOD (simplification hors ligne, meshoptimizer [T1]), fondu tramé | **retenu J1** | M. +30 à 35 % de mémoire de maillage (estimation) |
| Fusion par îlot au loin (HLOD) du village | **retenu J1** | M |
| Imposteurs octaédriques (arbres, maisons lointaines) [T2] | **retenu J1** arbres, J3 bâtiments | M. Atlas 2048² ≈ 5,6 Mo en ASTC 4×4 avec mips |
| Géométrie virtuelle type Nanite | écarté | XL |

### 3.2 Image et lumière

| Technique | Verdict | Coût et raison |
|---|---|---|
| MetalFX temporel (Apple7+ [A1][A7]), 3D à 0,6–0,75 | **retenu J1** | M. Impose jitter, vecteurs de mouvement (vent et poils compris), biais de mip. Remplace le MSAA. À comparer sur iPhone à MSAA 2× + spatial ; repli des vieux GPU |
| Interpolation d'images MetalFX (iOS 26 ; Apple5+, à vérifier par `supportsDevice`) [A1][A8][A9] | plus tard | M. Ajoute de la latence (déduction : l'image intercalée précède la suivante). Piste « 30 rendues → 60 affichées » contre la chauffe, à juger manette en main |
| Ombres du soleil en cascades [T3] : 2 × 2048, ~40 m ; cascade lointaine rafraîchie moins souvent | **retenu J1** | M. 33,6 Mo en Depth32 (16,8 en Depth16). Sous Godot, les ombres pesaient 26 à 49 % des triangles : peu de projeteurs |
| Ombres de contact : AO précalculée + pastille sous le héros et les objets mobiles | **retenu J1** | S. Défaut visible de la 0.3.0 |
| Ombres ray-tracées, SSAO, SSR | écarté / SSAO plus tard | coût GPU continu |
| Lumière indirecte précalculée [T4] : AO par sommet ou lightmap d'AO, sondes d'irradiance (ciel visible, rebond), lanternes la nuit | **retenu J1** (AO), J3 (sondes) | L, calcul Colab. Le soleil n'est pas cuit (cycle jour/nuit) |
| Illumination globale dynamique | écarté | XL, chauffe |
| Ciel, brume de hauteur, tonemap, étalonnage | **retenu J1** | S |
| Bloom | plus tard | S ; le jeu doit être beau sans |
| Eau : normales défilantes, écume de rive, cubemap ; pas de passe de reflet | **retenu J1** | M. La passe de reflet Godot ajoutait 370 à 700 k triangles |
| Particules GPU (feuilles, lucioles, fumée) | **retenu J1** | S |

### 3.3 Héros, végétation, animation

| Technique | Verdict | Coût et raison |
|---|---|---|
| Fourrure **A** : coques instanciées (sans géométrie dupliquée) + ailettes de contour [T5] | **prototype J2** | M. Surdessin et alpha-test ; scintillement à surveiller |
| Fourrure **B** : mèches en rubans interpolées depuis ~300 guides simulés (ressorts, vent, inertie, collision avec le corps) | **prototype J2** | L. 20 000 mèches × 3 segments = 120 000 triangles. Répond à la demande de vrais poils longs, bien simulés |
| Choix A/B/hybride | sur iPhone, par Valentin | cible ≤ 2 ms GPU pour tout le héros. La DA §6.4 (coques courtes) est à réviser ensuite |
| Simulation mèche par mèche physique | écarté | XL |
| Herbe en brins géométriques générés par compute selon la distance, courbée par vent et héros | **retenu J1** | L. Géométrie opaque plutôt qu'alpha |
| Arbres et buissons : troncs en LOD, feuillage en grappes découpées, imposteurs ; vent au sommet | **retenu J1** | M |
| Animation squelettique : clips glTF, échantillonnage et mélange en Rust, skinning en compute (une fois, réutilisé par ombres et poils), formes-clés | **retenu J1** (marche), J2 (complet) | L |
| IK des pattes, ressorts (queue, oreilles) | **retenu J2** | M |
| Compression d'animation (ACL [T6]), ozz-animation [T7] | plus tard / écarté | C++ ; une quarantaine de clips pour un héros n'en a pas besoin (estimation) |

### 3.4 Monde, chargement, physique

| Technique | Verdict | Coût et raison |
|---|---|---|
| Quadtree de tuiles 64 m → 4 km, parent gardé tant que les enfants manquent, végétation par cellules à graine fixe | **retenu J1** (village), J3 (immense) | M : `core/src/world/` existe. Ordre des triangles et format d'instances à adapter |
| Paquets lus par fichier mappé sur un fil de fond, budget d'intégration par image | **retenu J1** | M |
| `MTLIO` (file d'E/S Metal, compression, priorités) [A11][A12] | plus tard (J3) | S à M. Quand le volume le justifie |
| ASTC, mips précalculés (astcenc [T8]) | **retenu J1** | S. Par texture 2048² avec mips : 4×4 ≈ 5,6 Mo, 6×6 ≈ 2,5 Mo, 8×8 ≈ 1,4 Mo. 4×4 normales, 6×6 couleurs |
| Streaming de mips par remplacement de texture | retenu J3 | M |
| Textures sparse (Apple6+ [A1]) | plus tard | L |
| Physique : Rapier en Rust, contrôleur de personnage cinématique [T9], relief en heightfield, formes simples pour le bâti | **retenu J1** | M. Déterminisme local ; entre machines seulement avec `enhanced-determinism` [T10] |
| Jolt [T11] | écarté | C++ ; pas de besoin de corps rigides en masse |
| Droit `increased-memory-limit` [A13] | écarté | dépend du profil de signature ; non disponible sur tous les appareils |

### 3.5 Son, tactile, interface

| Sujet | Verdict | Coût |
|---|---|---|
| `AVAudioEngine` [A14] : 4 stems synchronisés, rampes, variantes de bruitages, bus, spatialisation simple | **retenu** J1 (ambiance, pas), J4 (musique adaptative d'`audio.md`) | M. Format de stems Apple (AAC ou CAF) au lieu d'Ogg : à vérifier pour le bouclage |
| PHASE [A15] | plus tard | M |
| Core Haptics [A16] | retenu J4 | S. Impulsions que Godot ne donnait pas |
| `UITouch` brut [A17] ; reconnaissance des gestes du GDD §4 dans `core/` | **retenu J1** | M, testable sur VPS |
| `GCVirtualController` [A18] | écarté | boutons affichés ; ne fait pas nos gestes |
| Manette physique | plus tard | S |
| Pause, réglages, carnet, import : SwiftUI ; en jeu, aucun HUD | retenu J1 (pause), J5–J6 | S. Fichiers, PDF, photo, Trousseau deviennent natifs |

## 4. Remplacer ce que Godot donnait

| Godot | Remplacement | Effort |
|---|---|---|
| Éditeur de scènes | Blender = éditeur du bâti (kit modulaire, propriétés : collision, LOD, lumière) ; placements du monde en fichiers texte + générateur Rust ; en jeu, caméra libre et affichage des collisions ; plan vu de dessus en PNG sur VPS | L |
| Import d'assets | `cooker/` avec contrôles (triangles, textures, licences) | L |
| Animation, AnimationTree | graphe d'états en données, dans `core/` | L |
| Physique | Rapier | M |
| Audio | `AVAudioEngine` | M |
| Interface, polices, saisie de texte | SwiftUI | S |
| Particules, matériaux, shaders | MSL, quelques familles fixes (DA §4) | XL (le gros du travail) |
| Profileur, HUD | panneau et CSV dans l'app | M |
| Export iOS | projet Xcode décrit en fichier texte, `xcodebuild` sans signature | M |

## 5. Démarrage, chaleur, mémoire

**Démarrage** (la 0.3.0 : 20 à 30 s ; cause supposée, non prouvée : compilation des pipelines) :
- shaders compilés en `metallib` à la CI ; peu de pipelines, créés en parallèle ; `MTLBinaryArchive` produite sur l'appareil et réutilisée [A19] ;
- zéro génération de maillage au lancement : tout vient des paquets ;
- d'abord les tuiles autour du joueur, le reste ensuite ; image de lancement sans logo jusqu'à la première image 3D [A20] ;
- chaque phase chronométrée et affichée dès J1a.

**Chaleur** : 60 i/s au plus (`preferredFrameRateRange`), 30 à l'arrêt prolongé ; budget GPU 10 ms ; échelle 3D dynamique ; `thermalState` [A21] fait descendre d'un cran (ombres, densité, poils), remontée après 60 s.

**Mémoire** (iPhone 13) : cible ≤ 900 Mo en pointe, plafond 1,2 Go ; marge lue par `os_proc_available_memory` [A22] et journalisée. Les budgets de la DA §9 (250 000 triangles, 700 Mo) ont été écrits pour Godot : proposer de les remplacer par les mesures de J1a. Les seuils de `perf.md` ne bougent pas.

## 6. Tests

Contrainte : **ni Mac ni GPU sur le VPS** ; le MSL ne se vérifie qu'à la CI ; pas de débogueur GPU Xcode ni d'Instruments à notre disposition.

| Niveau | Où | Quoi | Bloque |
|---|---|---|---|
| 1. Cœur | VPS, à chaque commit | `cargo test` : déterminisme du monde, raccords de tuiles, LOD, gestes rejoués, collisions (robot : 10⁵ pas aléatoires sans traverser ni tomber), sauvegarde interrompue, FSRS et verrou | le commit |
| 2. Contenu | VPS | cooker : budgets par asset, ASTC, LOD présents, collisions, licence, taille des paquets ; plans PNG | le paquet |
| 3. Aperçu | Colab | rendus Blender des mêmes données : contrôle des formes et couleurs, **pas** du rendu du moteur | revue |
| 4. Build | CI macOS | compilation Swift, MSL, Rust ; tests XCTest ; ABI | l'IPA |
| 5. Rendu | CI macOS, si le GPU virtuel le permet | images hors écran sur caméras fixes comparées à des références (tolérance), PNG en artefacts ; tri GPU = tri CPU ; triangles et tirages par vue sous budget ; validation de l'API Metal | l'IPA |
| 6. Appareil | iPhone 13 (Valentin) | mode banc : trajet automatique de 10 min, verdict `perf.md`, CSV (temps GPU/CPU par image, à-coups avec tuile chargée, chaleur, mémoire, phases de démarrage) ; 30 min pour la batterie | le jalon |

- **GPU des runners** : un autre agent le prouve ; son résultat prime. Signalement externe (projet wgpu, rapporté par [T12]) : périphérique « Apple Paravirtual device » qui rend hors écran, **sans ASTC ni mesh shaders**, validation des shaders cassée. D'où des textures de repli et le choix de ne rien fonder sur les mesh shaders. Aucune mesure de temps en CI n'a de valeur.
- Le Simulateur fait tourner du Metal, mais Apple demande un appareil pour les réglages finaux [A23].
- Les plantages sur appareil s'écrivent dans un fichier visible depuis l'app Fichiers.
- Ne rien demander à Valentin qu'un test sait vérifier : une IPA = un essai de 10 min + quelques captures.
- Chaque bogue corrigé ajoute son test au niveau le plus bas possible.

## 7. Feuille de route

Chaque jalon sort en IPA non signée. **P** = seuils de `perf.md` au palier Réf : ≥ 59 i/s chaque minute, ≤ 1 % d'images > 20 ms, pire ≤ 33,4 ms, GPU ≤ 10 ms, CPU ≤ 6 ms, chaleur nominal/fair.

### J1 — Un quartier de village jouable (effort XL)
En trois IPA :
- **J1a, preuve** : app Metal, relief et herbe depuis `core/`, caméra, MetalFX, panneau de mesures, phases de démarrage, CI avec images. Critères : première image ≤ 2 s ; 10 min sous P ; comparaison chiffrée temporel / MSAA ; paliers 0,5, 1, 1,5 M de triangles mesurés pour fixer les budgets.
- **J1b** : cooker, kit de bâti, collisions, héros provisoire (course, saut).
- **J1c** : village fini.

Critères de J1 :
| Critère | Mesure |
|---|---|
| Zone ≥ 150 × 150 m : ≥ 20 bâtiments issus d'un kit ≥ 60 modules, ≥ 40 sortes d'objets, ≥ 2 000 objets posés, ruelles, place, jardins, eau, lisière | comptage du cooker |
| Densité de texture ≥ 256 px/m à moins de 5 m | contrôle du cooker |
| Sur 6 vues comparées à la 0.3.0, Valentin juge le rendu nettement plus détaillé et le mélange village et nature réussi, au moins 5 fois | V |
| Lancement à froid : image ≤ 2 s, contrôle ≤ 3 s | journal + vidéo |
| P ; mémoire ≤ 900 Mo | banc |
| 30 min à 50 % de luminosité : batterie ≤ 12 %, jamais « serious » | appareil |
| Aucun bâtiment traversable, aucune chute hors monde | robot (test 1) + 10 min de jeu |
| iPad et fenêtre redimensionnée : rien de rogné | appareil |

Ne pas lancer la production en masse d'assets avant J1a.

### Suite
| Jalon | Contenu | Critères d'acceptation |
|---|---|---|
| **J2 — Pompli** (L) | silhouette validée, fourrure A/B, tous les verbes, animation, IK, caméra | héros ≤ 2 ms GPU ; doigt → mouvement < 100 ms (vidéo 240 i/s) ; ≤ 2 gestes mal lus sur 70 ; P avec le village ; accord de Valentin sur la fourrure et le plaisir de bouger |
| **J3 — Le pays** (XL) | ≥ 2 × 2 km, streaming, horizon, imposteurs, jour/nuit, sondes, 3 régions | traversée automatique à 12 m/s : aucune image > 33,4 ms, aucun trou visible sur les captures du trajet ; mémoire stable (±50 Mo entre minutes 5 et 30) ; P ; lancement inchangé |
| **J4 — Le jeu sans cours** (L) | 3 souffles, Grand Vent, délivrances, musique adaptative, bruitages, haptique, sauvegarde | critères 6, 7, 11, 12 du GDD §12.1 ; boucles audio sans clic sur 30 min ; P |
| **J5 — Apprentissage** (L) | interrupteur, Lumis, verrou, FSRS, carnet, cours d'essai | critères 14 à 18 du GDD |
| **J6 — Import** (M) | texte, puis PDF et image ; OmniRoute | critères 19 à 21 du GDD |

Écart avec D12 (« J0 corps » d'abord) : le premier jalon devient le village, à la demande de la tâche ; le plaisir de bouger passe en J2. À consigner dans `01-decisions.md`.

## 8. Risques
1. **Aucun débogueur GPU** : shaders déboguables seulement par images CI et vues de diagnostic dans l'app. Un Mac loué ou prêté serait le meilleur achat si on bloque.
2. **CI sans GPU utilisable** : le niveau 5 disparaît, chaque défaut visuel coûte un essai à Valentin.
3. **Contenu** : le détail vient d'abord des assets (village, kit, variété), pas du moteur. Faire avancer art et moteur ensemble.
4. **Scintillement** (poils, herbe) sous mise à l'échelle temporelle : à juger dès J1a et J2.
5. **Boucle lente** : chaque essai passe par la CI puis l'iPhone ; d'où les réglages lus dans un fichier de l'app, modifiables sans rebuild.

## 9. Ce qu'on garde de Godot
`core/src/world/`, les assets CC0 et `scripts/fetch_assets.py`, les modèles glTF, la logique des shaders (à réécrire en MSL), la chaîne d'IPA non signée. `game/` et `bridge/` partent quand J1 est accepté.

## 10. Sources
Apple :
- [A1] Feature Set Tables (23/10/2026) : https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf
- [A2] GPU à tuiles : https://developer.apple.com/documentation/metal/tailor-your-apps-for-apple-gpus-and-tile-based-deferred-rendering
- [A3] Harness Apple GPUs : https://developer.apple.com/videos/play/wwdc2020/10602/
- [A4] ICB encodés par le GPU : https://developer.apple.com/documentation/metal/encoding-indirect-command-buffers-on-the-gpu
- [A5] Modern Rendering with Metal : https://developer.apple.com/videos/play/wwdc2019/601/
- [A6] Mesh shaders : https://developer.apple.com/videos/play/wwdc2022/10162/
- [A7] Temporal scaler : https://developer.apple.com/documentation/metalfx/mtlfxtemporalscaler
- [A8] MetalFX upscaling et interpolation : https://developer.apple.com/videos/play/wwdc2025/211/
- [A9] Frame interpolator : https://developer.apple.com/documentation/metalfx/mtlfxframeinterpolatordescriptor
- [A10] https://developer.apple.com/documentation/quartzcore/cametaldisplaylink
- [A11] https://developer.apple.com/documentation/metal/resource-loading
- [A12] https://developer.apple.com/videos/play/wwdc2022/10104/
- [A13] https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.kernel.increased-memory-limit
- [A14] https://developer.apple.com/documentation/avfaudio/avaudioengine
- [A15] https://developer.apple.com/documentation/phase
- [A16] https://developer.apple.com/documentation/corehaptics
- [A17] https://developer.apple.com/documentation/uikit/uitouch
- [A18] https://developer.apple.com/documentation/gamecontroller/gcvirtualcontroller
- [A19] https://developer.apple.com/documentation/metal/mtlbinaryarchive
- [A20] https://developer.apple.com/documentation/xcode/reducing-your-app-s-launch-time
- [A21] https://developer.apple.com/documentation/foundation/processinfo/thermalstate-swift.enum
- [A22] https://developer.apple.com/documentation/os/os_proc_available_memory
- [A23] https://developer.apple.com/documentation/metal/developing-metal-apps-that-run-in-simulator

Techniques :
- [R1] https://doc.rust-lang.org/rustc/platform-support/apple-ios.html
- [T1] https://github.com/zeux/meshoptimizer
- [T2] https://shaderbits.com/blog/octahedral-impostors
- [T3] https://learn.microsoft.com/en-us/windows/win32/dxtecharts/cascaded-shadow-maps
- [T4] https://docs.blender.org/manual/en/latest/render/cycles/baking.html
- [T5] Lengyel et al., coques et ailettes : https://hhoppe.com/proj/fur/
- [T6] https://github.com/nfrechette/acl
- [T7] https://guillaumeblanc.github.io/ozz-animation/
- [T8] https://github.com/ARM-software/astc-encoder
- [T9] https://rapier.rs/docs/user_guides/rust/character_controller
- [T10] https://rapier.rs/docs/user_guides/rust/determinism
- [T11] https://github.com/jrouwe/JoltPhysics
- [T12] Rapport tiers sur les runners macOS : https://github.com/svswengine/svsw/issues/2
