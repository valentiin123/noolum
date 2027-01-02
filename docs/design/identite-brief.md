# Identité visuelle de noolum : consignes de l'équipe (tour 1)

## Demande de Valentin (27/12)
Une identité visuelle et graphique complète, interface comprise. Une vingtaine d'agents en groupes de 2 qui proposent, débattent, refont. Beaucoup de propositions à la fin, avec l'avis de chacun. Il tient beaucoup à un résultat de qualité.

## Ce qu'il a dit avant
- Monde ouvert 3D mignon, au crépuscule ; héros Pompli, petit animal blanc fantastique (pas un doudou), modèle validé : `~/drive-lueur/02-art/rendus/pompli-v10/` et `pompli-v9/` (ne pas le redessiner).
- Une identité de jeu complète, un beau design, un univers à part. Lancé directement dans le jeu : pas de menus, pas de boutons sauf nécessité.
- Le jeu doit se comprendre sans notice (il n'a pas compris les « lueurs » actuelles).
- Plus tard : import de cours (PDF, texte, image), interaction avec les habitants animaux, sprint, zones (forêt, etc.), iPhone 13/16 et iPad.
- Goût : premium et fini, pas de traits ni de typos maigres, pas d'éléments décoratifs en plus, rien qui copie un jeu, une marque ou un personnage existant.

## À lire (lecture seule, aucune opération git, aucune écriture dans ~/lueur)
`docs/design/direction-artistique.md`, `docs/design/gdd.md`, la fin de `docs/00-cahier-des-charges.md`. Captures du jeu : `engine/Tests/reference/iphone.png`, `ipad.png`.

## Travail
Chaque groupe a une direction. Membre A (marque) : logo « noolum » dessiné, icône d'app, palette, typographie, écran de démarrage. Membre B (jeu) : interface en jeu sans menus sur une vraie capture (gestes, sprint, signes d'interaction, progression, compréhension sans texte, import de cours), iPhone et iPad.
Les deux s'écrivent : `notes-a.md` et `notes-b.md` dans le dossier du groupe ; relire celles du partenaire en cours de route et aligner la direction.

## Livrables
Dans `~/drive-lueur/04-identite/tour1/groupe-NN/` : 1 planche PNG par membre (HTML/SVG rendu en PNG sur le VPS), les sources, et dans ses notes : l'idée en 3 phrases, ses choix, ses deux plus gros défauts. Au moins deux versions successives : regarder chaque rendu (une image à la fois), critiquer, refaire. Polices sous licence OFL seulement, noter lesquelles.
Aucun GPU, aucune dépense, pas de git, pas de partage public. Sorties d'outils de 20 lignes au plus. Machine partagée : rendus légers, aucun processus restant.

## Ensuite
Tour 2 : chaque groupe critique les autres et améliore le sien. Tour 3 : sélection de plusieurs propositions abouties pour Valentin, avec les désaccords. Un jury ne prédit pas son avis : c'est lui qui tranche.

## Ajout du 27/12
Les habitants seront des Pomplis de couleurs différentes, chacun avec son nom et son métier (le héros reste blanc). L'identité doit pouvoir les accueillir.

Le nom est **noolum**, décidé par Valentin : ne pas reposer la question (l'ancien nom des anciens documents est périmé).

## Tour 2 : critiques croisées, puis refonte
- Planches du tour 1 : `tour1/groupe-NN/planche-a.png` (marque) et `planche-b.png` (interface), NN de 01 à 10. `tour1/` en lecture seule.
- Chaque membre regarde les 9 planches des autres groupes dans sa spécialité, une image à la fois, puis écrit `tour2/groupe-NN/critique-a.md` (ou `-b`) : une force et un défaut par planche, son top 3 motivé (jamais la sienne), et ce sur quoi il n'est pas d'accord avec la solution la plus répandue.
- Puis il refait sa planche dans `tour2/groupe-NN/planche-a.png` (ou `-b`) : ses défauts corrigés, alignée avec son partenaire (lire ses notes). Chaque groupe garde sa direction, sans fusion avec les autres.
- À intégrer : les habitants sont des Pomplis de couleurs (plus de chat ni de lapin). Lire si présents, sans fetch ni autre opération git : `git -C ~/lueur show origin/art/village-pomplis:docs/design/village-pomplis.md` et `git -C ~/lueur show origin/feat/jeu-2:docs/design/jeu-v2.md`.
- Polices : comparer avec Fraunces et Atkinson de la direction artistique, et justifier un autre choix.
- Rendu : les sessions `browser_exec` échouent ici (libasound) ; Chromium en ligne de commande sans écran, bibliothèque extraite sous `$TMPDIR`, sans installation système.
