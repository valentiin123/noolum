> 01/01/2027 : les parties sur l'apprentissage, les porteurs de savoir, l'éveil et la priorité à la pensée sont abandonnées (`docs/02-feuille-de-route.md`).

# Direction musicale et sonore

> **Périmé en partie (01/01/2027).** L'objectif d'apprentissage est abandonné : les passages qui s'y rapportent ne s'appliquent plus. Voir la [feuille de route](../02-feuille-de-route.md). Texte conservé pour l'historique.

État au 24/12/2026. **Aucun audio généré, aucun crédit dépensé, rien mesuré sur iPhone.** Les choix sont des propositions à prototyper. Les numéros [n] renvoient aux sources en fin de document (pages ouvertes pendant la rédaction).

## 1. Intentions

**Le jeu d'abord** (précisions de Valentin du 24/12, fin du cahier des charges) : la musique et les sons appartiennent à l'univers et sont complets sans aucun cours. L'apprentissage est une couche activable ; désactivé, rien ne manque à l'oreille. Le jeu est **noolum** ; son héros, **Pompli**, est un petit être à fourrure blanche (ni peluche ni doudou). Les porteurs de savoir sont les **Lumis**. Les sept régions de la direction artistique font foi.

1. Un motif qu'on fredonne, pas une boucle qu'on subit.
2. **Le monde s'entend** : un lieu éveillé sonne plus riche, un lieu endormi plus nu. Jamais dissonante, anxiogène ou punitive.
3. **Le son s'efface devant la pensée** : au moment de lire ou de se rappeler, il se tait ou presque.
4. Le jeu reste entièrement jouable sans son ni vibration [6] : aucune information ne passe par l'audio seul.

Couleur : « conte à la veillée ». Bois, lames (marimba, kalimba, célesta), cordes pincées, harmonium ou nappe douce, petites percussions à la main. Pas d'orchestre épique, pas de chiptune, **pas de paroles**, pas de chœur articulé.

## 2. Musique

### 2.1 Le motif principal

Proposition à composer et écouter : en ré pentatonique majeur, **ré – fa♯ – la – mi** (montant, la neuvième reste suspendue). Au réveil d'un Grand Vent, il se résout **– ré**. Quatre à cinq notes, chantables, présentes dans :

- le premier son du lancement (le jeu démarre sans écran d'accueil) ;
- le thème du Creux, en entier ;
- chaque thème de région, en variation (instrument, registre, rythme) ;
- les stingers de réveil, sous forme de fragments.

La mémorisation du motif vient de sa rareté et de ses retours, pas d'une diffusion continue.

### 2.2 Thèmes par région

Les thèmes viennent de la géographie du monde, jamais des matières des cours. Un thème par région de la direction artistique ; chacun garde une graine stable (instrument soliste, transposition proche, ambiance). Instruments : propositions à écouter.

| Id | Région | Couleur sonore |
|---|---|---|
| `hearth` | Le Creux (départ) | motif complet, kalimba, nappe chaude |
| `grass` | Hautes herbes | bois, marimba, flûte en bois |
| `frost` | Pentes givrées | célesta, cloches douces, balancement ternaire de glisse |
| `spires` | Aiguilles | cordes tenues, harmoniques, beaucoup d'air |
| `mirror_marsh` | Marais-miroirs | clarinette douce, gouttes, pulsation lente |
| `mushroom_wood` | Bois creux | lames graves, réverbération |
| `sail_coast` | Côte aux voiles | cordes pincées, percussions à main |

Les essais `mus_foyer_*` et `amb_foyer_*` (`../tech/audio-essais.md`) correspondent à `hearth`.

Gabarit commun : **80 BPM, 4/4, 32 mesures = 96,0 s**, tonalités voisines (ré, sol, la, si mineur). La variation ternaire de `frost` se fait à l'intérieur du temps, sans changer le BPM.

### 2.3 Couches adaptatives

Quatre stems par thème, même longueur à l'échantillon près, même BPM :

| Stem | Contenu | Quand |
|---|---|---|
| `bed` | nappe, basse | toujours, si la musique joue |
| `harmony` | accords, arpèges rares | éveil du lieu ≥ ~0,35 |
| `melody` | thème et variations | ≥ ~0,65, et par intermittence |
| `pulse` | percussions légères | déplacement rapide, moment actif |

L'« éveil » est une valeur de 0 à 1 fournie par le jeu :

Il suit le jeu seul (exploration, découvertes, Grand Vent réveillé), de la même façon avec ou sans apprentissage, et ne redescend jamais. La mémoire n'y entre pas : l'oubli (R de FSRS) ne change que la signature et l'état du Lumi concerné, jamais la musique du lieu.

Seuils à régler au jeu, avec hystérésis et rampes de 2 à 4 s. Un lieu jamais visité reçoit un éveil par défaut confortable : il ne doit pas sonner pauvre.

### 2.4 Ne pas fatiguer

- **Le silence fait partie de la partition** : 2 à 4 min de musique, puis 1 à 3 min d'ambiance seule, avec reprise sur événement (découverte, réveil).
- La mélodie se retire une boucle sur deux ; deux variantes de mélodie à terme.
- Pas de relance immédiate du même thème après un aller-retour de frontière (délai ~60 s).
- Musique sous les effets, sans mélodie aiguë continue ; pas de montée dramatique en boucle.

Ces durées sont des réglages d'auteur, **pas des résultats de recherche**. La répétition n'est pas forcément nocive : dans une étude, l'appréciation a augmenté sur 28 écoutes en quatre semaines [14], mais ce n'est pas la même chose qu'une heure de boucle dans un jeu. À vérifier par des sessions de 30 à 60 min avec Valentin.

## 3. Son et mémorisation : ce qu'on peut honnêtement dire

Cette section ne concerne que l'apprentissage activé, sauf la règle de communication.

**La musique n'est pas un outil pour apprendre.** C'est un outil pour avoir envie de jouer, qui ne doit pas gêner.

| Constat | Portée et limite | Conséquence |
|---|---|---|
| Méta-analyse de 65 études sur la lecture : bruit, parole et musique nuisent un peu à la compréhension (musique g ≈ −0,19). La musique avec paroles distrait plus que sans paroles (écart g ≈ −0,19), autant que la parole intelligible [7] | Lecture seulement | Aucune parole ; silence sur les écrans de cours |
| Étude intra-sujets (N ≈ 113–123) : les paroles nuisent à la mémoire verbale, visuelle et à la lecture (d ≈ −0,3). L'instrumental lo-fi n'a pas d'effet crédible, ni bon ni mauvais (sur une tâche de mémoire, d = −0,23, ambigu) [8] | Une musique, des étudiants, en laboratoire | « Instrumental » ≠ « sans risque » |
| Des sons non verbaux changeants, dont une mélodie instrumentale, perturbent le rappel sériel de chiffres [9] | Mémoire à court terme, ordre d'items | Pendant un rappel, couper mélodie et pulsation |
| Une méta-analyse (47 études) trouve au contraire un petit effet **positif** de la musique de fond sur l'apprentissage (d = 0,31), surtout diffusée avant le test [10] | Résumé seul lu ; résultats hétérogènes avec les précédents | La question n'est pas close ; on ne promet rien |
| Musique et sons ajoutés à une leçon multimédia narrée ont dégradé rétention et transfert [11] | Leçons courtes avec narration | Pas d'habillage décoratif pendant une explication |
| Les effets de contexte environnemental sur la mémoire existent, mais diminuent quand d'autres indices dominent ou que le contexte est ignoré [12] | Contexte en général, pas la musique de jeu | Ne pas faire dépendre le souvenir du thème de région : au contrôle réel il n'y sera pas |
| Rejouer pendant le sommeil des indices associés aide un peu la mémoire (g ≈ 0,29) ; les auteurs ne trouvent pas d'effet en éveil [13] | Protocoles de laboratoire | Aucune fonction « apprendre en dormant » |

Règles qui en découlent :

1. **Moment de rappel** (le joueur doit retrouver une réponse) : en un temps musical, `melody` et `pulse` à zéro, `bed` très bas ; option « silence total ». Pas de compte à rebours sonore.
2. **Lecture d'un texte de cours** : musique et voix de personnages coupées, ambiance très basse.
3. Le son récompense **après** la réponse ; il ne la souffle jamais.
4. Chaque notion peut avoir une « signature » de 2–3 notes tirées de la gamme (hachage de son identifiant), jouée au réveil du Lumi. C'est de l'identité, **pas** une aide mnésique démontrée.
5. Dans le jeu et la communication : jamais « la musique fait retenir », « apprentissage inconscient » ni « fréquences ».

## 4. Effets sonores

Le héros a sa propre signature sonore, liée à sa façon de se mouvoir (foulée, frôlement de fourrure, élan, réception), à concevoir avec l'animateur ; pas de couinement de jouet. Principes : matières organiques, attaque nette, queue courte, accordés à la gamme quand ils sont tonaux. 4 à 6 variantes en alternance sans répétition immédiate, hauteur ±1 demi-ton (non tonals seulement) et volume ±1,5 dB (`AudioStreamRandomizer`, à confirmer au prototype). La réverbération vient des bus du moteur plutôt que des fichiers [2]. Priorité : rappel et retours du joueur > héros > êtres > ambiance ; maximum ~16 voix.

Bus : `Master → Music, Ambience, SFX, Creatures, Voice, UI`.

Cibles de mixage (convention de projet, à ajuster à l'écoute) : environ −18 LUFS intégrés, crête ≤ −1 dBTP ; lisible sur le haut-parleur d'iPhone, rien d'essentiel sous ~150 Hz.

Une mauvaise réponse a un son **doux et neutre** (le Lumi « hésite »), jamais un buzzer.

### 4.1 Haptique iOS

Recommandations Apple : haptique facultative et désactivable, cohérente avec l'image et le son, sans excès ; elle peut gêner caméra, gyroscope ou micro [5]. Accompagner d'une vibration les informations sonores importantes [6].

| Événement | Retour voulu |
|---|---|
| Pas, course, ambiance | **rien** |
| Ramasser, interagir | une impulsion légère et nette |
| Atterrissage | impulsion douce, selon la hauteur |
| Réveil d'un Lumi | deux impulsions montantes |
| Réveil d'un Grand Vent | vibration continue ~0,6 s en crescendo, rare |
| Réponse à revoir | une impulsion molle, unique |

**Limite de Godot 4.8** : `Input.vibrate_handheld(duration_ms, amplitude)` fonctionne sur iOS [15], mais le code n'envoie qu'un événement Core Haptics **continu**, avec la seule intensité [16]. Pas d'impulsion « transient » ni de netteté. Il faut un petit pont natif (plugin iOS Swift/ObjC, ou Rust via `gdext` et les liaisons Core Haptics), à prouver comme le reste de D3. Repli : `vibrate_handheld(15, 0.4)`, à juger sur l'appareil.

### 4.2 Session audio iOS

- Garder la catégorie par défaut de Godot, `audio/general/ios/session_category = 0` (**Ambient**) [15][17] : elle respecte le mode silencieux et laisse jouer la musique ou le podcast du joueur [4].
- Couper **notre** musique quand une autre app joue : je n'ai pas trouvé d'API Godot pour le savoir ; prévoir `secondaryAudioShouldBeSilencedHint` dans le pont natif (non vérifié).
- À tester sur appareil : appel entrant, Siri, écouteurs retirés, retour d'arrière-plan, Bluetooth.

Réglages (un seul petit panneau) : Musique, Sons, Vibrations, Lecture à voix haute.

## 5. Voix

- **Pas de dialogues doublés.** Le contenu vient des cours, il ne peut pas être enregistré d'avance, et la parole intelligible distrait [7].
- Le héros et les êtres : vocalisations courtes sans mots (souffles, petits « hm », rires), jamais pendant une lecture ou un rappel. Les rendre clairement non verbales.
- **Lecture à voix haute**, à la demande (accessibilité, langues) : voix système via `DisplayServer.tts_speak` (réglage `audio/general/text_to_speech`) [15][18]. Gratuit, sans clé ; qualité et disponibilité hors ligne des voix françaises non vérifiées.
- Voix IA (serveur ou ElevenLabs) : hors V1 ; coût, réseau et erreurs de prononciation à contrôler. Aucune clé de fournisseur dans l'app.

## 6. Implémentation Godot 4.8

Godot 4.8 stable date du 10/12/2026 [19].

| Classe | Ce que dit la doc ou le code | Usage |
|---|---|---|
| `AudioStreamSynchronized` [1] | jusqu'à 32 flux démarrés ensemble, volume par flux | les 4 stems |
| `AudioStreamInteractive` [34] | clips + table de transitions (immédiat, temps, mesure, fin ; fondu entrant, sortant, croisé, auto) ; clip de remplissage ; « hold » | passage entre régions et états |
| `AudioStreamPlaylist` [3] | suite de flux, mélange, fondu, 64 max | alterner les variantes d'ambiance ou de mélodie |

```
AudioStreamPlayer (bus Music)
└─ AudioStreamInteractive        # un clip par thème chargé
   ├─ clip "hearth":  AudioStreamSynchronized [bed, harmony, melody, pulse]
   └─ clip "grass":  AudioStreamSynchronized [...]
```

- Transitions : à la mesure, `FADE_CROSS` sur 4 à 8 temps, départ au début du clip cible. Appel : `get_stream_playback().switch_to_clip_by_name(&"grass")`.
- À l'import de chaque Ogg : `loop`, `bpm = 80`, `beat_count = 128`, `bar_beats = 4` [2]. `Synchronized` transmet bien ces valeurs au niveau supérieur [20].
- `set_sync_stream_volume` est relu à chaque bloc mixé, **sans lissage** [20] : faire la rampe nous-mêmes (interpolation par image) pour éviter les clics.
- **Tous les sous-flux sont décodés même à −60 dB** [20] : un stem muet coûte autant qu'un stem audible.
- MP3/Ogg ne gèrent qu'un point de début de boucle, pas de fin [2] : couper les fichiers exactement, et replier la queue de réverbération sur le début.
- Synchroniser une animation sur le temps : `get_playback_position() + get_time_since_last_mix() − get_output_latency()` [21] (page marquée non mise à jour pour 4.8).
- Ne charger que le thème courant et le suivant. Modifier les clips d'un `Interactive` en cours de lecture n'est pas vérifié ; repli : deux lecteurs et un fondu croisé.

**À prouver au premier prototype** (rien n'a été exécuté) : `Synchronized` imbriqué dans `Interactive`, boucle sans clic ni dérive après 30 min, transition à la mesure, coût CPU sur iPhone.

## 7. Formats et budgets

Tailles indicatives de la doc Godot [2] : Ogg 96 kb/s stéréo ≈ 12 Ko/s ; QOA 44,1 kHz mono ≈ 17 Ko/s ; WAV 16 bits mono ≈ 88 Ko/s. Ogg demande nettement plus de CPU à la lecture que QOA, et plus que MP3.

| Usage | Format embarqué | Sources (Drive) |
|---|---|---|
| Stems, stingers, ambiances | Ogg Vorbis 96 kb/s (ambiances 64 kb/s) | WAV 48 kHz 24 bits, MIDI, projet |
| SFX courts | WAV → QOA, mono | WAV 48 kHz |

| Poste | Estimation | Calcul |
|---|---|---|
| 28 stems (7 × 4 × 96 s) | ≈ 32 Mo | 2 688 s × 12 Ko/s |
| Stingers, ambiances | ≈ 3 Mo | |
| SFX (~120 s cumulées) | ≈ 2 Mo | × 17 Ko/s |
| **Total embarqué** | **≈ 37 Mo** ; plafond 60 Mo | |
| **RAM audio** | plafond 32 Mo | 2 thèmes chargés ≈ 9 Mo + SFX + ambiances |

Pour comparaison, les mêmes stems décodés en PCM 16 bits stéréo 48 kHz pèseraient ≈ 516 Mo : ne jamais importer la musique en WAV.

CPU et batterie : 5 flux Ogg en régime courant (4 stems + ambiance), jusqu'à 9 pendant une transition. Objectif : audio < 5 % d'un cœur, **à mesurer** avec Instruments (énergie, 30 min, haut-parleur et écouteurs). Si dépassement : fusionner `bed` + `harmony`, essayer MP3, arrêter le lecteur musical pendant les silences. Laisser `output_latency` par défaut, sauf latence perceptible.

## 8. Assets à produire

| Lot | Contenu | Nb | Priorité |
|---|---|---|---|
| Motif | partition MIDI + 3 variantes | 1 | P0 |
| Thèmes | `mus_<region>_<stem>.ogg`, 96 s : `hearth`, `grass` d'abord | 2 × 4 | P0 |
| Thèmes restants | `frost`, `spires`, `mirror_marsh`, `mushroom_wood`, `sail_coast` | 5 × 4 | P1 |
| Stingers | découverte, éveil d'un lieu, réveil d'un Grand Vent ; avec apprentissage : Lumi endormi ou réveillé, cours prêt | ~16 | P0 : 4 |
| Ambiances | `amb_<region>.ogg`, 30–60 s, boucle | 7 | P0 : 2 |
| Héros | pas (herbe, sable, pierre, eau, bois × 5), saut, atterrissage, gestes | ~40 | P0 |
| Voix sans mots | Héros et êtres : joie, curiosité, hésitation, salut | ~20 | P1 |
| Lumis (apprentissage activé) | apparition, rappel amorcé, réussi, à revoir, réveil, signatures | ~20 | P1 |
| Monde et interface | interagir, ramasser, ouvrir, confirmer, annuler, import prêt | ~20 | P0 |
| Haptique | motifs `hap_*` | 6 | P1 |

P0 = tranche verticale jouable **sans aucun cours** ; les sons du savoir suivent avec la couche d'apprentissage. Environ 100 fichiers d'effets à terme. Chaque asset entre dans `assets/audio/LICENSES.md` : fichier, origine, outil ou auteur, plan au moment de la génération, date, licence, prompt ou projet.

## 9. Production : options, licences, coûts

Prix et conditions relevés le 24/12/2026 ; à relire avant toute publication. Ceci n'est pas un avis juridique.

| Option | Licence | Coût | Forces / limites |
|---|---|---|---|
| **A. MIDI écrit par nous + rendu par instruments libres** | nos notes ; licence de chaque soundfont/instrument **à vérifier** | 0 € | stems exacts, motif cohérent, retouchable ; qualité sonore à prouver |
| **B. Eleven Music** [22] | plans individuels : usage commercial en « Indie Game » (< 500 000 $ de revenus du jeu **et** < 1 M$ pour l'entité) ; au-delà, offre Enterprise sous 60 jours ; pas de revente de modèle ni de bibliothèque musicale | ≈ 900 crédits/min [24] | rapide ; stems alignés non garantis ; Creator : pas de haute qualité (WAV ou MP3 192 kb/s), 62 min générées/mois |
| **C. ElevenLabs Sound Effects** [23] | usage dans un jeu permis, commercial si le plan le permet ; **interdit de diffuser les sons isolés** ou en bibliothèque | 40 crédits/s à durée fixée, 200 par génération sinon [24] ; 30 s max, boucle, WAV 48 kHz hors boucles [25] | bon pour sons magiques et ambiances |
| **D. Bibliothèques** : Kenney (CC0) [26], Sonniss GDC [27] | CC0 ; Sonniss : libre de droits, synchronisé dans un projet, pas de fourniture des sons seuls, **interdit pour l'IA** (entraînement ou développement) | 0 € | foley de pas fiable ; identité à travailler |
| **E. Compositeur** | contrat : exclusivité ou cession, stems, boucles, droit de retoucher | médiane indé 407 $/min, moyenne 618 $ (GameSoundCon 2025, lu via [28]) : 7 thèmes × 1,6 min ≈ **4 600 $** | meilleure chance d'un motif vraiment mémorable ; délai |
| **F. ACE-Step 1.5** sur Colab [29] | dépôt sous MIT ; provenance des données d'entraînement non vérifiée | GPU Colab | local, contrôlable ; qualité à tester |
| Stable Audio [30] | gratuit sous 1 M$ de revenus annuels, inscription requise pour usage commercial, obligations d'attribution à relire | GPU | possible pour ambiances |
| MusicGen [31] | poids **CC-BY-NC 4.0** | — | **exclu** |
| Suno [32] | usage commercial lié à un téléchargement autorisé sur offre payante | abonnement (prix non vérifié) | non retenu |

**Compte disponible** (lecture seule du 24/12) : ElevenLabs Creator, 222 492 crédits, 0 utilisé, renouvellement vers le 01/01/2027. Budget prévisionnel **à ne dépenser que dans une tâche qui l'autorise** :

- musique : 7 thèmes × 1,6 min × 5 essais = 56 min ≈ 50 400 crédits (proche du plafond de 62 min) ;
- effets : 90 × 4 essais × 1,5 s × 40 ≈ 21 600 ;
- ambiances : 7 × 3 essais × 30 s × 40 ≈ 25 200 ;
- total ≈ 97 000, hors séparation de stems (coût non vérifié).

**Recommandation**
1. Musique : prototyper `hearth` avec A, et le comparer à un essai B. Valentin choisit à l'écoute. Si aucun n'est mémorable : E, au moins pour le motif et `hearth`.
2. Effets : D pour le foley, C pour la magie, les êtres et les ambiances.
3. Ne pas compter sur un droit d'auteur sur une musique purement générée : l'US Copyright Office juge que des prompts seuls ne suffisent pas [33]. Un motif écrit par un humain est plus défendable.
4. Git ne reçoit que les fichiers finaux nécessaires au build. **Si le dépôt devient public pour compiler (D4), retirer d'abord les sons Sonniss et ElevenLabs** (diffusion isolée interdite), y compris de l'historique : préférer les tenir hors du dépôt dès le départ.

## 10. Vérifications avant de déclarer l'audio « bon »

- [ ] Prototype Godot de la section 6 sur iPhone, avec mesures CPU et énergie.
- [ ] Valentin fredonne le motif le lendemain d'une session.
- [ ] 45 min de jeu sans envie de couper le son.
- [ ] Sans aucun cours : l'univers sonne complet.
- [ ] Jeu complet en mode silencieux.
- [ ] Écoute sur iPhone 13 et sur iPad (haut-parleurs différents).
- [ ] Mode silencieux, musique tierce, interruption : comportement conforme.
- [ ] Registre des licences complet.

## Sources

Pages ou fichiers ouverts le 24/12/2026 ; [10] et [13] : résumé seulement.

1. Godot 4.8, AudioStreamSynchronized — https://docs.godotengine.org/en/4.8/classes/class_audiostreamsynchronized.html
2. Godot 4.8, Importing audio samples — https://docs.godotengine.org/en/4.8/tutorials/assets_pipeline/importing_audio_samples.html
3. Godot 4.8, AudioStreamPlaylist — https://docs.godotengine.org/en/4.8/classes/class_audiostreamplaylist.html
4. Apple HIG, Playing audio — https://developer.apple.com/design/human-interface-guidelines/playing-audio
5. Apple HIG, Playing haptics — https://developer.apple.com/design/human-interface-guidelines/playing-haptics
6. Apple HIG, Accessibility — https://developer.apple.com/design/human-interface-guidelines/accessibility (données JSON de la page)
7. Vasilev, Kirkby, Angele, 2018 — https://pmc.ncbi.nlm.nih.gov/articles/PMC6139986/
8. Souza, Barbosa, 2023 — https://journalofcognition.org/articles/10.5334/joc.273
9. Schweppe, Knigge, 2020 — https://pmc.ncbi.nlm.nih.gov/articles/PMC7381464/
10. de la Mora Velasco et al., 2023 — https://journals.sagepub.com/doi/10.1177/03057356231153070
11. Moreno, Mayer, 2000 — https://tecfa.unige.ch/tecfa/teaching/methodo/Moreno_Mayer00.pdf
12. Smith, Vela, 2001 — https://people.tamu.edu/~stevesmith/SmithMemory/Smith&Vela2001.pdf
13. Hu et al., 2020 — https://pmc.ncbi.nlm.nih.gov/articles/PMC7144680/
14. Madison, Schiölde, 2017 — https://pmc.ncbi.nlm.nih.gov/articles/PMC5374342/
15. Godot 4.8-stable, `doc/classes/Input.xml` et `ProjectSettings.xml` — https://github.com/godotengine/godot/tree/4.8-stable/doc/classes
16. Godot, `drivers/apple_embedded/apple_embedded.mm` — https://github.com/godotengine/godot/blob/4.8-stable/drivers/apple_embedded/apple_embedded.mm
17. Godot, `godot_app_delegate_service_apple_embedded.mm` — https://github.com/godotengine/godot/blob/4.8-stable/drivers/apple_embedded/godot_app_delegate_service_apple_embedded.mm
18. Godot, DisplayServer — https://docs.godotengine.org/en/4.8/classes/class_displayserver.html
19. Godot, archive — https://godotengine.org/download/archive/ (date lue dans l'extrait de recherche)
20. Godot, `audio_stream_synchronized.cpp` — https://github.com/godotengine/godot/blob/4.8-stable/modules/interactive_music/audio_stream_synchronized.cpp
21. Godot, Sync with audio — https://docs.godotengine.org/en/4.8/tutorials/audio/sync_with_audio.html
22. ElevenLabs, Music Terms (maj 09/10/2026) — https://elevenlabs.io/music-terms
23. ElevenLabs, ElevenCreative Terms, Exhibit 4 — https://elevenlabs.io/sound-effects-terms
24. ElevenLabs, tarifs — https://elevenlabs.io/pricing
25. ElevenLabs, doc Sound effects — https://elevenlabs.io/docs/overview/capabilities/sound-effects
26. Kenney, Interface Sounds — https://kenney.nl/assets/interface-sounds
27. Sonniss, licence GDC — https://sonniss.com/gdc-bundle-license/
28. Sounddeal, rémunération des compositeurs (cite GameSoundCon 2025) — https://www.sounddeal.com/blog/video-game-composer-contract
29. ACE-Step 1.5, LICENSE — https://github.com/ACE-Music/ACE-Step-1.5/blob/main/LICENSE
30. Stability AI Community License — https://stability.ai/community-license-agreement
31. MusicGen, fiche modèle — https://huggingface.co/facebook/musicgen-large
32. Suno, conditions — https://suno.com/terms
33. US Copyright Office, 2025 — https://www.copyright.gov/newsnet/2025/1060.html
34. Godot 4.8, AudioStreamInteractive — https://docs.godotengine.org/en/4.8/classes/class_audiostreaminteractive.html
