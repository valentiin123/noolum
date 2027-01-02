# Règles pour tout agent travaillant sur Lueur

Lire d'abord `docs/00-cahier-des-charges.md`, puis `docs/01-decisions.md`, puis le document de ton domaine. Documents en français, code et identifiants en anglais.

## Concept
Le concept, les noms et les exigences vivent dans `docs/` (les précisions datées à la fin du cahier des charges priment). Constante : **le jeu d'abord**, un univers autonome. Aucun objectif de jeu ni d'apprentissage pour l'instant (`docs/02-feuille-de-route.md`).

## Honnêteté
- Toute source citée doit avoir été ouverte et vérifiée. Sinon écrire « non vérifié ».
- Ne jamais dire qu'une chose marche sans l'avoir exécutée.

## Sécurité
- Aucun secret affiché, commité ou écrit dans un fichier du projet. Vérifier la présence seulement.
- Ne pas rendre le dépôt public sans que la tâche le demande explicitement.
- Aucun message ni publication vers l'extérieur.

## Ressources
- VPS : 4 CPU ARM, disque partagé et serré. `df -h /` avant tout téléchargement lourd, nettoyer ses caches. Rien de lourd en calcul ici : Colab (skill `colab-gpu`), runtime supprimé à la fin.
- Rust : `export RUSTUP_HOME=$HOME/.hermes/mcp/rust/rustup CARGO_HOME=$HOME/.hermes/mcp/rust/cargo`.

## Git
- Commits petits, limités à ses chemins : `git add <chemins> && git commit -m ... -- <chemins>`, puis `git push`. Le clone `~/lueur` est partagé entre agents : ne toucher qu'à ses fichiers ; `git pull --rebase` seulement si le push est refusé. Jamais `git stash`, jamais de force push.

- Suivi des demandes : lire `SUIVI.md`. Chaque vague d'agents comprend des agents dédiés à l'optimisation (règle de Valentin).
- **Périmètre (règle de Valentin) :** faire ce qu’il demande, rien à côté, agents compris. Pas d’alerte ni de recherche sur ce qu’il n’a pas demandé (son serveur et sa facturation sont gérés par lui). Ses demandes permanentes sur le jeu (optimisation continue) restent valables. Recopier cette règle dans chaque consigne d’agent.

- **Dépôt public depuis le 27/12 (décision de Valentin)** : il reste public, ne pas lancer `lueur_private.py` ni de minuteur. Avant tout push : `python3 ~/.hermes/scripts/lueur_public.py --check && git push`. Jamais de secret, son, IPA ni adresse dans git. Les artefacts de CI sont téléchargeables par des tiers : IPA et dSYM vont dans une release **brouillon**, jamais en artefact ; les autres artefacts sont supprimés après chaque run. Le brouillon des sons n’est jamais publié.
