# Personnages de noolum

Héros provisoire, habitants (créatures, `docs/design/habitants.md`) et animaux. Tout est reconstruit par script, sans source tierce ; **aucun binaire dans git** (`build/` est ignoré).

```
pip install numpy pillow scipy scikit-image fast-simplification meshoptimizer      # aperçus : moderngl==5.12.0 glcontext
python3 art/characters/hero.py                                       # build/hero.glb, build/hero_lod1.glb
xvfb-run -a python3 art/characters/residents.py                              # build/res_*.glb et res_*_lod1..5.glb
python3 art/characters/animals.py                                    # build/animal_*.glb et animal_*_lod1.glb
python3 art/characters/wild.py                                       # build/animal_{rabbit,deer}*.glb (forêt, docs/design/carte.md)
xvfb-run -a python3 art/characters/board.py DOSSIER                  # planches des habitants
xvfb-run -a python3 art/characters/preview.py out.png hero.glb:idle:0:30
```

## Format (indépendant du moteur) : glTF 2.0 binaire

- Mètres, +Y vers le haut, le personnage regarde +Z, pieds à y = 0. Triangles indexés.
- Un squelette par fichier, parents avant enfants. **Tous les os ont une rotation de repos identité** ; la matrice inverse de liaison est une pure translation.
- `JOINTS_0` (u16) et `WEIGHTS_0` (f32), 4 influences de somme 1.
- `COLOR_0` (RGBA8 normalisé, **linéaire**) multiplie `baseColorFactor` et la texture éventuelle.
- Clips = `animations` glTF : rotations locales (quaternions xyzw) et translations, interpolation linéaire, 30 clés/s. Les clips cycliques bouclent (dernière clé = première).
- `asset.extras` : taille, vitesses de référence des clips de marche et de course (cadence = vitesse réelle / vitesse de référence).

## Héros provisoire (`hero.py`)

Mascotte blanche debout d'environ 0,43 m ; les pattes et le corps sont une seule surface. En attendant le Pompli définitif (l'idée de forme vient de `art/blender/pompli_v6_shape.py`).

- Os : `root`, `body`, `head`, `leg.L`, `foot.L`, `leg.R`, `foot.R`. Clips : `idle` 3 s, `walk` 0,72 s, `run` 0,46 s, `jump` 1 s. La hauteur du saut est portée par `root` : le moteur peut l'ignorer et piloter sa propre trajectoire.
- Fourrure : **mèches opaques en triangles** (5 sommets, 3 triangles, sans texture ni alpha, donc sans surcoût de recouvrement transparent). Matériau double face, normale = celle de la peau. `TEXCOORD_0.u` = 0 à la racine, 1 à la pointe (poids du vent dans le vertex shader), `.v` = phase aléatoire. Le vent n'est pas cuit dans les clips.
- Budget : `hero.glb` 48 182 triangles (peau 4 200, environ 14 300 mèches, yeux) ; `hero_lod1.glb` 12 001 triangles. Coût sur iPhone **non mesuré**.
- Nœud `glints` : reflets des yeux, à rendre sans éclairage.

## Habitants (`residents.py`)

Neuf créatures originales modélisées et animées par code (`residents.py` ; vêtements, mains et objets dans `outfit.py`). 0,50 à 1,10 m ; proche 8 800 à 14 900 triangles, niveau le plus lointain 1 500 à 4 700 (dérivés du proche, `lod.py` ; écart mesuré par `lod_diff.py`) ; 16 à 21 os.

- Clips : `idle` 4 s, `walk` (sur place, `walk_speed_mps` = vitesse du pied d'appui), `work` 3 s, `tend` 4 s.
- Bras et jambes résolus par cinématique inverse à la construction ; l'objet tenu suit l'os de la main.
- Routines et trajets : `scripts/bake_routines.py`, à relancer si le village change.

## Animaux (`animals.py`)

Chat et chien : 23 os, `idle`, `walk`, `run`, `sit` (1,2 s, à jouer une fois puis tenir). Canard colvert : 11 os, `idle`, `walk`, `peck`. Pelage en mèches comme le héros ; `fur_whiskers` = moustaches. Chacun a un niveau lointain.

## Réalisme atteint

Niveau jeu stylisé : silhouettes et occupations lisibles, pas photoréaliste de près (matières unies, doigts simples, visages figés). Les aperçus viennent de `preview.py` (OpenGL logiciel), pas du moteur Metal ; rien n'est mesuré sur iPhone.
