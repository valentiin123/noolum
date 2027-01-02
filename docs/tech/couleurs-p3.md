# Couleurs P3 : lanternes et fleurs (validées le 02/01)

Simulation et table : Drive `08-creations/couleurs-p3/`. Validés : lanternes et fleurs seulement.
Choisi ensuite (02/01) : habitants +30 % (`pompli_final`, `coat.w` 1). Halo, flaque et Pompli inchangés.

Algorithme : le gain porte sur la couleur affichée, pas sur la scène (dans l'épaule de la courbe neutre, ×1,3 sur la
scène délavait les pelages). `T` = courbe neutre : sortie = `T⁻¹(g·T(c))`, `g = min(1,3 ; 0,94 / max T(c))`, au moins 1.
Les trois canaux affichés ont le même facteur (teinte, saturation gardées) ; rien ne brûle et la scène reste sous 1,5
(pas d'éclat HDR). Coût : O(1) par pixel d'habitant (deux courbes en analytique, une racine), non mesuré sur iPhone.
Écartés : masque dans la passe d'écran (un canal de plus), facteur plus fort sur la scène (délave davantage).
Exact avec la courbe « neutre » (défaut) ; approché avec ACES et AgX du panneau.

Mesure Metal (run 53338200702, ratio médian de luminance affichée par pixel d'habitant, contre sans gain) : avant
1,20 à 1,32, après 1,20 à 1,30 ; écart de chromaticité avant 0,006 à 0,033, après 0,002. La luminance n'était donc pas
écrasée : +30 % de lumière fait environ +12 % en valeurs d'écran, comme sur l'image validée. Les pixels clairs restent
sous 1,3 (plafond 0,94). Aperçu : Drive `08-creations/couleurs-p3/integre/habitants-metal-avant-apres.png`.

Contrôle : `testVillagerGainKeepsHueAndHero` (échoue sur l'ancien shader),
`coat_w_is_zero_for_the_hero_and_one_for_each_villager`.

Non appliqués : feuillage, eau, ciel, Pompli. Pelages inchangés.

| Élément | Traitement (`Scene.metal`) | Coût |
|---|---|---|
| vitres, reflet de lampe, nénuphars, pétales au sol et du pré | constantes de la table, sRGB linéaire étendu | nul |
| verres des lampes et bocaux chauds | `purer`, pureté ×1,4 au moins | quelques opérations par pixel de verre |
| fleurs du cœur (espèces 5 à 8) | `vivid` | idem, par pixel de plante fleurie |
| fleurs du village (atlas, rangée 1 et case 15 : copie de la feuille pour les pétales et les cœurs) | `vivid` | idem |
| chélidoine, pissenlit (`box.low.w`, `Nature.swift`) | `vivid` | un test par pixel de feuillage scanné |

- `purer` garde la luminance ; la teinte est gardée à peu près (RVB linéaire, pas OKLab comme la simulation).
- `vivid` ne touche ni blanc, ni crème, ni vert. Rien de recuit, aucune mémoire ajoutée. Coût GPU non mesuré.
- Les lanternes des habitants et les lueurs à ramasser de la table n'existent plus (`glow.rs` retiré) : rien à appliquer.
- SDR : la passe d'écran coupe les composantes négatives ; seuls les éléments ci-dessus changent.
- Non vérifié : MetalFX avec composantes négatives, rendu sur iPhone.

## Test HDR

`testHDRTargetKeepsThePicture` échouait à cause du P3 : sans le terme P3 du shader, 3 pixels s'écartent au lieu de
1174. Ramener l'image HDR en sRGB ne suffit pas (1122 pixels) : une composante négative, coupée en SDR, change aussi
la couleur affichée à l'intérieur de sRGB après la courbe. Le test lit donc la scène : même plafond (329) sur les
pixels de couleur sRGB ; les pixels P3 doivent différer (plus de 329) et rester sous 2 % de l'image.
