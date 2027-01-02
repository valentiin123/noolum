# Cahier des charges — demande de Valentin (24/12/2026)

> **Périmé en partie (01/01/2027).** L'objectif d'apprentissage est abandonné (y compris l'import de cours et l'IA associée) ; l'ancien nom du projet est périmé : le jeu s'appelle noolum. L'identifiant actuel est `com.valentiin.noolum`. Voir la [feuille de route](02-feuille-de-route.md). Texte conservé pour l'historique.

Source de vérité du *quoi*. Ne pas affaiblir une exigence sans son accord.

## Le jeu
- Jeu **iPhone**, **monde ouvert en 3D**, qualité très haute : modèles, animations, éclairage, effets, identité graphique complète et définie.
- Héros : petit animal fantastique mignon, type nounours, très bien animé.
- **Lancé directement dans le jeu** : pas d'écran d'accueil, très peu de menus et de boutons.
- Doit être un vrai bon jeu **même sans objectif d'apprentissage**. Pas un jeu éducatif enfermant, pas de quiz plaqués sur des missions.
- Son : musique agréable et mémorable, effets sonores très soignés.

## L'apprentissage

> **Périmé** : abandonné le 01/01/2027.
- Importer des cours en **PDF, texte ou image** ; l'IA les analyse (quelques minutes acceptées) et les intègre dans tout le jeu.
- **Toute matière** (sciences, français, etc.), utilisable par n'importe qui.
- On doit **réellement apprendre**, de façon naturelle : ça doit s'imprimer sans avoir l'impression de travailler, tout en restant visible dans le jeu.
- Concevoir à partir de la psychologie de l'apprentissage.

## Technique
- Moteur très performant, faible consommation de batterie et de ressources ; Rust si possible ou équivalent ; chercher des solutions récentes.
- Le jeu appelle le serveur **OmniRoute** de Valentin avec **sa propre clé** (fournie plus tard). La clé ne va jamais dans le dépôt ni dans l'IPA.
- Livrables de test : **IPA**.
- Compilation : Linux si possible, sinon GitHub Actions. Dépôt **privé** ; le passer public temporairement pour compiler est autorisé (de préférence non).

## Organisation
- Code et tout le projet sur **GitHub** ; fichiers lourds sur **Google Drive** (400 Go).
- GPU : **Google Colab**. Ne pas saturer le VPS (CPU, RAM, disque).
- Agents : **Claude Sonnet 5.6 uniquement**, sous-agents en parallèle, workflows dynamiques.
- Carte blanche sur la conception. Tout consigner dans des fichiers : rien ne dépend du chat.
- Travailler en autonomie, sans s'arrêter à chaque étape.

## Précisions du 24/12/2026 (priment sur ce qui précède en cas de conflit)
- **Le jeu d'abord** : un univers à part, riche, un monde ouvert où l'on se balade librement. Il n'est pas construit autour des cours.
- L'apprentissage reste une **fonction phare, activable**. Désactivé : jeu complet. Activé : on ne peut pas jouer et progresser sans apprendre, et l'univers reste entier.
- **Nom** : « Lueur » n'est pas retenu. Vouloir un nom à consonance anglaise ou un mot **inventé**, pas un mot existant, pas français.
- **Héros** : petit être mignon, très agréable à jouer, **fourrure blanche**, petits yeux mignons, façon de se mouvoir propre à lui et travaillée. « Nounours » n'était qu'une image : **pas l'air d'un doudou ni d'une peluche**.
- **Appareils** : iPhone 13 (référence de performance), iPad sous iPadOS 26, adaptation à différents écrans. Appareils plus anciens seulement si possible.
- **Signature** : livrer l'IPA **non signée** ; Valentin signe avec sa clé développeur.
- **Compilation sans quota** : quand le quota GitHub Actions est épuisé, passer le dépôt en public le temps de chaque compilation, puis le remettre en privé aussitôt, même si le build échoue. Avant : vérifier que l'historique ne contient ni secret ni fichier sous licence non redistribuable (sons ElevenLabs ou Sonniss).
- **Noms** (jeu et héros) : doux, mignons et lumineux, dans l'esprit de l'effet de « Lueur » mais pas en français ; rien qui sonne combat ou fantasy guerrière. Choix laissé à l'agent.
- **ElevenLabs** : dépense des crédits autorisée.
- **Démarrage** : aucun logo ni nom de moteur à l'écran.
- **Moteur** : la performance prime ; Godot est à remettre en cause s'il ne tient pas sur iPhone 13.
- **Héros, v1 refusée** (elle évoquait un chat) : plutôt une **boule de poils un peu allongée**, mignonne, modélisée avec bien plus de précision. Bas du corps : il ne doit pas être rond (à confirmer sur silhouettes). Ceci remplace le quadrupède décrit dans la direction artistique. Faire valider la silhouette avant tout modèle détaillé.
- **Héros, retour sur les silhouettes**  : il préfère plutôt la silhouette 1, avec une base plus grande, la forme actuelle en constituant le dessus, ou peut-être simplement de petites jambes […] un peu masquées par les poils. Lecture retenue, à confirmer sur images : la forme « Galet » devient le haut, posée sur une base plus large ; variante avec petites jambes à demi cachées. Il veut **beaucoup de versions différentes**, chacune poussée en détails, avec de **vrais poils, plus longs et bien mieux simulés**.
- **Identifiant de l'app** : `com.valentiin.noolume`. *(Périmé : voir « noolum » plus bas.)*
- **Monde, après essai de la scène de charge sur iPhone 13** : niveau de détail jugé **très insuffisant**. Il veut un vrai monde, un univers complet, un espace de jeu **immense**, avec beaucoup d'effets très réalistes et très fins. C'est une exigence de premier rang (le style du héros reste mignon).
- **Essai de la 0.3.0 sur iPhone 13** : (1) démarrage très long, environ 20 à 30 s sur un écran bleu vide (déjà le cas avant) ; (2) le téléphone **chauffe sensiblement** en se promenant simplement ; (3) l'environnement manque encore beaucoup de détail, la 3D aussi ; (4) **trop naturel, pas assez de civilisation** : il veut un mélange réussi de constructions et de nature, très fin.
- **Optimisation** : chercher puis implémenter les méthodes existantes, par exemple charger en version simplifiée ce qui est loin ou sur les côtés, là où la différence ne se voit pas.
- **Langages et techniques** : Rust n'était qu'un exemple. Prendre, pour chaque besoin, ce qui est le plus performant et le plus adapté.
- **Décision moteur (remplace Godot)** : le jeu utilise son propre moteur Metal optimisé ; il accepte que ce soit plus long, avec beaucoup de tests et de travail, pour un meilleur résultat sans transition ensuite.
- **Héros, les 14 versions v3 sont toutes refusées** : il veut à peu près le même héros qu'avant, avec beaucoup de poils assez longs tout autour et deux pattes : un petit personnage qui se tient debout, assez large, au pelage très stylé. Les petits yeux mignons demandés au départ restent valables.
- **Village v1** : début encourageant, mais le niveau de détail est très insuffisant.
- **Essai de la 0.6.0** : début encourageant, démarrage jugé suffisamment rapide. Exigences :
  - **Réalisme** : nettement insuffisant ; très grand niveau de détail, lumière, ciel et effets très poussés, au plus près d'un jeu AAA. Le héros reste mignon.
  - **Aucune disparition visible** : des éléments et des ombres apparaissent et disparaissent sur les côtés et au loin. Le très lointain peut être moins calculé, mais rien ne doit disparaître ni changer à vue.
  - **Intérieurs** : chaque maison a son intérieur, avec ses éléments propres, et on peut y entrer.
- **Qualité et cadence** (remplace les modes « Beau » 30 i/s et « Fluide » 60 i/s proposés dans `tech/rendu-realiste.md`) : toujours la qualité « beau », à 60 i/s ; les images par seconde ne baissent que si le téléphone commence à trop chauffer. Ni la résolution, ni les effets, ni le contenu ne baissent. Pendant son essai, il a jugé la chauffe modérée.
- **Héros, retour sur les variantes v4**  : poils un peu trop longs ; ils doivent couvrir tout le corps, y compris autour des yeux, avec un blanc plus lumineux. Une vraie mascotte, très mignonne et agréable à regarder, dans l'esprit d'un minion ; des appuis un peu plus larges, qui sont à la fois pieds et jambes, sans forme de pied dessinée. Message inachevé : suite à venir.
- **Réalisme du monde, rappel plus fort**  : il exige un réalisme bien plus poussé, le rendu paraissant toujours trop proche du dessin animé ; de petits détails un peu partout. Lecture : monde photoréaliste (formes, matières, végétation, lumière, couleurs naturelles), petits détails partout ; fini le rendu pastel et stylisé. Le héros reste la mascotte mignonne (lecture à confirmer).
- **Calcul 3D** : le calcul passe par Modal, avec interdiction de dépasser 30 $.. Tout calcul Modal passe par `~/.hermes/scripts/modal_gpu.py` (plafond 25 $ par mois), skill `modal-gpu`. Modal remplace Colab.
- **Essai de la 0.8.0** : le réalisme manque encore nettement et la chauffe est trop forte ; malgré des progrès, les couleurs, les petits détails, les ombres et le ciel ne paraissent pas réels, et beaucoup de petites choses clochent. Démarrage : instantané, à ne pas dégrader.
- **Couleurs, 0.8.0** : les couleurs paraissent un peu trop saturées et tirent un peu vers le gris.
- **Couleurs** (précision) : il trouve les couleurs insatisfaisantes depuis le début, pas seulement depuis la 0.8.0.
- **Moteur soigné**  : tout optimiser à fond, sans code écrit à la va-vite ; chaque traitement est à revoir et réanalysé, sans travail refait à chaque fois ni calculs inutiles qui font chauffer. Règles : `docs/tech/regles-moteur.md`.
- **Héros, retour sur la v5** : les pattes doivent prolonger le corps et le suivre, sans séparation nette ; le reste du corps (hors pattes) doit être un peu plus grand. Poils un peu plus longs, légèrement espacés, orientés un peu dans toutes les directions, un peu plus lumineux, et beaucoup plus mignon. Y réfléchir beaucoup. Les poils réagissent un peu au vent, sans être plaqués.

## Retours après la 0.9.0 (24/12, priment sur ce qui précède)
- **Nom** : « noolum », tout en minuscules ; identifiant `com.valentiin.noolum`.
- **Ambiance** : plutôt **crépuscule**, lampes allumées, éléments lumineux, lampadaires. Ciel bien plus réaliste. La courbe **neutre** est la meilleure, mais reste insuffisante.
- **Personnage provisoire** : un vrai personnage en jeu en attendant le héros définitif.
- **Détail** : résultat jugé correct, mais il faut beaucoup plus de détails, chaque élément vérifié et modélisé plus précisément, impression de photo. Le village paraît un peu ancien (sens à confirmer).
- **Optimisations invisibles** : pas de couleurs qui changent quand on s’approche.
- **Bogue** : des textures (les feuilles, par exemple) bougent quand on bouge au lieu de rester fixées à la surface.
- **Habitants** : PNJ, des gens avec qui interagir, peut-être des animaux.
- **Eau, herbe, environnement, physique** : bien meilleurs.
- **Mouvement et caméra** : appliquer les techniques éprouvées du jeu vidéo.
- **Ordre pour la suite** : héros définitif, puis l’univers du jeu et l’identité visuelle complète avec un vrai logo (autres consignes à venir). Prendre le temps de bien faire.
- **Optimisation dédiée**  : lancer des agents dédiés qui relisent le code et l’optimisent au maximum, sur tous les algorithmes et tous les calculs, en cherchant de nouvelles méthodes, avec une recherche continue.
- **Village** : un peu trop médiéval, mais son style est intéressant (le garder, moins médiéval).
- **Cohérence des matières** : pas de murs tout propres avec des pierres posées dessus ; petites saletés, usure logique.
- **Triangles visibles** : les triangles se voient un peu, le rendu n'est pas celui d'une photo. Tous les détails comptent.
- **Après la 0.9.0** : il veut un rendu photographique sur toute l'image ; il juge que c’est réalisable, que la chauffe de l’iPhone 13 reste modérée et que de très bons jeux 3D y tournent bien.
- **Héros, retour sur la v6**  : en progrès mais pas encore assez lumineux ; yeux et bouche très mignons ; personnage un peu plus grand ; de petits bras à une seule articulation, comme un bâton placé un peu sur le côté et dirigé vers le bas, capable de tourner sur son axe ou de s'écarter en 3D, mais pas un vrai bras. […] Une lumière venant du centre du personnage, qui le rende bien lumineux. Partir de la version 3 (Boule) en l'agrandissant en forme d'œuf, un peu plus haute. Poils un peu moins en désordre, très légèrement plus petits, un peu couchés vers la surface de la peau mais encore mobiles : un intermédiaire entre le désordre complet et une orientation parfaite. Les yeux gardent leur distance actuelle au sommet de la tête, donc ils apparaissent plus haut. L'ensemble doit être très mignon. Peut-être une bouche ; tout doit pouvoir s'animer dans le jeu, avec des mimiques. Animations possibles de la lumière intérieure : pas d'éclairage uniforme, plutôt une boule assez grande au centre, placée haut (plus près du sommet que des pieds), éclairant un peu moins le bas et les extrémités. Animations de marche, de saut et de course (sprint). Un corps un peu déformable, qui peut s'étirer un peu au saut. Des détails très précis. Les bras ne doivent pas le faire paraître plus gros ni casser son charme.
- **Bâtiments et caméra** : les maisons à étages doivent être cohérentes (un étage sans escalier n’est pas praticable) ; les maisons doivent différer les unes des autres ; tous les bâtiments doivent être visitables, étage compris. Les vues de la caméra sont à corriger : jamais de défaut, de traversée de mur ni de héros bloqué ; tout cela est à vérifier de près.
- **Essai de la 0.10.0** : chauffe nettement plus (ressentie hors test), attendu ; nette amélioration, ciel jugé correct. À faire : plus de détails partout ; le chargement au loin pas encore parfait, des textures qui changent de teinte quand on s'approche, des fenêtres pas transparentes tout le temps.
- **Règle permanente**  : ne jamais interrompre la recherche d'optimisations et d'améliorations de la logique des calculs. Quand un agent d'optimisation termine, en relancer un.
- **Ressources** : optimiser RAM, CPU, GPU et aussi la taille de l'application, sans rien réduire en qualité.
- **Eau et reflets** (très important) : eau et rendus associés très poussés. Le héros qui va dans l'eau est mouillé (poils), sèche doucement avec une durée cohérente avec le jeu, laisse des traces d'eau de plus en plus petites, l'eau coule sur lui de façon physiquement cohérente.
- **Surfaces trop lisses**  : des bâtiments manquent encore de texture et sont trop lisses pour paraître réalistes […] ; il faut au minimum une texture, sans aspect trop modélisé ; même construits et peints, ils gardent toujours de très légères imperfections. Vaut pour toutes les surfaces.
- **Retour du 25/12 sur Pompli v7**  : lumière forte, voire un peu plus ; bouche souriante au repos, mais capable de nombreuses réactions. Bras : plutôt les longs (parmi les 3 tailles), avec une forme plus proche d'un minion, un petit bras plus arrondi, comme une pilule un peu aplatie d'un côté et un peu moins de l'autre. Jambes : pas un simple point de contact, la jambe touche tout le bas, avec plus de surface, un peu plus carrée. L'ensemble un peu simplifié, très mignon et simple ; la version est déjà bien meilleure. Poils un peu moins uniformes, en léger dégradé, un peu foncés en bas et un peu plus blancs en haut. Bien régler la texture, l'élasticité et le reste.
- **Plantes**  : les plantes de la version 0.13 étaient bien meilleures, sans être encore très réussies ; beaucoup reste à améliorer. Il parle de la version qu'il a essayée (0.13) ; rien ne dit qu'il a essayé la 0.14.
- **PNJ** (remplace les habitants humains) : il ne veut pas d'humains ; les PNJ sont non humains (animaux ou créatures de ce genre), tous différents dans l'univers, mobiles, chacun avec ses propres occupations, sans se préoccuper du joueur. Ceci remplace, pour le comportement, les habitants humains qui se tournent et saluent.
- **Lointain** (priorité) : les variations au loin ne conviennent toujours pas : la transition doit être réellement progressive, les textures ne changeant jamais d'un coup ; ce sont exactement les mêmes, calculées avec moins de points, puis avec de plus en plus à mesure qu'on s'approche. Le changement se voit actuellement beaucoup trop.
- **Optimisation** : continuer l'optimisation continue et l'amélioration de la logique. **Réalisme** : en progrès, pas encore parfait ; il relèvera ce qu'il faut changer.
- **Essai de la 0.14.0** : chauffe encore perceptible mais acceptable, des optimisations sont attendues. Les plantes de la 0.14 sont moins réussies que celles de la 0.13 : reprendre la disposition de la **0.13.0** (6f409bd), pas celle de la 0.11.
- **Déplacement du héros** : le héros ne doit pas glisser pendant que ses pieds bougent ; il avance exactement au rythme du mouvement de ses pieds.
- **Mesures 0.14.0, iPhone 13** (ses captures) : paliers sobre 59,6 i/s (GPU 18,1 ms, 842 k triangles), moyen 36,9 i/s (25,0 ms, 1242 k), riche 30 i/s (25,1 ms, 1489 k), chaleur modérée ; pire image en jeu 316,9 ms à 128,2 s dont 302,5 ms d’attente écran ; démarrage 1489 ms ; mémoire en pointe 745 Mo.
- **GPU / 3D** (25/12) : passer par Colab plutôt que par l’autre service, car il est gratuit. Colab d’abord, Modal seulement si Colab refuse ou ne convient pas.
- **Modal, jamais facturé** (25/12) : ne pas continuer Modal si cela doit lui être facturé ; chercher alors un autre service gratuit. Crédit inclus : 30 $ par mois, plafond du script : 25 $.
- **Retour du 25/12 sur Pompli v8**  : la lumière doit se diffuser un peu mieux à l'intérieur ; le reste plaît. Revoir un peu la forme du bas, légèrement plus fine, et très légèrement les jambes, qui s'affinent très légèrement vers le bas. Bras : la deuxième version, ronde, est meilleure, mais leur esthétique d'ensemble est encore à améliorer. Les réactions plaisent. De profil, le corps paraît un peu trop imposant : les jambes légèrement amincies au bout, côté profil, y remédieront (de face elles ne doivent pas changer, elles sont très bien conçues), et le milieu peut être légèrement moins large en gardant une forme agréable. La forme nue ne doit pas avoir une texture d'argile. Animations très réussies, mais un peu trop de rebond et de mollesse : trouver un intermédiaire entre l'ancienne et la nouvelle version. Poils, dégradé et texture meilleurs, peut-être à aplatir un peu moins. Les PNJ demandent encore beaucoup d'améliorations.
- **Retour du 25/12 sur Pompli v9**  : très réussi, mais un peu trop squishy. Comme il l'avait déjà signalé, cela ne concerne pas seulement le saut ou le rebond, mais l'élasticité elle-même : elle doit être modérée, élastique sans aspect de gélatine. La couleur, les réactions et le reste plaisent. **La couleur de la v9 est validée.**
- **Retour du 25/12 (soir)**  : Pompli convient ; passer à la version 10 et l'intégrer dans le jeu. Toucher la partie droite de l'écran doit faire sauter (ce n'est pas le cas), avec une petite animation. Bien refaire toute la physique du jeu (le héros fonce parfois dans les murs). Puis continuer le jeu, encore à ses débuts, avec toutes les autres petites améliorations demandées. Examiner aussi d'autres services avec carte graphique, pour la 3D ou d'autres usages. **Pompli v10 est validé.**
- **Rapports de test 0.20.0, iPhone 13** (26/12, captures) : modes à 1369 k triangles : temporel 40,3 i/s (GPU 31,2 ms), MSAA 56,0 (21,7), spatial 47,7 (29,8). Paliers : tous tenus à 30 i/s (plafond enclenché dès le début, non départagés). Pire gel en jeu 278,9 ms, dont 268,4 d’attente écran. Démarrage 1683 ms. Mémoire en pointe 741 Mo.
- **Pompli mouillé** (26/12) : il doit paraître mouillé, pas couvert de boue. Trempé, il reste blanc et propre (couleur v9) : aucune teinte brune ou chaude assombrie ; l'eau se lit par les pointes collées, les reflets, les gouttes claires et le ruissellement. Remplace « plus sombre et chaud » (consigne de l'assistant).
- **Pompli mouillé, nouvelle direction** (26/12) : le rendu mouillé ne convient pas. Il veut un effet simple et physique : garder le personnage de base et seulement ajouter la réaction de l'eau sur son corps et ses poils, sans le déformer ; l'effet peut ne toucher qu'une partie du corps si elle seule est dans l'eau. Remplace les mèches trempées, l'amincissement et les références Blender.
- **Pompli mouillé, dosage** (27/12) : effet à marquer un peu plus. Toujours sans déformer le poil, blanc et propre.
- **Dépôt public** (27/12) : le dépôt reste public, à condition de vérifier qu’il ne contient rien d’important, avec la licence la plus restrictive possible et une indexation limitée au maximum. Aucun mail sur le blocage trouvé (Hotmail, Gmail, iCloud).

## Retour du 27/12 sur la 0.23.0 (ses demandes, reformulées au plus près)
- **Visage de Pompli** (rapide) : yeux un peu plus grands, et tout le visage avec (sourire, expressions, petits détails), afin de le rendre un peu plus mignon.
- **Lumière de Pompli** : légèrement plus lumineux, comme une constante ajoutée à toutes ses variations (saut, effets). La hausse reste légère, sans excès, mais visible.
- **Identité visuelle et graphique** complète, interface comprise : une équipe d'une vingtaine d'agents (groupes de 2) qui proposent, débattent, refont ; beaucoup de propositions à la fin, avec l'avis de chacun.
- **Caméra** : un peu plus proche de Pompli, pas collée. Pouvoir vraiment la tourner, surtout dans les bâtiments : voir le personnage et toute la maison.
- **Sprint** à gérer.
- **Réactions** incohérentes : il réagit à l'arrêt sans raison. Des réactions liées à des situations concrètes, différentes selon la situation.
- **Village** : vérifier chaque élément. Sur une petite maison, des briques flottent sans le mur autour. Intérieurs : même matière que les murs, pas construits ; ajouter des détails partout, un univers complet.
- **Jeu** : le but du jeu n'a pas du tout été compris ; les petites choses qui volent, il n'en voit pas l'intérêt, à rehausser.
- **Musique** (ElevenLabs) qui colle au jeu et change progressivement selon la zone (forêt, etc.). Il n'en a pas entendu (son peut-être pas monté).
- **Carte** : différentes zones (forêt, etc.) dans la zone définie, toute la carte ; des animaux ; à terme des monstres la nuit qui attaquent, et d'autres parties. D'abord ce village.
- **Villageois** : pouvoir interagir avec eux, plus tard (après l'identité visuelle) ; réfléchir dès maintenant à la logique.
- **Optimisation et performance** : beaucoup travailler ; plusieurs versions à tester. La 0.23 fonctionne très bien, pas de vrai problème de chauffe. Effet mouillé jugé correct.
- **Organisation** : autant de sous-agents que nécessaire, en parallèle (jusqu'à 1000 au total), la consommation n'est pas un problème.

- **Habitants = des Pomplis** (27/12) : il ne veut plus des petits personnages actuels du village, mais un village rempli de Pomplis de couleurs différentes ; chaque habitant a sa couleur, son nom, sa propre identité et ses tâches. Tout un petit village de ces personnages, qui peuvent aussi sortir parfois. Plus tard, peut-être des animaux qu’ils puissent monter (chevaux, etc.), et à terme d’autres choses ; à implémenter. Remplace les neuf créatures. Pompli (le héros) reste blanc.

## Identité de marque, choix du 28/12 (ses demandes, au plus près)
- **Marque seulement** pour l'instant. L'interface en jeu viendra plus tard ; garder le travail fait.
- **Icône** : comme la 08 (la tête de Pompli), mais mieux représentée, plus lumineuse, avec les nouveaux yeux et le visage plus grand.
- **Mot « noolum »** : le style de lettres de la 07, mélangé à la 06 : le mot entier comme la 06, sans le papillon, et sans les traits sous les « o » de la 07. Essayer des « o » qui rappellent un peu les yeux de Pompli (dans le style d'écriture) et peut-être un trait léger dessous comme un sourire, seulement si ça rend bien.
- **Démarrage** : comme la 08, une lueur rapide. Elle vient de tous les bords de l'iPhone, blanche au bord et de moins en moins vers l'intérieur, fait apparaître le titre dans un flou, puis disparaît. Animation pas linéaire du tout : lent, rapide, lent. Le montrer en vidéo.
- Autres couleurs : libres, mais bien faites.
- Les agents ont **manqué d'originalité et de créativité** : nouvelles propositions bien meilleures, en groupes de 2, avec votes.
