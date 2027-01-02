# Game design (GDD)

> **Périmé en partie (01/01/2027).** L'objectif d'apprentissage est abandonné et l'ancien nom du projet est périmé : le jeu s'appelle noolum. Voir la [feuille de route](../02-feuille-de-route.md). Texte conservé pour l'historique.

État au 24/12/2026. **Proposition : rien n'est prototypé ni testé.** Tous les chiffres sont des réglages de départ, à ajuster manette en main. Ce document tranche le jeu ; le détail reste dans `apprentissage.md`, `direction-artistique.md` (DA) et `audio.md`. Les arbitrages entre eux sont résumés au §13.

Jeu **noolum**, héros **Pompli**, porteurs de savoir : les **Lumis** (un Lumi).

## 1. La promesse

Un petit animal à fourrure blanche, un grand pays sauvage, et un corps qu'on a plaisir à déplacer. On voit quelque chose au loin, on y va, on y trouve quelque chose. Aucun cours n'est nécessaire.

L'apprentissage est un interrupteur. Activé, le pays et les gestes sont les mêmes, mais **la progression (souffles, Grands Vents) n'avance pas sans un rappel réussi**.

Règles de conception :

1. **Se déplacer est la première récompense.** Si courir dans un terrain vide n'est pas agréable, on ne construit pas le reste.
2. **Toujours quelque chose en vue** : depuis tout point praticable, au moins un repère qui donne envie d'aller voir.
3. **Rien à lire pour jouer**, sans apprentissage.
4. **Aucune pression** : ni mort, ni chrono, ni monnaie, ni série quotidienne, ni perte.
5. **Ajout seulement** : ce que le joueur change dans le monde reste changé.

## 2. Monde : arbitrage de la prémisse

**Décision (provisoire) : on garde les vents, on abandonne « ils se sont tus ».**

Un monde dont les vents se sont tus commence immobile : plus d'herbes qui ondulent ni de voiles tendues, alors que c'est ce que la DA a de plus beau et que la première minute doit montrer. La prémisse retenue :

> Le pays respire : une brise court toujours. Mais ses **sept Grands Vents** se sont assoupis, chacun dans sa région. Pompli rassemble leurs **souffles** et les réveille. Un Grand Vent réveillé ne répare rien : il **ajoute**, un courant qui porte, des voiles qui se tendent, des routes en l'air, des bêtes qui reviennent jouer.

- Ni catastrophe, ni ennemi, ni urgence. Le joueur peut ignorer les vents et se promener.
- Un Grand Vent ne se rendort jamais, même si une notion est oubliée.
- Le récit passe par les lieux et les bêtes, sans dialogues ni cinématiques imposées.
- Vocabulaire : on **réveille** un vent.

## 3. Verbes et sensations

Tous les verbes sont disponibles dès la première minute. La progression ouvre des routes et de l'endurance, jamais les gestes de base.

| Verbe | Sensation visée | Réglages de départ |
|---|---|---|
| **Courir** | élan qui se construit, poids dans les virages | pas 0,9, trot 2,0, course 3,8, sprint 6,7 m/s en tirant le pouce au-delà du stick |
| **Bondir** | « arc et coulée » : ramassé puis détente | environ 1,1 m ; tolérance après un rebord 0,12 s ; saut mémorisé 0,15 s avant le sol |
| **Vriller** (second saut) | rattrapage joyeux, queue qui mène | environ 0,8 m de plus, une fois par envol |
| **Planer** | silence, air dans la fourrure, maîtrise | chute 1,6 m/s, avance 6 m/s ; endurance 4 s au départ, +1 s par Grand Vent ; la voile frémit avant de céder (aucune jauge) |
| **Glisser** | vitesse grisante, godille | seul sur les pentes raides, la neige et le sable ; volontaire par un geste ; jusqu'à 12 m/s ; sauter en sortie conserve l'élan |
| **Se hisser** | jamais bloqué par 10 cm | automatique sur un rebord à portée |
| **Toucher** | museau en avant, le monde répond | sur un objet ou une bête à portée |

Les bêtes et les petits objets réagissent au passage du héros : l'herbe s'ouvre, les lucioles s'envolent, les carillons sonnent. Une chute ramène sans dégât à la dernière position sûre. L'eau profonde n'est pas un verbe de la V1 : le héros revient à la rive.

Cible de réactivité : moins de 100 ms entre le doigt et le début du mouvement visible. Aucune animation ne retient le joueur.

## 4. Commandes tactiles

Paysage. **Un seul bouton permanent** (en haut à droite : pause et réglages). Zones et manche invisibles tant qu'on ne les touche pas.

| Geste | Effet |
|---|---|
| Pouce gauche posé et tiré (moitié gauche) | manche flottant ; l'amplitude règle l'allure |
| Toucher bref à droite | bondir ; second toucher en l'air : vriller |
| Maintenir à droite en l'air | planer tant que le doigt reste |
| Tirer vers le bas à droite | glisser au sol ; piquer en l'air |
| Tirer de côté à droite | tourner la caméra |
| Toucher un objet signalé, à portée | interagir |
| Toucher Pompli à l'arrêt | caresse (`petted`) |

Règles pour éviter les conflits entre saut et caméra (à éprouver dès le premier prototype) :

- à droite, le saut part au relâchement, ou après 80 ms si le doigt a bougé de moins de 12 pt ; un doigt qui franchit 12 pt avant cela ne saute pas ;
- **la direction tranche, jamais la vitesse** : au franchissement des 12 pt, un geste vers le bas à moins de 45° de la verticale est une glisse (ou un piqué), tout autre geste pilote la caméra. Le choix est verrouillé jusqu'au lever du doigt ;
- la caméra ne se tourne à la main qu'**horizontalement** ; son inclinaison est automatique ;
- manche et geste droit fonctionnent ensemble ; un toucher sur un objet signalé ne saute pas.

La caméra se replace seule derrière le mouvement : on peut jouer sans jamais la toucher. Pendant une **délivrance** (§6), le héros s'assoit, la caméra se cadre, et les gestes agissent sur les objets (poser, tirer, tracer). S'éloigner par le manche quitte à tout moment. Mode gaucher en miroir. Chaque glisser a un équivalent en deux touchers.

## 5. La première minute

Premier lancement, sans compte, menu, texte, ni demande d'autorisation.

| Temps | Ce qui se passe |
|---|---|
| 0–3 s | écran de lancement sombre, puis fondu sur Pompli en boule au Creux ; premières notes du motif |
| 3–6 s | réveil (`wake`), interruptible après 1 s |
| 6–15 s | la brise traverse les herbes vers la sortie. Si aucun doigt après 4 s, un cercle discret pulse à gauche |
| 15–30 s | on court ; un muret bas appelle le saut (même indice à droite, une seule fois) |
| 30–45 s | une crête s'ouvre sur le pays : la première aiguille, ses voiles repliées, une lumière à son sommet |
| 45–60 s | une pente herbue fait glisser, un tremplin naturel lance en l'air : maintenir, la voile s'ouvre |

Ensuite le joueur va où il veut. Les lancements suivants reprennent là où il était, en moins de 3 s, sans rejouer le réveil complet.

## 6. Boucles et mécaniques

| Échelle | Boucle |
|---|---|
| secondes | enchaîner course, bond, plané, glisse en gardant l'élan |
| 1–3 min | repérer → trouver le chemin → découvrir (bête, carillon, vue, abri) |
| 10–20 min | trouver les **3 souffles** d'une région → réveiller son Grand Vent → emprunter les nouvelles routes |
| longue | sept Grands Vents ; le Creux se peuple ; bêtes et lieux rares selon l'heure et les vents réveillés |

**Chaque souffle se gagne en deux temps.**

1. **L'approche** : atteindre le lieu par l'adresse, l'observation ou le pistage. Identique dans les deux modes.
2. **La délivrance** : une mécanique libère le souffle (gué, balance, appel, fils d'étoiles : M1 à M11 d'`apprentissage.md`). Sans apprentissage, elle porte des signes du monde. Avec un cours, elle porte des notions.

Sans apprentissage, la réponse est toujours **visible ou déductible sur place** (un signe gravé, des traces, l'essai physique) : aucun verrou de mémoire. La délivrance doit être un bon petit casse-tête de 30 à 90 s.

Les porteurs de savoir sont les **Lumis**, petites volutes turquoise posées sur les fleurs-carillons, pierres et moulins (DA §2.1). Ils n'apparaissent qu'avec l'apprentissage activé. Un Lumi porte 1 à 6 items.

À côté des souffles, des plaisirs libres : parcours de vent (sans chrono), bêtes à rencontrer, points de vue, objets à rapporter au Creux pour l'aménager.

## 7. Régions

Un seul pays sans chargement visible, cible d'environ 1,5 × 1,5 km (tuiles de 64 m). Toutes les régions sont **accessibles à pied dès le début** ; les vents ajoutent des raccourcis aériens.

| Région | Repère | Mouvement mis en valeur | Le Grand Vent ajoute | Délivrances types | Thème audio |
|---|---|---|---|---|---|
| Le Creux (départ) | grand arbre évidé | courir, bondir | feuillage animé, lanternes | M3, M10 | `hearth` |
| Hautes herbes | collines et moulins | courir, se faufiler | vagues qui poussent la course | M2, M4 | `grass` |
| Aiguilles | pitons, voiles repliées | planer | colonnes d'air | M5, M8 | `spires` |
| Pentes givrées | sapins, congères | glisser | tremplins de neige | M3, M5 | `frost` |
| Marais-miroirs | lucioles | sauts précis | nénuphars qui dérivent | M1, M11 | `mirror_marsh` |
| Bois creux | champignons géants | explorer | spores porteuses | M6, M9 | `mushroom_wood` |
| Côte aux voiles | épaves, dunes | longues glisses | char à voile naturel | M7, M9 | `sail_coast` |

Ces sept régions sont celles de la DA ; la dernière colonne renvoie aux thèmes d'`audio.md` §2.2. Avec un cours, les notions vont vers la mécanique que leur structure demande, où qu'elle soit : **un cours ne crée ni ne colore une région**.

## 8. Progression

| On gagne | Par | Effet |
|---|---|---|
| Souffle (3 par région) | approche + délivrance | un fil de vent rejoint le Creux |
| Grand Vent (7) | les 3 souffles + une délivrance plus ample | routes aériennes, endurance +1 s, région transformée |
| Creux vivant | vents, rencontres, objets rapportés | habitants, décor, récit |

Pas d'inventaire, pas de points, pas de carte à icônes. Les vents réveillés et la direction des herbes servent de boussole ; une vue depuis l'arbre du Creux montre les lieux connus.

### 8.1 Apprentissage activé : le verrou

**Libre** : se déplacer, explorer, rencontrer, atteindre tous les lieux, jouer les parcours, déplacer au Creux ce qu'on a déjà.
**Verrouillé** : souffles, Grands Vents, et tout ce qui en découle (routes, endurance, récit, nouveau décor).

Il y a **une seule progression** : les deux modes écrivent dans la même partie.

Comme le verrou porte sur un état du monde et non sur un mur, aucune acrobatie ne le contourne.

- Seul compte un rappel **juste, au premier essai, sans indice**. Un essai à l'aveugle, même juste, ne compte pas.
- Chaque délivrance demande un nombre de rappels comptés (1 à 6), fixé par elle et **jamais réduit**. Un rappel ne sert qu'à une délivrance ; les rappels réussis restent acquis.
- Un même item compte **au plus une fois par 12 h** (réglage de départ) ; faute d'items distincts, le même recompte après ce délai.
- Notion neuve : essai à l'aveugle → exemple montré → geste guidé → 2 à 5 min d'autre chose → rappel sans aide.
- Consulter la source d'un item rend son prochain essai non comptable pendant au moins 2 min et une autre activité.
- L'essai est **écrit sur disque à la validation**, avant toute animation : fermer l'app n'efface pas une erreur.
- Erreur : la conséquence, puis la bonne réponse en clair ; `not_yet`, aucune perte.
- « Fausse ou floue » : l'item sort du jeu et attend dans le carnet d'être corrigé ou supprimé. **Écarter ne débloque jamais** : le nombre de rappels demandés ne change pas, un autre item prend la place en suivant le même cycle.
- **Rappel anticipé** : quand rien n'est dû et qu'aucune notion neuve n'est disponible, les Lumis proposent les items pas comptés depuis 12 h, les plus fragiles d'abord. Un cours épuisé ne bloque donc pas plus de 12 h. Pourquoi : les rappels restent séparés (souvent par une nuit), sans bourrage possible, et FSRS tient compte du temps réellement écoulé. Attendre l'échéance bloquerait des jours ; ouvrir sans délai récompenserait la répétition en rafale.
- En attendant : exploration, parcours, rencontres, points de vue, aménagement du Creux (aucun n'ouvre la progression), import d'un autre cours. L'écran de pause dit quand revenir.
- Le verrou s'arme au premier cours qui donne un item jouable. Ensuite, écarter ou supprimer des items ou des cours ne le lève pas : sans item jouable, il attend un import ou une correction.
- **Couper le mode** passe par la pause, avec une confirmation claire, et pas au milieu d'un rappel. La progression et la mémoire sont conservées dans les deux sens. C'est un choix de la personne, pas une triche à combattre.
- Activé sans avoir jamais eu de cours : jeu identique au mode désactivé, et un Lumi en bourgeon au Creux invite à importer.

Session type, FSRS, notes et mesure : voir `apprentissage.md` §5, §6 et §9.

## 9. Importer un cours, vu du joueur

1. Pause → **Apprentissage** → activer. Une phrase honnête : « Tu devras te souvenir pour avancer. Cela demande un effort. »
2. **Ajouter un cours** : texte collé, PDF (Fichiers), image (Photos ou appareil photo, autorisation demandée à ce moment-là).
3. La première fois : saisir la clé OmniRoute (gardée dans le Trousseau, D7) et accepter que le contenu du cours parte au serveur.
4. L'analyse tourne ; le joueur retourne jouer. Un carillon au Creux signale la fin. Si l'app est fermée, l'analyse reprend au retour, sans promesse d'arrière-plan.
5. **Carnet du cours** : notions trouvées, extrait source, corriger ou supprimer (un item corrigé repart comme neuf). Les items douteux sont marqués et restent en lecture seule, hors progression. Passer par le carnet est facultatif, mais le consulter suit la règle de la source (§8.1).
6. Les Lumis apparaissent sur les souffles à venir, puis sur des lieux déjà faits pour les révisions.

Échecs dits en clair, sans rien perdre : hors ligne, clé refusée, serveur en panne, image illisible, PDF protégé, document trop long (limite de départ : 30 pages), matière qui se prête mal au jeu. Supprimer un cours retire ses Lumis ; les vents réveillés restent.

Non vérifié : extraction PDF et OCR sur l'appareil (pont natif probable), capacités des modèles servis par OmniRoute.

## 10. Sauvegarde

- Automatique, aucun bouton, une seule partie.
- Écrite à chaque découverte, souffle, essai de rappel, et passage en arrière-plan.
- Trois données séparées : **monde** (vents, souffles, objets, position sûre), **cours** (items, sources), **journal mémoire** (essais bruts, ajout seul).
- Format versionné dans `user://`, écriture atomique (fichier temporaire puis renommage), une copie précédente gardée. La logique vit dans `core/`, testable sans Godot.
- Fonctionne hors ligne (D8). Première tranche : **sauvegarde locale**, iPhone et iPad ont des parties distinctes. La synchronisation entre les deux vient ensuite (moyen à choisir).
- La sauvegarde doit survivre à une réinstallation par-dessus avec la même signature (à vérifier). Désinstaller l'app la supprime.

## 11. iPad et écrans

- Même jeu et mêmes gestes. Champ de vision selon le format : table de la DA §7.
- Manche et gestes ancrés sous les pouces, près des bords ; les distances sont en points, pas en proportion d'écran.
- Fenêtres redimensionnables d'iPadOS 26 : la vue et l'interface se recalculent sans relancer ; une fenêtre perdant le focus met le jeu en pause. Une fenêtre haute garde un champ horizontal d'au moins 60°.
- Zones sûres et gestes système : aucun contrôle dans les marges ; les gestes du bas sont différés (à vérifier dans Godot).
- Le Pencil agit comme un doigt. Manette et clavier : plus tard.
- Performance : iPhone 13 est la référence ; les iPad modestes reçoivent le niveau « éco » au mieux (DA §9).

## 12. Première tranche jouable

**Contenu** : environ 256 × 256 m (16 tuiles) : le Creux, un pan des Hautes herbes, une aiguille. Le Grand Vent du Creux et ses 3 souffles, 20 à 30 min de première découverte. Trois jalons, chacun livré en IPA non signée.

- **J0, le corps** : Pompli gris, terrain témoin, tous les verbes et la caméra. On ne passe pas à J1 sans l'accord de Valentin sur le plaisir de bouger.
- **J1, le jeu sans cours** : la zone, le héros fini, 3 souffles (délivrances M3, M5 et une variante de M3), et celle du Grand Vent (M3 et M5), le Grand Vent, thèmes `hearth` et `grass`, sauvegarde.
- **J2, l'apprentissage** : interrupteur, Lumis, verrou, M3 (suites d'étapes) et M5 (grandeurs, formules) sur un **cours d'essai embarqué** d'au moins 12 items, FSRS, carnet en lecture.
- **J3, l'import** : texte collé → OmniRoute → items M3 et M5. Dépend de la clé. PDF et image ensuite.

Hors tranche : les six autres régions pleines, M2, M4, M6 à M11, photo, édition avancée du carnet, synchronisation.

### 12.1 Critères d'acceptation

Méthodes : **T** test automatique sur le VPS ; **A** appareil (iPhone 13 ; les builds de test ont un panneau de mesures caché) ; **V** jugement de Valentin ou d'un testeur.

| # | Jalon | Critère | Méthode |
|---|---|---|---|
| 1 | J0 | Du lancement à froid au héros contrôlable : ≤ 3 s avant image, ≤ 6 s avant contrôle ; aucun menu | A, vidéo |
| 2 | J0 | Doigt → mouvement visible < 100 ms sur 10 essais | A, vidéo à 240 i/s |
| 3 | J0 | Sur 50 sauts et 20 mouvements de caméra, au plus 2 gestes mal interprétés | A |
| 4 | J0 | Les sept verbes s'exécutent ; course → bond → plané → glisse garde l'élan | A |
| 5 | J0 | Valentin a envie de continuer à bouger après 5 min sur terrain vide | V |
| 6 | J1 | Un testeur sans explication bondit et plane dans les 3 premières minutes | V |
| 7 | J1 | Les 3 souffles et le vent se terminent sans lire un mot ni importer un cours | A, V |
| 8 | J1 | Depuis 10 points tirés au hasard, au moins un repère attirant est visible | A, captures |
| 9 | J1 | 60 i/s : au 95e centile, image ≤ 16,7 ms sur 10 min ; ≤ 130 draw calls, ≤ 250 000 triangles | A, panneau |
| 10 | J1 | Batterie ≤ 12 % en 30 min à 50 % de luminosité, sans état thermique « serious » (budget DA) | A |
| 11 | J1 | App tuée en jeu puis relancée : acquis intacts, position sûre | A, T |
| 12 | J1 | Aucun blocage ni chute hors du monde en 30 min d'exploration libre | A |
| 13 | J1 | iPad et fenêtre redimensionnée : rien de rogné, commandes atteignables | A |
| 14 | J2 | Activé avec le cours d'essai : aucune suite d'actions sans rappel juste au premier essai n'accorde un souffle ni le Grand Vent | T |
| 15 | J2 | Essai à l'aveugle juste, essai avec indice, source consultée, item ou cours écarté ou supprimé, app fermée après erreur : aucun ne débloque. Cours épuisé, horloge avancée de 12 h : un rappel anticipé compte | T |
| 16 | J2 | Le journal permet de recalculer l'état FSRS à l'identique ; échéances correctes en avançant l'horloge | T |
| 17 | J2 | Désactivé : aucune différence de contenu, texte ou verrou avec J1 ; bascule aller-retour sans perte | T, A |
| 18 | J2 | Un testeur ne décrit pas spontanément les délivrances comme un « quiz » | V |
| 19 | J3 | Sur 3 textes d'essai, chaque item jouable cite un extrait présent dans la source ; les calculs sont revérifiés par le code | T |
| 20 | J3 | Hors ligne, clé refusée, réponse invalide : message clair, jeu et sauvegarde intacts | T, A |
| 21 | tous | La clé n'apparaît ni dans le dépôt, ni dans l'IPA, ni dans les journaux | T |

Ces critères prouvent que le jeu marche, **pas qu'on apprend** : voir le protocole à 7 et 28 jours d'`apprentissage.md` §9.

## 13. Arbitrages entre documents

- Noms : noolum, Pompli, les Lumis.
- Régions : les sept de la DA ; l'audio les suit. Aucune n'est liée à un cours ; l'oubli n'abîme ni le pays ni la musique, seul le Lumi s'endort.
- Vocabulaire : on **réveille** un vent ou un Lumi.
- Photo : une image de cours s'importe après le texte (J3 et suite). Pas de mode photo dans le jeu.
- Commandes : la direction du geste sépare glisse et caméra (§4).

## 14. Choix provisoires

Pris sur carte blanche (`01-decisions.md`), révisables par Valentin : prémisse des sept Grands Vents assoupis ; nom des Lumis ; rappel anticipé à 12 h ; progression unique ; commandes du §4. Restent à vérifier : les marques (noolum, Pompli, Lumi) et tous les réglages, manette en main.
