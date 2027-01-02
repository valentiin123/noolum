# Rendus 0.29 (release/029-moteur + main)

- `testReferenceImages`, `testSameAsBaselineShaders` : voulus, dus a l'herbe (c6deb9d, d013622, f14f6cb). Avec les shaders de main plus ceux de l'herbe comme base, `testSameAsBaselineShaders` passe (run 53343696423). References non reenregistrees ; avant/apres : Drive `07-etudes/rendus-029/`.
- `testSortedSceneIsTheSamePicture` : 494192b (ordre du passage). Ordre d'origine remis ; le test compare donc deux fois le meme ordre tant qu'aucun tri n'est reintroduit. Gain du tri jamais mesure sur iPhone.
- `testNothingPopsWhileWalking` : ouvert. Village 2,90 % au pas 24 (plafond 2,7 ; main 2,67, connu > 1,5 %). Apparait avec l'herbe ; modifier la pousse des derniers brins ne change rien (2,86 a 3,27 %).
