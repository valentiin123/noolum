# Sprint et réactions de Pompli (retour du 27/12)

Code : `core/src/reactions.rs` (choix), `core/src/pompli.rs` (poses), `core/src/touch.rs` et `core/src/player.rs` (sprint).

## Situation -> réaction

Règle : **aucune réaction sans cause**. Restent hors table les clignements et la respiration.

| Situation | Déclencheur exact | Réaction | Priorité | Délai | Non-répétition |
|---|---|---|---|---|---|
| Grande chute | réception 2,5 m ou plus sous l'appel | peur | 9 | 0,15 s | 6 s |
| Choc contre un mur | élan de plus de 3 m/s arrêté net au sol | moue triste (« aïe ») | 8 | 0 | 5 s |
| Chute | réception de 1,2 à 2,5 m sous l'appel | surprise | 8 | 0,15 s | 6 s |
| Pousse contre un mur | stick poussé sans avancer | effort, tant qu'il pousse | 7 | 0,35 s | aucune |
| Saut haut | sommet 1 m ou plus au-dessus de l'appel, sans chute | joie | 4 | 0,1 s | 20 s |
| Eau | les pieds passent sous la surface | rire | 4 | 0,1 s | 30 s |
| Habitant proche | un habitant entre à moins de 1,6 m | gêne | 3 | 0,4 s | 45 s par habitant, 12 s entre deux |
| Porte | passage de dehors à dedans | curiosité | 2 | 0,3 s | 40 s |
| Nuit | tombée de la nuit | curiosité | 2 | 1 s | 10 min |
| Longue inactivité (rare) | 45 s sans bouger ni sauter | sommeil, jusqu'au réveil | 1 | 45 s | une fois par arrêt |

**Nuit : pas encore déclenchée.** Le jeu n'a pas de cycle jour/nuit (soleil fixe). La situation est codée et testée ; il suffira d'appeler `notice(Situation::Night)`.

## Arbitrage
- Une seule réaction jouée et une seule en attente. En attente, la priorité égale ou supérieure remplace.
- Une réaction n'est coupée que par une priorité strictement supérieure ; l'autre attend, puis est abandonnée 1,5 s après son délai. La coupée s'efface en 0,2 s.
- Le délai de non-répétition part quand la réaction est jouée, pas quand la situation est vue.
- En l'air : un saut coupe la réaction ; les attentes patientent jusqu'au sol.
- En mouvement : la réaction passe par le visage et la lumière, le corps et les pieds gardent la marche. Bouger réveille (surprise).
- Première image et téléportation : rien (on n'« entre » pas dans ce où l'on apparaît).

## Sprint sans bouton
- Le pouce gauche tire le stick **au-delà de sa course** : à 1,7 fois (94 points) on sprinte, on revient à la course sous 1,35 fois. Remplace l'accélération cachée après 1,5 s en ligne droite.
- 1,6 x la vitesse de course (6,7 m/s) ; 14 m/s² jusqu'à la course, puis la vitesse (sa longueur seule) monte à 6 m/s² (environ 0,4 s) ; on tourne comme à la course ; freinage inchangé. L'eau ralentit.
- Animation au-delà de la course : buste penché, bras en arrière, poils couchés, yeux décidés, pieds levés plus haut. Les appuis restent ancrés au sol.
- Caméra : recul jusqu'à 4,9 m (4,0 à l'arrêt) et champ élargi de 4 degrés dehors (`camera-mouvement.md`), en fondu.

## Coût par image
Choix : une comparaison par situation, tableaux fixes, `O(1)`, aucune allocation. Habitant proche : `O(acteurs)` distances. Pose de sprint : un mélange de 48 nombres, seulement quand il sprinte. Écarté : file d'événements dynamique (allocation), recherche spatiale (moins de 20 acteurs).
