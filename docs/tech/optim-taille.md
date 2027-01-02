# Taille de l'application et mémoire, sans perte (branche `perf/taille`)

Base : `origin/main` 8a6f25d, IPA 0.15.0 (116,46 Mo compressés, 119,49 Mo installés). Mo = 10⁶ octets.

## Mesuré : contenu de l'IPA (installé / dans le zip)
| Fichier | installé | zip |
|---|---|---|
| nature.nnat | 73,72 | 72,33 |
| village.nvil | 25,94 | 25,83 |
| characters.nchr | 9,16 | 9,15 |
| Assets.car | 8,17 | 8,13 |
| exécutable noolum | 1,88 | 0,73 |
| metallib, icônes, reste | 0,62 | 0,30 |

- Assets.car : image de lancement 2532×1170 5,11 ; icône 1024 2,45 ; le reste 0,6.
- nature.nnat : 34,6 Mo de blocs ASTC sont rangés tels quels (`STORED`, gain zstd sous 10 %).
- Exécutable : 0,58 Mo de table de symboles (221 552 o + 356 560 o de chaînes).
- Doublons : aucune couche de texture identique (nature, village, personnages, octets ASTC comparés) ; aucun sommet
  inutilisé ; maillages identiques 0,04 Mo ; sommets identiques dans un maillage du village : 22 012 (0,6 Mo).

## Fait
| Changement | Gain | Statut |
|---|---|---|
| (annulé, voir Relecture) `WORTH` 0,9 → 0,98 : les blocs ASTC qui gagnent au moins 2 % passent en zstd (même décodeur, même format) | voir Résultats | mesuré ci-dessous |
| `STRIP` de l'exécutable à la construction | ≈ 0,5 Mo installé | estimé (table des symboles), Xcode non lancé |
| `ASSETCATALOG_COMPILER_OPTIMIZATION: space` (compression sans perte plus forte d'actool) | 0 à 1,5 Mo | estimé, **non vérifié** |

Coût du premier : une décompression zstd de plus au chargement pour ces segments (rien par image).
Aucun code n'utilise `callStackSymbols` ni `backtrace` : le retrait des symboles ne change pas le journal.
Un rapport de plantage iOS ne sera plus symbolisé sans le dSYM.

## Écarté
- Filtre de sommets : sur 4,2 Mo du village, filtre actuel 894 ko, delta 32 bits 1 024, XOR 959, plans seuls 957.
- `zstd --ultra -22` : 0,1 % sur le même échantillon. Plans d'octets ASTC : moins bons ou +1 % sur l'albédo.
- LZMA : autre décodeur et chargement plus lent (non mesuré).
- Profondeur d'ombre 16 bits, cible `rg11b10`, autres formats de sommet : perte de précision.
- Deux images de drawable au lieu de trois, tampon d'herbe unique pour les 3 images en vol : risque sur la cadence.
- Dédoublonnage des sommets : 0,6 Mo de mémoire, mais renumérote les plages du village ; pas rentable.

## Mémoire : aucun gain sûr trouvé
Les grosses allocations sont utiles et déjà décodées directement vers Metal. Par le code (Mo, estimés sauf textures) :
textures nature 102, sommets et indices du village 64, personnages 20 (décodé), textures du village 12, deux ombres
2048² 32 bits 34, ciel 2048×512 RGBA16F 11, cibles de rendu et drawables ≈ 80 (dépend de l'écran et du palier).
La somme reste sous les 501–617 Mo relevés : **le reste n'est pas expliqué** sans iPhone.

Pistes, à mesurer sur appareil avant de coder :
1. Noter `device.currentAllocatedSize` à chaque étape de préparation et après une minute de jeu.
2. Herbe : une cellule pleine fait 243 ko (12 160 brins × 20 o) et le cache ne purge qu'au-delà de 600 cellules
   (pire cas théorique ≈ 145 Mo). Plafonner en octets coûterait du re-semis au retour : mesurer d'abord.
3. Herbe : `bladeStates` = brins × 56 o × 1,25 × 3 tampons (300 000 brins → 63 Mo, nombre de brins non relevé).

## Résultats (paquets refaits depuis l'IPA 0.15.0, sur le VPS)
| Paquet | avant | après | gain |
|---|---|---|---|
| nature.nnat | 73 719 206 | 71 449 726 | 2 269 480 |
| village.nvil | 25 943 270 | 25 780 624 | 162 646 |
| characters.nchr | 9 155 843 | 9 155 843 | 0 |

Gain mesuré : 2,43 Mo installés sur les fichiers. Effet sur l'IPA compressée non mesuré (elle recompressait déjà un peu ces blocs).

Identité (SHA-256 du fichier décodé, ancien paquet = nouveau) :
- nature `aa8a6b43a212f399328a30e1769c28d3afdd86827fd794c66a0c259ea9510ca0`
- village `31862c338e6128dd5cd017ff1c69bb5525730fffc9a1beeff8f8e30869b7d404`
- personnages `31c7b73c736970041fc8efb7a5181974f8a2f7b9a1a71b56ab0a53027b71ab3f`

`scatter … check` : 1400 morceaux nature et 396 village égaux.

**Coût au chargement** : décodage de nature, 8 passes, médiane 52 → 72 ms (VPS, charge 8 à 15) ; village non
comparé. Non mesuré sur iPhone ; la nature est décodée en parallèle d'autres préparations, l'effet sur le
démarrage peut être moindre. Pour revenir en arrière : `WORTH = 0.9`.

À vérifier à la prochaine construction : taille de `Assets.car` et de l'exécutable, compilation avec `STRIP`,
démarrage (ms) et mémoire sur iPhone. La clé du cache CI suit `pack_assets.py` : la nature et le village sont recuits.

## Relecture et décision (25/12, `perf/reunion`)
- `WORTH` remis à **0,9**. Refait sur VPS (charge 16 à 22) : paquets décodés identiques octet pour octet, nature −2,27 Mo,
  mais CPU de décodage 131 → 193 ms (médiane de 12 lancements de 5 décodages) ; village −0,16 Mo, 171 → 176 ms.
  Le démarrage instantané passe avant 2,4 Mo. Temps mur trop bruité pour conclure ; rien mesuré sur iPhone.
- `STRIP` gardé, avec dSYM : `engine.yml` vérifie son UUID, le zippe et le garde 90 jours (artefact `dsym`).
  Au-delà, le conserver avec l'IPA livrée. **Ni Xcode ni CI lancés** : gain et dSYM non vérifiés.
