# Posture de marche et de course de Pompli (audit-05, point 1)

## Algorithme
Cisaillement horizontal de la pose au repos, dans `pompli_deform` (-Y : l'avant),
`h = z/H`, `u = clamp((h - 0,12) / 0,88, 0, 1)` :
`y += -BOW * 16u²(1-u)² + TRAIL * u²(3-2u) - PUSH * s(h) * f(y)`.
`s` monte de h = 0,12 à 0,42, reste plate jusqu'à 0,62 (visage droit), puis
redescend à la moitié au sommet. `f` vaut 1 devant et 0,25 derrière
(y = -0,02 à 0,12) : le ventre se remplit au lieu de creuser le dos ; le volume
n'est donc plus conservé à la course. Rien sous h = 0,12 (pieds). La normale
reçoit la transposée inverse (`y` étiré, puis `n.z -= n.y * dy/dz`). Les mèches
penchent avec la peau en marche ; avec PUSH, de moins en moins (poil du front).

| Allure | BOW | TRAIL | PUSH |
|---|---|---|---|
| marche | 0,045 | 0,028 | 0 |
| course | 0 | 0,020 | 0,085 |
| sprint | 0 | 0,026 | 0,110 |

`LEAN_Y` nul à ces allures. `TRAIL` passe par un 10e ressort (2,8 Hz,
amortissement 0,55), cible `TRAIL + 0,002 × accélération avant`, bornée à
0..0,04. Héros seul : les habitants gardent leur penché.

Transport : `arms[0][1].w` (BOW), `arms[0][2].w` (TRAIL), `arms[1][0].w` (PUSH),
libres. `lod.zw`, proposé par l'audit, est pris par les habitants.

## Coût
Processeur : un ressort de plus (240 pas/s), O(1), aucune allocation.
GPU : une dizaine d'opérations par appel de déformation (peau, visage,
mèches), O(sommets) ; 0 triangle, 0 mémoire, `Uniform` de même taille.
Non mesuré sur iPhone.

## Écarté
Squelette ou maillages par allure (mémoire) ; rotation par tranches (volume
non conservé, sinus par sommet) ; poids `(z/H)²` actuel (la tête plonge).
