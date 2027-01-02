# Identité de marque noolum, 2e série (28/12)

**Marque seulement** : pas d'interface en jeu. Le travail de `04-identite/tour1` à `tour3` est gardé, en lecture seule.

## Demande de Valentin
1. **Icône** : comme la planche `tour3/groupe-08/planche-a.png` (la tête de Pompli), mais mieux représentée, plus lumineuse, avec les nouveaux yeux et le visage plus grand (0.24 : yeux ×1,14, bouche ×1,12, joues ×1,2).
2. **Mot « noolum »** : le style de lettres de `tour3/groupe-07/planche-a.png`, mélangé à `groupe-06` : le mot entier comme la 06, **sans le papillon**, **sans les traits sous les « o »** de la 07. Essayer des « o » qui rappellent un peu les yeux de Pompli, en restant dans le style d'écriture, et peut-être un trait léger dessous comme un sourire. Seulement si c'est beau : montrer avec et sans.
3. **Démarrage (vidéo)** : comme la 08, une lueur rapide. Elle apparaît **sur tous les bords** de l'iPhone en même temps, blanche au bord et de moins en moins blanche vers l'intérieur, fait apparaître le titre dans un flou, puis disparaît. Animation **jamais linéaire** : lent, rapide, lent. Le rendu doit être particulièrement réussi.
4. Il donnera **plus tard les couleurs de la lueur** : la faire blanche pour l'instant, avec la teinte en un seul réglage. Les autres couleurs sont libres, mais bien choisies.
5. Au tour précédent les agents ont **manqué d'originalité et de créativité** : il veut beaucoup mieux, dans sa ligne.

## Organisation
10 duos. Dossier `~/drive-lueur/04-identite/marque2/groupe-NN/`.
- **Membre A** : mot, icône, palette → `planche.png` et les sources.
- **Membre B** : animation de démarrage → `demarrage.mp4` (iPhone 13 en paysage, 2532×1170 ou moitié, 60 i/s, 2 à 3 s), `images-cles.png` (6 instants), sources avec les courbes et les durées écrites.
- Chacun lit les notes du partenaire (`notes-a.md`, `notes-b.md`) : un seul système par duo.
- Créativité : proposer d'abord trois idées vraiment différentes (croquis rendus), écarter la première venue, développer la meilleure. L'angle du groupe doit se voir. Ne pas sortir de la demande, ne rien copier d'une marque existante.
- Au moins trois versions, une image regardée à la fois, critiquée sans complaisance.

## Pompli pour l'icône
Rendus communs, fond transparent, dans `marque2/pompli/` (un seul agent les produit). Les attendre pour l'icône finale ; en attendant travailler le mot et l'animation. Ne pas redessiner Pompli à la main.

Rendus livrés (voir `marque2/pompli/LISEZMOI.md`). **`face.png` a été remplacé par la version définitive** (identique à `face-fort.png`) : toute planche faite avec le provisoire est à recomposer au tour 2. Pour l'icône, à partir du tour 2 : `face-gros-plan-fort-duvet-net.png` (museau et tour des yeux couverts d'un duvet, points bruns des yeux retirés ; les versions précédentes sont gardées).

## Animation : contraintes
- Doit être reproductible dans l'application (Metal ou Core Animation) sans vidéo embarquée, à coût faible, et se jouer pendant le chargement sans le retarder (démarrage mesuré : 1,7 s).
- Courbes d'accélération explicites ; aucun palier visible, aucun saut entre deux images ; vérifier sur une planche d'images successives.
- Méthode : HTML/canvas ou Python, images puis ffmpeg. Capture et encodage sous `flock ~/.hermes/cache/video-render.lock` (une seule à la fois, machine partagée).

## Règles
Polices OFL seulement, notées. Aucun git, aucun partage public, aucune dépense. Temporaires dans son propre sous-dossier de `$TMPDIR`, supprimés à la fin. Chromium sans écran en ligne de commande (les sessions navigateur échouent : `libasound` absente, l'extraire sous `$TMPDIR`). Ne rendre la main qu'une fois les fichiers vérifiés sur le Drive (`~/.local/bin/rclone lsf`). Réponse courte en français.

## Tour 2 : critiques, votes, refonte
Le tour 1 (`marque2/groupe-NN/`) est en lecture seule. Livrer dans `marque2/tour2/groupe-NN/`.

1. **Critiquer les 9 autres**, sans complaisance : A juge les `planche.png` (marque), B juge les animations (`images-cles.png`, et des images extraites des `demarrage.mp4`). Top 3 classé, jamais son propre groupe. Écrire `critique-a.md` ou `critique-b.md`.
2. **Refaire la sienne**, plus aboutie et plus originale. Garder l'angle du duo : ne pas converger vers la direction la mieux notée. Reprendre un détail d'un autre groupe est permis, en le citant.
3. **Un seul système par duo.** A écrit d'abord, tôt, `tour2/groupe-NN/notes-a.md` (mot en SVG, reflets, couleurs, positions). B attend ce fichier avant son rendu final et utilise exactement ce SVG, jamais une police à la place.

Défauts relevés au tour 1, à ne pas refaire :
- la lueur ressemble à un cadre gris, à un voile ou à un flash au lieu de lumière ;
- paliers ou pauses visibles, fragments isolés, raccords en fondu gris ;
- mot net trop tard : il doit l'être avant 1,7 s, et la fin doit pouvoir être coupée ;
- icône illisible à 40 px (yeux, bouche, joues) : montrer un test à 40 px, avec un cadrage propre aux petites tailles ;
- reflets qui ne suivent pas Pompli (grand reflet en haut à droite) ou qui font « morsures » ou pupilles ; « o » qui se lit « q » ; clin qui se lit « ^ ».

Livrables A : `planche.png`, `icone-1024.png`, sources. Livrables B : `demarrage.mp4`, `images-cles.png`, `notes-b.md`, sources.

## Ensuite
Compter les votes (marque et animation séparés), puis présentation à Valentin avec les vidéos.

## Règle ajoutée pendant le tour 2
- Fichiers temporaires : créer son sous-dossier nommé sous `$TMPDIR` et ne supprimer que lui, par son chemin complet écrit en toutes lettres. Jamais `rm` sur `$TMPDIR` lui-même, ni par motif : le dossier est partagé entre tous les agents.

## Votes sur le tour 1 (10 votants par spécialité, aucun vote pour soi)
Nombre de top 3. Marque : G02 7, G07 6, G03 3, G06 3, G08 3, G10 3, G05 2, G01 1, G04 1, G09 1. Démarrage : G04 9, G05 9, G01 4, G02 3, G08 2, G09 2, G03 1, G06 0, G07 0, G10 0.

## Finalisation (avant présentation)
`marque2/tour2/` en lecture seule. Livrer dans `marque2/final/groupe-NN/` : `planche.png`, `icone-1024.png`, `demarrage.mp4`, `images-cles.png`, `defauts.md`, sources corrigées.
- Icône partout depuis `pompli/face-gros-plan-fort-duvet-net.png` (garder cadrages et réglages du groupe).
- La vidéo doit montrer exactement le dernier mot SVG du membre A ; sinon la corriger et la refaire (sous le verrou de rendu).
- Défauts d'exécution seulement (texte coupé, chevauchement, détourage, cadrage). Ni direction, ni logo, ni couleurs, ni rythme changés.
- Chaque fichier déposé dès qu'il est prêt.
Ensuite : nouveau vote sur ces versions finales, puis présentation.

## Jury final
Jurés qui n'ont rien créé, sur `marque2/final/` seul (lecture seule). Top 3 classé, raisons courtes, défauts bloquants. Marque et démarrage votés séparément. Résultats dans `marque2/jury/`.

## Résultat du jury (5 votants par spécialité, versions finales ; 1re place 3 pts, 2e 2, 3e 1)
- Démarrage : G01 10, G09 8, G08 5, puis G04, G05, G07 2 ; G06 1.
- Marque : G01 6, G02 6, G05 5, G08 3 (cité 3 fois), puis G03, G07, G09, G10 2 ; G04, G06 1.
- Réserves du jury : icônes presque identiques (même rendu de Pompli), écarts faibles entre les mots ; aucune lueur n'éclaire vraiment les lettres ; G02 peut se lire « naolum » ; jugé sur images, pas à vitesse réelle.
- En attente : le choix de Valentin.
