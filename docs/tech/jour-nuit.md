# Jour et nuit (branche code/jour-nuit)

Première tranche : table des moments, ciel, soleil. Swift et Metal **non compilés**, rien mesuré sur iPhone.

## Algorithme et coût

- Horloge (`core/src/daytime.rs`) : journée de 24 min (`day_minutes`, 0 = arrêtée), départ au crépuscule (`start_hour` < 0). L'heure avance par minutes de jeu entières : 1 s, 0,25° de soleil.
- Table : 14 clés, une recherche et une interpolation par image sur le CPU, sans allocation. La clé 18 h 02 reprend les nombres d'avant.
- Shaders : les constantes de lumière sont multipliées par `tintSun`, `tintSky`, `disc` (rapports au crépuscule, tous à 1 à cette heure). Quelques multiplications par pixel.
- Lune : elle prend la passe d'ombre de 19 h 18 à 4 h 42, quand la lumière directe est nulle. Lumière jamais sous 2° de hauteur.
- Ciel (`SkyCycle.swift`) : trois panoramas. Un ciel toutes les 8 s, cuit en 64 tuiles, fondu en 32 pas avec leurs mips. Lecture par pixel inchangée. Mémoire **+22 Mo** (calculé).
- Écartés : ciel recuit d'un coup (à-coup), lecture de deux panoramas par pixel (coût sur tout le ciel et la brume).

## Son (audit-09)

Le thème du soir suit l'heure (`daytime::nightness` : monte de 18 h 30 à 19 h 54, redescend de 4 h 42 à 5 h 54), plus les lueurs. À la fusion avec `code/sans-objectifs`, dans `core/ffi/src/sound.rs`, garder leur version et remplacer `night: 0.0,` par `night: game.night(),` (leur champ `evening` s'appelle `night`). `Game::night()` et `daytime::nightness` viennent de cette branche.

## Avant / après attendu

| Poste | Avant | Après (estimé, non mesuré) |
|---|---|---|
| Carte d'ombre proche | si l'empreinte change | au moins une fois par seconde |
| Carte d'ombre lointaine | si l'empreinte change | au moins une fois par seconde |
| Ciel | une cuisson au lancement | deux au lancement, puis 1/64 par image au plus et jusqu'à 32 mélanges 2048×512 par 8 s |
| Mémoire | 11 Mo de ciel | 33 Mo |

## Reste à faire

1. Compiler (CI), `testSameAsBaselineShaders` (à `day_minutes = 0`), captures Metal à plusieurs heures.
2. Lampes, fenêtres, halos et reflets de lampes selon l'heure (aujourd'hui allumés tout le temps).
3. Rebond précalculé par direction du soleil (`bake_light.py` cuit toujours pour le crépuscule ; ici il est seulement teinté).
4. Fondu entre deux cartes d'ombre (aujourd'hui un pas de 0,25° par seconde).
5. Lune texturée, étoiles.
6. La dérive des nuages tourne tout le panorama : la lueur s'écarte du disque (défaut antérieur, plus gênant avec un soleil mobile).
7. Mesures sur iPhone 13 (ombres, tuiles, mélange, lancement), puis relecture par un autre agent.
8. Réglage des couleurs à l'œil avec Valentin.
