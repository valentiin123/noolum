# Sans objectifs, habitants plus lumineux (01/01/2027)

## Retrait
Lueurs, veilleuses, collecte, leur sauvegarde, la mise en scène des habitants qui les montraient, et `interactions.rs` (courses et leçons, jamais branché). Restent : habitants, métiers, trajets, couleurs, lampes, halos, vitres, sons et thèmes. Le thème de nuit attend l'heure du jour (`sound::Scene::night`, 0 pour l'instant).
Coût retiré : une mise à jour `O(24 + 8)` par image, un pipeline et un appel de dessin additif.

## Luminosité (`pompli_brighter`, `engine/Shaders/Scene.metal`)
`c' = c * (1 + 0,40 * max(0, 1 - max(c) / 0,95))`, sur les seuls habitants.
- Même facteur sur les trois canaux : rapports entre canaux inchangés avant la courbe d'affichage.
- Croissante (pente au moins 0,6) et `max(c') <= 0,95` si `max(c) < 0,95` ; au-delà, identité. Aucune zone claire n'est poussée plus haut.
- Coût : `O(1)`, trois `max`, une division par constante, quatre multiplications, par pixel d'habitant. Aucune texture, aucune allocation.
- Écarté : monter les albédos (écrête Mielle, casse le contrôle contre le JSON) ; monter `VILLAGER_GLOW` (teinte chaude, inégal selon l'angle) ; gain constant (brûle les zones claires).

Non mesuré : GPU et chauffe sur iPhone. Couleur à juger sur images Metal.
