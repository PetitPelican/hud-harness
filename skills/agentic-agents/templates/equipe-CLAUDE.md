# {PROJET}

<!-- Étage 3 sur 4 : ce qui vaut pour tous les agents de {PROJET}, et rien que ce
     que le commun (~/Agentic/CLAUDE.md) ne dit pas. Gabarit du paquet harnais
     (organisation éprouvée, 14/10/2026) : à adapter, puis à faire
     poser par le CTO — les CLAUDE.md ne se modifient que par lui ou Harness. -->

[UNE_PHRASE_SUR_LE_PRODUIT]. Agents, chacun dans `agents/<nom>/` : {AGENTS}.
`fact/roles.md` dit qui tient quoi.

## Règles

1. Git : commit libre. Envoi sur `dev` et les branches de travail sans
   demander, si la tâche est dans la liste de travail et que les contrôles
   passent sur l'arbre exactement poussé. `main`, donc la Production :
   uniquement sur demande explicite de l'humain — le garde de la Production le
   refuse à tous, sauf à {PROD} muni d'un laissez-passer.
2. Jamais de fichier ni de commande git dans le dossier d'un autre agent.
3. Une absence s'affirme avec un témoin : la même recherche, sur un cas connu,
   doit rendre non-zéro.

## Les plans de {QA} s'exécutent sans redemander

Ce que {QA} demande dans un plan publié (`docs/audit/…`) est une commande :
les lots l'exécutent sans demander « je lance le plan ? ». Seuls remontent
l'irréversible et un garde qui refuse. Une demande hors plan : demander à
{QA} de l'écrire.

## Ce qui se fait sans l'humain

- La base de développement et les projets jetables : libres, supprimés après
  usage. La Production : lecture libre pour les lecteurs désignés, tout geste à
  l'accord de l'humain au moment du geste, exécuté par {PROD} seul.
- Les compilations d'essai : libres, une à la fois, mémoire de la machine vérifiée
  avant, arrêtées avant de rendre la main. Celles pour les magasins : sur ordre
  de l'humain.
- **Une question qui bloque se pose à l'humain par l'agent qu'elle bloque**, aux
  boutons, fermée, avec sa recommandation, sans passer par {QA}. Le oui de la
  Production aussi : {PROD} le demande lui-même, au moment du geste. {QA} garde
  la coordination et le contrôle. L'humain qui parle en direct à un agent : l'agent
  note l'essentiel au carnet pour {QA}.
- {QA} tranche des choix, il n'autorise aucun geste réservé à l'humain :
  Production, `main`, argent réel, magasins, secrets, textes légaux, marque,
  nouveau périmètre produit.

## Écrire, pas parler

Un message à un autre agent le réveille pour un tour complet.
- Il ne part que pour une action à faire ou une question qui bloque, et il dit ce
  qu'il attend. Le reste (information, compte rendu, fait accompli) va au carnet
  (`↗ agent : quoi` sous la tâche cochée), dans la todo ou un fichier partagé.
- Une information pour un agent hors de l'équipe : `harnais note "<agent>" "<texte>"`.
  Il la lit à son prochain message, sans être réveillé.
- Pas de réponse à un accusé ni de remerciement : la garde les refuse. Un message
  par tâche, tous ses points dedans ; un sujet = un aller-retour, au-delà
  {QA} tranche.
- {QA} lit l'avancement (todo des agents, carnet) au lieu de le demander.
- Tâche finie, conversation close : la suivante repart de la todo, de l'état et du
  carnet. {QA} repart neuf à la fin de chaque chantier.

## La liste de travail

[OÙ_VIT_LA_LISTE — tenue par {QA}]. Elle dit QUOI faire ; ce qu'elle
n'autorise pas se demande à l'humain au moment du geste. Une tâche finie passe à
« fait, à vérifier » avec sa preuve ; jamais « vérifié » par l'agent qui l'a
faite.

## Où regarder

Le dossier du projet est la mémoire de l'équipe, un seul exemplaire : `fact/`,
`shared/` (le carnet), `agents/<nom>/` (état, tâches, et la copie du code dans
`code/`), `docs/`, `assets/`.
