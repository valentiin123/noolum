# 0.28.0 : réunion (02/01/2027)

Réunis : `code/sans-objectifs` (sans `code/nage`), `release/028-lumiere` (`night: game.night()`), `code/demarrage`, `code/posture`, `code/maisons`, `docs/readme`, son v2 et mixage `audio-01` (session `.ambient` gardée).

- Retiré : HDR10 (et sa chaîne P3), deux tests Metal en échec (`hdr-p3.md`).
- Références réenregistrées (changement voulu : ombres, lumière, murs), part de pixels changés : iphone 13,5 %, ipad 12,9 %, square 13,3 %, lake 4,1 %, tree 3,9 %, meadow 2,8 %. `iphone_t20` identique.
- `shaders-baseline` avancé à la 0.28 après examen des images avant/après.
- Son : niveaux dans `son.md`, rien d'écouté.
- Limites : rien essayé sur iPhone (son, ombres, chauffe, cadence) ; nuit peu marquée sur le village (sol et façades restent chauds) ; le code du son ajouté à l'intégration n'a pas eu de relecture indépendante.

## Livraison

- `lueur:04-builds/noolum-0.28.0-52230e3-unsigned.ipa`, dSYM dans `lueur:06-sauvegardes/dsym/`. Run CI 53264158594 : vert (14 tests Metal, core, ffi, robot).
- Simulateur : musique en lecture (journal, 4 pistes) ; démarrage : mot « noolum » et sortie en fondu vus sur iPhone, mouvement de l'animation non observé.
