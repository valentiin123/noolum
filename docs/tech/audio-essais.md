# Premiers essais audio (ElevenLabs)

24/12/2026. **Rien n'a été écouté** : ni par l'agent, ni encore par Valentin. Seuls la durée, le niveau et les silences ont été mesurés (ffmpeg). Ce sont des essais, pas des assets validés.

Flow ElevenLabs : `noolum - essais audio` (`n5KlZtbD62UEAWHEZ8ea`). Drive : `03-audio/musique/essais-2026-12-24/` et `03-audio/sons/essais-2026-12-24/`. Liens privés (propriétaire seul, vérifié le 24/12) ; aucun fichier audio dans git ni dans son historique.

## À écouter : 3 variantes du thème du Foyer

- **A, kalimba** : veillée calme, 80 BPM, ré pentatonique (la plus proche de `design/audio.md`).
- **B, valse boîte à musique** : célesta, guitare, flûte, 3/4, sol.
- **C, balade au marimba** : plus sautillante, 104 BPM.

Tempo, tonalité, motif ré–fa♯–la–mi, instruments et absence de voix sont **demandés dans le prompt, pas vérifiés**.

| Fichier | Identifiant de génération | Durée | LUFS intégrés | Crête dBFS | Crédits |
|---|---|---|---|---|---|
| [mus_foyer_A_kalimba.mp3](https://drive.google.com/file/d/1NaHOLOylUIOjay8ypuy0bApn070RnV8-/view) | `NzwG80lXZFdIUKlp9HqR` | 48,0 s | -18,9 | -2,9 | 359,92 |
| [mus_foyer_B_musicbox_waltz.mp3](https://drive.google.com/file/d/10w_Mb2vKZ_ZfrCCSlruMELxCS2cvV2HL/view) | `OURygtIdRVjzgQurk7mt` | 48,0 s | -15,0 | -3,9 | 359,92 |
| [mus_foyer_C_marimba_stroll.mp3](https://drive.google.com/file/d/1SxztGIHEXASBXi8oSguhWA1KotsyiJG6/view) | `0nLeCw6bmiOGvx5CoQ29` | 48,0 s | -16,6 | -0,1 | 359,92 |

Mesures : aucune n'est muette. B commence par 0,6 s de silence ; B et C finissent en silence (~0,6 à 1 s), A se termine à un niveau plus bas qu'au début. **Aucune n'est une boucle prête à l'emploi.** C frôle l'écrêtage (−0,1 dBFS) : baisser d'au moins 1 dB avant intégration. Cible du projet : ≈ −18 LUFS, crête ≤ −1 dBTP.

## Ambiance du Foyer et sons de Pompli

Les originaux sont **très faibles** (presque inaudibles pour certains). Pour écouter, prendre les `_ecoute.wav` : même son, gain seul pour une crête à −3 dBFS. Ce gain remonte aussi le bruit de fond ; les niveaux entre sons ne sont donc pas un mixage.

| Son | Écoute · original | Identifiant | Durée | LUFS / crête (original) | Gain dB | Crédits |
|---|---|---|---|---|---|---|
| `amb_foyer_loop` | [amb_foyer_loop_ecoute.wav](https://drive.google.com/file/d/18F1mHq4DDAOamKodwgxG0PuULJ-0ea4d/view) · [amb_foyer_loop.mp3](https://drive.google.com/file/d/1p81_QDZvm1vpLfxKMr6SaSlsSW8wNBtD/view) | `BDnYUDDh3Q1XyvidflDy` | 30,0 s | -50,7 / -30,4 | +27,4 | 50,0 |
| `sfx_pompli_step_grass_1` | [sfx_pompli_step_grass_1_ecoute.wav](https://drive.google.com/file/d/1x1JyoiqE7QMK6RsZxzonMYaGIdKMGNVC/view) · [sfx_pompli_step_grass_1.mp3](https://drive.google.com/file/d/1jQaMO4vzSRyczNshyYaXncDhOT2jkPgs/view) | `hmYYCDRb4tmDJTZhVbwB` | 0,48 s | -45,6 / -31,0 | +28,0 | 1,0 |
| `sfx_pompli_step_grass_2` | [sfx_pompli_step_grass_2_ecoute.wav](https://drive.google.com/file/d/1ZUCpJvxoNBOlVHMrHC0u_T9q-ACaB2zJ/view) · [sfx_pompli_step_grass_2.mp3](https://drive.google.com/file/d/1p00v3Zjind7WwNUlFihsg9T4BO5fPTLO/view) | `iPxhkjJmzG6oNbPLykOD` | 0,48 s | -41,3 / -26,9 | +23,9 | 1,0 |
| `sfx_pompli_step_wood` | [sfx_pompli_step_wood_ecoute.wav](https://drive.google.com/file/d/15a4Zth2ps8VOryP1W6GRkvpHGAZg10-3/view) · [sfx_pompli_step_wood.mp3](https://drive.google.com/file/d/1xNz8Pf4r7pG7jXtbf_Wt3NyHJa3c7v3Z/view) | `ZT8SYGEQVcZP9T37TmCT` | 0,48 s | -52,2 / -33,2 | +30,2 | 1,0 |
| `sfx_pompli_jump` | [sfx_pompli_jump_ecoute.wav](https://drive.google.com/file/d/1Ky8Z0MjZ15IzmkkbiSIHS_fth5JQIfrH/view) · [sfx_pompli_jump.mp3](https://drive.google.com/file/d/1ZE_1-jylybbcTYmO4fSHBpUsR8ejk7gC/view) | `f1G4VfqTS02Lxw4KKqzu` | 0,68 s | -28,9 / -18,4 | +15,4 | 1,17 |
| `sfx_pompli_land` | [sfx_pompli_land_ecoute.wav](https://drive.google.com/file/d/13pFoYOVZ22fM0CPjstqUnZvWPqqwtBsE/view) · [sfx_pompli_land.mp3](https://drive.google.com/file/d/1jhZSMPwKBfNMs5D6MLsD6YbduNTxfLr0/view) | `ND7bOWUi6CVRDxdEKvyg` | 0,6 s | -38,5 / -18,1 | +15,1 | 1,0 |
| `sfx_pompli_glide_loop` | [sfx_pompli_glide_loop_ecoute.wav](https://drive.google.com/file/d/17kb7wmVrauvih2LZyC6LE7MYk6WZ32GV/view) · [sfx_pompli_glide_loop.mp3](https://drive.google.com/file/d/1FhQAmJ8dj-UB4LQszrjSZJlW2_4ErGVO/view) | `0uhg2voC3FO2Etn4IKjO` | 5,0 s | -43,9 / -29,1 | +26,1 | 8,33 |
| `vox_pompli_joy` | [vox_pompli_joy_ecoute.wav](https://drive.google.com/file/d/1As8zBvKobuzXMWp8HEk3iNUarR6b9F_c/view) · [vox_pompli_joy.mp3](https://drive.google.com/file/d/1TRqcaeA1Mb8xkHwB6gagQatK__V4FBtK/view) | `m4qJUp9yhSAnUW1rfL0j` | 1,0 s | -33,7 / -24,1 | +21,1 | 1,67 |
| `vox_pompli_curious` | [vox_pompli_curious_ecoute.wav](https://drive.google.com/file/d/1i4M8CRWg8C6FCPZztUs5gpdHBl3s2Vgv/view) · [vox_pompli_curious.mp3](https://drive.google.com/file/d/1isOqP3Ysv4MCeahS4NmyIHgIpw5Dyb6g/view) | `5mZqr5Gh3TU4lGe2E8Xr` | 1,0 s | -25,6 / -18,2 | +15,2 | 1,67 |
| `vox_pompli_hello` | [vox_pompli_hello_ecoute.wav](https://drive.google.com/file/d/1CV7K_vUcfMD0T834WlUBEcHBIqoFvbWo/view) · [vox_pompli_hello.mp3](https://drive.google.com/file/d/13J1O8yjoYeGVelzv-LT8pnAsz7HfCoZW/view) | `PcWo9y18504ayg869MNV` | 1,2 s | -25,3 / -15,5 | +12,5 | 2,0 |
| `vox_pompli_unsure` | [vox_pompli_unsure_ecoute.wav](https://drive.google.com/file/d/1pKyjeVyPHxMKOuOQQJeCddy6yRH4PFGY/view) · [vox_pompli_unsure.mp3](https://drive.google.com/file/d/1YLLQMcE4FKNcFLUg-Gay54Bg6uZj5mGd/view) | `XHsCNZOlUw9lg1spO4aV` | 1,0 s | -26,4 / -20,7 | +17,7 | 1,67 |

- Silences : saut, atterrissage (≈ 0,18 s en tête) et voix (0,16 à 0,28 s en tête, queue muette) sont à rogner avant intégration.
- Boucles (`amb_foyer_loop`, `glide_loop`) : le saut d'amplitude au raccord du MP3 décodé est inférieur aux sauts internes ; l'absence de clic ou de rupture audible **reste à juger à l'oreille** et dans Godot (le MP3 ajoute du remplissage selon le décodeur).
- Voix : à vérifier à l'écoute qu'elles sont sans mots, mignonnes, ni jouet ni oiseau, et qu'elles semblent venir du même être.
- Un seul essai par son. Manquent : variantes de pas (4 à 6), sable, pierre, eau, stems.

## Prompts et réglages

**`mus_foyer_A_kalimba`** — `eleven_music_v2_5`, 48 s, `instrumental=true`, `lyrics_type=instrumental`, 1 prise.
> Gentle instrumental theme for a cosy home inside a hollow tree, storybook by the fireside. 80 BPM, 4/4, D major pentatonic. A simple hummable motif D - F# - A - E, then resolving to D, played on kalimba, answered with soft variations. Warm soft pad, subtle low plucked bass, lots of space. Tender, cute, luminous. No vocals, no choir, no drums, no epic or orchestral build, no chiptune.

**`mus_foyer_B_musicbox_waltz`** — `eleven_music_v2_5`, 48 s, `instrumental=true`, `lyrics_type=instrumental`, 1 prise.
> Light instrumental lullaby waltz, 3/4 time, about 96 BPM, G major. Celesta and music box sing a tiny rising tune D - F# - A - E and resolve to D, with fingerpicked nylon guitar and a soft wooden flute answering. Airy, sparkling, sweet, peaceful morning light. No vocals, no choir, no percussion hits, nothing dramatic or martial.

**`mus_foyer_C_marimba_stroll`** — `eleven_music_v2_5`, 48 s, `instrumental=true`, `lyrics_type=instrumental`, 1 prise.
> Playful bouncy instrumental stroll for a tiny fluffy creature exploring a sunny meadow. 104 BPM, D major pentatonic. Wooden marimba carries a catchy motif D - F# - A - E then D, with pizzicato strings, ukulele, soft hand shaker and woodblock, small clarinet replies. Cheerful, cute, bright, gentle. No vocals, no choir, no epic drums, no brass, no chiptune.

**`amb_foyer_loop`** — `eleven_text_to_sound_v3`, 30 s, `prompt_influence=0.4`, `loop=true`.
> Quiet warm room inside a big hollow tree: soft wood creaks, faint tiny embers crackling, gentle breeze outside, a distant sleepy bird now and then. Calm, cosy, no music, no voices.

**`sfx_pompli_step_grass_1`** — `eleven_text_to_sound_v3`, 0,5 s, `prompt_influence=0.6`, `loop=false`.
> One single very soft footstep of a tiny light furry animal on short grass, delicate rustle, close, dry, no squeak

**`sfx_pompli_step_grass_2`** — `eleven_text_to_sound_v3`, 0,5 s, `prompt_influence=0.6`, `loop=false`.
> One single tiny paw step on soft mossy grass, light padded thump with a little fur brush, close, dry, no squeak

**`sfx_pompli_step_wood`** — `eleven_text_to_sound_v3`, 0,5 s, `prompt_influence=0.6`, `loop=false`.
> One single soft padded paw step of a tiny animal on warm wooden floor, gentle round tap, close, dry

**`sfx_pompli_jump`** — `eleven_text_to_sound_v3`, 0,7 s, `prompt_influence=0.55`, `loop=false`.
> Small light hop of a tiny fluffy creature: quick soft fur whoosh upward with a subtle airy sparkle, gentle, no cartoon boing, no voice

**`sfx_pompli_land`** — `eleven_text_to_sound_v3`, 0,6 s, `prompt_influence=0.55`, `loop=false`.
> Tiny light animal landing softly on grass, muffled cushy puff and short leaf rustle, gentle, no voice

**`sfx_pompli_glide_loop`** — `eleven_text_to_sound_v3`, 5 s, `prompt_influence=0.5`, `loop=true`.
> Soft airy gliding on a gentle breeze, fluffy fur fluttering lightly, smooth warm wind, steady, no music, no voice

**`vox_pompli_joy`** — `eleven_text_to_sound_v3`, 1,0 s, `prompt_influence=0.6`, `loop=false`.
> Tiny cute imaginary creature, short happy wordless chirp-hum, two rising notes, soft breathy and warm, no words, not a toy squeaker, dry

**`vox_pompli_curious`** — `eleven_text_to_sound_v3`, 1,0 s, `prompt_influence=0.6`, `loop=false`.
> Tiny cute imaginary creature, short curious wordless 'hmm?' rising at the end, soft, breathy, warm, no words, dry

**`vox_pompli_hello`** — `eleven_text_to_sound_v3`, 1,2 s, `prompt_influence=0.6`, `loop=false`.
> Tiny cute imaginary creature greeting, short soft wordless trill and little coo, friendly and gentle, no words, not a bird, dry

**`vox_pompli_unsure`** — `eleven_text_to_sound_v3`, 1,0 s, `prompt_influence=0.6`, `loop=false`.
> Tiny cute imaginary creature, short hesitant wordless 'mm-mh', gentle falling tone, soft breathy, not sad, no words, dry

## Coût

Compte Creator, 222 492 crédits. **Avant : 0 utilisé. Après : 1 151** (musique 1 080, ambiance 50, sons et voix ≈ 21). Reste 221 341. La musique compte aussi dans le quota mensuel de minutes (2,4 min utilisées sur 62 d'après les durées et la table des conditions ; compteur non relevé).

## Droits d'usage

Pages ouvertes le 24/12/2026 ; pas un avis juridique.

- **Musique** ([Music Terms](https://elevenlabs.io/music-terms), maj 09/10/2026) : le plan Creator permet l'usage commercial, **sauf film, TV, radio et « Studio Game »**. Un jeu reste « Indie Game » sous 500 000 $ de revenus cumulés **et** si l'éditeur a fait moins de 1 M$ sur tous ses jeux au dernier exercice ; au-delà, 60 jours pour changer de plan. Attribution non requise en Creator. Interdit : bibliothèque musicale, revente du modèle. Creator est réservé aux particuliers.
- **Effets** ([ElevenCreative Terms, Exhibit 4](https://elevenlabs.io/sound-effects-terms), maj 18/12/2026) : usage dans un jeu permis (commercial si le plan le permet), **uniquement combiné à autre chose**. Interdit de les mettre à disposition comme fichiers ou échantillons isolés : donc jamais dans un dépôt ou un artefact public.
- L'option « partage communautaire » des effets sonores n'a pas été vérifiée dans le compte : la laisser désactivée.

## Embarquer les sons dans l'IPA sans les publier

**Proposition, non essayée.** Le workflow compile sans aucun son ; on les ajoute ensuite sur le VPS :

1. Fichiers retenus, convertis (Ogg pour la musique et les ambiances, WAV/QOA pour les effets), placés dans `game/assets/audio/`. **Ajouter d'abord ce dossier au `.gitignore`** (pas encore fait).
2. Le jeu les charge s'ils existent (`ResourceLoader.exists`) et reste muet sinon, pour que le build public passe.
3. CI : IPA non signée sans audio, comme aujourd'hui.
4. VPS : `godot --headless --path game --export-pack iOS Lueur.pck` avec les sons présents, puis remplacer `Payload/Lueur.app/Lueur.pck` dans l'IPA (chemin vérifié dans l'IPA du 24/12) avec `zip`. L'IPA n'est pas signée : Valentin signe après.
5. Déposer l'IPA complète seulement sur le Drive (`04-builds`).

À prouver : que le `.pck` exporté sous Linux est accepté par l'app sur iPhone, avec la même version de Godot et l'extension Rust.

À éviter : télécharger les sons dans le workflow. Même avec une URL secrète, l'artefact IPA d'un dépôt public peut être récupéré par des tiers, sons compris. Alternative si l'étape VPS échoue : compiler uniquement quand le dépôt est privé.
