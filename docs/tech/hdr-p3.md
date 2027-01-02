# Display P3 et HDR10 (code/hdr-p3)

## Sources Apple (lues le 01/01/2027)
- `developer.apple.com/documentation/metal/using-color-spaces-to-display-hdr-content` : `wantsExtendedDynamicRangeContent`, `.bgr10a2Unorm`, `CGColorSpace.itur_2100_PQ`.
- WWDC21 10161 : en PQ, 100 nits = EDR 1.0 (blanc SDR). WWDC22 10113 : iOS lit `UIScreen.potentialEDRHeadroom` / `currentEDRHeadroom` (iOS 16), sans notification ; 10 bits compactés pour PQ/HLG, flottant pour le linéaire étendu ; les flottants coûtent mémoire, bande passante et batterie.
- `quartzcore/cametallayer/edrmetadata` : sans métadonnées, aucun mappage système ; avec, mappage « coûteux en mémoire et GPU », documenté pour un format > 1.0 et un espace linéaire.
- `metal/performing-your-own-tone-mapping` : garder les valeurs sous la marge courante (page macOS).
- support.apple.com/111872 : iPhone 13, écran P3, 800 nits, crête HDR 1200 nits.

## Choix
Couche `bgr10a2Unorm` + `itur_2100_PQ`, courbe faite par le jeu, **pas** de `CAEDRMetadata` (HDR10 = PQ 10 bits BT.2020 ; les métadonnées ajouteraient une passe système).
MSAA (résolu avant) et MetalFX (`rgba16Float` linéaire, avant la courbe) : inchangés. Seule la dernière passe change. Écran sans EDR ou simulateur : chemin SDR actuel, au bit près.

Écartés : `rgba16Float` P3 linéaire étendu (4 o/px de plus : +12 Mo par image présentable, environ +1,4 Go/s à 60 images/s avec la composition) ; `bgr10_xr_srgb` (marge de 1,6 seulement) ; espace de travail P3 dans toute la scène (une matrice par texture et couleur, aucun gain, les sources sont en sRGB).

## Algorithme (dernière passe)
1. `p = M(sRGB→P3) · scène` : une couleur P3 hors sRGB (composantes négatives en `float16`) reste entière.
2. La table 48³ du chemin SDR (axes sRGB), puis `M` : dans sRGB, au bit près la même couleur (aucune saturation ajoutée) ; la part négative en sRGB, que la table ignore, suit la courbe. (Une seconde table à axes P3 donnait jusqu'à 10 pas sRGB 8 bits d'écart par interpolation.)
3. Poids `w = smoothstep(log2 1,5 ; log2 5 ; log2 max(scène))`, nul pour ce qui n'est pas une lumière. Dans le shader : luminance × `1 + (H−1)·w`.
4. `H` = marge courante bornée à [1,2 ; 3], 1 si l'état thermique est sérieux, variation progressive.
5. Vignettage, matrice P3→2020, PQ (`nits = 100 × valeur`), tramage sur 10 bits.

## Coût (écrit avant le code ; non mesuré sur iPhone)
- Mémoire : 0 octet de plus (4 o/px comme aujourd'hui ; la même table de 442 Ko). Un état de rendu de plus.
- Bande passante : inchangée.
- GPU, par pixel de sortie (2,96 Mpx) : 4 produits matrice 3×3, 1 `log2`, 1 `smoothstep`, 6 `pow` en 32 bits. Estimé 0,2 à 0,6 ms.
- Démarrage : table cuite une fois, comme avant ; un état de rendu compilé à la première image HDR. CPU par image : une lecture de marge.
- Batterie, chaleur : le GPU compte peu ; l'écran consomme plus sur les zones plus lumineuses (lumières, petites surfaces). Coupé en état thermique sérieux.

## Ce qui gagne réellement
- **Gamme : aucune couleur actuelle du jeu ne sort de sRGB.** Textures (ASTC sRGB), sommets et palettes (8 bits sRGB), lumières et ciel (constantes sRGB positives), interface, démarrage : le rendu de chaque couleur est le même qu'avant. Les étiqueter P3 n'aurait fait que les sursaturer.
- Le pipeline, lui, porte maintenant toute la gamme P3 jusqu'à l'écran : une couleur écrite hors sRGB (`inverse(M) · p3`, composante négative en `float16`) n'est plus coupée. Choisir ces couleurs (lanternes, fleurs, effets) est une décision d'art, à faire ensuite. Passage de valeurs négatives par MetalFX : à vérifier sur iPhone.
- **Luminosité (HDR)** : tout pixel de scène > 1,5 monte jusqu'à 3 fois le blanc SDR (fenêtres, lanternes, lampes, reflets du soleil, bords de nuages très éclairés). Le reste est identique.

## À vérifier sur iPhone 13
Blanc SDR identique avant/après (100 nits PQ = EDR 1.0 est dit par WWDC21, pas vérifié sur iOS actuel) ; marge réellement accordée ; coût de la passe « final » ; crépuscule ; valeurs négatives dans MetalFX ; captures et enregistrement d'écran.

## Fusion
`Scene.metal` : un seul bloc ajouté après `screen_fragment` (plus `sharpened()` sorti de celle-ci). Aucun ciel, matériau ni couleur touché. `Renderer.swift` : passe finale et deux propriétés. `GameViewController.swift` : couche, marge et sa ligne dans le panneau. `RenderTests.swift` : deux tests de la passe HDR.

**Retiré de la 0.28** : HDR10 (`testHDRPassShowsTheSDRColours`, `testHDRTargetKeepsThePicture` en échec, run 53244840085) ; cause non établie.
