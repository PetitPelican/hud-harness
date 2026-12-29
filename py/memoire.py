# -*- coding: utf-8 -*-
"""OÙ VIT LA MÉMOIRE D'UN PROJET — une seule autorité, pour tous.

Ce n'est pas un hook : c'est le module que les autres importent. Compté le
08/09/2026, **huit programmes** résolvaient chacun de leur côté l'emplacement de
la mémoire. Tant qu'ils sont d'accord ça ne se voit pas ; le jour où
l'emplacement change, un oublié ne proteste pas — il lit l'ancien endroit, le
trouve vide, et se tait.

DEUX FORMES SONT SERVIES.

    brain      <projet>/brain/fact/ et <projet>/brain/mind[/<nom>]/
    équipe     <projet>/fact/, <projet>/shared/, <projet>/agents/<nom>/

L'ANCIENNE ORGANISATION (`.fact/`, `.mind/`, `memoire/`) N'EST PLUS LUE depuis la
1.4.0 (décision du 28/12/2026). Elle reste RECONNUE et NOMMÉE (`Forme.Ancienne`,
`message_ancienne`) : un projet resté dessus doit l'apprendre à l'ouverture,
jamais tomber dans un silence qui ressemble à « tout va bien ».

LE REPÈRE EST `--git-common-dir`, JAMAIS `--show-toplevel`. Le second rend
l'arbre de travail COURANT : appelé depuis les trois copies d'un projet il rend
trois chemins, donc trois mémoires.

`resous()` rend TOUJOURS une FORME NOMMÉE : elle ne se devine jamais de la
présence d'un dossier.
"""
import os
import sys

# LA FORME CIBLE — décidée par le commanditaire le 10/09/2026, en même temps que les
# mots. Un CERVEAU, plusieurs ESPRITS.
#
#   mono   <projet>/brain/fact/              les faits du projet
#          <projet>/brain/mind/              state.md · todo.md
#
#   multi  <racine>/brain/fact/              COMMUN aux agents, + roles.md
#          <racine>/brain/mind/<nom>/        un esprit par agent
#          <racine>/brain/workspace/         le carnet commun
#
# Le dossier est TOUJOURS à la racine. `brain/` a-t-il son propre dépôt git ? Cela
# ne décide que d'une chose, où l'on commite.
BRAIN = "brain"

_VUS = {}


def git(depart, args):
    """LA MÊME QUESTION N'EST POSÉE QU'UNE FOIS PAR PROCESSUS.

    DÉFAUT MESURÉ le 10/09/2026 (audit P4), avec un faux `git` qui journalise :
    **UN briefing lançait DIX-NEUF fois `git`** — dix `--git-common-dir` et neuf
    `--show-toplevel`, c'est-à-dire DEUX questions posées dix-neuf fois. À 10 ms
    le lancement, ces 19 processus sont la totalité du coût du hook : 0,17 s
    mesurés, 0,19 s pour 19 `git` seuls. Le hook le plus cher de l'atelier ne
    calculait rien, il redemandait.

    La mise en cache est SANS RISQUE DE PÉREMPTION, et c'est ce qui la rend
    acceptable ici : la racine d'un dépôt ne peut pas changer pendant qu'un hook
    s'exécute. Le cache meurt avec le processus — il ne peut donc pas servir une
    réponse d'hier, ce qui est exactement le défaut que ce dispositif existe pour
    éviter. On ne met en cache QUE ces questions de topologie ; rien qui décrive
    un CONTENU.
    """
    cle = (str(depart), tuple(args))
    if cle in _VUS:
        return _VUS[cle]
    r = git_sans_cache(depart, args)
    _VUS[cle] = r
    return r


def dossier_info(chemin):
    """Le dossier `info` d'un VRAI dépôt, créé s'il manque ; faux sinon. On n'écrit jamais dans
    un `.git` qui n'existe pas : le créer ferait passer tout ce qui est dessous pour un dépôt."""
    info = os.path.dirname(chemin)
    if not os.path.isfile(os.path.join(os.path.dirname(info), "HEAD")):
        return False
    try:
        os.mkdir(info)
    except FileExistsError:
        pass
    except OSError:
        return False
    return True


def git_sans_cache(depart, args):
    import subprocess
    try:
        o = subprocess.run(["git"] + list(args), cwd=str(depart), stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except (OSError, ValueError):
        return None
    if o.returncode != 0:
        return None
    s = o.stdout.decode("utf-8", "replace").strip()
    return s if s else None


def depart_defaut():
    """Le point de départ : `CLAUDE_PROJECT_DIR`, sinon le dossier courant."""
    d = os.environ.get("CLAUDE_PROJECT_DIR")
    if d:
        return d
    try:
        return os.getcwd()
    except OSError:
        return "."


# ── arithmétique de chemins ──────────────────────────────────────────────

def _composants(p):
    """Les composants d'un chemin, comme `Path::components()` : les séparateurs
    répétés et les `.` disparaissent."""
    p = str(p)
    if os.sep != "/":
        p = p.replace(os.sep, "/")
    return [c for c in p.split("/") if c and c != "."]


def _strip_prefix(p, base):
    """`Path::strip_prefix` : le reste de `p` sous `base` (composant par
    composant — `/d/Projet` n'est pas un préfixe de `/d/Projet PO/x`), ou None.
    Le reste est une liste de composants, vide si les deux se confondent."""
    if os.path.isabs(str(p)) != os.path.isabs(str(base)):
        return None
    a, b = _composants(p), _composants(base)
    if a[:len(b)] == b:
        return a[len(b):]
    return None


def _canon(p):
    """`Path::canonicalize` : le chemin résolu, ou None s'il n'existe pas."""
    p = str(p)
    if not os.path.exists(p):
        return None
    try:
        return os.path.realpath(p)
    except (OSError, ValueError):
        return None


def natif(p):
    """Un chemin rendu par git, écrit comme le système l'écrit. Sous Windows git
    rend `C:/dossier/…` et Python `C:\\dossier\\…` : comparés tels quels, le même
    dossier n'était jamais lui-même (mesuré par la CI Windows, 16/10/2026 :
    déménagement refusé, « n'est pas le checkout principal »)."""
    if p and os.name == "nt":
        return os.path.normpath(p)
    return p


def racine_depot(depart):
    """La racine du dépôt PRINCIPAL — la même depuis tous ses arbres de travail."""
    g = git(depart, ["rev-parse", "--path-format=absolute", "--git-common-dir"])
    if g is None:
        return None
    if os.path.basename(g) == ".git":
        return natif(os.path.dirname(g))
    return None


def arbre_courant(depart):
    """L'arbre de travail COURANT — celui d'où l'on parle."""
    return natif(git(depart, ["rev-parse", "--show-toplevel"]))


def lot(depart):
    """`agents/<nom>` si l'agent en est un, sinon `""`.

    La POSITION d'un agent se mesure dans SON arbre de travail, l'IDENTITÉ du
    dépôt sur le dépôt principal : les confondre était le défaut du 08/09/2026.
    """
    a = arbre_courant(depart)
    if a is None:
        return ""
    d, a = _canon(depart), _canon(a)
    if d is None or a is None:
        return ""
    p = _strip_prefix(d, a)
    if p is None:
        return ""           # hors de l'arbre : comme relative_to qui lève
    if len(p) >= 2 and p[0] == "agents":
        return "%s/%s" % (p[0], p[1])
    return ""


class Forme(object):
    """LA FORME D'UN PROJET — une valeur, plus une déduction.

    Elle était lue huit fois de suite sur la présence d'un dossier. Un dossier
    qui déménage change alors huit comportements à la fois, dont le contrat que
    `mind-guard` exige d'un état d'agent. Ici elle se transporte.
    """
    # Aucun dépôt au-dessus : la plupart des gardes ne s'appliquent pas.
    HorsDepot = "HorsDepot"
    # UN DÉPÔT, ET AUCUNE MÉMOIRE — le cas normal avant adoption. Il portait le
    # nom `HorsDepot` jusqu'au 26/09/2026 : le diagnostic écrivait « forme :
    # hors-depot » et, à la ligne suivante, la racine du dépôt (audit § 6 ③).
    # Même comportement partout : seul le nom change.
    SansMemoire = "SansMemoire"
    # L'ORGANISATION D'AVANT `brain/`, reconnue et plus servie : ni `fact` ni
    # `mind`, `projet` nomme le dossier trouvé. Voir `message_ancienne`.
    Ancienne = "Ancienne"
    # `<racine>/brain/` porte tout, mono comme multi. Une seule règle.
    Brain = "Brain"
    # LES DEUX À LA FOIS. État qu'une migration interrompue laisse derrière
    # elle. On ne choisit PAS : un choix silencieux lit le mauvais fichier et se
    # tait. L'appelant décide quoi faire d'une ambiguïté nommée.
    Ambigue = "Ambigue"
    # L'ÉQUIPE (décision du 14/10/2026 : un dossier par agent). Le dossier du
    # projet EST la mémoire, avec son propre dépôt : `X/fact/`, `X/shared/`,
    # `X/agents/<nom>/` (badge, `state.md`, `todo.md`, et `code/`, la copie du
    # code de l'agent). Plus de `brain/` : ce qu'il portait monte d'un étage.
    Equipe = "Equipe"


_MOTS = {
    Forme.HorsDepot: "hors-depot",
    Forme.SansMemoire: "sans-memoire",
    Forme.Ancienne: "ancienne",
    Forme.Brain: "brain",
    Forme.Ambigue: "AMBIGUE",
    Forme.Equipe: "equipe",
}


def forme_mot(forme):
    return _MOTS[forme]


def a_des_faits(forme):
    """Vrai quand la forme sépare les faits de l'état."""
    return forme in (Forme.Brain, Forme.Ambigue, Forme.Equipe)


Forme.mot = staticmethod(forme_mot)
Forme.a_des_faits = staticmethod(a_des_faits)


class Resolution(object):
    """Tout ce qu'un appelant doit savoir, résolu UNE fois.

    `fact` et `mind` sont absolus. `prefixe_fact` est le même dossier vu depuis
    le DÉPÔT QUI PORTE SES COMMITS, avec sa barre finale — c'est ce que `git
    diff --cached` rend, et c'est la seule forme contre laquelle une garde de
    commit peut comparer. Ce dépôt n'est PAS toujours la racine : c'est l'arbre
    courant, ou `brain/` quand il a son propre dépôt.
    `base_des_prefixes` le nomme (audit § 6 ③ : ce texte disait « la racine du
    dépôt », et le contrat JSON ne nommait aucune base).

    Champs (chemins en `str`, ou None) :

    forme          une constante de `Forme`.
    racine         le dépôt PRINCIPAL — le même depuis tous ses arbres de
                   travail. C'est lui qui décide où vit la mémoire.
    arbre          l'arbre de travail COURANT — celui d'où l'on parle. C'est LUI
                   qui donne les préfixes, parce que `git diff --cached` rend
                   des chemins relatifs à l'arbre courant. Les confondre ne se
                   voit que dans un worktree, et alors la garde compare des
                   chemins qui ne se rencontrent jamais.
    projet         le dossier qui porte la mémoire (None hors forme) ; en forme
                   ancienne, l'ancien dossier trouvé.
    lot            `agents/<nom>` — nu, c'est un identifiant.
    prefixe_lot    le même avec sa barre finale, ou vide. C'est un PRÉFIXE de
                   chemin, et les deux ne s'échangent pas.
    nom_agent      le NOM nu de l'agent (`Projet QA`), sans `agents/`. En `brain/` c'est
                   lui qui nomme le sous-dossier de `mind/` — `agents/` n'existe
                   plus dans le cerveau, il ne désigne que le dossier de
                   LANCEMENT dans le code.
    fact, mind     les faits (communs) et l'état (de l'agent).
    workspace      le carnet commun. N'existe qu'en équipe — en mono il n'y a
                   personne à qui écrire, et un dossier vide se lirait comme un
                   carnet muet.
    brain_autonome `brain/` a-t-il son PROPRE dépôt git ? Ne décide plus que d'une
                   chose : où l'on commite la mémoire.
    prefixe_mind   L'ESPRIT VU DEPUIS LE DÉPÔT QUI PORTE LES COMMITS — avec barre
                   finale. Composé à la main, il visait un nom qui n'existait
                   plus et laissait passer un état sans en-tête (10/09/2026).
    """
    __slots__ = ("forme", "racine", "arbre", "projet", "lot", "prefixe_lot",
                 "nom_agent", "fact", "mind", "workspace", "brain_autonome",
                 "prefixe_projet", "prefixe_fact", "prefixe_mind")

    def __init__(self, forme=Forme.HorsDepot, racine=None, arbre=None, projet=None,
                 lot="", prefixe_lot="", nom_agent="", fact=None, mind=None,
                 workspace=None, brain_autonome=False, prefixe_projet="",
                 prefixe_fact="", prefixe_mind=""):
        self.forme = forme
        self.racine = racine
        self.arbre = arbre
        self.projet = projet
        self.lot = lot
        self.prefixe_lot = prefixe_lot
        self.nom_agent = nom_agent
        self.fact = fact
        self.mind = mind
        self.workspace = workspace
        self.brain_autonome = brain_autonome
        self.prefixe_projet = prefixe_projet
        self.prefixe_fact = prefixe_fact
        self.prefixe_mind = prefixe_mind

    def __repr__(self):
        return "Resolution(%s)" % ", ".join(
            "%s=%r" % (k, getattr(self, k)) for k in self.__slots__)

    def __eq__(self, autre):
        return (isinstance(autre, Resolution)
                and all(getattr(self, k) == getattr(autre, k) for k in self.__slots__))

    __hash__ = None

    def base_des_prefixes(self):
        """Le dossier depuis lequel se lisent `prefixe_fact`, `prefixe_mind` et
        `prefixe_projet` — `None` quand il n'y a rien à préfixer."""
        if self.forme == Forme.Equipe:
            return self.projet
        if self.forme == Forme.Brain and self.brain_autonome:
            return self.projet
        if self.forme == Forme.Brain:
            return self.arbre
        return None

    def workspace_prevu(self):
        """OÙ LE CARNET D'ÉQUIPE DOIT VIVRE — qu'il existe déjà ou non.

        `workspace` ci-dessus ne rend le chemin que si le dossier EST là : c'est
        ce qu'il faut pour lire. Pour CRÉER, il faut l'emplacement prévu, et
        c'est ce que cette fonction rend.

        Une seule règle, ici : écrite aussi dans `carnet`, elle avait créé un
        carnet que le résolveur ne voyait pas (10/09/2026). Sans mémoire servie,
        pas d'emplacement : un carnet créé là n'aurait aucun lecteur.
        """
        if self.forme == Forme.Equipe:
            return os.path.join(self.projet, "shared") if self.projet is not None else None
        if self.forme == Forme.Brain:
            # Le cerveau range le commun avec le reste du commun.
            return os.path.join(self.projet, "workspace") if self.projet is not None else None
        return None


# ── L'ANCIENNE ORGANISATION : reconnue, nommée, jamais lue ─────────────────

def _isdir(*p):
    return os.path.isdir(os.path.join(*p))


def anciens_faits(depart, arbre, racine):
    """L'ancien dossier de FAITS — `.fact/` en remontant jusqu'à l'arbre de
    travail, ou l'ancienne `memoire/` à la racine —, sinon None. Un dossier
    `memoire/` quelconque ne compte pas : il doit porter l'ancienne forme."""
    p = str(depart)
    while True:
        if _isdir(p, ".fact"):
            return os.path.join(p, ".fact")
        q = os.path.dirname(p)
        if p == arbre or not q or q == p:
            break
        p = q
    m = os.path.join(racine, "memoire")
    if _isdir(m, ".fact") or _isdir(m, ".mind"):
        return m
    try:
        noms = os.listdir(os.path.join(m, "agents"))
    except OSError:
        noms = []
    return m if any(_isdir(m, "agents", n, ".mind") for n in noms) else None


def ancien_etat(depart, arbre):
    """Un `.mind/` qui porte un état, en remontant jusqu'à l'arbre de travail."""
    p = str(depart)
    while True:
        d = os.path.join(p, ".mind")
        if any(os.path.isfile(os.path.join(d, n)) for n in ("state.md", "todo.md")):
            return d
        q = os.path.dirname(p)
        if p == arbre or not q or q == p:
            return None
        p = q


# La dernière version qui convertit l'ancienne organisation.
VERSION_QUI_CONVERTIT = "1.3.2"


def message_ancienne(res, depuis=None):
    """CE QU'ON DIT D'UN PROJET RESTÉ SUR L'ANCIENNE ORGANISATION — les mêmes mots
    partout (briefing, diagnostic, vue, adoption, mise à niveau). Des lignes."""
    import adopte
    import socle
    d = str(res.projet)
    vu = socle.chemin_affiche(depuis or res.racine or os.path.dirname(d), d)
    l = ["Ce projet garde sa mémoire dans `%s/`, l'ancienne organisation. Le harnais ne la lit" % vu,
         "plus depuis la 1.4.0 : ni cap, ni état, ni tâches, ni garde de la mémoire.",
         "Rien n'y a été touché. La convertir en `brain/`, sessions du projet arrêtées :"]
    if os.path.basename(d) == ".mind":
        # À la racine du dépôt : l'état d'un agent garde son nom.
        de = socle.chemin_affiche(res.racine or os.path.dirname(d), d)
        nom = "/" + res.nom_agent if res.nom_agent else ""
        l += ["    mkdir -p brain%s && git mv '%s' 'brain/mind%s'" % ("/mind" if nom else "", de, nom),
              "    harnais adopte --go        (pose les faits, qu'elle n'avait pas)"]
    else:
        l += ["    git clone --depth 1 -b v%s https://github.com/%s <dossier temporaire>"
              % (VERSION_QUI_CONVERTIT, adopte.DEPOT),
              "    sh <dossier temporaire>/bin/harnais mise-a-niveau <ce projet>",
              "la %s est la dernière version qui convertit ; elle montre d'abord,\n    `--apply --agents-arretes` écrit."
              % VERSION_QUI_CONVERTIT]
    return l


def porteur_equipe(depart):
    """`(X, nom)` quand `depart` est sous `X/agents/<nom>/` et que `X` porte la
    mémoire d'une équipe — un dépôt à lui (`X/.git`) et `X/fact/` ; `(X, "")`
    quand on parle depuis `X` lui-même ; sinon None.

    LE PREMIER QUI CONVIENT, EN REMONTANT. Démarré dans `agents/PO/code/apps/`,
    la remontée croise d'abord la copie du code — qui peut porter encore son
    ancien dossier `agents/` tant qu'il n'a pas été retiré — mais celle-ci n'a
    pas de `fact/` à sa racine : elle ne convient pas, et la remontée continue
    jusqu'à l'équipe. Aucun appel à git : seulement des `isdir`."""
    p = str(depart)
    while True:
        if (os.path.isdir(os.path.join(p, "fact")) and os.path.isdir(os.path.join(p, "agents"))
                and os.path.exists(os.path.join(p, ".git"))
                and not os.path.isdir(os.path.join(p, BRAIN))):
            return (p, "")
        parent = os.path.dirname(p)
        if not parent or parent == p:
            return None
        if os.path.basename(parent) == "agents":
            x = os.path.dirname(parent)
            if (os.path.isdir(os.path.join(x, "fact")) and os.path.exists(os.path.join(x, ".git"))
                    and not os.path.isdir(os.path.join(x, BRAIN))):
                return (x, os.path.basename(p))
        p = parent


def dossier_du_commit(cmd, courant):
    """OÙ GIT VA VRAIMENT TOURNER — `git -C <dir>` ou `cd <dir> && …` en tête.

    Le hook reçoit le dossier de la SESSION, pas celui où la commande se place.
    Tant que les deux tombaient dans le même dépôt, la différence ne se voyait
    pas. En équipe (14/10/2026) l'agent se tient dans `agents/<nom>/` — le dépôt
    de la MÉMOIRE — et enregistre son code par `git -C code commit` : juger
    l'index du dossier de session, c'est juger la mémoire à la place du code.
    Un dossier qui n'existe pas rend le dossier courant : git échouera de
    lui-même, bruyamment."""
    import re
    m = re.search(r"\bgit\s+-C\s+(\"[^\"]*\"|'[^']*'|[^\s;&|]+)", cmd)
    if m is None:
        m = re.match(r"\s*cd\s+(\"[^\"]*\"|'[^']*'|[^\s;&|]+)\s*&&", cmd)
    if m is None:
        return courant
    d = os.path.expanduser(m.group(1).strip("\"'"))
    d = os.path.normpath(os.path.join(courant, d))
    return d if os.path.isdir(d) else courant


def resous(depart):
    """LA RÉSOLUTION. Toujours des chemins, toujours une forme nommée."""
    return resous_depuis(depart, depart)


def resous_depuis(ou_git, depart):
    """La même, quand GIT ne tourne pas là où l'agent se tient.

    Les deux coïncident presque toujours, et c'est ce qui rend la confusion
    invisible. Mais la garde de commit juge l'index du dépôt où `git commit`
    s'exécute — le DOSSIER COURANT — pendant que la position de l'agent se lit
    sur `CLAUDE_PROJECT_DIR`. Les confondre ne se voit que si les deux pointent
    des dépôts différents, et alors on juge le mauvais index en silence.
    """
    ou_git, depart = str(ou_git), str(depart)
    # CANONICALISÉE, comme `arbre` : git écrit `C:/…`, le système `C:\\…`. Deux
    # orthographes du même dossier dans une seule structure ne se comparent pas
    # (mesuré le 10/09/2026 sur Windows, sur le carnet d'équipe).
    racine = racine_depot(ou_git)
    if racine is None:
        # UN ARBRE DE TRAVAIL D'UN DÉPÔT NU N'A PAS DE DÉPÔT PRINCIPAL, ET IL EST
        # QUAND MÊME UN DÉPÔT (20/12/2026). Mesuré ce jour-là sur un poste réel :
        # quatre équipes sur cinq rangent le code dans un dépôt nu hors du
        # projet, et chaque agent en tient un arbre dans `code/`. Rendre ici
        # « hors dépôt » faisait de toute question posée depuis `code/` une
        # question sans réponse : le carnet d'équipe n'a jamais rien reçu, et la
        # garde de commit réclamait un `git add state.md` impossible. Sans
        # principal, c'est l'arbre courant qui en tient lieu.
        racine = arbre_courant(ou_git)
        if racine is None:
            ici = _canon(depart) or depart
            vieux = anciens_faits(ici, ici, ici) or ancien_etat(ici, ici)
            if vieux is not None:
                return Resolution(forme=Forme.Ancienne, projet=vieux)
            return Resolution()
    racine = _canon(racine) or racine
    # L'arbre courant sert à TOUTE l'arithmétique de chemins ; la racine ne sert
    # qu'à trouver la mémoire. Hors worktree les deux coïncident, et
    # c'est ce qui rend la confusion invisible onze fois sur douze.
    a = arbre_courant(ou_git)
    arbre = (_canon(a) if a is not None else None) or racine
    l = lot(depart)
    lp = l + "/" if l else ""
    depart_c = _canon(depart) or depart

    # ── L'ÉQUIPE ────────────────────────────────────────────────────────────
    # AVANT TOUT LE RESTE, et sur la POSITION de l'agent, pas sur le dépôt où git
    # tourne : un `git commit` lancé dans `code/` parle depuis le dépôt du code,
    # mais l'agent est toujours dans son dossier. La mémoire a TOUJOURS son
    # propre dépôt (`brain_autonome`) ; savoir si git tourne DEDANS se lit en
    # comparant `racine` à `projet`, et c'est à l'appelant d'en décider.
    eq = porteur_equipe(depart_c)
    if eq is not None:
        x, n = eq
        x = _canon(x) or x
        le = "agents/" + n if n else ""
        ws = os.path.join(x, "shared")
        return Resolution(
            forme=Forme.Equipe,
            brain_autonome=True,
            fact=os.path.join(x, "fact"),
            mind=os.path.join(x, "agents", n) if n else os.path.join(x, "agents"),
            workspace=ws if os.path.isdir(ws) else None,
            projet=x,
            prefixe_projet="",
            prefixe_fact="fact/",
            prefixe_mind=le + "/" if le else "agents/",
            lot=le, prefixe_lot=le + "/" if le else "", nom_agent=n,
            racine=racine, arbre=arbre)

    vieux = anciens_faits(depart_c, arbre, racine)
    nom = l.rsplit("/", 1)[-1]

    # ── L'ANCIEN ET LE NEUF EN MÊME TEMPS ? ─────────────────────────────────
    # La question se pose AVANT de choisir : c'est ce qu'une migration
    # interrompue laisse derrière elle, et servir l'un des deux servirait
    # peut-être l'état d'hier, sans un mot.
    cerveau = os.path.join(racine, BRAIN)
    if os.path.isdir(cerveau) and vieux is not None:
        return Resolution(forme=Forme.Ambigue, projet=vieux, lot=l, prefixe_lot=lp, nom_agent=nom,
                          racine=racine, arbre=arbre)

    # ── LE CERVEAU ──────────────────────────────────────────────────────────
    # Une seule règle, mono comme multi.
    if os.path.isdir(cerveau):
        c = _canon(cerveau) or cerveau
        esprit = os.path.join(c, "mind", nom) if nom else os.path.join(c, "mind")
        ws = os.path.join(c, "workspace")
        # Les chemins que la garde compare viennent du dépôt qui porte le
        # cerveau : nus s'il est autonome, préfixés sinon.
        autonome = os.path.exists(os.path.join(racine, BRAIN, ".git"))
        pre = "" if autonome else BRAIN + "/"
        return Resolution(
            forme=Forme.Brain,
            brain_autonome=os.path.exists(os.path.join(c, ".git")),
            fact=os.path.join(c, "fact"),
            mind=esprit,
            workspace=ws if os.path.isdir(ws) else None,
            projet=c,
            prefixe_projet="",
            prefixe_fact=pre + "fact/",
            prefixe_mind=pre + "mind/" + (nom + "/" if nom else ""),
            lot=l, prefixe_lot=lp, nom_agent=nom,
            racine=racine, arbre=arbre)

    vieux = vieux or ancien_etat(depart_c, arbre)
    if vieux is not None:
        return Resolution(forme=Forme.Ancienne, projet=vieux, lot=l, prefixe_lot=lp,
                          nom_agent=nom, racine=racine, arbre=arbre)

    # UN DÉPÔT SANS MÉMOIRE. L'emplacement PRÉVU est rendu quand même : l'appelant
    # doit pouvoir dire « cherché ici, absent », jamais rester muet.
    return Resolution(
        forme=Forme.SansMemoire,
        mind=os.path.join(cerveau, "mind", nom) if nom else os.path.join(cerveau, "mind"),
        prefixe_mind=BRAIN + "/mind/" + (nom + "/" if nom else ""),
        lot=l, prefixe_lot=lp, nom_agent=nom,
        racine=racine, arbre=arbre)


def _debug_str(s):
    """Une chaîne entre guillemets, `"` `\\` `\\n` `\\r`
    `\\t` `\\0` échappés ; tout ce qui n'est pas imprimable, et les marques
    d'extension de graphème, en `\\u{xxxx}`. L'apostrophe n'est pas échappée."""
    sortie = ['"']
    unicodedata = None
    for c in s:
        o = ord(c)
        if c == '"':
            sortie.append('\\"')
        elif c == "\\":
            sortie.append("\\\\")
        elif c == "\n":
            sortie.append("\\n")
        elif c == "\r":
            sortie.append("\\r")
        elif c == "\t":
            sortie.append("\\t")
        elif c == "\0":
            sortie.append("\\0")
        elif 0x20 <= o < 0x7f:
            sortie.append(c)
        elif o < 0x80:
            sortie.append("\\u{%x}" % o)
        else:
            if unicodedata is None:
                import unicodedata
            cat = unicodedata.category(c)
            # Non imprimables et Grapheme_Extend (Mn, Me, et
            # les quelques Mc qui en font partie) : `\u{…}`. APPROCHÉ pour les
            # points de code rares ; exact sur les chemins d'un poste.
            if cat in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp", "Zs", "Mn", "Me"):
                sortie.append("\\u{%x}" % o)
            else:
                sortie.append(c)
    sortie.append('"')
    return "".join(sortie)


def resolution_json(args):
    """LA RÉSOLUTION ENTIÈRE, EN JSON — pour les outils du poste.

    Elle existe pour que les outils du poste cessent de recomposer les chemins à la
    main : ils rendaient « mémoire absente » sur un projet qui en avait une.

    Les chaînes y sont écrites par `_debug_str`, pas par un sérialiseur JSON :
    le témoin compare à l'octet.
    """
    if args:
        d = args[0]
    else:
        try:
            d = os.getcwd()
        except OSError:
            d = ""
    r = resous(d)

    def s(o):
        return "null" if o is None else _debug_str(o)

    def b(x):
        return "true" if x else "false"

    sys.stdout.write(
        '{"forme":%s,"racine":%s,"arbre":%s,"projet":%s,"fact":%s,"mind":%s,'
        '"workspace":%s,"lot":%s,"nom_agent":%s,"brain_autonome":%s,'
        '"prefixe_fact":%s,"prefixe_mind":%s,"prefixe_projet":%s,"prefixes_depuis":%s,'
        '"a_des_faits":%s}\n' % (
            _debug_str(forme_mot(r.forme)), s(r.racine), s(r.arbre), s(r.projet),
            s(r.fact), s(r.mind), s(r.workspace), _debug_str(r.lot),
            _debug_str(r.nom_agent), b(r.brain_autonome), _debug_str(r.prefixe_fact),
            _debug_str(r.prefixe_mind), _debug_str(r.prefixe_projet),
            s(r.base_des_prefixes()), b(a_des_faits(r.forme))))
    return 0
