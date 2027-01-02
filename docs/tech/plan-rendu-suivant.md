# noolum, version suivante : rendu, physique, habitants

24/12/2026. Répond aux « Retours après la 0.9.0 » du cahier des charges. Caméra et déplacement : `../design/camera-mouvement.md`.

**Rien n'est codé ni mesuré. Tous les coûts sont des estimations** (A15, 3D 1696×782 soit 1,33 Mpx, sortie native), fiables au mieux à un facteur 2.

## 0. Règles et point de départ

- Qualité « beau » à 60 i/s ; la chaleur ne baisse que la cadence (cahier des charges, `regles-moteur.md`). Cela remplace les deux paliers de `rendu-realiste.md` §2.
- **Aucune optimisation visible** : pas de saut de couleur, de forme, d'ombre ou d'animation avec la distance. Un niveau de détail garde la même couleur moyenne ; toute bascule est fondue ou sous le pixel. Les bogues de `bogues-0.9.0.md` se corrigent d'abord.
- Dernière mesure sûre : 0.8.0, 24,8 à 26,3 ms GPU à chaud (`perf.md`). La 0.9.0 et la suite ne sont pas mesurées : **il n'y a aucune marge connue**.

**Derniers retours du cahier des charges** (ajoutés pendant la rédaction) :
- Triangles visibles (retour de Valentin) : pour l'eau, l'herbe, les habitants et les lampadaires livrés ici, juger la silhouette en gros plan (normales lissées, chanfreins, segments ajoutés près de la caméra, avec fondu). Le reste du décor demande un chantier d'art séparé, non traité ici.
- Optimisation par des agents dédiés : une relecture de performance par lot, en plus de la mesure.
- Village moins médiéval, matières cohérentes (saleté, usure) : travail d'art, hors de ce document.

## 1. Ciel et crépuscule

**Technique.** Un instant fixe, juste après le coucher (soleil à −3°). Ciel = photo HDR CC0 « puresky » de Poly Haven (candidats listés par leur API : `qwantani_dusk_1_puresky`, `qwantani_dusk_2_puresky`, `qwantani_sunset_puresky`, `belfast_sunset_puresky` ; images pas encore regardées). Une photo donne les nuages et les dégradés réels qu'un bruit ne donne pas.

**Algorithme.**
- Cuisson : HDR → panorama 2048×1024 + mips préfiltrés, ASTC HDR (≈ 3 à 4 Mo, estimé). Soleil et horizon calés sur la direction du moteur. Irradiance en harmoniques sphériques pour l'ambiance, couleur d'horizon par azimut pour la brume et la perspective aérienne.
- Image : une lecture de panorama, comme aujourd'hui. Nuages : distorsion très lente des coordonnées (2 lectures de plus, au-dessus de l'horizon seulement). Étoiles et lune : additives, au zénith.
- Lumière : dôme du ciel + lueur directionnelle faible côté couchant. Exposition fixée par lieu (dehors, dedans), transition ≈ 1 s. Courbe « neutre » conservée.
- **Lampes** : la carte `light_map` de `art/village/build.py` (320², deux hauteurs, 8 lampadaires) devient une grille 3D cuite avec occlusion (ombres des murs), ≈ 192×12×192, ≈ 2 Mo. Une lecture par pixel du village, plus la direction dominante pour le relief. Reflet spéculaire analytique des 2 lampes les plus proches de chaque objet. Fenêtres et lanternes émissives, halo de brume analytique autour des lampes proches.
- **Bloom** : 5 réductions puis remontées, depuis l'image HDR mise à l'échelle.

**Coût par image (estimé).** Ciel ≈ 0,3 ms ; grille de lampes 0,3 à 0,6 ms ; halos 0,1 ms ; bloom 0,5 à 0,8 ms. Soleil sous l'horizon : les passes d'ombre solaire disparaissent (−1 à −2 ms), sans perte de qualité puisqu'il n'y a plus d'ombre solaire.

**Écartés.**
- Atmosphère de Hillaire en direct : bonne pour un cycle jour/nuit (≈ 1 ms sur iPhone 6s dans Fortnite [R1]) ; inutile pour un instant fixe. À reprendre avec le cycle ; l'ozone y est nécessaire pour les bleus au soleil rasant.
- Nuages volumétriques en direct [R2] : coût continu.
- Lumières dynamiques en « clustered forward » : inutile pour des lampes immobiles.
- Ombres dynamiques par lampe : chauffe.

**Variante à comparer sur l'appareil** : soleil à +2° avec longues ombres, par un bouton le temps d'un essai.

**Critères iPhone 13.** Sur `square`, `lake`, `hills` : Valentin juge le ciel réaliste ; aucune bande, aucune couture au raccord du panorama ; lampadaires allumés qui éclairent sol et murs sans traverser ceux-ci ; lampes visibles jusqu'à l'horizon (le `sight=45` des lampadaires est à vérifier) ; aucun noir bouché ; bloom ≤ 0,8 ms au chronomètre ; démarrage pas plus long de 0,2 s.

## 2. Eau

**Technique.** Eau d'étang et de ruisseau, calme : petites vagues de Gerstner [R3], normales à deux échelles, carte de courant pour le ruisseau [R4], absorption selon la profondeur, reflet précalculé corrigé en parallaxe [R5].

**Algorithme.**
- Sommet : 3 ou 4 vagues de Gerstner, amplitude 1 à 3 cm, nulle à la rive. Longueurs d'onde trop courtes pour la maille : dans les normales seulement.
- Normales : 2 textures cuites avec mips, à la place du bruit actuel ; courant en deux phases fondues avec bruit de décalage [R4]. La rugosité croît avec la distance (pas de scintillement, pas de bascule).
- Fond : la vraie matière du terrain, lue à la position réfractée selon la profondeur, puis absorbée par couleur (loi de Beer), caustiques faibles par texture. Pas de copie d'écran.
- Reflet : Fresnel ; cube 256² des berges par plan d'eau, rendu une fois (instant fixe), pendant le fondu de lancement, une face par image ; reflets des lampes calculés depuis leur position (8 au plus), allongés par la rugosité. C'est l'effet fort au crépuscule.
- Rive : bande mouillée sur le terrain (albédo assombri, plus lisse), écume très discrète.
- Sillages : tampon circulaire de 8 ronds analytiques (personnage, animaux, objets).

**Coût (estimé).** +0,3 à +0,8 ms quand l'eau couvre un tiers de l'écran.

**Écartés.** FFT de Tessendorf (utile pour la mer) ; reflet planaire (redessine la géométrie) ; reflet en espace écran (instable, copie d'image) ; réfraction par copie d'écran (bande passante) ; simulation de fluide.

**Critères.** Fond visible au bord et qui s'éteint avec la profondeur ; lampes et berges reflétées à leur place en marchant ; courant lisible ; aucun motif répété ni scintillement au loin ; rond sous chaque pas dans l'eau ; ≤ 1 ms sur `lake`.

## 3. Herbe

**Technique.** Garder les brins instanciés en courbe de Bézier (déjà en place), ajouter touffes, rafales, piétinement et lumière rasante. Les brins individuels générés par GPU sont l'approche annoncée pour Ghost of Tsushima [R6] (résumé seul lu ; les détails ci-dessous sont les nôtres).

**Algorithme.**
- Cuisson/génération : touffes par cellules de Voronoï qui partagent hauteur, teinte, orientation et espèce ; photos CC0 pour la couleur.
- Vent : un champ unique (direction + rafales de grande échelle qui défilent), lu aussi par arbres, eau, tissus et poils. Balancement à deux fréquences, longueur de brin conservée [R7].
- Piétinement : texture 128² en anneau couvrant 32 m autour du joueur (direction et force), jusqu'à 12 acteurs, redressement ≈ 1,5 s. Mise à jour en calcul ; une lecture par sommet.
- Lumière : normale arrondie en travers du brin, transmission à contre-jour du couchant et des lampes, pied assombri.
- Loin : brins qui rétrécissent dans la couleur moyenne exacte du sol (même albédo).

**Coût (estimé).** +0,3 à +0,8 ms (surtout sommets et surdessin).

**Écartés.** Mesh shaders (pas d'arguments indirects sur A15, voir `moteur-metal.md`) ; simulation physique par brin ; plans « billboard » croisés ; ombre portée de chaque brin.

**Critères.** Des rafales traversent le pré ; l'herbe s'ouvre devant le personnage et les animaux puis se relève ; aucune limite de densité visible en courant ; contre-jour lumineux ; ≤ 3 ms au total pour l'herbe.

## 4. Physique et collisions

**Technique.** Code maison dans `core/`, pas fixe à 60 Hz avec interpolation [R8] (aujourd'hui `step` reçoit le `dt` de l'image). Personnage cinématique en capsule ; petits objets et éléments souples en Verlet avec contraintes [R9].

**Algorithme.**
- Capsule : « collide and slide » contre boîtes, plans et relief [R10], 3 itérations ; remplace le refus de déplacement actuel.
- Grille spatiale statique cuite : test des seuls voisins.
- Verlet : enseignes, lanternes, linge, cordes, portillons ; ballon, caisses légères, feuilles. Sous-pas plutôt qu'itérations [R11]. Mise en sommeil à l'arrêt ; reprise sur contact ou rafale.
- Sons et particules (poussière, éclaboussures) déclenchés par la matière touchée.

**Coût CPU (estimé).** ≤ 0,5 ms pour 1 personnage, 20 habitants et animaux (capsules), 300 particules Verlet. GPU ≈ 0.

**Écartés.** Moteur complet (Rapier, Jolt) : poids et frontière inutiles pour ces besoins ; XPBD [R12] : utile si la raideur des tissus doit être indépendante du pas, pas nécessaire ici ; ragdolls ; destruction.

**Critères.** Aucun passage à travers mur, clôture ou porte, même en sprint ; glisse le long des murs sans accroc ; aucun tremblement à l'arrêt ; le linge et les lanternes réagissent au vent et au passage ; même trajectoire rejouée à 30 et 60 i/s (test sur VPS).

## 5. Habitants et animaux

**Dépendance : le moteur n'a pas encore d'animation squelettique** (aucun skinning dans `Scene.metal`). Elle sert aussi au personnage provisoire demandé.

**Technique.** glTF squelette + clips dans le cooker ; skinning en calcul, une fois par image, réutilisé par toutes les passes ; comportement par scores d'utilité [R13] sur un emploi du soir ; points d'activité posés dans le décor (banc, étal, puits, fenêtre) ; graphe de chemins cuit ; évitement et arrivée par « steering » [R14].

**Algorithme.**
- V1 : 6 habitants, chacun avec métier, lieu, 2 ou 3 activités ; chat, chien, poules, canards, oiseaux, lucioles.
- Décision 2 fois par seconde, étalée entre images ; mouvement et animation à chaque image. Au loin, la fréquence d'animation ne baisse que si le mouvement fait moins d'un pixel.
- Chemin : A* sur le graphe, seulement au changement de but.
- Animaux : machine à états (brouter, se poser, fuir, suivre) ; nuées en boids [R14].
- Interaction : voir `camera-mouvement.md` §7. Réactions lisibles sans texte (tête qui suit, geste, son) ; bulle courte facultative. **À faire trancher** : le GDD dit « sans dialogues ».

**Coût (estimé).** Skinning 100 k sommets : 0,3 à 0,6 ms ; dessin et ombres de contact 0,5 à 1,5 ms ; CPU ≤ 0,8 ms. Mémoire 20 à 40 Mo.

**Écartés.** Recast/Detour [R15] (à reprendre si le monde dépasse le village) ; arbres de comportement ou GOAP (trop pour six habitants) ; motion matching (volume d'animations) ; génération de dialogues en ligne.

**Contenu.** Source de modèles et d'animations réalistes et libres **non vérifiée** : à régler avant le lot 3. C'est le plus gros risque de ce lot.

**Critères.** 5 minutes au village : chacun a une activité compréhensible ; aucun pied qui glisse visiblement, aucun habitant dans un mur ou figé ; tout habitant répond au toucher ; les animaux réagissent à l'approche ; personne n'apparaît ni ne disparaît à vue.

## 6. Lots livrables

Chaque lot : une IPA, ses limites écrites, relecture par un autre agent, essai de 10 min.

| Lot | Contenu | Accepté si |
|---|---|---|
| **0. Assainir et mesurer** | capture « Comparer paliers » sur la 0.9.0/0.10.0, bogues de `bogues-0.9.0.md`, pas fixe, enregistrement/rejeu des entrées | ms par passe connus ; plus de textures qui glissent ni de couleurs qui changent |
| **1. Se déplacer** | `camera-mouvement.md` §2 à §6, collide and slide | critères de ce document ; coût GPU nul |
| **2. Crépuscule** | §1 | ciel et lampes validés par Valentin ; coût net ≤ +0,5 ms |
| **3. Un corps** | skinning, personnage provisoire, 2 habitants, 1 chat | personnage qui marche, court et saute sans glisser |
| **4. Eau** | §2 | critères §2 |
| **5. Prairie vivante** | §3 et Verlet du §4 | critères §3 et §4 |
| **6. Village habité** | reste du §5, interactions | critères §5 |

Le cahier des charges met le héros définitif avant l'univers : le lot 3 prépare la chaîne que le héros utilisera ; les lots 4 à 6 peuvent attendre lui.

**Budget cumulé (estimé).** Ajouts GPU des lots 2 à 6 : +3 à +6 ms ; ombres solaires retirées au crépuscule : −1 à −2 ms. Net **+1 à +5 ms**. Si le lot 0 montre plus de 13 ms à froid, optimiser (sans toucher à l'image) avant le lot 3.

**Seuil commun.** iPhone 13, 10 min : ≥ 59 i/s chaque minute, état thermique « modéré » au plus, aucune passe au-delà de son coût annoncé sans explication.

## 7. Sources

Ouvertes le 24/12/2026, le plus souvent en partie seulement.

- [R1] Hillaire, EGSR 2020 : https://sebh.github.io/publications/egsr2020.pdf
- [R2] Schneider, nuages de Horizon (SIGGRAPH 2015) : https://d3d3g8mu99pzk9.cloudfront.net/AndrewSchneider/The-Real-time-Volumetric-Cloudscapes-of-Horizon-Zero-Dawn.pdf
- [R3] GPU Gems ch. 1, eau : https://developer.nvidia.com/gpugems/gpugems/part-i-natural-effects/chapter-1-effective-water-simulation-physical-models
- [R4] Vlachos, Water Flow in Portal 2 : https://advances.realtimerendering.com/s2010/Vlachos-Waterflow(SIGGRAPH%202010%20Advanced%20RealTime%20Rendering%20Course).pdf
- [R5] Lagarde, cubemaps à parallaxe (reprise de `rendu-realiste.md`, non rouverte) : https://seblagarde.wordpress.com/2012/09/29/image-based-lighting-approaches-and-parallax-corrected-cubemap/
- [R6] GDC, herbe de Ghost of Tsushima (résumé) : https://gdcvault.com/play/1027214/Advanced-Graphics-Summit-Procedural-Grass
- [R7] GPU Gems ch. 7, herbe (page atteinte, titre vérifié) : https://developer.nvidia.com/gpugems/gpugems/part-i-natural-effects/chapter-7-rendering-countless-blades-waving-grass
- [R8] Fiedler, Fix Your Timestep : https://gafferongames.com/post/fix_your_timestep/
- [R9] Jakobsen, Advanced Character Physics : https://www.cs.cmu.edu/afs/cs/academic/class/15462-s13/www/lec_slides/Jakobsen.pdf
- [R10] Fauerby, collisions : https://www.peroxide.dk/papers/collision/collision.pdf
- [R11] Macklin et al., Small Steps : https://mmacklin.com/smallsteps.pdf
- [R12] Macklin et al., XPBD : https://matthias-research.github.io/pages/publications/XPBD.pdf
- [R13] Graham, théorie de l'utilité (Game AI Pro) : http://www.gameaipro.com/GameAIPro/GameAIPro_Chapter09_An_Introduction_to_Utility_Theory.pdf
- [R14] Reynolds, Steering Behaviors : https://www.red3d.com/cwr/steer/gdc99/
- [R15] Recast : https://recastnav.com/
- Poly Haven, licence : https://polyhaven.com/license ; liste des ciels : https://api.polyhaven.com/assets?type=hdris&categories=skies
