> Abandonné le 01/01/2027 : aucun objectif de jeu (`docs/02-feuille-de-route.md`). Gardé pour l'historique.

# Interagir avec les villageois

> **Périmé en partie (01/01/2027).** L'objectif d'apprentissage est abandonné : les passages qui s'y rapportent ne s'appliquent plus. Voir la [feuille de route](../02-feuille-de-route.md). Texte conservé pour l'historique.

27/12/2026. **Proposition : rien n'est branché au jeu, aucun joueur ne l'a essayée, aucune interface ni art.** Cœur : `core/src/interactions.rs`. Toutes les durées et distances sont des réglages de départ.

Les habitants sont neuf **Pomplis de couleur** (cahier, 27/12 ; `village-pomplis.md`, branche `art/village-pomplis`) ; Pompli, le héros, reste le seul blanc. Ils sont désignés ici par leur métier ; noms et couleurs restent des données d'art.

Demande : pouvoir interagir avec les villageois, plus tard, après l'identité visuelle ; réfléchir dès maintenant à la logique.

## 1. Principes

- **Rien ne change tant qu'on ne touche personne** : la règle du 25/12 reste (ni salut ni regard). Seul un toucher à portée attire l'attention d'un habitant. C'est une exception nouvelle à `habitants.md`, à valider.
- **Sans menus ni texte** : on touche l'habitant, il se tourne, tend son outil ou montre l'ouvrage ; on touche l'objet ou on reste là. **S'éloigner quitte**, à tout moment.
- Un seul habitant à la fois. Aucun refus, échec, perte, monnaie, inventaire ni série quotidienne.
- L'habitant s'arrête sur place puis reprend sa routine où elle en était. Il ne quitte jamais son trajet cuit : deux trajets ne se rapprochent toujours pas.
- Le chat, le chien et le canard ne sont pas concernés.
- Un Pompli qui dort ne se laisse pas appeler (`Input::asleep`) ; une lettre pour lui attend.
- En sortie hors du village, mêmes règles : le cœur ne connaît que sa position. Les trajets de sortie (pas encore faits) devront eux aussi ne jamais se croiser.

## 2. Ce qu'on fait avec chacun

| Métier (nom) | Ce qu'il tend ou montre | Ce que fait le héros | Règle |
|---|---|---|---|
| Boulangère (Mielle) | un petit pain sur la pelle | le prend (un toucher) | `Touch(1)` |
| Pêcheur (Ondelin) | la berge à côté de lui | reste immobile jusqu'à la touche (6 s) | `Wait` |
| Allumeur (Veillou) | la mèche du lampadaire | l'allume (un toucher) | `Touch(1)` |
| Jardinier (Ramille) | l'arrosoir | arrose trois rangs (trois touchers) | `Touch(3)` |
| Facteur (Timbrelin) | une lettre | la porte à un autre Pompli (il touche celui-ci) | `Carry` vers un habitant |
| Balayeur (Houpin) | le tas de feuilles | rabat deux fois les feuilles | `Touch(2)` |
| Lavandière (Bulline) | un linge | le porte au fil (touche le fil) | `Carry` vers le fil |
| Meunier (Épautin) | son sac, puis il part | marche à ses côtés (6 s de marche cumulées) | `Accompany` |
| Horlogère (Tinteline) | la grande clé | la tient tournée (maintenir, 3 s) | `Hold` |

Les destinataires du facteur tournent sur les huit autres, dans l'ordre. On ne porte qu'une chose à la fois ; tant qu'on porte, le facteur et la lavandière saluent sans rien confier. La course reste en mémoire après avoir quitté le jeu, sans délai.

## 3. États

```
Routine --toucher à portée (1,6 m)--> Noticing (0,4 s) --> Offering --geste--> Doing --> Thanking (1,5 s) --> Routine
                                                            |  (Carry : objet pris, directement Thanking)
     Noticing/Offering/Doing --éloigné de plus de 3 m-------+--> Routine
     Offering/Doing --8 s sans progrès----------------------+--> Routine
```

- La marche avec le meunier et l'ouvrage (`Lesson`) n'ont pas de délai.
- Seul `Doing` du meunier le laisse marcher ; partout ailleurs l'habitant engagé est retenu (`holds`).
- `Wait` : bouger remet l'attente à zéro. `Hold` et `Accompany` : une pause garde l'avancée. Quitter l'abandonne.
- Livrer : toucher le destinataire (ou le fil) à portée. Il passe directement à `Thanking`.
- Un habitant retenu se tourne vers le héros (`attend`) puis se retourne seul vers son trajet à la reprise.

## 4. Mémoire

Par habitant : `count` (moments partagés) et `last` (date du dernier compté). Plus la course en cours.

- `count` augmente au plus une fois par 10 min et par habitant : on peut rejouer autant qu'on veut, sans rien à « farmer ».
- Familiarité : 0 jamais, 1 dès le premier moment, 2 à partir de 3, 3 à partir de 7. **Elle ne redescend jamais.** Pour l'instant elle ne change aucune règle ; l'art dira plus tard ce qu'elle montre (un geste, un objet posé chez lui).
- Une livraison compte pour celui qui a confié et pour celui qui reçoit.

## 5. Sauvegarde

Partie « monde » (GDD §10), texte versionné :

```
noolum-villagers 1
letters 4
met baker 3 1798300000
carry letter gardener
```

Écrite à chaque effet émis (`Took`, `Done`, `Delivered`) et au passage en arrière-plan. Écriture atomique (`.tmp` puis renommage), copie `.bak` de la précédente. Un fichier d'une version plus récente n'est jamais écrasé. L'engagement en cours n'est pas sauvé : au retour, l'habitant est à sa routine.

## 6. Accroche pour les cours

Les trois ouvrages d'`apprentissage-tranche1.md` (branche `feat/apprentissage`) se rattachent à leur habitant :

| Métier | Forme de `learn` | Ouvrage |
|---|---|---|
| Jardinier | `sequence` | pierres dans les vannes |
| Facteur | `sort` | lettres dans les boîtes |
| Allumeur | `timeline` | bannières aux lampadaires |

- Quand l'apprentissage est actif et qu'un item de cette forme est proposable, l'app lève le bit de l'habitant dans `Input::lessons`. Au geste d'acceptation, le cœur émet `Lesson { villager, shape }` à la place de la tâche ordinaire.
- L'app pose alors la `Round` de `learn`, **écrit l'essai dans le journal à la validation** (GDD §8.1), puis renvoie `Input::lesson_over`. Le cœur ne sait pas si c'est juste : la relation ne dépend jamais d'un rappel.
- S'éloigner pendant l'ouvrage le quitte sans `lesson_over` ni essai noté. L'exposition (source vue) reste à signaler à `learn` par l'app.
- Apprentissage coupé : `lessons = 0`, comportement identique.
- `pairs` n'a pas encore d'habitant. `learn` n'est pas une dépendance de `core`.

Écart à trancher : la tranche 1 dit « jamais avec eux ». Ici les ouvrages peuvent rester sans habitant ; l'accroche ne sert que s'ils en reçoivent un.

## 7. Coût (écrit avant le code)

Par image : un seul engagement, donc O(1) : une distance, un compteur ; pour une livraison ou un toucher, un accès direct par indice. Aucune allocation, rien de recalculé. Sauvegarde : O(9), seulement aux effets.

Écarté : un automate par habitant (neuf états à garder pour un seul actif) ; dévier un habitant vers le héros (casserait la garantie des trajets) ; une file de dialogues ; des quêtes avec journal ; `serde` dans `core` pour onze lignes.

## 8. Reste à faire

Après l'identité visuelle : signal « touchable », objets tendus, gestes et clips, sons, position du fil à linge, montures (non traitées), relecture du code par un autre agent (règle 4), branchement à `Walker` et à l'entrée tactile, FFI et Swift. À éprouver manette en main : portées, durées, et si l'arrêt d'un habitant en plein chemin gêne.
