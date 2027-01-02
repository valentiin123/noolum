
## Session du 25/12/2026 (Hermes)

**Règle de Valentin (25/12) :** à chaque vague d'agents, inclure des agents dédiés à l'optimisation (algorithmes, calculs, CPU, GPU, mémoire, taille de l'application), sans rien réduire en qualité. Quand l'un finit, lancer le suivant à partir des pistes qu'il a notées.

| Demande | État | Agent |
|---|---|---|
| 0.16.0 : transitions au loin, essais comparables, sol en fond | livrée (bbc514c), non essayée sur iPhone ; au village le pire pas est à 2,78 % pour 1,5 % visé | terminé |
| Caméra, étages, murs en fondu, traversées à zéro | rendue (fix/camera-4 5ba8130), traversées non réglées (18 / 35), reprise par la 0.17 | sa-0-4f9980b8 |
| Pompli v9 | livrée et montrée ; couleur et réactions validées, élasticité refaite en v10 | terminé |
| Optimisation, vague 1 : plantes CPU, pixels (ombres), taille (strip, actool ; zstd annulé car démarrage plus lent) | relue et réunie sur perf/reunion ; Swift non compilé, rien vu sur iPhone | relecture terminée |
| PNJ non humains, fortes améliorations | niveaux de détail relus et allégés (art/habitants-loin-relue 03e41c4), à réunir après la 0.17 (cuisson avec xvfb, durée en CI inconnue) ; pas encore réalistes | terminé, pas dans le jeu |
| Optimisation, vague 1 : plantes CPU (perf/plantes-cpu, ~0,1 ms), pixels (perf/pixels, pas de gain notable), taille (perf/taille, 2,4 Mo) | faits, non relus, hors 0.16 | relecture et suite lancées |
| Bilan demande par demande (docs/bilan-demandes.md) ; manquent surtout apprentissage, son, vrai jeu, identité | bilan fait ; son et apprentissage lancés | |
| Pompli v10 : élasticité modérée partout | livrée (art/pompli-v10), montrée à Valentin, attend son avis | terminé |
| Recherche services gratuits et étudiants | faite, dans docs/services/ ; inscriptions à faire par Valentin ; réduction des minutes CI lancée | terminé |
| Autres GPU gratuits et autres options de compilation | fait : docs/services/gpu2.md et build2.md ; aucune inscription | terminé |
| Intégrer Pompli v10 (validé) dans le jeu | livré en 0.18.0, non essayé sur iPhone | terminé |
| Saut au toucher à droite, avec animation ; physique et collisions refaites | livrée en 0.17.0 (af78878), non essayée sur iPhone ; 12 traversées restantes au robot pour 0 visé | terminé |
| Autres services avec GPU (3D et autres) ; analyse seulement | en cours | sa-4-02219a49 |
| Changements au loin restants (village, pointillé MSAA) | en cours (fix/lointain-2) | sa-2-a8682e6d |
| Optimisation : mémoire et coût de l’herbe | en cours (perf/herbe) | sa-3-71923abe |
| Son, 1re tranche : relue (feat/son-relu 3fb2064), sons dans une release brouillon à ne jamais publier ; proposé à la 0.17 | jamais écoutée par Valentin | sa-0-4f9980b8 |
| Apprentissage, 1re tranche (feat/apprentissage) : cœur codé, pas branché au jeu | attend les décisions et éléments de Valentin | terminé |
| Optimisations réunies et relues (perf/reunion-2 7f75727) | proposées à la 0.17 | sa-0-4f9980b8 |
| 0.17.0 : saut, physique, caméra, étages, son | livrée (af78878), non essayée sur iPhone ; 12 traversées restantes | terminé |
| 0.18.0 : Pompli v10 dans le jeu, au loin, herbe, physique, Pompli allégé | livrée (9774818), non essayée sur iPhone ; Pompli moins doux que le modèle validé | terminé |
| Physique : traversées et largeur de Pompli | livrée en 0.18, 0 traversée au robot | terminé |
| Optimisation : coût de Pompli | livrée en 0.18 | terminé |
| Portes à 0,92 m (fix/portes-relue e146a6b) | relues ; 0 faute de déplacement, caméra un peu moins bonne au rez ; proposées à la 0.19 | sa-0-4bbfad6c |
| Rapprocher le Pompli du jeu du v10 validé | 4 passes, fourrure en nuage non atteinte (feat/pompli-fourrure-2 86d38f3), options chiffrées en attente du choix de Valentin ; crâne brûlé et halo demandés à la 0.19 | sa-0-4bbfad6c |
| Relecture et optimisation des correctifs de la 0.18 | faite (perf/018-relue 8bc9021), prise par la 0.19 | terminé |
| 0.19.0 : habitants dans le jeu, portes, lumière au seuil, halo, teinte | livrée (1d1804f), non essayée sur iPhone ; plafonds caméra dépassés | terminé |
| Optimisation : travail par sommet (perf/019-relue 2fac665) | relue, aucun défaut ; prise par la 0.20 | sa-0-b802eb1f |
| Caméra : repasser sous les plafonds du robot (fix/camera-5 6206ad4) | plafonds tenus, 32 pièces sur 33 au hasard ; relecture dans la 0.20 | sa-0-b802eb1f |
| 0.20.0 : caméra, dessin des formes | livrée (c25254c), non essayée sur iPhone ; léger tremblement de caméra à corriger | terminé |
| Optimisation : démarrage et mémoire (perf/demarrage-relue 94a5129) | livrée en 0.21.0 ; la suite demande des mesures iPhone | terminé |
| Caméra : léger tremblement | livré en 0.21.0 (ee642c6), non essayé sur iPhone | terminé |
| 0.21.0 : tremblement de caméra, démarrage | livrée (ee642c6), non essayée sur iPhone | terminé |
| Optimisation : calcul par pixel du shader de scène | rien de gardé, pas de gain prouvable (perf/pixels-scene ca7a934) | terminé |
| Rapports iPhone 0.20.0 : coût de MetalFX temporel (perf/metalfx 85e1af2) | aucun gain à image identique ; choix temporel ou MSAA en attente de Valentin | terminé |
| Rapports iPhone 0.20.0 : gel et démarrage (perf/gel ebabd2b) | cause du gel inconnue, mesure ajoutée ; cibles créées en parallèle, relues et corrigées dans la 0.22 | sa-0-3cb6db9c |
| 0.22.0 : démarrage et diagnostic du gel | livrée (b0d3b10), non essayée sur iPhone | terminé |
| Optimisation : triangles du village (6766d42) | rien de gardé, pas de gain notable | terminé |
| Vrai jeu : première tranche « les lueurs du soir » (feat/jeu be733c8) | codée ; relecture et livraison dans la 0.23 ; 4 choix à valider par Valentin | sa-0-00014521 |
| Pompli mouillé : effet plus marqué et allégé (perf/mouille-relue c37aa78) | relu, tests cœur et FFI réussis, Swift et Metal non compilés ; attend le choix de Valentin (dose 1,5 ou ombre froide) | Valentin |
| Optimisation : mémoire Metal (perf/memoire-metal) | ventilation ajoutée, aucun gain ; 130 à 140 Mo non attribués, à relever sur iPhone ; prise par la 0.23 | terminé |
| Optimisation : lueurs et halos (perf/jeu) | en cours | sa-1-8fb692e1 |
| **GitHub a désactivé le dépôt (26/12)** : plus de push, de CI ni de passage en public tant que GitHub n’a pas répondu à Valentin ; la 0.23.0 attend (release/0.23, local) | bloqué | Valentin |
| Optimisation : plants() sur un fil (b6c81c9) ; plusieurs fils rejeté | relue et ajoutée à release/0.23 (non compilée pour iPhone) | terminé |
| Mails sur le blocage GitHub (hotmail, supprimés compris) ; puis dépôt laissé public : contenu vérifié, licence la plus restrictive, indexation limitée | en cours | assistant |
| Mails sur le blocage : aucun trouvé. Dépôt public : historique et journaux vérifiés, artefacts supprimés, licence tous droits réservés, garde pre-push | fait ; reste l’adresse hotmail du 1er commit (choix de Valentin) | assistant |
| 0.23.0 : jeu des lueurs et eau sur le poil | livrée (c0c596e), non essayée sur iPhone ; anciens caches de compilation supprimés | terminé |
| Optimisation : coût à sec de l’eau sur le poil (perf/mouille-sec) | gain négligeable, rien gardé | terminé |

## Vague du 27/12, après la 0.23.0

| Demande | État | Agent |
|---|---|---|
| Visage plus grand, lumière légèrement plus forte, caméra un peu plus proche (0.24.0) | livrée (f38fc00), non essayée sur iPhone ; code non relu par un second agent ; images de référence pas repassées en comparaison | terminé |
| Identité visuelle et interface, équipe de 20 avec débat | 3 tours faits, 20 planches et avis sur le Drive (04-identite/tour3) ; attend le choix de Valentin | Valentin |
| Caméra plus proche et orientable, surtout dans les maisons | en cours | deleg_79cb292e |
| Sprint | en cours | deleg_79cb292e |
| Réactions liées à des situations concrètes | en cours | deleg_79cb292e |
| Briques qui flottent, chaque élément du village, intérieurs détaillés | en cours | deleg_79cb292e |
| Jeu incompris : revoir le but et les lueurs | en cours | deleg_79cb292e |
| Musique par zone, progressive | en cours | deleg_79cb292e |
| Carte par zones, forêt, animaux (monstres la nuit à terme) | en cours | deleg_79cb292e |
| Logique d'interaction avec les villageois (conception) | en cours | deleg_79cb292e |
| Optimisation et performance | perf/gpu-027 (8ad3c50) : eau et ombre lointaine, gains estimés petits ; à relire (suite de tests entière comprise), compiler et réunir avec la 0.24 | à relire après la vague en cours |
| Village de Pomplis (couleurs, noms, identités, tâches) | un seul système (feat/village-pomplis-2 b893aca), 45 000 mèches pour neuf, non compilé ; à relire, puis réunir avec la 0.24 ; surveiller la chauffe | à relire |
| Identité de marque, 2e série (icône 08, lettres 07+06, démarrage en vidéo, duos, votes) | jury rendu, montage présenté ; attend le choix de Valentin (résultat dans marque2-brief.md) | Valentin |
| 0.24.0 : visage, lumière, caméra | livrée (f38fc00), non essayée sur iPhone | terminé |
| 0.27.0 livrée (5d6dfa5), non essayée sur iPhone ; restent : lapins peu lisibles en forêt, testScannedNature aveugle aux maillages ouverts, 916 points dans les murs, pince et foulard (choix de Valentin) ; optimisation en attente de mesures iPhone | à essayer | Valentin |
| 0.27.0 (build 27, 5d6dfa5) livrée dans `04-builds`, non essayée sur iPhone ; lapins peu lisibles dans l'herbe, chevreuils petits (docs/tech/relecture-027.md) | à essayer par Valentin |
| 0.26.0 (26) : habitants à accessoires, animaux de la forêt, décor corrigé | livrée (3a25dc8, run 52276107566), non essayée sur iPhone ; images de référence iphone, ipad, square, meadow refaites (nouveau village) ; restent : points dans les murs 916 contre 656, plusieurs accessoires non reconnaissables sur les images de la CI, surface brune de la boulangerie non retrouvée, corrections de livraison non relues | terminé |
| 0.25.0 (25) : contrôles, Pomplis, jeu et son, mémoire, essai exposition MetalFX ; halo des habitants blanc tiède ; indoor_view bloquant (décor exclu) | livrée (c0ddd0a, run 52226060174), non essayée sur iPhone ; référence square et shaders de référence refaits (changements voulus), seuils inchangés | terminé |
| Feuille de route du 01/01 (docs/02-feuille-de-route.md) | études deleg_8792c59a, créations deleg_17e30083, audits et README deleg_51dace3e ; code après la réécriture de l historique | 30 agents |
| Historique GitHub : retirer adresse e-mail personnelle et messages recopiés | fait le 01/01 sur toutes les branches, anciens runs Actions supprimés ; les SHA ont changé ; reste la purge côté GitHub (demande au support à envoyer par Valentin) | terminé |
| Montrer les propositions pas encore validées | à présenter | |
| Choix du 01/01 : démarrage 07 (couleurs exactes), mot 07, icône à refaire (plus blanche, yeux moins droits), accessoires à retoucher, son à refaire | icône deleg_8d0932f5, démarrage deleg_e5357175, accessoires deleg_fbd2bfa4, son deleg_de6f8900 | 8 agents |
| Code de la feuille de route : objectifs retirés, posture, maisons, collisions, eau et roue, herbe, jour et nuit, ombres, nage, visibilité | lancé : deleg_34094318 (branches code/*), un seul intégrateur ensuite | 10 agents |
| Bruitages refaits (05-son/v2/bruitages, 147 fichiers) | vérifiés par mesures, non écoutés ; à écouter par Valentin, puis intégration | Valentin |
| Accessoires retravaillés (08-creations/accessoires) : présentés ; foulard de Houpin raté, deux options (balai ou foulard) | deleg_ee3c28c8 ; intégration après son choix | 1 agent |
| Couleurs P3 sur toute la gamme et HDR10 | release/029-couleurs 2379801 relu, livrable ; effet possible sur des feuilles non vertes à vérifier : deleg_88223ecc ; réunion avec les paliers : deleg_ada0213f ; iPhone non vérifié ; pour la 0.29 | 1 agent |
| Bruitages bien trop forts par rapport à la musique | mixage : deleg_0082a003 ; transmis à la musique | 2 agents |
| Audits du 01/01 rendus (07-etudes) ; suite : intérieurs, caméra, CPU, README ; moulin à vent ajouté à l agent de l eau ; musique du soir à brancher sur l heure | lancé : deleg_42976c1f ; grimpe et tables après posture et collisions | 4 agents |
| Houpin : foulard noué ou balai présentés (08-creations/accessoires/houpin-options.png) | attend le choix de Valentin | Valentin |
| Mixage : musique devant, pas environ 20 dB dessous (07-etudes/audio-01-musique-muette.patch) | correctif prêt, non compilé ni écouté ; à intégrer | intégrateur |
| Grimpe aux arbres, bras étirables (accord du 01/01) | lancée : deleg_0493a12c (code/grimpe) ; tables après code/interieurs | 1 agent |
| Démarrage 07 intégré sur code/demarrage (400b9e6), non compilé ; image 51 corrigée (écart restant 4 niveaux au plus) | à réunir à la 0.28 par l intégrateur ; raccourcir la pause : choix de Valentin | intégrateur |
| Maisons (code/maisons 96fed75) : construction complète en échec sur h_tower (2 triangles de façade partent avec les fausses pièces) | relancé : deleg_cc11991b ; ne pas intégrer avant | 1 agent |
| Musiques v2 (05-son/v2/musique) : 6 thèmes, non écoutés | à écouter par Valentin ; intégration : musicFrames 6144000, thème soir à la place de mus_night, matin et nuit à brancher sur l heure (code/jour-nuit), mixage à concilier avec audio-01 (musique devant) | Valentin |
| Musique muette : cause non prouvée, mode silencieux seul peu probable | patch 07-etudes/audio-01 ; essai sur 0.27 et choix « son en silencieux » attendus | Valentin |
| Icône : 13 variantes (08-creations/icones-choix.png), conseillée la 5 (icone-2/a-tendre) | attend le choix de Valentin | Valentin |
| Visibilité (code/visibilite 62f0bf4) : tests sans village réussis (core 204, ffi 5) ; jamais testée avec le village, image identique non prouvée | à vérifier par 028-monde sur release/028-monde-vis ; hors 0.28 sinon | 1 agent |
| Château terminé (08-creations/chateau), non intégré ; défauts : intérieurs sombres, escalier et objet de la chapelle à vérifier, décor proche 434765 triangles (cible 250000) | avis de Valentin attendu | Valentin |
| Créations rendues (08-creations) : tank, destruction, mines, aéroport, petit avion, lac, île, arc-outils-lit, vie ; château en cours (deleg_49240d98) | aucune intégrée ; avis de Valentin attendu. Arc : bras étirés jusqu à 2,8, à ramener (accord limité à 1,7 en grimpe) | Valentin |
| Vague de code rendue (10 branches code/*) ; posture trop arquée en course et sprint | posture : deleg_fb9ea7ef ; relecture et réunion release/028-jeu, 028-lumiere, 028-monde : deleg_a268228c ; 0.28 ensuite, avec un seul intégrateur | 4 agents |
| Grimpe codée (code/grimpe 4b9d2b5, posture et collisions 017ed1b incluses) : prise peu lisible, bras dans le poil | à montrer ; reprendre la posture adoucie, réunir avec code/camera, recuire le village, relecture avant intégration | intégrateur |
| Posture adoucie (code/posture d6cfd5c), seuils de ses propres tests arc et traîne ajustés ; sprint encore en pointe au visage | présentée, attend l avis de Valentin ; code/grimpe contient l ancienne (bd82330) : fusionner d6cfd5c ; relecture à faire | Valentin |
| Jour et nuit, HDR, ombres mobiles : release/028-lumiere (93614b6), core 207 et ffi 5 réussis ; Swift et Metal non compilés | à réunir à la 0.28 (docs/tech/integration-028-lumiere.md) ; night: game.night() une fois sans-objectifs réuni | intégrateur |
| Intérieurs (code/interieurs f098d17) : pas prêt (métier à tisser de h_long, 6 fautes, passages) | relancé : deleg_88646817 | 1 agent |
| Caméra (code/camera 148dbac, contient collisions), CPU (code/cpu 8dad89a), herbe | relecture et réunion release/028-camera-cpu : deleg_48fe79d5 ; avec code/visibilite, ajouter Visible::cut et opened à la clé Rest (village.rs) | 1 agent |
| README (docs/readme fbcb645) : prêt ; AGENTS.md parle encore d apprentissage | à fusionner avec ou après code/sans-objectifs | intégrateur |
| Maisons (code/maisons 17cd399) : h_tower corrigée, construction et check.py réussis ; avant/après présenté | relecture et réunion ajoutées à release/028-monde (sa-2-fe4f6c04) ; arche de h_potion et plaque de briques à vérifier ; gouttière et supports décalés restent à examiner | 1 agent |
| release/028-camera-cpu (a48eac9) : core hors robot et ffi réussis ; robot complet en échec (immobile, 30/33 pièces, saut caméra), comme le code de main sur ce village ; non livrable | cause non établie (héros immobile reproduit) ; robot complet en cours (proc_9f9d5f3be3aa) ; diagnostic : deleg_8c4e07a0 (fix/robot-028) | 1 agent |
| Intérieurs (code/interieurs 7f841f6) : six maisons agrandies, test de plantation en échec (249 éléments figés) ; décision : le décor suit les murs, sans nouveau tirage | relancé : deleg_be8dbcd9 ; hors 0.28 tant que non livrable | 1 agent |
| 0.28.0 livrée (52230e3), non essayée sur iPhone ; sans HDR/P3 (2 tests Metal en échec), son en .ambient ; à relire : code son ajouté à l intégration | à essayer | Valentin |
| Lots bloqués, hors 0.28 : moulin inaccessible (028-monde), nage coincée (028-jeu), masquage sans effet (028-monde-vis), robot 028 | moulin deleg_aaad3fda, nage deleg_59733110, masquage deleg_2367292f, robot deleg_8c4e07a0 | 4 agents |
| release/028-camera-cpu (609b9f4) : caméra, collisions, CPU, herbe et correctif du héros coincé ; robot complet 33/33, core 212 et ffi réussis ; non essayé à l écran | livrable, prévu pour la 0.29 | intégrateur |
| Moulin, eau et roue : release/029-monde, village reconstruit : escaliers 0 traversée, ffi et moulin réussis ; robot en échec (pièces 17 et 18, 22 positions piégées) | 22 positions piégées ; réunion avec la correction des escaliers et robot : deleg_88a9edbf (release/029-monde-escaliers) ; pour la 0.29 | 1 agent |
| Nage (relecture/nage-029 58d1120) : prouvée, compilée, 14 tests Metal réussis ; zone sombre = ombres normales de deux sapins au soleil bas, rien à corriger ; réunion à 029-moteur : deleg_58c3decd (release/029-nage) ; pour la 0.29 | 1 agent |
| release/029-moteur (362afea) : caméra, collisions, CPU, herbe, masquage, découpe de pièce optimisée, feuilles au bord de l écran par grand vent corrigées ; core avec village 184 et ffi réussis ; robot 33/33 avant ce dernier correctif ; Swift non compilé | escaliers levés sur relecture/escaliers-029 24630e9 (robot 33/33 et caméra réussis), non réunis : tests de rendu Metal en échec (run 53334041337), causes (fix/rendus-029 95e4d35) : références et shaders de base = herbe changée exprès, à accepter après examen des images (07-etudes/rendus-029) ; scène triée : deleg_98635d04 ; marche 2,90 pour 2,7 : deleg_e1c13446 ; pour la 0.29 | 1 agent |
| Intérieurs (code/interieurs 45410dd) : causes établies ; refreeze --prove échoue à cause du changement voulu de code/maisons (référence à changer par l intégrateur) ; le rouet de h_mill disparaît avec release/028-monde | à réunir après ou avec 028-monde, puis construction complète et robot | intégrateur |
| Nage (relecture/nage-029 58d1120) : prouvée, compilée, 14 tests Metal réussis ; zone sombre = ombres normales de deux sapins au soleil bas, rien à corriger ; réunion à 029-moteur : deleg_58c3decd (release/029-nage) ; pour la 0.29 | 1 agent |
| Nom en minuscules partout : noolum (demande du 02/01) | fait dans main (6b5028b), Swift non compilé ; à vérifier à la prochaine compilation (noolum.app) | intégrateur |
| Herbe et décor : changements d un coup au niveau de qualité | herbe relue ; plantes et village (fix/paliers-decor 83fb9df) prouvés : core 190, FFI, robot avec et sans, aucun saut inexpliqué sur le village ; plantes scannées non couvertes, tests Metal à passer ; réunion aux couleurs : deleg_ada0213f (release/029-paliers) ; pour la 0.29 | intégrateur |
