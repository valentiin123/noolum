# Passation 0.23.0

noolum, `com.valentiin.noolum`, 0.23.0 (23), ni signature ni profil. Réunit `feat/jeu` be733c8 (`docs/design/tranche-jeu.md`), `perf/memoire-metal` f4ba8cf, `perf/plantes-un-relue` b6c81c9, `perf/mouille-relue` c37aa78.

Seul correctif à la compilation de la CI : les gouttes de Pompli sont facultatives avec les shaders de référence (`Pompli.swift`), qui faisaient planter `testSameAsBaselineShaders`.

Run 52115401960 (sans simulateur, 27f2e78) vert, 15 tests de rendu, 0 échec. Les 35 `glow-*.png` (run 52111142760) regardées en planches : lueurs et veilleuses visibles, aucune vue coupée par un mur (petites images : un accroc fin peut échapper) ; `the_cooked_village` confirme les 32 places hors des murs.

Run final 52118455788 (avec simulateurs iPhone et iPad, c0c596e) vert, 15 tests de rendu, 0 échec. IPA `noolum-0.23.0-c0c596e-unsigned.ipa` (Drive `04-builds/`, 116 888 349 octets, taille vérifiée par rclone), dSYM dans `06-sauvegardes/dsym`. Après les runs, sans jeton : aucune release ni aucun artefact accessible.

**Dépôt public permanent** : IPA et dSYM passent par une release brouillon `build-<run>` que `scripts/ci.py` récupère puis supprime ; artefacts à 1 jour, supprimés après téléchargement. Ne jamais publier un brouillon. `ci.py` rend la main après `CI_WAIT` s (540 par défaut, code 3) : reprendre avec `run=<id>`.

Non prouvé sur iPhone 13 : tout. Jeu des lueurs (toucher, sauvegarde, lisibilité), eau sur le poil (aspect, coût), ventilation mémoire (130 à 140 Mo non attribués), gain des plantes, cadence, chauffe.

# Passation 0.22.0

Réunit `perf/gel` ebabd2b (relue et corrigée, `optim-demarrage.md`, « Relecture ») et `perf/metalfx` 85e1af2 (documents). `com.valentiin.noolum`, 0.22.0 (22), ni signature ni profil. Mode d'affichage par défaut inchangé.

Run 51957156182 (sans simulateur, b0d3b10) vert : 14 tests de rendu, 0 échec, dont `testEarlyTargetsAreReused` ; `cargo test --release` sans échec sur le VPS. Run 51962430628 (même commit, avec simulateurs) vert, 14 tests de rendu, 0 échec. IPA `noolum-0.22.0-b0d3b10-unsigned.ipa` (Drive `04-builds/`, 116 854 632 octets, taille vérifiée par rclone).

Corrigé à la relecture : sur un appareil à MetalFX temporel, les cibles anticipées en MSAA ou spatial avaient 1 échantillon au lieu de 4 et étaient recréées ; une mauvaise prévision de taille libère les cibles avant de créer les bonnes.

À lire dans le bilan iPhone 13 : « cibles en parallèle (reprises) », « image 1 : attente des cibles », « image 1 : cibles » (370 en 0.20.0), « démarrage (ms) » étape image (1683), pic mémoire (741 Mo) ; pour un gel, la ligne « images (fin GPU (durée)/affichage) ».

Non prouvé sur iPhone 13 : gain au démarrage, création des cibles et de MetalFX temporel hors du fil principal, repli et fichier témoin, pic mémoire au chargement, relevé par image ; cause du gel toujours inconnue.

# Passation 0.21.0

IPA `noolum-0.21.0-ee642c6-unsigned.ipa` (Drive `04-builds/`, 116 848 382 octets, taille vérifiée par rclone), run 51952287333 vert avec simulateurs (13 tests de rendu, 0 échec).

Réunit `fix/camera-6` (relue et complétée, `camera-collisions.md`) et `perf/demarrage-relue` 94a5129 (`optim-demarrage.md`), dont le Swift compile et passe les 13 tests de rendu en CI (run 51947528334, sans simulateur). `com.valentiin.noolum`, 0.21.0 (21), ni signature ni profil.

Ajout à la relecture : le dernier pas de l'œil est retenu pendant une image immobile. Robot complet (VPS, village 0.19), pièces et étages : allers-retours > 1 cm 626 (plafond 627), après une pause 65 (125 avant ; plafond ajouté 73), géométrie pièces 2 705 (3 660) ; 0 traversée, coincé, piégé, chute ; seul échec, 1 pièce sur 33 non atteinte par la marche au hasard (comme avant). Aucun plafond relevé. Une partie des retours est seulement retardée de 2 à 3 images.

Non prouvé sur iPhone 13 : tremblement à l'œil, gain de démarrage, chargement en parallèle des habitants et de Pompli (mémoire, chauffe).

# Passation 0.20.0

IPA `noolum-0.20.0-c25254c-unsigned.ipa` (Drive `04-builds/`, 116 846 389 octets, taille vérifiée par rclone), run 51929840442 vert avec simulateurs (13 tests de rendu, 0 échec). `com.valentiin.noolum`, 0.20.0 (20), ni signature ni profil.

Réunit `fix/camera-5` (relue, `camera-collisions.md`) et `perf/019-relue`. Aucun changement Swift ni Metal. Aucun plafond relevé.

VPS : `cargo test --release` sans échec ; robot : plafonds caméra tenus, 0 traversée, coincé, piégé, chute ; seul écart, 1 pièce sur 33 non vue par la marche au hasard (étage de `h_potion`).

Non prouvé sur iPhone 13 : caméra (portes, terrasses, œil écarté des murs), gain du nouvel ordre des triangles.

# Passation 0.19.0

noolum 0.19.0 (19), ni signature ni profil. IPA `noolum-0.19.0-1d1804f-unsigned.ipa` (Drive `04-builds/`, 116 639 722 octets, taille vérifiée par rclone), run 51916960278 vert avec simulateurs (13 tests, 0 échec). Réunit `perf/018-relue`, `art/habitants-loin-relue`, `fix/portes-relue`.

## Fait
- Neuf habitants non humains à leurs routines (`docs/design/habitants.md`), routines recuites sur le village aux portes élargies. Ils poussent doucement le héros (`Site::walk`, glisse le long des murs).
- Lumière de Pompli progressive au seuil des portes (`pompli-moteur.md`).
- Portes élargies ; escaliers réels à la cuisson : 0,66 m dans `h_potion`, `h_flower` (ses deux foyers, dont « h_flower_1 »), `h_tower` ; 0,86 m `h_narrow` ; 0,90 m ailleurs. Le héros (0,82 m) reste plus large que les trois premiers.
- Halo, lueur au sol et ombre de contact de Pompli dessinés après le ciel et l'eau (le ciel recouvrait le halo ; repris de `feat/pompli-fourrure`, sans le reste de la branche).
- Teinte de Pompli moins brûlée et moins orange (`pompli-moteur.md`), mesurée sur les images Metal.
- Moteur : un fichier de personnages sans texture ne demande plus une liste vide au cœur (`Cooked.decode`).
- Visibilité du dépôt : uniquement par `~/.hermes/scripts/lueur_public.py <minutes>`.

## Mesuré en CI (run 51914054472)
Crâne de Pompli 241,216,189 (0.18 : 247,208,169 ; visé 238,219,194), bas 206,187,164 (visé 211,186,160). Ombres un peu moins rouges que la v9 (190,172,155 contre 202,176,155). Halo : aucune tache sur les images, mais aucune vue ne le montre devant le ciel ou l'eau. Robot complet (VPS) : bras court dehors 21 (plafond 11), saut en tournant dehors 1 (0), pièces géométrie 3880 (3660), bras court en pièce 3107 (3095), mouvement : 1 pièce non visitée sur 33 ; aucun plafond relevé ; 0 traversée, coincé, piégé, chute.

## Non relu par un second agent (règle 4)
Teinte, ordre du halo, Résolution des fusions, poussée par `walk`, mélange de lumière au seuil, `Cooked.decode`, ligne d'escalier dans `build.py`.

## Non prouvé
Les neuf habitants n'ont pas tous été vus sur des images Metal (les vues de la CI n'en montrent que quelques-uns).
Tout sur iPhone 13 : habitants (aspect, mouvement, chauffe, cadence), relais tramés, seuil des portes, escaliers. Plafonds caméra du robot toujours dépassés, aucun relevé.

# Passation 0.18.0

noolum, `com.valentiin.noolum`, 0.18.0 (18), ni signature ni profil. Rien n'est essayé sur appareil. Réunit `feat/pompli`, `fix/lointain-2`, `perf/herbe`, `fix/physique-2`, `perf/pompli`. IPA `noolum-0.18.0-9774818-unsigned.ipa` (Drive `04-builds/`, 122 451 761 octets, taille vérifiée par rclone), run 51895862079 vert avec simulateurs (13 tests, 0 échec).

## Fait
- Pompli v10 remplace le héros provisoire, saut compris. Ombre et lueur sur le sol sous ses pieds, étages compris.
- Entre deux murs : les bras rentrent, le corps se resserre d'au plus 8 % (0,12 s, sans rebond). Vu à l'aperçu GLSL seulement : contour lisse, bras presque effacés, yeux un peu rapprochés.
- Pieds d'appui : plus traînés en virage serré (test à 3 rad/s, sous 2 mm).
- Au jour, Pompli reçoit un tiers de la lumière de scène (la moitié le brûlait), et sa lumière intérieure est à 72 % hors des pièces.
- Robot : 0 traversée, coincé, piégé, chute ; étape bloquante.
- Lointain : bande 0,8 à 2,0 fois la distance. Partage des échantillons MSAA retiré (village 3,45 %). Seuil de marche 2,7 %.

## Écarts avec les rendus validés
- Poil plus rêche et clairsemé, pas de halo visible en plein jour, bras peu détachés, encoche des jambes peu lisible vue de dessus.
- Marche et course : pas peu visibles de dos.

## Non atteint ou non prouvé
- Relecture (règle 4) non faite sur les correctifs écrits pendant l'intégration (resserrement et pas en virage, lumière, shaders) ni sur `cook_pompli.py`.
- Faite depuis (perf/018-relue, Linux ; Swift et Metal non compilés) : pied d'appui qui glissait corps resserré (corrigé), `Site::fit` moins cher (`physique-hero.md`). Reste : un demi-tour instantané tire encore un pied de moins de 3 cm.
- Marche au village : pire pas 2,57 % pour 1,5 % visé ; champs 1,08 % (0,16 : 0,92 %).
- Pointillé à l'arrêt (`village2`) : 3,5 % des pixels (0,16 : 1,72 %), plus de surface en fondu avec la bande longue.
- Niveaux de loin de Pompli : 1,4 % de ses pixels à 4,6 m. Vérifié à l'aperçu en reculant de 1 cm par image : mêmes écarts avec et sans, aucun saut. Pas vérifié en Metal.
- Pièces vues par la marche aléatoire : 31 sur 33.
- Portes élargies (`fix/portes`) : non incluses.
- Sur iPhone 13 : aspect, saut, toucher, resserrement, lointain, mémoire de l'herbe, son, chauffe, cadence.

# Passation 0.17.0

IPA `noolum-0.17.0-af78878-unsigned.ipa` (Drive `04-builds/`, 122 170 252 octets), run 51853902395 vert avec simulateurs (13 tests de rendu, 0 échec ; le robot, non bloquant, échoue). Ombres réordonnées de `perf/reunion-2` : pas comparées à l'image avec l'ancien ordre.

noolum, `com.valentiin.noolum`, 0.17.0 (17), ni signature ni profil. Rien n'est essayé sur appareil. Réunit `fix/camera-4` (caméra, étages, fondu), `perf/reunion-2`, `feat/son-relu` et la refonte physique et saut (`physique-hero.md`).

## Fait
- Toucher dans le cœur (`core/src/touch.rs`, testé) : tape à droite ou doigt droit immobile, second doigt à droite, pendant que le pouce gauche dirige.
- Contrôleur à pas fixe 1/120 s, saut selon l'appui, contacts sur la largeur du corps, habitants solides, élasticité du corps (valeurs v10, pieds non déformés).

## Non prouvé ou non atteint
- 12 traversées restantes au robot (8 à la marche, 4 en saut) ; zéro visé, non atteint. Plafonds inchangés, robot rapporté sans bloquer en CI.
- Rayon de 0,28 m dehors (0,20 m dedans) pour un héros de 0,82 m de large : les bords du poil peuvent encore entrer dans un mur.
- Forme v10 de Pompli non intégrée : seules les valeurs d'élasticité le sont.
- Sensation du saut, des touches et de l'élasticité, son, chauffe et cadence : à essayer sur iPhone.

# Passation 0.16.0

Version 0.16.0 (16), noolum, `com.valentiin.noolum`, ni signature ni profil. Rien n'est essayé sur appareil. Réunit `fix/lointain`, `perf/mesures-relue`, `perf/sol` (relue : cellules avant les tuiles, voir `optim-sol.md`).

IPA `noolum-0.16.0-bbc514c-unsigned.ipa` (Drive `04-builds/`, 116 493 498 octets), run 51826165017 vert avec simulateurs (13 tests, 1 sauté, 0 échec inattendu). Au simulateur (MSAA, sans MetalFX temporel), une trame en points reste signalée sur des surfaces (analyse visuelle, non mesurée) : la correction ne touche pas ce mode.

## Test de marche (run 51821663887, mêmes chiffres au 51826165017)
- Village : pire pas 2,78 % (pas 29), pas 25 à 32 au-dessus de 1,5 %, médiane 1,18 %. 0.15 : 3,1 %.
- Champs : 0,92 % (objectif atteint). 0.15 : 2,1 %.
- Seuil bloquant : 2,9 % (0.15 : 4 % ; les 2,5 % écrits dans `fix/lointain`, jamais exécutés, n'étaient pas tenus).
- Cause des pas 25 à 32 : non établie (changements surtout sur la grande couronne à droite et l'herbe).

## Pointillé à l'arrêt
- Prouvé : des bandes de fondu restent tramées caméra fixe (`testDitheredLevelsAtRest` : 0,40 % et 1,72 % des pixels dépendent de la phase, bruit 0,003 %). Surtout végétation et sol ; sur murs et toits, seulement quelques pixels de bord.
- Changement : en mode temporel, la trame suit le jitter (les ombres gardent une trame fixe). Non prouvé sur appareil : MetalFX temporel absent du runner ; risque de scintillement à vérifier.

## Images de référence
`lake`, `meadow`, `ipad` refaites depuis le run 51821663887 (différences vues sur l'herbe seulement). La comparaison avec les shaders de `main` est sautée (nouveaux shaders d'ombre).

## Reste
- Pas 25 à 32 du village ; pointillé à juger sur iPhone ; retards de cellules et chauffe des tuiles à mesurer sur iPhone.

# Passation 0.15.0

IPA `noolum-0.15.0-d2a82de-unsigned.ipa` (Drive `04-builds/`), run 51809575631 vert (un échec attendu : test de marche). noolum, `com.valentiin.noolum`, 0.15.0 (15), ni signature ni profil. Rien n'est essayé sur appareil. La branche `proof/0.15-pop` (preuves, étape CI temporaire) peut être supprimée.

## Fait
- Transitions au loin : voir `transitions.md`. Progressives, mais l'objectif de 1,5 % par pas n'est pas atteint (3,1 % village, 2,1 % champs ; 0.14 : 5,9 et 4,6 %).
- Plantes : disposition de la 0.13 (figée, `planting.json`). Atlas des feuillages identique à la 0.13 sur les 17 couches. Cause : l'ordre du tri `np.argsort` sur des tailles égales dépend du processeur du runner ; numpy est bridé à AVX2 dans le workflow.
- `unfloat.py` écarté comme cause : feuillage du village à 193 177 triangles en 0.13 comme en 0.15.
- Pieds (`core/src/gait.rs`) : pied d'appui fixe dans le monde. Test sur le squelette réel : marche 100 %, course 25 % ; 0.14 : 0 %.

## Reste
- Pas 3 (village) et 7 (champs) du test de marche.
- À 4,2 m/s avec des jambes de 13 cm, la course est faite de bonds : ralentir le héros est à décider par Valentin.
- Test du squelette réel : ligne droite à plat seulement (virage, pente, arrêt : test de `gait.rs` ; mur : non testé).
- Relecture par un autre agent (règle 4) : non faite.

## À prouver sur iPhone 13
Aspect des transitions en mouvement, pieds, chauffe, 60 i/s, coût des 3 vues d'imposteur et du sommet de sol à 32 octets.

# Passation 0.14.0

Livrée : `noolum-0.14.0-702e27d-unsigned.ipa` (Drive `04-builds/`, 116 065 376 octets), run 51765469120 vert (11 tests, simulateurs iPhone et iPad). Rien n'est essayé sur appareil. Panneau, bilan et « Fermer » tiennent à l'écran au simulateur ; le défilement n'y est pas exercé.

## Contenu
- `perf/a-coups-relue` (à-coups, cellules hors du fil principal, CPU Swift) : compilée pour la première fois, sans correction.
- `perf/cuisson` 1fe843f puis `perf/cuisson-relue` 1165b6e. `scripts/village_woods.py` supprimé.
- Plantation figée : `art/village/planting.json` (positions de la 0.11 : bois, plantes au sol, cailloux, objets au pied des murs, moutons, poules, ruches). `build.py` ne tire plus rien au hasard pour elles ; une maison nouvelle s'habille avec son propre générateur. Test `scripts/test_village_planting.py` (échoue sur 764cb21 pour une maison en plus ou en moins).
- Les emplacements 0.11 tombés sous les murs des maisons agrandies depuis (quelques centaines) sont déplacés contre le mur libre le plus proche, pas à leur position exacte. Par rapport à la 0.11, aucun module n'a moins d'exemplaires, sauf `tower` (devenue `h_tower`) et `fence` 38 -> 37 (changements de la 0.12). Fougères 202 (0.11 : 201).

## Vérifié
- Avec les paquets cuits de la 0.13.0, le nouveau code rend les 6 vues de référence comme la 0.13 à quelques centaines de pixels près (au plus 591, écart au plus 14/255), du même ordre qu'entre deux machines pour la 0.13 elle-même. Pas identique à l'octet. Run 51761472649.
- Références refaites avec le village 0.14 ; iphone, square, meadow regardées (pas d'arbre ni de gros objet disparu). Les maillages des maisons ne sont pas recomparés à la 0.11.

## Reste
- Le paquet nature recuit en CI diffère de celui de la 0.13 sans changement de `art/nature` (cause non établie ; visible sur les feuillages de `tree`).
- Plantation et déplacements non relus par un autre agent.
- `fix/camera-collisions`, `fix/camera-2` hors version.

## À prouver sur iPhone 13
Les à-coups (envoyer bilan et `journal.txt`), défilement du panneau et du bilan, fichiers écrits en quittant l'app, démarrage, mémoire, chauffe, i/s, plantes au pied des murs.

# Passation 0.13.0

Livrée : `noolum-0.13.0-6f409bd-unsigned.ipa` (Drive `04-builds/`, 116 083 438 octets), run 51743891132 vert (11 tests, simulateurs iPhone et iPad). Rien n'est essayé sur appareil. Au simulateur, première image à 11,9 s (iPhone) et 11,5 s (iPad) : non comparable à l'appareil. Vues hors références non comparées à la 0.11.

## Contenu
- Bois autour du village remis à sa place de la 0.11.0. Cause : la maison ajoutée en 0.12 consommait des tirages du même générateur aléatoire que le bois (`art/village/build.py`, `scatter`), qui a été entièrement replanté ailleurs. Preuve : listes du planificateur (nature) identiques entre cb29f6e et e363595, listes du village différentes ; l'image `meadow` est prise depuis la vue `start` ; ses deux arbres proches (x 14,8 z -25,7 et 7,9 -24,8, repère du village) n'existaient plus.
- Correctif hors de `art/` : `scripts/village_woods.py` (modifie `build.py` en mémoire, lit `scripts/village_woods.json`), test `scripts/test_village_woods.py` lancé en CI. À intégrer proprement dans `build.py` par l'agent d'art : un générateur séparé par zone.
- `perf/integration-014` (mémoire au chargement, pixels, plantes pleines, personnages empaquetés), village d08111a.

## Autres objets
- Les plantes au sol (touffes, fleurs, fougères, roseaux, nénuphars) sont encore tirées après les maisons : leur disposition diffère de la 0.11. Non restauré. Comparé avant d08111a : fougères 201 (0.11) -> 129, fleurs 455 -> 465, touffes 1099 -> 1178, roseaux 20 -> 29.
- La tour `tower` de la 0.11 est remplacée par la maison `h_tower` (changement voulu de la 0.12).
- Références examinées pour meadow, iphone, ipad, lake, square, tree : pas d'autre disparition vue. La grande ombre au sol de `lake` en 0.12 venait d'un arbre du bois replanté ; elle n'y est plus, comme en 0.11.

## À prouver sur iPhone 13
Démarrage, préparation, pic mémoire, chauffe, i/s, textures des 8 personnages (nouveau chargement), A/B « Plantes pleines ».

# Passation 0.12.0

Livrée : `noolum-0.12.0-e49ded7-unsigned.ipa` (Drive `04-builds/`, 121 645 158 octets ; 0.11.0 : 130 012 406). Run 51726338044 vert : 10 tests de rendu, simulateurs iPhone et iPad. Rien n'est essayé sur appareil.

## Contenu
- `perf/suite` (paquets compressés), `perf/clusters-2` 4f75a67 (grappes, sol hors cascade proche), `perf/sommets-4` 0f98b80 (ombres des plantes), `feat/eau`, `feat/personnages`, `main` jusqu'à 1036594. Nom `noolum`, grain des vitres.
- CI : village et personnages cuits sur Linux, avec cache. `scripts/ci_python/` corrige les types de `meshoptimizer` (plantage x86_64).
- Références d'images et base de comparaison des shaders (`5a37e25`) refaites après examen d'une partie des vues ; seuils inchangés.

## Hors version
- `fix/camera-collisions` (0186e2d) : reculs mesurés par le robot. Pas de saut ; `Player::airborne` reste faux. Sans ses collisions à niveaux (`walk.rs`), le héros reste au rez-de-chaussée : escaliers et étages se voient mais ne se montent pas.
- `perf/memoire` : non relue, non compilée.

## Reste
- Personnages : `feat/personnages` n'a pas eu de relecture par un autre agent au-delà de cette intégration ; ni collisions ni déplacements des habitants.
- Héros vu de dos : boule blanche très plate, sans relief ni ombre de contact nette. À juger sur iPhone.
- Vue `meadow` : un grand arbre proche des références 0.11 n'y est plus. L'élimination du village n'en est pas la cause (essai local sur cette vue) ; cause non établie.
- Parcours d'essai (`VILLAGE_PATH`) décalé de 0,3 m pour sortir d'une maison ; la salle 16 n'est atteinte qu'en contournant un meuble (test adapté).
- Surfaces coplanaires : découpées à la source (`art/village/coplanar.py`), non vérifiées à l'œil sur appareil.

## À prouver sur iPhone 13
- Chauffe, images par seconde, coût GPU de l'eau et des personnages.
- Démarrage (ms) et pic mémoire au chargement : les paquets sont décodés en mémoire « sale » (jusqu'à ≈ 76 Mo compressés lus, ≈ 119 Mo décodés pour la nature). Simulateur : moteur prêt 7,0 s (iPhone) et 4,1 s (iPad) au premier lancement, contre 6,9 et 7,4 s en 0.11.0 ; non comparable à l'appareil.
- MetalFX temporel, aspect de l'eau, mouillage.

# Passation 0.11.0

## Fait (branche `fix/0.11`)
- Teinte à l'approche : imposteurs éclairés comme les feuilles (lampes comprises) ; maillages lointains sans uv désormais texturés au cook (`scripts/flat_uv.py`).
- Fenêtres lointaines : pièce simulée dans le shader (parallaxe et dégradé) au lieu d'un aplat. Les vitres pleines (tour, lucarnes) restent opaques.
- Petits éléments : au bout de leur portée ils rapetissent au lieu de se tramer.
- À-coups : attribution à la bonne image (cause des 217 ms inconnue).
- Ciel : bords des nuages adoucis près de l'horizon.

- Corrigé avant livraison : `flat_uv` touchait le feuillage (pétales et feuilles de lierre disparus) ; il ne s'applique plus qu'aux maillages opaques.
- Images de référence refaites (run 51702972248) : le run 51694644680 tournait à 889150c, celles de 0.10.0 ne correspondaient plus au village. Base de comparaison des shaders : `engine/Tests/reference/shaders-baseline`.
- Contient le village de main (f77087d : grain sur toutes les surfaces).

- Livrée : `noolum-0.11.0-cb29f6e-unsigned.ipa` (Drive `04-builds/`), run 51704977066 vert (10 tests, simulateurs iPhone et iPad). Rien n'est essayé sur appareil. Au simulateur : image en MSAA (pas MetalFX), premier rendu ~12 s, à-coup de 633 ms sur iPad.
- Le village fusionné ensuite depuis main (66b2f78, escaliers et étages) n'est ni dans l'IPA ni testé en CI. `fix/camera-collisions` non fusionnée (Swift non compilé).

## Reste
- Chauffe (rien de plus que main), relecture par un autre agent (règle 4), chargement au loin des ombres et des arbustes (non traité).
- `art/village` : uv des murs de `houses.wall` décalées avec `/1.6` quelle que soit la matière (raccords visibles possibles sur argile et brique) ; textures d'enduit peu contrastées.

# Passation 0.10.0

IPA `noolum-0.10.0-933777f-unsigned.ipa` (Drive `04-builds/`), run record 51684906726 vert (IPA comprise). Contrôlée : noolum, `com.valentiin.noolum`, 0.10.0 (10), ni signature ni profil.
Comparaison aux nouvelles références (run 51686253385, 3aaafae) : 9 tests de rendu sans échec ; run ensuite annulé à l'étape IPA par un autre run (`concurrency: engine`). **Simulateur non lancé pour la 0.10.0.** Rien n'est essayé sur appareil.

## Fait
- Nom noolum, crépuscule, 197 lampes précalculées, lampadaires, fenêtres allumées.
- Feuilles fixées à leur surface, mêmes couleurs de près et de loin, normales lissées, saletés des murs.
- Nature photoscannée intégrée.
- Défauts 1 et 2 de `relecture-0.9.0.md` corrigés, avec tests (52 + 2 tests Rust verts).

## Reporté
- Lancement au simulateur.
- Personnage provisoire et habitants avec qui interagir : pas dans le moteur. Héros définitif.
- Eau, physique, mouvement et caméra.
- `relecture-0.9.0.md` n° 3, 4 et coûts inutiles : non revérifiés.
- Relecture de la 0.10.0 par un autre agent : non faite.

## CI
- Quota Actions épuisé (24/12) : dépôt public le temps d'un run, puis privé.
- `cancel-in-progress` : lancer un run annule celui d'une autre branche. Vérifier qu'aucun ne tourne.

## À prouver sur iPhone 13
Démarrage, 60 i/s, chauffe, mémoire (IPA 127 Mo), temps GPU par passe, MetalFX temporel, rendu au crépuscule, portes.

# Passation 0.9.0 (moteur)

IPA `noolume-0.9.0-4560a22-unsigned.ipa` (Drive `04-builds/`), run 51670413628 vert, simulateurs iPhone et iPad compris. Rien n'est essayé sur appareil.

## Fait
- 17 maisons où l'on entre : porte qui s'ouvre, collisions, caméra gardée dans la pièce, éclairage intérieur, pièces dessinées à 6 m à la place du faux décor.
- Perf : plantes écartées par cellule, liste d'ombre lointaine à la demande, cascades gardées tant que rien ne change, brume et ombres sautées là où elles ne changent rien, courbe en table, chronomètre par passe (1 image sur 7).
- Image : courbe au choix (neutre / AgX / 0.8.0), peintures moins grises, moins d'ambiance, vitres sans rayures ni éclat à l'ombre, contact plus marqué sous les personnages.

## Reporté
1. **Nature photoscannée (`art/nature/`) : rien d'intégré.** Commencer par sols, rochers, petits détails ; 105,8 Mo d'ASTC à budgéter, téléchargement non essayé en CI, imposteurs pâles, `shrub_01` qui change entre niveaux, densité à régler (~1,2 M de triangles contre 450 k visés).
2. Audit perf : points 3 (plantes opaques sans `discard`), 4, 5 (faces arrière), 6 à 11. Précision `half`.
3. Chargement des pièces à la demande : toutes sont en mémoire dès le démarrage (19,7 Mo cuits), seul le dessin dépend de la distance.
4. Défauts vus sur sa capture : motif croisé entre les pavés, ligne près du grand pignon, forme pâle au bord droit de la tour ; nuages mous ; occlusion au pied des murs et des marches ; reste de `defauts-visuels.md`.
5. Relecture par un autre agent (règle 4 de `regles-moteur.md`) : **non faite** sur le code de la 0.9.0.

## Limites connues
- Une porte ouverte projette encore l'ombre d'une porte fermée.
- Grange sans intérieur (art).
- Ombres gardées : l'égalité d'image à l'arrêt tient à un niveau près sur quelques pixels.

## À prouver sur iPhone 13
Temps GPU par passe, chauffe, 60 i/s, mémoire, démarrage (village cuit plus gros), MetalFX temporel, entrée dans les maisons au doigt, courbe préférée.
