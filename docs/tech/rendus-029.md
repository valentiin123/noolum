# Rendus 0.29 (release/029-moteur + main)

- `testReferenceImages`, `testSameAsBaselineShaders` : dus a l'herbe voulue (c6deb9d, d013622, f14f6cb). Avec pour base les shaders de main plus ceux de l'herbe, `testSameAsBaselineShaders` passe (run 53343696423). References non reenregistrees ; avant/apres : Drive `07-etudes/rendus-029/`.
- `testSortedSceneIsTheSamePicture` : ouvert. Quelques pixels (31 sur 14 vues) different entre deux rendus neufs, meme sans reordonner la scene (run 53346593869) : l'ordre des plantes et maisons n'est pas la cause, et 494192b n'a fait qu'ajouter le test. Piste non verifiee : ordre des brins apres `grass_cull`.
- `testNothingPopsWhileWalking` : ouvert. Village 2,90 % au pas 24 (plafond 2,7 ; main 2,67, ecart connu au-dessus de 1,5 %). Apparait avec l'herbe ; changer la pousse des derniers brins ne suffit pas (2,86 a 3,27 %).
