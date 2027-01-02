# release/028-lumiere : notes pour l'intégrateur

- `code/jour-nuit` (2f74592), `relecture/hdr-p3` (e3b0d03) et `code/ombres` (dfb4dd6) réunis.
- Une fois `code/sans-objectifs` réuni : dans `core/ffi/src/sound.rs`, garder leur version et passer `night: game.night(),`.
- Corrigé à la relecture : une accolade dans un commentaire (`SkyCycle.swift`), l'argument `u` manquant
  d'`indoor_light` (personnages dedans), les ombres des mobiles et leur pose hors champ qui restaient
  sur le soleil du crépuscule (`mobile_box`, `shadow_seen`).
- Swift : syntaxe seule vérifiée (`swiftc -parse`, Linux). Types Swift et Metal **non compilés**.
- HDR : seuils inchangés. Estimation : le pic d'une surface claire au soleil ne dépasse à aucun moment
  celui du crépuscule (2,5 en lumière de scène, soit environ ×1,8 à marge 3, déjà vrai avant le cycle).

## Verdict : livrable à l'intégrateur

- core : 207 réussis, 0 échec, 1 ignoré ; ffi : 5 réussis, 0 échec.
- Restent : compilation Swift et Metal, images de référence, mesures sur iPhone. Pas de quoi livrer une IPA avant.

## Changement de test (validé)

- Cause : `shadow_key` inclut la matrice de lumière et le soleil avance chaque seconde ; à l'arrêt, les deux cartes
  sont redessinées. Même échec sur `code/jour-nuit` seule (2f74592).
- `shadows_are_drawn_again_only_when_something_moved` : temps arrêté (`day_minutes = 0`). Assertions inchangées.
- Ajouté : `a_moving_sun_draws_each_shadow_map_at_most_once_a_second` (10 s à l'arrêt, au plus un redessin par
  seconde et par carte, au moins un en tout). En forçant un redessin à chaque image (essai non commité), il échoue :
  « second 0: 60 near, 60 far ».
- Coût à l'arrêt (temps iPhone de la capture 0.14.0, `optim-pixels.md`, non remesuré) : proche 0,44 à 0,53 ms et
  lointaine 0,50 à 0,54 ms par passe, une fois par seconde chacune : environ 1 ms de GPU par seconde, soit 0,1 %
  du temps et 0,016 à 0,018 ms par image à 60 images/s ; pointe d'environ +1 ms sur une image. Soleil haut, lune,
  CPU et chauffe : non mesurés.
