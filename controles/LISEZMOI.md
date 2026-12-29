# Les contrôles — et les témoins figés

17 contrôles, lancés d'un seul geste — plus deux vérifications du lanceur
lui-même (ses propres témoins, et le programme livré qui répond à `version`) :

    python3 controles/tous-les-controles.py /tmp/controles

**Les contrôles jugent le programme désigné par `HARNAIS_BIN`**, et à défaut le
lanceur du paquet, `bin/harnais`.

**Ce qu'ils ont rendu la dernière fois est dans `verdict.txt`** — daté, avec
l'état exact du source jugé (`py/`, `hooks/`, `skills/`), et une ligne par
contrôle. Ce fichier ne dit pas « tout passe » : il dit QUAND et SUR QUOI. On le
refait à chaque publication, après avoir monté la version. Un verdict sur des modifications non enregistrées se
déclare « NON ENREGISTRÉ » : il ne vaut pas preuve.

Une limite, dite : trois contrôles (canal de déploiement, formes réelles,
conversion en équipe) jugent l'état réel de l'atelier ou le programme livré par
nature ; ils disent ce qui tourne chez les agents, pas seulement ce que le dépôt
contient.

La plupart comparent ce que rend le programme à un **témoin figé**, gardé en données
dans `temoins/`. Les autres jugent autre chose : le relecteur, la conversion en équipe,
le canal de déploiement, la forme des projets réels, la fin de tour muette, la mémoire
partagée à deux, la garde des experts (`faits-experts.sh`), et la forme « un dossier par
agent » de bout en bout (`equipe-v3.py`). La documentation est jugée par les essais
(`tests/test_doc_code.py`), en moins d'une seconde.

## La passe mécanique, avant de publier

    python3 controles/passe-mecanique.py /chemin/absolu/jetable

Six questions que les contrôles ne posent pas : passent-ils depuis un dossier vide, le
programme livré est-il son source, toute sous-commande a-t-elle un appelant ou un mode
d'emploi, une déclaration sans programme le dit-elle, chaque voie du code est-elle
déclarée, le paquet installé est-il le dépôt. Elle relance tous les contrôles, donc
réécrit `verdict.txt`. Chemin ABSOLU : un argument qui commence par un tiret est pris
pour un dossier.

## Refaire un témoin

    python3 controles/<contrôle>.py --gel
    bash controles/<contrôle>.sh --figer

Seulement quand un changement VOULU déplace la sortie, et dans cet ordre : relire
chaque écart, vérifier qu'il est celui qu'on attend, puis refiger et relire la
différence. Un gel refuse de s'écrire si le programme ne tient pas les cas positifs
et négatifs du contrôle : un témoin produit par un programme qui ne fait rien
rassure, et c'est pire que pas de témoin.

## Ce qu'un témoin porte

| champ | ce qu'il dit |
|---|---|
| `commit_depot` | l'état du dépôt au moment du gel |
| `contre_exemple` | deux cas dont les sorties doivent DIFFÉRER |
| `cas` | l'entrée fabriquée et la sortie attendue |

**Le contre-exemple n'est pas décoratif.** Deux programmes qui ne font rien se
comparent égaux. On exige donc que deux cas nommés rendent des sorties
différentes — dans le témoin figé ET dans ce que le programme vient de
produire. Si le rendu confond les deux cas, le contrôle échoue même sans écart.

Trois contrôles lisaient l'atelier vivant — le carnet réel d'un projet, les
arbres réels de la flotte. Un différentiel sur l'état vivant ne prouve que les
chemins que le jour emprunte ; un **témoin** figé sur l'état vivant est pire :
il périme en silence à la première migration, et il recopie la mémoire d'un
autre agent dans ce dépôt-ci.

Leur corpus est donc fabriqué, forme par forme, en reproduisant les formes
relevées dans le vrai. Et **les seuils sont joués des deux côtés, à l'unité** :
48 h / 50 h pour la fenêtre du résumé, 29 j / 31 j pour l'oubli de la confiance,
trois rechutes qui mordent et une quatrième qui passe.

## Pièges rencontrés en figeant

1. **Restaurer un fichier par `mv` lui rend sa DATE** : un cache qui se fie à une date
   ne voit pas la restauration. Toujours `touch` après avoir restauré.
2. **Masquer APRÈS avoir trié range les clés dans l'ordre du haché.** Les noms
   deviennent stables, l'ordre non — le témoin clignote. On masque d'abord, on
   trie ensuite ; et on ne trie JAMAIS une liste sur une empreinte.
3. **Une empreinte se calcule sur le texte que le LECTEUR recompose**, pas sur
   celui qu'on croit avoir écrit : une transmission sur deux lignes laisse sa
   seconde ligne dans le texte.
