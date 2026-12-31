# harnais — le socle d'un atelier d'agents

Un agent de code oublie d'une session à l'autre, affirme sans vérifier, et garde ses
questions pour lui. Lui demander d'y penser ne suffit pas. Le harnais est un paquet
pour Claude Code (et Antigravity) qui branche des **déclencheurs** : la machine les
exécute à chaque fois, que l'agent y pense ou non.

Il apporte à chaque agent :

- **une mémoire** dans son projet (`brain/`), relue à chaque ouverture ;
- **des gardes** qui refusent un geste dangereux avant qu'il parte ;
- **une fin de tour** qui le renvoie au travail s'il rend la main dans un mauvais état ;
- **des parcours** : le chantier écrit étape par étape, chacune avec sa preuve.

> **Vous découvrez ?** [`DEMARRER.md`](DEMARRER.md) : de l'installation de l'app à une
> équipe de trois agents, pas à pas, avec les messages à copier-coller.
> **Vous voulez comprendre ?** [`COMMENT-CA-MARCHE.md`](COMMENT-CA-MARCHE.md).

## Ce qu'il faut

- Claude Code, connecté à un compte.
- **Un vrai Python, 3.9 au moins.** Rien d'autre à installer, rien à compiler.
  macOS : `brew install python`. Windows : python.org ou
  `winget install Python.Python.3.13` (pas le `python.exe` du Microsoft Store).
  Linux : celui du système.
- Git. Sous Windows, Git pour Windows : il fournit le `sh` qui lance les déclencheurs.

Sans Python, le paquet le **dit**, et les gardes refusent plutôt que de laisser passer
sans contrôle.

## Monter un atelier sur une machine neuve

> **À l'agent qui lit ceci** : suis ces étapes dans l'ordre ; à chacune, dis ce qui est
> vérifié bon, vérifié mauvais ou pas mesuré, et arrête-toi au premier échec.
> Ne pose rien avant que le banc (étape 2) soit vert.

1. **Le paquet, pour l'utilisateur** :
   ```bash
   claude plugin marketplace add PetitPelican/hud-harness
   claude plugin install harnais@atelier
   ```
2. **Le banc** : `python <dossier du paquet>/controles/banc-deploiement.py`. Il monte un
   atelier, un projet seul et une équipe dans un dossier jetable, et les éprouve.
   Attendu : `0 en échec`.
3. **L'atelier**, à blanc puis pour de bon :
   ```bash
   sh <dossier du paquet>/bin/harnais atelier-monte --racine ~/Agentic --utilisateur <Prénom>
   sh <dossier du paquet>/bin/harnais atelier-monte --racine ~/Agentic --utilisateur <Prénom> --go
   ```
   Il pose la fiche de la machine (`~/.claude/CLAUDE.md`), les consignes communes
   (`~/Agentic/CLAUDE.md`) et le poste du CTO (`~/Agentic/CTO`). Il n'écrase rien.
4. **Remplir** la fiche de la machine et le cap du CTO (`~/Agentic/CTO/brain/fact/base.md`).
5. **Inscrire le paquet chez le CTO** : dans `~/Agentic/CTO`,
   `claude plugin install harnais@atelier --scope project`.
6. **Rendre la main** : l'humain ouvre une session dans `~/Agentic/CTO`. La preuve est le
   briefing d'entrée. Le CTO monte ensuite les projets.

Le détail est dans la compétence `/agentic-init`.

## Poser le harnais sur un projet

```bash
claude plugin marketplace add PetitPelican/hud-harness --scope project
claude plugin install harnais@atelier --scope project
harnais adopte          # dit ce qu'il poserait, n'écrit rien
harnais adopte --go     # pose la mémoire brain/ et déclare le paquet
```

Une équipe naît en un geste : `harnais adopte --equipe OPS,PO,QA --modeles ops,po,qa
--code <dépôt>`. Chaque agent a son dossier, son rôle, ses droits, son état et sa copie
de travail du code.

**L'installation se fait dans CHAQUE dossier d'où un agent démarre** : la racine s'il est
seul, chaque `agents/<nom>/` en équipe. Un dossier qui *déclare* le paquet sans y être
*inscrit* ne le charge pas, et rien ne le dit. `harnais equipe-vue` montre, agent par
agent, si le paquet est déclaré, inscrit et réellement servi.

## La mémoire d'un projet

| | |
|---|---|
| `brain/fact/` | les faits du projet : la base d'abord, puis chaque fiche avec son premier fait |
| `brain/mind/` | l'état d'un agent, `state.md` et `todo.md` ; en équipe, un jeu par agent |
| `docs/` | les traces datées : décisions, archives |

Un projet resté sur l'ancienne organisation n'est plus lu depuis la 1.4.0 : le harnais le
reconnaît, le dit, et nomme la version qui le convertit (la 1.3.2).

## Ce que les gardes refusent

Avant qu'un geste parte :

| Garde | Ce qu'elle arrête |
|---|---|
| **secrets** | toute commande ou lecture qui afficherait une clé ; un commit qui en ferait entrer une |
| **Production** | une mise en ligne sans le oui de l'humain, ou par un agent qui n'est pas nommé |
| **envois** | un `push` ou une fusion vers `main`, `master`, `dev`… attend le clic de l'humain ; les branches de travail sont libres |
| **contournements** | essai affaibli ou effacé, vérification sautée, historique réécrit, échec maquillé, erreur avalée |
| **consignes** | l'écriture d'un `CLAUDE.md` par un agent qui n'en est pas gardien |
| **mémoire** | un commit de code sans état à jour ; un fait modifié sans accord |
| **questions** | une question à l'humain sans son motif : l'agent décide seul de ce qui lui revient |
| **sous-agents** | la lecture d'images en masse sans l'accord de l'humain |
| **sessions, messages** | une seconde session pour un agent qui en a une ; un message qui n'est qu'un accusé de réception |
| **artefacts** | une page neuve quand il en existe une à reprendre |

Quand l'humain dit oui, son accord cité ouvre un laissez-passer limité dans le temps :
`harnais laissez-passer` (Production), `harnais laissez-passer-lot` (images),
`harnais laissez-passer-contournement`. Tout est journalisé.

**Ouvrir la Production d'un projet.** Ses règles la ferment par un en-tête ; l'humain peut
y ajouter `production-oui: non` pour que l'agent nommé mette en ligne sans demander :

```
---
production: main
production-commandes: deployer.sh
production-oui: non
---
```

La fin de tour a ses propres gardes : la liste est dans
[`COMMENT-CA-MARCHE.md`](COMMENT-CA-MARCHE.md).

## Les commandes utiles

Tout ce qui écrit est **à blanc par défaut** ; `--go` (ou `--apply`) écrit. La liste
complète : `harnais --help`, ou `harnais catalogue --json` pour un programme.

**Voir**

| | |
|---|---|
| `harnais equipe-vue` | l'état de chaque projet et agent ; `--html`, `--json` |
| `harnais mesure` | versions, renvois par garde, mémoire, savoir-faire, parcours |
| `harnais leurre` | joue chaque garde sur un cas piégé et un cas légitime |
| `harnais diagnostic` | ce que le paquet trouve ici, ce qu'il ne trouve pas, et pourquoi |
| `harnais verifie` | une vérification datée du poste, lisible par une application de suivi |
| `harnais versions` | la version chargée par chaque agent à sa dernière ouverture |

**Travailler**

| | |
|---|---|
| `harnais parcours` | l'étape en cours ; `controle` joue sa preuve, `range` archive le fini, `etat --json` pour un tableau de bord |
| `harnais relis` | la relecture du code par un juge à contexte neuf |
| `harnais faits` | proposer un fait, le trancher, voir les fiches vides ou froides |
| `harnais demandes` | ce que l'humain a demandé, mot pour mot |
| `harnais passation` | le récapitulatif que la conversation suivante recevra |
| `harnais dis` | un message à un coéquipier : il ouvre un tour chez lui |
| `harnais note` | une information, lue à son prochain message, sans le réveiller |
| `harnais ecart` | ce qui change entre deux captures d'écran, dit en texte |
| `harnais pbi` | un rapport Power BI lu en texte : pages, visuels, mesures, dépendances |

**Entretenir**

| | |
|---|---|
| `harnais mise-a-niveau` | complète un projet `brain/` ; `--atelier` fait le diagnostic de tous |
| `harnais equipe` | passe un projet en équipe, ou lui ajoute un agent |
| `harnais demenage` | passe une équipe à « un dossier par agent » |
| `harnais profil` | donne à un agent en place le profil d'une autre fiche |
| `harnais outils` | n'ouvre à un agent que les outils de son métier |
| `harnais savoir-faire` | ce qui sert, ce qui est oublié, ce qui peut partir |
| `harnais repetitions` | les gestes refaits d'une session à l'autre, à ranger en outil |
| `harnais curateur` | la mémoire automatique : ce qui sert, ce qui dort |
| `harnais etat`, `harnais decisions` | archivent l'état trop long, les décisions anciennes |
| `harnais menage` | les caches à supprimer, les mémoires trop grosses |
| `harnais sauvegarde` | recopie la mémoire des agents choisis dans un dépôt privé |
| `harnais bascule` | passe un projet de crochets écrits à la main au paquet |
| `harnais savoirs` | recopie les savoir-faire là où Antigravity les lit |

### Changer le profil d'un agent (1.4.0)

    harnais profil DOSSIER                                 son profil d'aujourd'hui
    harnais profil DOSSIER --vers qa                       l'aperçu : ajouté, retiré, gardé, à relire
    harnais profil DOSSIER --vers qa --go --empreinte E    écrire ce que l'aperçu a montré
    harnais profil DOSSIER --annule --go                   revenir à l'état d'avant, à l'octet

Changent : la fiche de métier, ses savoir-faire, ses outils, ses variables, ses
sous-agents. Ne bougent jamais : la mémoire, le code, les savoir-faire propres à l'agent,
les phrases de rôle écrites à la main. La fiche est copiée dans `.claude/rules/profil.md`
et suit sa source : on corrige la fiche, jamais la copie. Refusé sans rien écrire : un
agent au travail, un aperçu périmé, des réglages illisibles, un passage vers ou depuis le
profil `expert`.

### Sauvegarder les mémoires

`harnais sauvegarde inventaire` dit ce qui partirait et ce qui reste, avec la raison ;
`preparer` recopie les agents **nommés** dans un dépôt local ; `envoyer` le pousse vers un
dépôt privé ; `restaurer` le remet sur un poste. Ne partent jamais : les conversations, le
code, un fichier de secrets ou qui porte une clé, `brain/local/`. Deux listes, une entrée
par ligne, règlent le poste : `~/.claude/harnais-sauvegarde-mentions` (ce qu'aucun fichier
envoyé ne doit contenir ; sans elle, l'envoi est refusé) et
`~/.claude/harnais-sauvegarde-exclus` (les agents jamais lus).

## Mettre à jour

    harnais maj A B          ce qui serait fait pour ces dossiers, sans rien écrire
    harnais maj A B --go     fait, puis relit le registre pour le prouver
    harnais aligne --go      en équipe : aligne les agents d'un même dépôt

Agents arrêtés : la commande ne sait pas si l'un d'eux travaille. Chacun prend la nouvelle
version **à son prochain démarrage**. Les nouveautés sont dans
[`NOUVEAUTES.md`](NOUVEAUTES.md).

Le cache de Claude Code suit le **numéro de version**, jamais le contenu : publier une
correction sans monter le numéro laisse les postes sur l'ancien code.

## Sous Antigravity

    agy plugin install <dossier du paquet>

Le même paquet garde un agent Gemini : briefing, refus, demandes, fin de tour. Il lui sert
aussi les consignes, la mémoire automatique et les droits refusés du projet, qu'Antigravity
ne lit pas seul. Ce qui n'a pas d'équivalent est dit à l'agent au début de session. Le
détail est dans [`COMMENT-CA-MARCHE.md`](COMMENT-CA-MARCHE.md).

`harnais filet antigravity --go` ajoute un filet : les fichiers de secrets interdits dans les
réglages d'Antigravity lui-même, si nos gardes ne démarrent pas. Il couvre la racine du projet
et le dossier personnel, pas les sous-dossiers, et interdit aussi d'y écrire. `--retire --go`
l'enlève ; vos propres lignes restent.

## Sous OpenCode

Le même paquet garde un agent OpenCode (mesuré sur la 2.6.7). Depuis le paquet :

```
python py/main.py opencode          # son état, sans rien écrire
python py/main.py opencode --go     # poser, pour tous les agents OpenCode du compte
python py/main.py opencode --retire --go
```

OpenCode charge un petit module (`opencode/harnais.ts`) qui passe chaque geste aux gardes
du paquet : les mêmes que sous Claude Code, tirées de la même liste (`hooks/hooks.json`).
Briefing à l'ouverture, refus avant un geste, sous-agents et outil de code compris, renvoi en
fin de tour, refus écrits dans les réglages du projet. Les `CLAUDE.md` et les savoir-faire de
`.claude/skills`, OpenCode les lit seul.

La pose prend effet tout de suite sur un serveur OpenCode déjà ouvert, agents au travail compris.

Ce qui diffère :

- **Un module en panne laisse tout passer, sans un mot.** `opencode` (sans option) dit quand
  le module s'est chargé pour la dernière fois ; « jamais » après une session veut dire que rien
  n'est gardé.
  Un filet reste : `opencode --go` interdit aussi les fichiers de secrets dans les réglages
  d'OpenCode, qui les refuse sans nous (une commande à joker et l'outil de recherche passent).
- **En mode `--auto`, un geste qui demande l'accord de l'humain est refusé** : OpenCode
  l'accorderait sans personne.
- En une commande `opencode run`, la session se ferme avant les gardes de fin de tour ; elles
  jouent dans le terminal interactif et avec le serveur.
- Pas mesuré : les outils d'un serveur MCP, macOS et Linux.

## Ce que contient le dépôt

| | |
|---|---|
| `hooks/hooks.json` | les dix-neuf déclencheurs ; chacun lance le lanceur, rien d'autre |
| `bin/harnais` | le lanceur : il trouve Python, ou dit qu'il manque |
| `py/` | le programme, en Python, bibliothèque standard seule |
| `skills/` | les compétences : monter un atelier, un projet, une équipe ; les parcours de métier |
| `criteres-*.md` | les critères des juges, livrés avec le paquet pour que l'agent jugé ne les change pas |
| `rechutes.md` | l'amorce de la liste de contrôle rejouée avant d'affirmer |
| `tests/`, `controles/` | les essais (`python3 -m unittest discover tests`) et le banc ([`LISEZMOI.md`](controles/LISEZMOI.md)) |

L'état du paquet (témoins, journaux, listes) vit dans le dossier de données que Claude Code
lui donne : une mise à jour remplace le code, jamais ce qui a été appris.

Pour l'essayer sans rien installer : `claude --plugin-dir <dossier du dépôt>`.

## Licence

Logiciel libre, sous licence GNU Affero General Public License, version 3 (AGPL-3.0) : voir
[LICENSE](LICENSE). Copyright © 2026 PetitPelican. Une version modifiée, distribuée ou
servie à d'autres par le réseau, doit publier son code sous la même licence.
