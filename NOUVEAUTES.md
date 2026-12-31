# Nouveautés

Ce qui change pour qui utilise le paquet. Un changement qui casse un usage existant est
marqué **à savoir**.

## 1.6.2

- **Garde mémoire machine** : quand l'outil local `mac-memoire` est installé sur le poste, `garde-commande` demande que les commandes lourdes au premier plan (compilations mobiles/web, suites d'essais complètes, émulateur) passent par `mac-memoire lance`, et les démarrages de services en fond (simulateur, base locale, VM locale, `docker compose up -d`) par `mac-memoire prends --cle … --temoin …`. Silencieux sur les postes sans `mac-memoire`, sans jamais freiner les petites commandes.

## 1.6.1

- **La garde des secrets juge enfin tous les fichiers de sa liste.** Un tri rapide, avant elle, ne laissait juger que quelques noms : `cat cle.pem`, `id_rsa`, `.npmrc`, `credentials.json`… passaient, comme `grep -r` et `rg` en 1.6.0. Le tri est supprimé. **À savoir** : lire ces fichiers, permis par erreur jusqu'ici, est maintenant refusé.
- Essais : chaque nom de la liste passe par le vrai crochet ; un échec chez GitHub se lit sans compte.

## 1.6.0

- **Une recherche large ne montre plus un secret.** Chercher dans tout un dossier (outil de recherche, `grep -r`, `rg`, `git grep`) affichait aussi les lignes d'un fichier de secrets que Git n'ignore pas. La recherche est refusée si, et seulement si, elle en montrerait une ; le refus donne le fichier à exclure. Un filtre `*.json` n'est plus refusé d'office.
- **Un filet sous OpenCode et Antigravity** (`harnais filet --go`) : les fichiers de secrets sont aussi interdits dans les réglages de l'app, pour le cas où nos gardes ne démarrent pas. Il se pose avec `harnais opencode --go` ; vos propres réglages restent. **À savoir** : sous Antigravity, il ne couvre que la racine du projet et le dossier personnel, et un agent n'y écrit plus non plus un `.env`.

## 1.5.0

- **Le harnais garde aussi les agents OpenCode** (`harnais opencode --go`) : les mêmes gardes que sous Claude Code, à l'ouverture, avant chaque geste et en fin de tour. **À savoir** : un module en panne ne se voit pas seul (`harnais opencode` le dit) ; en mode `--auto`, un geste qui demande l'accord est refusé.

## 1.4.4

- **Garde des envois (`dev-oui: non`)** : un projet dont les règles (`fact/rules.md`) portent `dev-oui: non` ne demande plus le clic pour pousser ou fusionner vers `dev` ; `main`, toute branche de Production déclarée et toute cible illisible gardent le clic. Retirer la ligne le rétablit aussitôt.

## 1.4.3

- **Fichier de sommeil** : une tâche libre endormie en même temps qu'un chantier n'y passe plus pour une étape de ce chantier.
- **Guide** : Python, Git et le harnais dès la page d'entrée ; un bouton pour installer le harnais ; la page d'accueil se rouvre depuis les Réglages.
- Noms d'exemple neutres dans les essais.

## 1.4.2

- **Des réglages abîmés ne sont plus remplacés.** À la pose, un fichier de réglages illisible était pris pour un fichier absent : ses permissions étaient perdues. La pose s'arrête et le dit. Un fichier valide enregistré avec une marque d'ordre des octets est lu normalement.
- **Le montage d'un atelier rend un résultat lisible** : `atelier-monte --json`, et un code de sortie relu sur le disque. `--sans-poste` n'écrit rien hors de la racine. Sans dépôt git dans le dossier du CTO, la pose s'arrête au lieu de remonter dans un dossier parent.
- **Guide** : ce qu'il faut avant de commencer, le CTO, vider la conversation d'un agent.

## 1.4.1

- Un geste refusé par le mode auto est rappelé une fois en fin de tour, seulement si l'agent
  ne l'a pas dit à l'humain.
- **La todo se vide toute seule.** À l'ouverture d'une session, les tâches finies partent dans
  `todo-fait.md`, et celles qui n'ont pas bougé depuis quatorze jours (dont cinq où l'agent a été ouvert) dans `todo-sommeil.md`.
  Rien n'est effacé.
- **À savoir** : quinze tâches ouvertes au plus. Au-delà, une liste qui grandit encore est
  renvoyée en fin de tour ; un chantier « Parcours » compte pour une seule.

## 1.4.0

- **Changer le profil d'un agent** : `harnais profil` montre ce qui change, l'écrit, et sait
  revenir en arrière.
- **À savoir** : un projet resté sur l'ancienne organisation de la mémoire n'est plus lu. Le
  harnais le nomme et dit comment le convertir avec la 1.3.2.
- **À savoir** : un dépôt sans mémoire n'est plus refusé au commit pour l'absence d'état ;
  seul le contenu est jugé (secrets, conflits).
- Une garde a une minute avant d'être coupée ; un poste chargé ne la fait plus sauter.
- **À savoir** : le harnais n'impose plus de modèle aux sous-agents ; `HARNAIS_FORFAIT` n'a
  plus d'effet.
- Trois renvois de fin de tour retirés : la forme d'une question dans la todo, une décision
  annoncée, un geste refusé par le mode auto.
- Des réglages illisibles se disent en clair et ne sont plus réécrits.
- Commandes retirées : `memoire`, `brain-migre`. Documentation refaite, plus courte.

## 1.3

- `harnais maj` met à jour plusieurs dossiers d'un coup et prouve chacun.
- La sauvegarde des mémoires envoie vers un dépôt privé, après avoir tout relu.
- Le code d'un dépôt imbriqué se juge contre la mémoire de l'agent.

## 1.1 et 1.2

- `harnais sauvegarde` : inventaire, préparation, restauration.

## 1.0

- Le paquet a son dépôt public, `PetitPelican/hud-harness`. `harnais adopte`,
  `mise-a-niveau` et `bascule` déplacent un projet qui déclare l'ancienne adresse.
- `harnais dis`, `harnais note`, `harnais passation`.
- Les savoir-faire et les gardes d'un projet sont servis aussi sous Antigravity.
