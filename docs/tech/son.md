# Son (première tranche le 25/12, thèmes par zone le 27/12/2026)

**Rien n'a été écouté** (l'agent ne peut pas juger à l'oreille). **Swift non compilé, rien mesuré sur iPhone.**

## Contenu
| Lot | Fichiers | Origine |
|---|---|---|
| Musique : village, forêt, eau, soir ; une boucle de 96 s chacun | 4 | ElevenLabs Music `eleven_music_v2_5`, 3 600 crédits inclus (découpe : `scripts/audio/compose.py`) |
| Ambiances en boucle de 18 s : vent, ruisseau, feu, grillons | 4 | ElevenLabs `eleven_text_to_sound_v3` |
| Pas (herbe, pierre, bois, sable, eau) × 5 | 25 | idem |
| Éclaboussure 3, porte 2 + 2, chouette 2, grenouille 2, oiseau 1 | 12 | idem |
| Voix sans mots du héros : surprise 2, contentement 2 | 4 | idem, dont les essais du 24/12 |

## Licence et dépôt
Formule Creator, crédits inclus, aucune dépense facturée. Conditions relues le 25/12 (music-terms du 09/10/2026, ElevenCreative du 18/12/2026) : usage dans un jeu permis ; pas de bibliothèque de sons redistribuée. **Aucun fichier audio n'est dans git**, même le temps d'un build public : ElevenCreative, annexe 4 §2 (18/12/2026, https://elevenlabs.io/sound-effects-terms), interdit de mettre les effets à disposition comme fichiers isolés.

## Fourniture à la CI (`scripts/audio/files.py`)
- Les 49 fichiers sont dans un zip attaché à une **release brouillon** du dépôt : GitHub ne liste les brouillons qu'aux comptes avec droit d'écriture, dépôt public compris. **Ne jamais publier ce brouillon.**
- `scripts/audio/lock.json` : nom de la release et SHA-256 de chaque fichier.
- `engine.yml` : téléchargement en première étape avec le `GITHUB_TOKEN` du job (`contents: write`, aucun secret ajouté), puis contrôle du dossier `audio` de l'app. Fichier manquant, en trop ou différent : le build échoue. **Pas encore exécuté en CI.**
- Sons changés : `python3 scripts/audio/files.py publish ~/drive-lueur/05-son/jeu`, puis commiter `lock.json`.
- Build local : `python3 scripts/audio/files.py fetch app/Generated/audio`.

## Régénérer
```
python3 scripts/audio/compose.py ORIGINAUX OUT   # ORIGINAUX/music_<zone>.mp3 (Drive 05-son/originaux)
python3 scripts/audio/process.py RAW OUT ESSAIS_24_12
python3 scripts/audio/check.py OUT     # longueurs, crêtes, raccords, LUFS
python3 scripts/audio/listen.py OUT ECOUTE
```

Invites Music (120 s, instrumental, toutes en ré majeur à 80 BPM, sans intro, fin ni batterie) : village = kalimba, piano feutré, marimba, cordes pincées ; forêt = flûte en bois, clarinette alto, marimba grave, harpe, couleur lydienne ; eau = arpèges de harpe, célesta, vibraphone ; soir = boîte à musique, célesta, violoncelle.

## Musique par zone : algorithme et coût
- Quatre boucles de même longueur partent ensemble ; seul leur volume change.
- Deux fois par seconde, un poids par zone (somme 1) : eau selon la distance (pleine à 2 m, nulle à 20 m, moitié au village) ; forêt selon la densité d'arbres moyennée sur 7 points, hors village (le village lâche sur 20 m) ; le reste au village, dont le thème de nuit attend l'heure du jour (`night` vaut 0 pour l'instant).
- Les poids glissent (constante 2,5 s), volume = racine du poids (puissance constante) ; l'app limite en plus la montée (3 s).
- Plus de silences de 60 à 120 s : la musique joue en continu, sinon un changement de zone pouvait passer inaperçu.
- Coût : au plus 7 couvertures de terrain à 2 Hz hors village, aucune allocation ; 4 flux AAC lus en continu.
- Niveaux mesurés (décodés) : -16 LUFS (soir -17), crêtes sous -1,5 dBFS, raccords sous le saut habituel ; gain de l'app 0,7.

## Règles (cœur, `core/src/sound.rs`, `noolume_sound`)
- Pas : à chaque pose de pied, selon le sol (eau, planches ou intérieur, pavé, sable, herbe).
- Portes à l'ouverture et à la fermeture ; éclaboussure et « oh » en entrant dans l'eau ; petit son après 9 s d'arrêt.
- Animaux toutes les 7 à 23 s, placés autour du héros.
- Ruisseau : point d'eau le plus proche (cherché 2 fois par seconde, 72 échantillons au plus). Feu : pièce la plus proche.
- Musique : voir ci-dessus.

## App (`app/Sources/Audio.swift`)
- AVAudioEngine créé après la première image, hors du fil principal.
- Catégorie `.ambient` : le mode silencieux coupe le jeu ; la musique d'une autre app continue et la nôtre s'efface.
- Interruption ou changement de sortie : tout repart, couches alignées, la musique depuis le début en fondu. Retour au premier plan : reprise, et nouvelle lecture de « une autre app joue-t-elle ? ».
- Démarrages et arrêts sur une file à part, sous un verrou que l'image ne fait qu'essayer : le fil principal n'attend jamais le matériel audio.
- Les 4 flux de musique sont arrêtés quand une autre app joue.
- Bouton « Son » dans le panneau.
- Pas d'allocation voulue par image ; Swift peut en faire dans les appels AVFoundation (à vérifier avec Instruments).

## Format et coût
AAC (`.m4a`) 32 kHz : lu nativement par AVAudioFile, sans bibliothèque ajoutée. Thèmes à 128 kb/s stéréo, lues en flux ; effets et ambiances mono à 64 kb/s, décodés en mémoire. Boucles : marge périodique de 8192 échantillons de chaque côté, pour ne pas dépendre de l'amorce du codec ; PNS désactivé (il cassait le raccord).
- Taille ajoutée : 7,2 Mo (49 fichiers).
- Mémoire : environ 13 Mo de PCM (effets et ambiances), plus les tampons de lecture.
- Batterie : **non mesurée**. À mesurer avec Instruments, 30 min, son oui puis non.

## Limites
Une seule prise par thème et par ambiance ; les thèmes n'ont pas été écrits pour se superposer (même tonalité et tempo demandés, à juger à l'oreille) ; pas de saut ni d'atterrissage (le héros ne saute pas encore) ; pas d'haptique ; pas de réglage séparé musique / sons ; la réverbération intérieure n'existe pas.

## 0.28 : sons v2

- 144 fichiers dans le brouillon : 4 thèmes de 192 s (la « nuit » est `mus_soir`), 5 ambiances, bruitages v2 (sans `swim` ni `drips`, la nage étant absente).
- Session `.ambient` inchangée. Gains : musique 0,9, ambiances 0,8 (x 0,8 par boucle), bruitages 1.
- Niveaux calculés (ebur128, caméra à 4,5 m, limiteur non simulé) : village -17,4 LUFS ; pas -39 à -40 (22 dB dessous) ; réception -37, porte -37, voix -36, saut et oiseau -42 ; ruisseau -32, vent -41, feuilles -40, grillons -43.
- Nouveaux : saut, réception, voix liées aux réactions, cinquième ambiance (feuilles), chouette et grillons la nuit, portes à moins de 15 m, éclaboussure au plus toutes les 3 s. Plus de son automatique à l'arrêt.
- Crédits : `app/LICENCES-SONS.txt` (MIT, banque MuseScore_General).
- HDR10 retiré de la 0.28 : ses deux tests Metal échouent en CI (passe HDR à marge 3 différente du SDR, rendu HDR hors borne).
