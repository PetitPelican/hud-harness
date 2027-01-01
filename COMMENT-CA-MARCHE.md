# Le harnais — comment ça marche

Pour quelqu'un qui n'a jamais vu ni « boucle agentique » ni « harnais ».

## 1. Le problème

Un agent de code, c'est un modèle de langage à qui on donne un dossier, des outils (lire,
écrire, exécuter) et un but. Trois choses tournent mal, toujours les mêmes :

| | ce qui se passe |
|---|---|
| **Il oublie** | chaque session repart de zéro |
| **Il affirme** | « c'est fait, tout marche », sans avoir vérifié |
| **Il garde ses questions** | une décision qui revient à l'humain finit enterrée dans un paragraphe |

On peut le lui demander : « pense à vérifier », « pense à noter ». Une consigne reste
indicative : c'est le modèle qui décide s'il s'en souvient. **Le harnais fait l'inverse : il
branche des déclencheurs que la machine exécute, que l'agent le veuille ou non.**

```mermaid
flowchart LR
    H([Humain]) -->|le quoi, le pourquoi| A
    A[Agent] -->|le comment| T[Travail]
    T --> G{{Gardes de fin de tour}}
    G -->|ça passe| H
    G -->|ça bloque| A
    A -.lit.-> M[(Mémoire)]
    T -.écrit.-> M
```

## 2. Les déclencheurs

Un déclencheur (un *hook*) est un moment du travail où Claude Code exécute une commande, et
**le code de sortie décide** : `0`, ça passe ; `2`, c'est bloqué, et le message revient à
l'agent, qui doit traiter.

| Moment | Ce que fait le paquet |
|---|---|
| ouverture d'une session | le **briefing** : le cap, l'état, l'étape en cours, ce qui attend l'humain, les fiches de faits à ouvrir |
| chaque message | l'étape en cours, et seulement ce qui a changé depuis |
| avant une commande, une lecture, une écriture | les **gardes** : elles refusent, ou demandent le clic de l'humain |
| avant une question, un message, un sous-agent, une session, une page publiée | une garde pour chacun |
| après un geste | le journal des commits, l'usage de la mémoire, le témoin des clés passées en clair |
| fin de tour | les vingt-deux gardes ci-dessous |

Quatre principes :

- **Une panne se dit.** Une garde du risque (secrets, Production, consignes,
  contournements) qui ne peut pas juger refuse, et dit pourquoi. Une panne ailleurs laisse
  travailler.
- **Pas de repli silencieux.** Sans Python, le lanceur l'écrit, avec le remède. Une version
  de secours dégradée recevrait la confiance de l'originale.
- **PowerShell est jugé comme Bash**, alias et commandes encodées compris.
- **Une seule garde par commande.** Un seul démarrage de Python joue toutes les gardes des
  commandes ; au-delà de 20 secondes, elle refuse d'elle-même plutôt que d'être coupée.

## 3. Les vingt-deux gardes de fin de tour

Quand l'agent s'apprête à rendre la main, chacune peut le renvoyer travailler.
Les numéros sautent : des gardes ont été retirées.

| | Ce qu'elle refuse |
|---|---|
| **B1** | du code a bougé et la todo n'a pas suivi |
| **B4** | une demande suivie (`!cible`) n'a pas été prise en compte |
| **B5** | un chantier partagé fini sans une ligne au carnet d'équipe |
| **B6** | un fichier de faits modifié sans l'accord de l'humain (levée pour un expert) |
| **B7** | un constat écrit sans de quoi le rejouer plus tard |
| **B9** | une vérification tombée qu'on s'apprêtait à ignorer |
| **B10** | la liste des rechutes non rejouée avant d'affirmer |
| **B11** | trois fois la même approche sans changer de méthode |
| **B12** | une affirmation qu'un relecteur indépendant a contredite |
| **B13** | une question nouvelle rangée dans la todo sans être posée |
| **B15** | mémoire partagée entre deux postes : le même passage modifié des deux côtés |
| **B16** | expert : son registre local, qui identifie quelqu'un, est suivi par git |
| **B17** | un message qui demande à l'humain de taper une commande, ou qui tait un geste refusé par le mode auto |
| **B19** | une question posée en clair au lieu des boutons de l'app |
| **B20** | du travail fait sans étape de parcours en cours |
| **B21** | des faits proposés qui attendent, alors que le chantier est clos |
| **B22** | un chantier clos sans que l'état ait bougé |
| **B23** | une todo de plus de quinze tâches ouvertes qui grandit encore |
| **B24** | un message en attente dans HUD que l'agent ignore |
| **B25** | un message d'un coéquipier arrivé pendant le tour, pas lu |
| **B26** | un arrêt sur « j'attends un contrôle » alors qu'une tâche libre reste ouverte |
| **B27** | une tâche secondaire traitée alors que la priorité n° 1 est active |

**Pourquoi B7.** Une tâche reste vraie jusqu'à ce qu'on la fasse ; un constat peut cesser
d'être vrai tout seul. On écrit donc dessous la commande qui le rejoue :

```
- [ ] !haut @user ?constat  **J'ouvre une page de contact ? oui / non**
      oui → tes clients peuvent t'écrire ; 1 h de travail.
      non → ils n'ont que le téléphone ; on ferme le sujet.
      ↻ service :: curl -s -o /dev/null -w '%{http_code}' https://x/contact :: ^404$
```

Elle est rejouée au moment où la question part : elle **tient**, elle **tombe** (la question
disparaît), ou elle est **muette**. Un contrôle qui échoue n'est jamais un constat confirmé.

## 4. La mémoire

Un dossier « notes » unique finit avec le même fait en deux versions. D'où quatre maisons,
chacune avec ce qu'elle refuse.

| | Ce qui y vit | Ce qui n'y va pas |
|---|---|---|
| `brain/fact/` | ce qui est vrai du projet, pour tous ses agents | ce qui est daté, ou propre à un agent |
| `brain/mind/` | où en est **un** agent (`state.md`), ce qui l'attend (`todo.md`, vidée à l'ouverture vers `todo-fait.md` et `todo-sommeil.md`) | l'historique, ce qu'un coéquipier doit savoir |
| `docs/` | décisions et traces datées | ce qui est vrai maintenant |
| mémoire automatique | les leçons de méthode, valables ailleurs | ce qui est propre à un projet |

Ce qu'un agent **produit** (plans, analyses, scripts livrés) va dans `assets/`.

**Un fait dit comment il a été établi** : *mesuré*, *observé*, *lu*, *supposé* ou *dit*, avec
sa date et sa source. L'agent le **propose** (`harnais faits propose`) ; à la fin du chantier,
une question groupée, et l'humain garde, corrige ou rejette. Une fiche naît avec son premier
fait. Ouverte trop longtemps après sa dernière révision, elle dit son âge.

**L'état reste court** (40 lignes) et se met à jour à la clôture d'un chantier. Les décisions
de plus de 90 jours partent en archive, l'index reste.

**La confiance bouge.** Quand un résultat tient, les notes lues en chemin gagnent un peu ;
quand il tombe, elles perdent. Une supposition vieillit deux fois plus vite qu'un fait. Ce qui
ne sert plus s'endort ; `harnais curateur` le montre et archive, sans jamais effacer.

## 5. Deux profils : développeur et expert

Un **développeur** (le défaut) tient les faits d'un projet de code. Un **expert** (juriste,
comptable, conseil) tient le dossier d'un métier. On le déclare dans l'`env` de ses réglages :
`HARNAIS_PROFIL=expert`.

| | développeur | expert |
|---|---|---|
| faits | `base`, puis `stack`, `rules`, `architecture`, `workflow`, `roles` en équipe | un socle (`base`, `sources`, `rules`, `workflow`), puis des fiches libres |
| écrire un fait | avec l'accord de l'humain | c'est son travail |
| ce qui identifie quelqu'un | — | `brain/local/registre.md`, jamais suivi par git |

**Un expert, plusieurs projets** (`HARNAIS_PROJETS=oui`) : une conversation, une fiche
(`fiches/<projet>.md`) et un carnet (`carnets/<projet>.md`) par projet. La fiche et le carnet
sont servis au premier message qui nomme le projet ; l'expert ne bascule jamais lui-même.

## 6. Le parcours : un chantier qui se prouve

La todo porte en tête le chantier en cours :

```
## Parcours — Export des commandes

- [x] 1. Besoin — sortie : les champs validés par l'humain
- [>] 2. Extraction — sortie : un jour réel extrait — contrôle : `python -m pytest tests/export`
- [ ] 3. Chargement — sortie : zéro écart de volume — contrôle : aucun (accord de l'humain)
```

Une seule étape en cours, redite à chaque message. `harnais parcours controle` joue le
contrôle et écrit la preuve, avec l'empreinte du code jugé. Le contrôle d'une étape commencée
ne s'affaiblit plus. `harnais parcours range` archive ce qui est fini.

Des parcours de métier sont livrés : `/fonctionnalite`, `/flux-donnees`, `/powerbi-pilote`,
`/contre-expertise`.

## 7. Celui qui écrit ne juge pas

Se relire dans le même contexte, c'est confirmer son propre biais. `harnais relis` donne le
changement et ses critères à un **juge neuf** : un processus séparé, sans outil, sans la
conversation. Il répond `CONFIRME`, `CONTREDIT` ou `INSUFFISANT`, et rien d'autre. Un juge
muet n'est jamais un accord. L'agent peut lui donner tort, à condition de l'écrire.

## 8. Un agent seul, ou une équipe

**Commencer seul.** Un agent suffit tant qu'une personne suit un chantier à la fois. Une
équipe se justifie quand les responsabilités diffèrent vraiment : quelqu'un met en ligne,
quelqu'un construit, quelqu'un contrôle.

```mermaid
flowchart TB
    subgraph mono["Un agent"]
      P1[projet/] --- F1[brain/fact/ · brain/mind/ · docs/]
    end
    subgraph multi["Une équipe"]
      P2["projet/ — la mémoire commune"] --- A1["agents/OPS/ — seul en Production"]
      P2 --- A2["agents/PO/ — construit"]
      P2 --- A3["agents/QA/ — contrôle et coordonne"]
    end
```

Chaque agent se lance dans **son** dossier : son rôle, ses droits, son état, sa copie de
travail du code. Les réglages ne s'héritent pas ; le paquet s'inscrit dans chacun.

**Se parler coûte un tour.** Le briefing dit à chacun ce que les autres ont en cours, sans
aucun message. Dans l'ordre de préférence :

- le **carnet** d'équipe : `↗ agent : quoi`, sous une tâche ;
- `harnais note` : une information, lue plus tard, sans réveiller ;
- `harnais dis` : un message, seulement pour une action ou une question qui bloque.

Un agent ne peut jamais en **autoriser** un autre : l'accord vient de l'humain. Ses mots sont
gardés (`harnais demandes`), pour que le verdict cite la demande d'origine.

**Deux personnes, deux postes, une mémoire.** `HARNAIS_SYNCHRO=git` partage le `brain/` par
son propre dépôt ; `git-depot` partage tout le dépôt de l'agent, consignes comprises. On
récupère au démarrage, on envoie en fin de tour. Le même passage modifié des deux côtés
s'arrête : rien n'est écrasé, rien n'est forcé.

## 9. Les outils et le modèle

**À chaque métier ses outils.** Les définitions d'outils sont relues à chaque tour ; ceux
qu'un agent n'appelle jamais se paient quand même. La fiche de profil nomme des types
d'outils, le projet dit lequel remplit chaque type (`.claude/outils.json`), et
`harnais outils` refuse le reste.

**Le modèle reste votre choix.** Le harnais n'en impose aucun, ni à l'agent ni à ses
sous-agents. Celui du juge de `harnais relis` se règle par `HARNAIS_JUGE_MODELE`.

## 10. Sous Antigravity

Antigravity ne décrit pas un déclencheur comme Claude Code et ne lit pas ses réponses. Le
lanceur reconnaît sa demande, rejoue la garde au format Claude et traduit la réponse.

- Servi en plus à l'agent, parce qu'Antigravity ne le lit pas seul : les consignes
  (`CLAUDE.md`, `.claude/rules/`), la mémoire automatique, les savoir-faire, les gardes et les
  droits refusés que le projet déclare.
- **Un code d'erreur n'y arrête rien** : le refus doit être écrit. Les gardes du risque
  écrivent donc un refus même en panne.
- Sans équivalent, donc pas branché : le refus de permission, les pages publiées,
  l'ouverture de sessions.
- Le prix : environ un tiers de seconde par outil sur un poste Windows.

Ces mesures valent pour la version essayée (`agy` 1.5.18) ; elles se refont quand il change.

## 11. Comment on sait que ça marche

Le harnais ne fait aucun bruit quand il autorise : un silence ne prouve donc rien.

- **Le battement** : chaque déclencheur note qu'il a tourné, sa durée, ses refus.
- **Le leurre** : `harnais leurre` joue chaque garde, par la commande vraiment déclarée, sur un
  piège qu'elle doit refuser et sur un cas légitime qu'elle doit laisser passer.
- **La mesure** : `harnais mesure` rassemble les chiffres, agent par agent.
- **Le banc** : avant chaque version, des entrées fabriquées sont rejouées et comparées à
  l'octet à un témoin figé. Chaque contrôle porte son contre-exemple : deux programmes qui ne
  font rien se comparent égaux.

La panne la plus vicieuse : tout est installé, et rien ne part. `harnais diagnostic` dit ce qui
a été cherché, ce qui a été trouvé, et par quel shell.

## 12. Ce que ça ne fait pas

- **Ça ne décide pas à la place de l'humain.** Le harnais fait remonter, il ne tranche pas.
- **Ça ne juge pas l'architecture du code.** Les gardes portent sur la forme du travail.
- **Ça ne rattrape pas un mauvais découpage des rôles.** Trois agents mal découpés se marchent
  dessus, harnais ou pas.
- **Ça ne voit pas tout.** Une garde reconnaît des gestes connus ; un contournement écrit
  autrement passe.
- **Ça ne tourne pas sans Python.**

## 13. Cinq idées à retenir

1. Ce qui doit arriver à chaque fois est un déclencheur, jamais une consigne.
2. Ne rien voir n'est pas un succès : vérifié bon, vérifié mauvais, **pas mesuré**.
3. Un mécanisme sans appelant se lit comme présent. Chercher qui déclenche.
4. Celui qui écrit ne peut pas être celui qui juge.
5. Une trace datée a le droit d'être dépassée ; ce qui est vivant se juge sur l'état du jour.
