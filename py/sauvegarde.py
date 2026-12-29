# -*- coding: utf-8 -*-
"""LA SAUVEGARDE DE L'ATELIER (22/12/2026, lot 2 le 27/12/2026).

Mesuré le 22/12 sur un poste de 44 agents : 31 n'avaient aucune copie distante,
et la mémoire du compte (`~/.claude/projects/*/memory`) n'était dans aucun git.
La sauvegarde emporte, dans UN dépôt de sauvegarde, la forme et la mémoire des
agents CHOISIS ; elle ne touche jamais aux dépôts des agents.

Une liste blanche, pas une liste noire : un fichier hors de la liste ne part pas.
Dans la liste, un fichier reste sur le poste, avec sa raison, s'il est un fichier
de secrets, s'il porte une clé en clair (jugée par le coffre : la sorte et
l'empreinte sont dites, jamais la valeur), une mention que le poste interdit
(`~/.claude/harnais-sauvegarde-mentions`, une par ligne, jamais redite), s'il est
trop gros ou binaire.

    harnais sauvegarde inventaire [--racine R] [--json]
    harnais sauvegarde preparer   --racine R --depot-local D --agents a,b [--tete-distante C|aucune] [--go] [--json]
    harnais sauvegarde restaurer  --depuis D --racine R [--agents a,b] [--go] [--json]
    harnais sauvegarde envoyer    --depot-local D --url https://… [--vu ARBRE] [--json]

`preparer` recopie les agents choisis dans le dépôt local et y fait un commit ;
`restaurer` remet un dépôt de sauvegarde sur un poste. Les deux sont à blanc sans
`--go`. CE QUI PART EST CE QUI EST CHOISI ET MONTRÉ (contre-expertise du 29/12/2026) : un
agent décoché sort du dépôt, et ce qui n'est pas encore parti tient en UN commit, posé sur le
dernier envoyé ; l'historique ne porte donc jamais un état que l'humain n'a pas vu. Après un
envoi dont la réponse s'est perdue, `preparer` refuse tant qu'on ne lui dit pas la tête du
distant, relue (`--tete-distante`, code `tete_distante_requise`). Aucun agent ne part sans être nommé par `--agents` (le choix de l'humain,
dans HUD). Un agent que le poste exclut (`~/.claude/harnais-sauvegarde-exclus`, une
clé par ligne) n'est jamais lu, `brain/local/` jamais emporté. Avant chaque commit, le
contenu indexé est relu contre les secrets et les listes locales : une touche, et rien
n'est commité. Aucun crochet git ne doit être posé dans le dépôt local : refusé, jamais
contourné.

`envoyer` (décision de l'humain, 27/12/2026 : sur son clic, agents cochés seulement ;
gardes de sécurité du 27-28/12) pousse la branche `main` vers l'adresse https donnée,
refspec explicite, jamais forcé. L'identification est réglée par l'application dans la
configuration locale du dépôt ; rien ne passe par un argument ni une variable. Au premier
envoi, l'empreinte de l'arbre montré à l'humain doit égaler celle qui part. Tout ce qui part
est relu juste avant, avec les listes du jour.
"""
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys

import coffre
import socle

# Au-delà, un fichier n'est pas une mémoire (un journal, un export) : il reste sur le poste.
MAX_OCTETS = 1024 * 1024

FICHIERS_AGENT = ("CLAUDE.md", "AGENTS.md", ".claude/settings.json", "docs/decisions.md")
DOSSIERS_AGENT = (".claude/agents", ".claude/skills", ".claude/commands", ".claude/hooks",
                  ".claude/rules", "brain", "fact", "mind")
LOCAUX_AGENT = (".claude/settings.local.json", "CLAUDE.local.md")

FICHIERS_COMPTE = (".claude/CLAUDE.md", ".claude/settings.json", ".claude/rechutes.md")
DOSSIERS_COMPTE = (".claude/skills", ".claude/agents", ".claude/commands")
LOCAUX_COMPTE = (".claude/settings.local.json",)

IGNORES = {"node_modules", ".git", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache"}

JAMAIS = [
    "les transcriptions des conversations (~/.claude/projects/*.jsonl) : lourdes, et elles portent tout ce que les agents ont lu",
    "les réglages locaux (settings.local.json, CLAUDE.local.md)",
    "les fichiers de secrets et les fichiers qui portent une clé en clair",
    "le code : il a son propre dépôt",
    "les caches (node_modules, .git, __pycache__…)",
]

LOCAL = "réglages locaux : restent sur le poste"
MENTION = "porte une mention que ce poste interdit de sauvegarder"
MENTIONS = (".claude", "harnais-sauvegarde-mentions")
# Les agents que ce poste n'envoie jamais, par clé (une par ligne) : réglage local, comme les
# mentions — le paquet est public, la liste est celle du poste.
EXCLUS = (".claude", "harnais-sauvegarde-exclus")
EXCLU_POSTE = "agent exclu par ce poste (~/.claude/harnais-sauvegarde-exclus) : rien n'est lu"
# La mémoire qu'un agent déclare locale ne quitte jamais le poste.
BRAIN_LOCAL = "brain/local"
BRAIN_LOCAL_RAISON = "mémoire locale (brain/local) : reste sur le poste"
MANIFESTE = "sauvegarde.json"
COMPTE = "compte"
# La mémoire automatique de Claude Code vit hors du dossier de l'agent
# (`~/.claude/projects/<dossier encodé>/memory`) : elle part AVEC son agent, sous ce
# préfixe, et revient à la place que lui donne le dossier où l'on restaure.
AUTO = "memoire-auto"
AUTO_ORPHELINE = "mémoire automatique d'un dossier qui n'est pas un agent de l'atelier : reste sur le poste"


def encode(dossier):
    """Le nom que Claude Code donne au dossier de projet d'un chemin."""
    return re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(dossier))


def memoire_auto(maison, dossier):
    return os.path.join(maison, ".claude", "projects", encode(dossier), "memory")


def _rel(base, p):
    return os.path.relpath(p, base).replace("\\", "/")


def _dedans(base, p):
    """Le chemin réel reste sous la base : une jonction ou un lien ne mène pas ailleurs."""
    b, r = os.path.realpath(base), os.path.realpath(p)
    return r == b or r.startswith(b.rstrip(os.sep) + os.sep)


# Gérés par l'app Claude (savoir-faire synchronisés depuis le compte) : pas à sauvegarder ici.
GERES_PAR_L_APP = {".claude/skills/synced"}


def _lien(base, p):
    return "lien vers un autre dossier (%s) : noté, pas copié" % os.path.realpath(p)


def _parcours(base, racine, vus, exclus):
    """Les fichiers sous `racine` ; un dossier qui mène hors de `base` (lien, jonction) est dit
    une fois, sans y descendre."""
    if not os.path.isdir(racine):
        return
    if not _dedans(base, racine):
        exclus.append({"chemin": _rel(base, racine), "raison": _lien(base, racine)})
        return
    for dirpath, dirnames, filenames in os.walk(racine):
        garde = []
        for x in sorted(dirnames):
            q = os.path.join(dirpath, x)
            if x in IGNORES:
                continue
            if not _dedans(base, q):
                exclus.append({"chemin": _rel(base, q), "raison": _lien(base, q)})
            elif _rel(base, q) in GERES_PAR_L_APP:
                exclus.append({"chemin": _rel(base, q), "raison": "géré par l'app Claude (savoir-faire synchronisés) : pas sauvegardé ici"})
            elif _rel(base, q) == BRAIN_LOCAL:
                exclus.append({"chemin": BRAIN_LOCAL, "raison": BRAIN_LOCAL_RAISON})
            else:
                garde.append(x)
        dirnames[:] = garde
        vus += [os.path.join(dirpath, f) for f in sorted(filenames)]


def _candidats(base, fichiers, dossiers, exclus):
    vus = []
    for f in fichiers:
        p = os.path.join(base, *f.split("/"))
        if os.path.isfile(p):
            vus.append(p)
    for d in dossiers:
        _parcours(base, os.path.join(base, *d.split("/")), vus, exclus)
    return vus


def _lignes_locales(maison, rel):
    """Les lignes utiles d'un réglage local (ni vides ni commentées) ; [] s'il manque."""
    p = os.path.join(maison or socle.maison(), *rel)
    try:
        with open(p, encoding="utf-8") as h:
            lignes = h.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    return [x.strip() for x in lignes if x.strip() and not x.lstrip().startswith("#")]


def mentions(maison=None):
    """Les mentions que ce poste interdit de sauvegarder, en motifs. Elles viennent d'un
    réglage local, jamais du code : le paquet est public, la politique est celle du poste."""
    return [re.compile(r"(?<!\w)%s(?!\w)" % re.escape(x), re.IGNORECASE)
            for x in _lignes_locales(maison, MENTIONS)]


def exclus_poste(maison=None):
    """Les clés d'agent que ce poste n'envoie jamais (comparées sans la casse)."""
    return {x.strip("/").replace("\\", "/").casefold() for x in _lignes_locales(maison, EXCLUS)}


def _juge(base, p, motifs=()):
    """`(fichier, None, octets)` s'il part, `(None, raison, None)` s'il reste sur le poste."""
    rel = _rel(base, p)
    if os.path.islink(p) or not _dedans(base, p):
        return None, "lien vers un autre dossier : ne part pas", None
    if coffre.fichier_secret(rel):
        return None, "fichier de secrets", None
    try:
        taille = os.path.getsize(p)
    except OSError:
        return None, "illisible", None
    if taille > MAX_OCTETS:
        return None, "trop gros (%d Ko, au plus %d Ko)" % (taille // 1024, MAX_OCTETS // 1024), None
    try:
        with open(p, "rb") as h:
            brut = h.read(MAX_OCTETS + 1)
    except OSError:
        return None, "illisible", None
    if len(brut) > MAX_OCTETS:
        return None, "trop gros (au plus %d Ko)" % (MAX_OCTETS // 1024), None
    if b"\x00" in brut:
        return None, "binaire : pas une mémoire lisible", None
    try:
        texte = brut.decode("utf-8")
    except UnicodeDecodeError:
        return None, "binaire : pas une mémoire lisible", None
    if any(m.search(texte) for m in motifs):
        return None, MENTION, None
    vues = coffre.cles(texte)
    if vues:
        return None, "clé en clair : " + ", ".join("%s (empreinte %s)" % (s, e) for s, _, e in vues), None
    return {"chemin": rel, "octets": len(brut)}, None, brut


def juge(base, p, motifs=()):
    """`(fichier, None)` s'il part, `(None, raison)` s'il reste sur le poste."""
    f, raison, _ = _juge(base, p, motifs)
    return f, raison


def _unite(nom, sorte, cle, dossier, fichiers, dossiers, locaux, motifs=(), auto=None):
    garde, exclus = [], []
    sources = [("", dossier, _candidats(dossier, fichiers, dossiers, exclus))]
    if auto and os.path.isdir(auto):
        vus, ex = [], []
        _parcours(auto, auto, vus, ex)
        exclus += [{"chemin": AUTO + "/" + e["chemin"], "raison": e["raison"]} for e in ex]
        sources.append((AUTO + "/", auto, vus))
    for pre, base, vus in sources:
        for p in vus:
            f, raison = juge(base, p, motifs)
            if f:
                f["chemin"] = pre + f["chemin"]
                garde.append(f)
            else:
                exclus.append({"chemin": pre + _rel(base, p), "raison": raison})
    for loc in locaux:
        if os.path.isfile(os.path.join(dossier, *loc.split("/"))):
            exclus.append({"chemin": loc, "raison": LOCAL})
    garde.sort(key=lambda f: f["chemin"])
    return {"nom": nom, "sorte": sorte, "cle": cle, "dossier": dossier, "auto": auto, "fichiers": garde,
            "exclus": exclus, "octets": sum(f["octets"] for f in garde)}


def _source(u, chemin):
    """(base, chemin absolu) d'un fichier retenu d'une unité."""
    if u.get("auto") and chemin.startswith(AUTO + "/"):
        return u["auto"], os.path.join(u["auto"], *chemin[len(AUTO) + 1:].split("/"))
    return u["dossier"], os.path.join(u["dossier"], *chemin.split("/"))


def _paquets(maison):
    """Les paquets inscrits (nom, version, portée) : de quoi les réinstaller, jamais leur cache."""
    p = os.path.join(maison, ".claude", "plugins", "installed_plugins.json")
    try:
        with open(p, encoding="utf-8") as h:
            d = json.load(h)
    except (OSError, ValueError):
        return []
    vus = []
    for nom, entrees in sorted((d.get("plugins") or {}).items()):
        for e in entrees if isinstance(entrees, list) else []:
            if not isinstance(e, dict):
                continue
            v = {"nom": nom, "version": e.get("version"), "portee": e.get("scope")}
            if v not in vus:
                vus.append(v)
    return vus


def _agents(racine):
    """Les dossiers d'agent de l'atelier, et la racine de chaque équipe « un dossier par agent »."""
    import vue
    d = vue.donnees(vue.scanne(racine, ""), racine)
    unites, equipes = [], {}
    for p in d["projets"]:
        for a in p["agents"]:
            # Un dossier sans paquet déclaré ni mémoire n'est pas un agent (comme la mesure).
            if a["declare"] == "non" and not a["memoire"]:
                continue
            dossier = a["dossier"]
            parent = os.path.dirname(os.path.normpath(dossier))
            if a["nom"] and os.path.basename(parent).lower() == "agents":
                equipes.setdefault(os.path.dirname(parent), p["nom"])
                unites.append(("%s · %s" % (p["nom"], a["nom"]), "agent", dossier))
            else:
                unites.append((a["nom"] or p["nom"], "agent", dossier))
    for dossier, nom in equipes.items():
        unites.append((nom, "equipe", dossier))
    return sorted(unites, key=lambda u: (u[0].lower(), u[1]))


def _exclue(nom, sorte, cle, dossier, auto=None):
    """Une unité que le poste n'envoie jamais : montrée, jamais lue."""
    return {"nom": nom, "sorte": sorte, "cle": cle, "dossier": dossier, "auto": auto, "fichiers": [],
            "exclus": [{"chemin": ".", "raison": EXCLU_POSTE}], "octets": 0, "exclu_poste": True}


def inventaire(racine, maison=None):
    maison = maison or socle.maison()
    motifs = mentions(maison)
    hors = exclus_poste(maison)
    unites = []
    for nom, sorte, dossier in _agents(racine):
        cle, auto = _rel(racine, dossier), memoire_auto(maison, dossier)
        unites.append(_exclue(nom, sorte, cle, dossier, auto) if cle.casefold() in hors else
                      _unite(nom, sorte, cle, dossier, FICHIERS_AGENT, DOSSIERS_AGENT, LOCAUX_AGENT, motifs, auto))
    compte = (_exclue("Compte", "compte", COMPTE, maison) if COMPTE in hors else
              _unite("Compte", "compte", COMPTE, maison, FICHIERS_COMPTE, DOSSIERS_COMPTE, LOCAUX_COMPTE, motifs))
    # Une mémoire automatique sans agent (dossier d'essai, projet hors de l'atelier) ne part
    # pas avec le compte : elle pourrait porter ce qu'un agent exclu a appris.
    prises = {os.path.normcase(os.path.abspath(u["auto"])) for u in unites if u.get("auto")}
    for m in sorted(glob.glob(os.path.join(maison, ".claude", "projects", "*", "memory"))):
        if os.path.normcase(os.path.abspath(m)) not in prises:
            compte["exclus"].append({"chemin": _rel(maison, m), "raison": AUTO_ORPHELINE})
    compte["paquets"] = _paquets(maison)
    unites.append(compte)
    return {
        "format": 1,
        "quand": datetime.datetime.now().isoformat(timespec="seconds"),
        "racine": racine,
        "maison": maison,
        "unites": unites,
        "total": {"unites": len(unites), "fichiers": sum(len(u["fichiers"]) for u in unites),
                  "octets": sum(u["octets"] for u in unites),
                  "exclus": sum(len(u["exclus"]) for u in unites)},
        "jamais": JAMAIS,
    }


# ── Lot 2 : le dépôt local de sauvegarde ───────────────────────────────────────

def _prefixe(cle):
    """Où une unité se range dans le dépôt : `compte/…` ou `atelier/<son chemin>/…`."""
    return COMPTE if cle == COMPTE else "atelier/" + cle


def _sur(rel):
    """Un chemin relatif sans remontée ni racine : rien n'écrit hors de sa place."""
    if not isinstance(rel, str) or not rel or "\\" in rel or rel.startswith("/") or ":" in rel:
        return False
    return all(x not in ("", ".", "..") for x in rel.split("/"))


def _lis_manifeste(depot):
    try:
        with open(os.path.join(depot, MANIFESTE), encoding="utf-8") as h:
            m = json.load(h)
    except (OSError, ValueError):
        return {"format": 1, "unites": {}}
    if not isinstance(m, dict) or not isinstance(m.get("unites"), dict):
        return {"format": 1, "unites": {}}
    return m


# Ce qui, dans l'environnement, changerait la destination, le dépôt visé, la vérification
# du serveur ou le programme lancé par git.
_ENV_GIT_ECARTE = re.compile(
    r"^GIT_(CONFIG.*|DIR|WORK_TREE|INDEX_FILE|OBJECT_DIRECTORY|ALTERNATE_OBJECT_DIRECTORIES|COMMON_DIR|"
    r"NAMESPACE|SSL_.*|SSH.*|PROXY_.*|EXEC_PATH|TEMPLATE_DIR|EXTERNAL_DIFF|TRACE.*|CURL_VERBOSE|"
    r"ALLOW_PROTOCOL|GRAFT_FILE|SHALLOW_FILE|REPLACE_REF_BASE|NO_REPLACE_OBJECTS|AUTHOR_.*|COMMITTER_.*)$", re.IGNORECASE)


def _env_git():
    """L'environnement de TOUS les appels git de la sauvegarde : ni la configuration du
    système, ni celle de l'utilisateur. Un `url.<autre>.insteadOf` global détourne même une
    adresse donnée en clair (prouvé le 28/12/2026) ; un filtre, un assistant ou un proxy
    global changeraient aussi ce qui part ou par où. Sous Windows, le certificat du serveur
    se vérifie par le magasin du système, que la configuration ignorée réglait."""
    e = {k: v for k, v in os.environ.items() if not _ENV_GIT_ECARTE.match(k)}
    e["GIT_CONFIG_NOSYSTEM"] = "1"
    e["GIT_CONFIG_GLOBAL"] = os.devnull
    # Un objet remplacé (`refs/replace`) ferait montrer une histoire et en envoyer une autre.
    e["GIT_NO_REPLACE_OBJECTS"] = "1"
    if os.name == "nt":
        e.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.sslBackend", GIT_CONFIG_VALUE_0="schannel")
    return e


def _git(depot, *a, entree=None):
    if entree is None:
        return subprocess.run(["git", "-C", depot] + list(a), capture_output=True, text=True, env=_env_git(),
                              encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=120)
    return subprocess.run(["git", "-C", depot] + list(a), capture_output=True, text=True, env=_env_git(),
                          encoding="utf-8", errors="replace", input=entree, timeout=120)


def _git_octets(depot, *a, entree=b""):
    return subprocess.run(["git", "-C", depot] + list(a), capture_output=True, input=entree, env=_env_git(),
                          timeout=120)


# LA CONFIGURATION LOCALE ADMISE, en liste fermée : ce que `git init` écrit, l'origine, et
# l'assistant d'identification de l'application. Tout le reste refuse (insteadOf,
# pushInsteadOf, pushurl, proxy, sslVerify, include, filter, extensions…).
CLES_LOCALES = {
    "core.repositoryformatversion", "core.filemode", "core.bare", "core.logallrefupdates",
    "core.symlinks", "core.ignorecase", "core.precomposeunicode",
    "remote.origin.url", "remote.origin.fetch", "credential.helper",
}


def cles_locales_refusees(depot):
    """Les clés de la configuration locale hors de la liste, sans leur valeur. Une
    configuration illisible compte comme refusée. `core.hooksPath` a son propre refus."""
    # Le fichier lui-même, sans passer par le dépôt : un réglage (core.worktree) peut
    # empêcher git de l'ouvrir.
    r = _git(depot, "config", "--file", os.path.join(depot, ".git", "config"), "--no-includes",
             "--list", "--name-only", "-z")
    if r.returncode:
        return ["configuration locale illisible"]
    return sorted({k for k in r.stdout.split("\0") if k and k.lower() not in CLES_LOCALES
                   and k.lower() != "core.hookspath"})


def crochets(depot):
    """Les crochets git qui tourneraient dans le dépôt de sauvegarde (dossier des crochets
    effectif, réglage compris). Il n'en faut aucun : un crochet posé par un tiers ferait
    tourner son code au commit ou à l'envoi. On refuse plutôt que de les contourner."""
    # Un dossier des crochets réglé dans le dépôt de sauvegarde, quelle que soit sa valeur,
    # est refusé : vide, il peut faire chercher les crochets à la racine du dépôt.
    if _git(depot, "config", "--local", "--get", "core.hooksPath").returncode == 0:
        return ["réglage core.hooksPath de la configuration locale"]
    r = _git(depot, "rev-parse", "--git-path", "hooks")
    if r.returncode:
        return []
    d = r.stdout.strip()
    d = d if os.path.isabs(d) else os.path.join(depot, d)
    try:
        noms = sorted(os.listdir(d))
    except OSError:
        return []
    return [n for n in noms if not n.endswith(".sample") and os.path.isfile(os.path.join(d, n))]


def _changes(depot):
    """Ce qui a changé dans le dépôt de sauvegarde hors d'un commit (chemins)."""
    r = _git(depot, "status", "--porcelain", "-z", "--untracked-files=all")
    return [x[3:] for x in r.stdout.split("\0") if len(x) > 3]


def _gitdir(depot):
    # Jamais demandé à git : dans un dépôt qu'il ne peut plus ouvrir, la réponse est vide,
    # et le journal s'écrirait au milieu de ce qui part. `.git` est toujours un dossier ici.
    return os.path.join(depot, ".git")


TRACE_PREPARER = "harnais-preparer"
JOURNAL_ENVOIS = "harnais-envois.jsonl"


def _arbre(depot):
    return _git(depot, "rev-parse", "--verify", "-q", "HEAD^{tree}").stdout.strip() or None


def _contenu(depot):
    r = _git(depot, "ls-tree", "-r", "-z", "--name-only", "HEAD")
    return sorted(x for x in r.stdout.split("\0") if x) if r.returncode == 0 else []


def _git_sur(depot, *a, entree=None):
    """Un appel git dont dépend ce qui part : son échec arrête tout, il ne se lit pas « vide »."""
    r = _git(depot, *a, entree=entree)
    if r.returncode:
        raise ValueError("git %s a échoué : %s" % (a[0], _propre(r.stderr or r.stdout)))
    return r.stdout


def _parents(depot, commit):
    """Les parents écrits DANS le commit : ni greffe ni histoire tronquée ne les cache."""
    tete = _git_sur(depot, "cat-file", "commit", commit).split("\n\n", 1)[0]
    return [l.split()[1] for l in tete.split("\n") if l.startswith("parent ")]


def scanne(depot, base, arbre, maison=None):
    """Le contenu de `arbre` que le commit `base` ne porte pas (tout, sans `base`) : chemins et
    octets, relus contre les secrets et les listes locales du poste. Rend les touches (chemin,
    liste), jamais le terme trouvé."""
    avant = (base + "^{tree}") if base else _git_sur(depot, "mktree", entree="").strip()
    morceaux = _git_sur(depot, "diff-tree", "-r", "--raw", "-z", "--no-abbrev", "--no-renames",
                        "--diff-filter=d", avant, arbre).split("\0")
    entrees = [(tete.split()[3], chemin) for tete, chemin in zip(morceaux[::2], morceaux[1::2])]
    if not entrees:
        return []
    lot = _git_octets(depot, "cat-file", "--batch",
                      entree="".join(sha + "\n" for sha, _ in entrees).encode("ascii"))
    flux, pos, touches = lot.stdout, 0, []
    motifs = mentions(maison)
    for sha, chemin in entrees:
        fin = flux.index(b"\n", pos)
        champs = flux[pos:fin].split()
        if len(champs) != 3:   # « <sha> missing » : rien ne suit la ligne
            pos = fin + 1
            touches.append({"chemin": chemin, "liste": "illisible dans l'index"})
            continue
        taille = int(champs[2])
        brut = flux[fin + 1:fin + 1 + taille]
        pos = fin + 1 + taille + 1
        texte = brut.decode("utf-8", errors="replace")
        if coffre.fichier_secret(chemin) or coffre.cles(texte):
            touches.append({"chemin": chemin, "liste": "secret"})
        elif any(m.search(chemin) or m.search(texte) for m in motifs):
            touches.append({"chemin": chemin, "liste": "mentions du poste"})
    return touches


class TeteDistanteRequise(ValueError):
    """Un envoi a pu arriver sans que sa réponse revienne : on ne refond pas à l'aveugle."""
    code = "tete_distante_requise"


ETAT_ENVOI = "harnais-envoi.json"


def etat_envoi(depot):
    """{envoye, tente} : le dernier commit que le distant a, et celui dont l'envoi est parti
    sans réponse sûre. None : on ne sait pas (état illisible, ou journal d'une version d'avant
    qui a pu envoyer)."""
    try:
        with open(os.path.join(_gitdir(depot), ETAT_ENVOI), encoding="utf-8") as h:
            e = json.load(h)
        return {"envoye": e["envoye"], "tente": e["tente"]}
    except FileNotFoundError:
        pass
    except (OSError, ValueError, KeyError, TypeError):
        return None
    try:
        with open(os.path.join(_gitdir(depot), JOURNAL_ENVOIS), encoding="utf-8") as h:
            lignes = [json.loads(l) for l in h if l.strip()]
        if any(l.get("premier") is not None and l.get("etat") != "a_voir" for l in lignes):
            return None
    except FileNotFoundError:
        pass
    except (OSError, ValueError, AttributeError):
        return None
    return {"envoye": None, "tente": None}


def _note_envoi(depot, envoye, tente=None):
    p = os.path.join(_gitdir(depot), ETAT_ENVOI)
    with open(p + ".neuf", "w", encoding="utf-8", newline="\n") as h:
        json.dump({"envoye": envoye, "tente": tente}, h)
    os.replace(p + ".neuf", p)


def _base(depot, tete_distante=None):
    """Le commit sur lequel poser ce qui n'est pas encore parti, ou None (rien n'est parti)."""
    if tete_distante is None:
        e = etat_envoi(depot)
        if e is None or e["tente"]:
            raise TeteDistanteRequise("un envoi précédent a pu arriver sans que sa réponse revienne : relire la tête "
                                      "du dépôt distant et la donner (--tete-distante <commit>, ou « aucune »)")
        return e["envoye"]
    if tete_distante == "aucune":
        _note_envoi(depot, None)
        return None
    if not re.match(r"^[0-9a-f]{40}([0-9a-f]{24})?$", tete_distante):
        raise ValueError("--tete-distante attend un commit entier, ou « aucune »")
    if _git(depot, "merge-base", "--is-ancestor", tete_distante, "HEAD").returncode:
        raise ValueError("le distant porte un commit que ce poste n'a pas envoyé : jamais écrasé, à regarder")
    _note_envoi(depot, tete_distante)
    return tete_distante


def _identite(depot):
    """L'identité git du poste si elle existe ; sinon une identité neutre, jamais devinée."""
    if _git(depot, "config", "user.email").stdout.strip():
        return []
    return ["-c", "user.name=harnais sauvegarde", "-c", "user.email=sauvegarde@harnais.invalid"]


def _ouvre_depot(depot):
    """Le dépôt local existe et est un dépôt git ; le crée s'il est absent ou vide."""
    if os.path.isdir(os.path.join(depot, ".git")):
        return
    if os.path.isdir(depot) and os.listdir(depot):
        raise ValueError("le dossier de sauvegarde existe, n'est pas un dépôt git et n'est pas vide : %s" % depot)
    os.makedirs(depot, exist_ok=True)
    r = _git(depot, "init", "-q", "-b", "main")
    if r.returncode:
        raise ValueError("git init a échoué : %s" % r.stderr.strip())


def _cles(agents):
    return [x.strip().strip("/").replace("\\", "/") for x in (agents or "").split(",") if x.strip()]


def preparer(racine, depot, choisis, maison=None, go=False, tete_distante=None):
    """Recopie les unités choisies dans le dépôt local (`go`), ou dit ce qui serait fait. Une
    unité non choisie n'est pas lue, et sort du dépôt. Ce qui n'est pas encore parti est refondu
    en un seul commit, posé sur le dernier envoyé."""
    maison = maison or socle.maison()
    depot = os.path.abspath(depot)
    for interdit in (racine, maison and os.path.join(maison, ".claude")):
        if interdit and _dedans(interdit, depot):
            raise ValueError("le dépôt de sauvegarde ne peut pas être dans %s" % interdit)
    out = {"format": 1, "depot": depot, "go": bool(go), "unites": [], "inconnus": [], "exclus_poste": [],
           "commit": None, "rien_de_neuf": True, "rien_coche": not choisis, "bloque": [],
           "base": None, "retirees": [],
           "arbre": None, "contenu": []}
    if not choisis:
        return out
    if go:
        _oublie_trace(depot)   # tant que celle-ci n'est pas au bout, la précédente ne part plus
    inv = inventaire(racine, maison)
    par_cle = {u["cle"]: u for u in inv["unites"]}
    out["inconnus"] = [c for c in choisis if c not in par_cle]
    out["exclus_poste"] = [c for c in choisis if c in par_cle and par_cle[c].get("exclu_poste")]
    motifs = mentions(maison)
    ancien = _lis_manifeste(depot)
    # Choisie mais introuvable sur le poste : sa dernière copie reste, c'est là qu'elle sert.
    neuf = {"format": 1, "unites": {c: ancien["unites"][c] for c in out["inconnus"] if c in ancien["unites"]},
            "paquets": []}
    a_ecrire = []
    for cle in [c for c in choisis if c in par_cle and not par_cle[c].get("exclu_poste")]:
        u = par_cle[cle]
        pre = _prefixe(cle)
        retenus, ecartes = [], [{"chemin": e["chemin"], "motif": e["raison"]} for e in u["exclus"]]
        for f in u["fichiers"]:
            # Rejugé au moment d'écrire : ce qui part est l'octet jugé, pas un fichier changé depuis.
            g, raison, brut = _juge(*_source(u, f["chemin"]), motifs=motifs)
            if g:
                retenus.append(f["chemin"])
                a_ecrire.append((pre + "/" + f["chemin"], brut))
            else:
                ecartes.append({"chemin": f["chemin"], "motif": raison})
        avant = (ancien["unites"].get(cle) or {}).get("fichiers") or []
        retires = sorted(set(x for x in avant if _sur(x)) - set(retenus))
        neuf["unites"][cle] = {"nom": u["nom"], "sorte": u["sorte"], "fichiers": retenus}
        if cle == COMPTE:
            neuf["paquets"] = u.get("paquets", [])
        out["unites"].append({"cle": cle, "nom": u["nom"], "sorte": u["sorte"], "retenus": retenus,
                              "ecartes": ecartes, "retires": retires})
    out["retirees"] = sorted(set(ancien["unites"]) - set(neuf["unites"]))
    if not go:
        out["rien_de_neuf"] = None   # à blanc : on ne le sait qu'en écrivant
        return out
    if not out["unites"] and not os.path.isdir(os.path.join(depot, ".git")):
        return out
    _ouvre_depot(depot)
    etrangeres = cles_locales_refusees(depot)
    if etrangeres:
        raise ValueError("la configuration locale du dépôt de sauvegarde porte des réglages non admis (%s) : à retirer"
                         % ", ".join(etrangeres))
    poses = crochets(depot)
    if poses:
        raise ValueError("un crochet git est posé dans le dépôt de sauvegarde (%s) : rien n'est écrit, à retirer"
                         % ", ".join(poses))
    etrangers = _changes(depot)
    if etrangers:
        raise ValueError("le dépôt de sauvegarde a des changements qui ne viennent pas de la sauvegarde "
                         "(%s) : rien n'est écrit, à regarder" % ", ".join(etrangers[:10]))
    out["base"] = base = _base(depot, tete_distante)
    suivis = set(_contenu(depot))
    voulus = {rel for rel, _ in a_ecrire} | {MANIFESTE} | {
        _prefixe(c) + "/" + f for c in out["inconnus"] for f in (neuf["unites"].get(c) or {}).get("fichiers") or []}
    a_retirer = sorted(suivis - voulus)
    touches = [rel for rel, _ in a_ecrire] + a_retirer + [MANIFESTE]
    try:
        for rel, brut in a_ecrire:
            p = os.path.join(depot, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as h:
                h.write(brut)
        for rel in a_retirer:
            p = os.path.join(depot, *rel.split("/"))
            if os.path.isfile(p) and _dedans(depot, p):
                os.remove(p)
        with open(os.path.join(depot, MANIFESTE), "w", encoding="utf-8", newline="\n") as h:
            json.dump(neuf, h, ensure_ascii=False, indent=1, sort_keys=True)
            h.write("\n")
        # Seuls les chemins écrits ici entrent dans l'index : jamais un fichier déposé par un tiers.
        indexes = [x for x in touches if x in suivis or os.path.isfile(os.path.join(depot, *x.split("/")))]
        r = _git(depot, "add", "-A", "--pathspec-from-file=-", "--pathspec-file-nul",
                 entree="".join(":(literal)" + x + "\0" for x in indexes))
        if r.returncode:
            raise ValueError("git add a échoué : %s" % r.stderr.strip())
        arbre = _git_sur(depot, "write-tree").strip()
        out["bloque"] = scanne(depot, base, arbre, maison)
        if out["bloque"]:
            _remets(depot, touches, suivis)
            out["rien_de_neuf"] = None
            out["arbre"], out["contenu"] = _arbre(depot), _contenu(depot)
            return out
        tete = _git(depot, "rev-parse", "--verify", "-q", "HEAD").stdout.strip()
        if base and arbre == _git_sur(depot, "rev-parse", base + "^{tree}").strip():
            neuve = base   # revenu à ce qui est déjà parti
        elif tete and arbre == _arbre(depot) and _parents(depot, tete) == ([base] if base else []):
            neuve = tete
        else:
            quand = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            noms = ", ".join(x["nom"] for x in out["unites"])
            neuve = out["commit"] = _git_sur(depot, *(
                _identite(depot) + ["commit-tree", arbre] + (["-p", base] if base else [])
                + ["-m", "Sauvegarde du %s : %s" % (quand, noms)])).strip()
            out["rien_de_neuf"] = False
        if neuve != tete:
            _git_sur(depot, "update-ref", "HEAD", neuve)
    except BaseException:
        _remets(depot, touches, suivis)
        raise
    _trace(depot)
    out["arbre"], out["contenu"] = _arbre(depot), _contenu(depot)
    return out


def _oublie_trace(depot):
    try:
        os.remove(os.path.join(_gitdir(depot), TRACE_PREPARER))
    except (FileNotFoundError, NotADirectoryError):
        pass


def _trace(depot):
    """Le dernier commit fait par la sauvegarde, gardé hors de ce qui part : l'envoi refuse
    un commit qui n'en vient pas."""
    tete = _git(depot, "rev-parse", "--verify", "-q", "HEAD").stdout.strip()
    if tete:
        with open(os.path.join(_gitdir(depot), TRACE_PREPARER), "w", encoding="ascii") as h:
            h.write(tete + "\n")


def _remets(depot, touches, suivis):
    """Défait une préparation arrêtée : l'index et les fichiers touchés reviennent au dernier commit."""
    _git(depot, "reset", "-q")
    for rel in touches:
        p = os.path.join(depot, *rel.split("/"))
        if rel in suivis:
            _git(depot, "checkout", "-q", "HEAD", "--", ":(literal)" + rel)
        elif os.path.isfile(p) and _dedans(depot, p):
            os.remove(p)


def restaurer(depot, racine, choisis=None, maison=None, go=False):
    """Remet un dépôt de sauvegarde sur ce poste. Un fichier absent est créé ; un fichier qui
    diffère est montré, et avec `go` remplacé APRÈS une copie de l'existant à côté de lui."""
    maison = maison or socle.maison()
    m = _lis_manifeste(depot)
    if not m["unites"]:
        raise ValueError("pas de sauvegarde lisible dans %s (%s absent ou vide)" % (depot, MANIFESTE))
    cles = choisis or sorted(m["unites"])
    out = {"format": 1, "depot": os.path.abspath(depot), "go": bool(go), "unites": [],
           "inconnus": [c for c in cles if c not in m["unites"]]}
    tampon = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    for cle in [c for c in cles if c in m["unites"]]:
        u = m["unites"][cle]
        if cle != COMPTE and not _sur(cle):
            out["unites"].append({"cle": cle, "nom": u.get("nom"), "refuse": "chemin d'unité refusé"})
            continue
        base = maison if cle == COMPTE else os.path.join(racine, *cle.split("/"))
        r = {"cle": cle, "nom": u.get("nom"), "a_creer": [], "identiques": 0, "differents": [],
             "refuses": [], "ecrits": [], "copies_avant": []}
        for rel in u.get("fichiers") or []:
            if not _sur(rel):
                r["refuses"].append(str(rel))
                continue
            src = os.path.join(depot, *(_prefixe(cle) + "/" + rel).split("/"))
            if cle != COMPTE and rel.startswith(AUTO + "/"):
                dst = os.path.join(memoire_auto(maison, base), *rel[len(AUTO) + 1:].split("/"))
            else:
                dst = os.path.join(base, *rel.split("/"))
            try:
                with open(src, "rb") as h:
                    brut = h.read()
            except OSError:
                r["refuses"].append(rel)
                continue
            if os.path.isfile(dst):
                with open(dst, "rb") as h:
                    if h.read() == brut:
                        r["identiques"] += 1
                        continue
                r["differents"].append(rel)
            else:
                r["a_creer"].append(rel)
            if go:
                if os.path.isfile(dst):
                    copie = dst + ".avant-restauration-" + tampon
                    shutil.copy2(dst, copie)
                    r["copies_avant"].append(rel + ".avant-restauration-" + tampon)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, "wb") as h:
                    h.write(brut)
                r["ecrits"].append(rel)
        out["unites"].append(r)
    return out


def _ko(n):
    return "%d Ko" % max(1, round(n / 1024)) if n else "0 Ko"


def terminal(inv):
    t = inv["total"]
    print("Sauvegarde de l'atelier — inventaire à blanc (%s)" % inv["quand"])
    print("%d unités, %d fichiers, %s ; %d restent sur le poste. Rien n'est écrit ni envoyé.\n"
          % (t["unites"], t["fichiers"], _ko(t["octets"]), t["exclus"]))
    for u in inv["unites"]:
        print("%-28s %-7s %4d fichiers  %8s   [%s]" % (u["nom"], u["sorte"], len(u["fichiers"]),
                                                     _ko(u["octets"]), u["cle"]))
        for e in u["exclus"]:
            print("    reste : %s — %s" % (e["chemin"], e["raison"]))
    print("\nJamais emportés :")
    for j in inv["jamais"]:
        print("  - " + j)


def _terminal_preparer(r):
    if r["rien_coche"]:
        print("aucun agent choisi : rien à sauvegarder")
        return
    for u in r["unites"]:
        print("%-28s %4d fichiers, %d écartés, %d retirés" % (u["nom"], len(u["retenus"]), len(u["ecartes"]),
                                                              len(u["retires"])))
        for e in u["ecartes"]:
            print("    écarté : %s — %s" % (e["chemin"], e["motif"]))
    for c in r["inconnus"]:
        print("inconnu : %s" % c)
    for c in r["retirees"]:
        print("plus choisi, sort de la sauvegarde : %s" % c)
    if not r["go"]:
        print("à blanc : rien d'écrit — `--go` pour écrire dans %s" % r["depot"])
    elif r["commit"]:
        print("commit %s dans %s" % (r["commit"][:12], r["depot"]))
    else:
        print("rien de neuf depuis la dernière sauvegarde")


def _terminal_restaurer(r):
    for u in r["unites"]:
        if "refuse" in u:
            print("%-28s refusé : %s" % (u["nom"], u["refuse"]))
            continue
        print("%-28s %d à créer, %d identiques, %d différents%s" % (
            u["nom"], len(u["a_creer"]), u["identiques"], len(u["differents"]),
            (", %d refusés" % len(u["refuses"])) if u["refuses"] else ""))
        for x in u["differents"]:
            print("    diffère : %s" % x)
    for c in r["inconnus"]:
        print("absent de la sauvegarde : %s" % c)
    if not r["go"]:
        print("à blanc : rien d'écrit — `--go` pour écrire (l'existant qui diffère est copié à côté avant)")


# ── Lot 3 : l'envoi (27/12/2026, sur clic de l'humain, agents cochés seulement) ─

_JETON_URL = re.compile(r"(https?://)[^/@\s]+@")
# Les réponses de git qu'on sait lire. Un distant qui a d'autres commits n'est JAMAIS
# écrasé : l'envoi est refusé, l'humain le voit.
_REJETE = ("[rejected]", "non-fast-forward", "fetch first", "failed to push some refs", "! [remote rejected]")
_IDENT = ("authentication failed", "could not read username", "permission denied", "403",
          "access denied", "invalid username or password", "terminal prompts disabled",
          "repository not found", "401")
# La poussée a pu être appliquée avant la coupure : ni un refus, ni un échec sûr.
_COUPE = ("rpc failed", "hung up unexpectedly", "unexpected disconnect")
_RESEAU = ("could not resolve host", "unable to access", "timed out", "connection refused",
           "connection reset", "network is unreachable", "failed to connect", "operation timed out")


def _propre(texte):
    """Un message de git sans identifiant d'adresse, court."""
    t = _JETON_URL.sub(r"\1", texte or "").strip()
    return " ".join(t.split())[:300]


def _env_envoi():
    """Jamais d'invite : un envoi sans identifiant échoue au lieu d'attendre une saisie.
    L'identifiant vient de l'application (assistant d'identification ou GIT_ASKPASS)."""
    e = _env_git()
    e["GIT_TERMINAL_PROMPT"] = "0"
    e["GCM_INTERACTIVE"] = "never"
    return e


def _lecture_anonyme(url):
    """Le distant se lit-il SANS identifiant ? True : il est public. False : il refuse.
    None : on ne sait pas (pas d'https, réseau). Mesuré, pas supposé : une adresse https
    qu'on lit sans rien présenter est publique, quel que soit le service."""
    if not re.match(r"^https?://", url or ""):
        return None
    e = {k: v for k, v in _env_git().items() if k not in ("GIT_ASKPASS", "SSH_ASKPASS")}
    e.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GIT_ASKPASS="")
    try:
        r = subprocess.run(["git", "-c", "credential.helper=", "-c", "core.askPass=", "ls-remote",
                            "--heads", url], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", stdin=subprocess.DEVNULL, env=e, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode == 0:
        return True
    bas = r.stderr.lower()
    if any(x in bas for x in _RESEAU):
        return None
    return False


def _classe(code, sortie, erreur):
    """(etat, raison) d'un `git push --porcelain`."""
    tout = (sortie or "") + "\n" + (erreur or "")
    bas = tout.lower()
    if code == 0:
        return ("rien", "le distant a déjà ce commit") if "[up to date]" in bas else ("ok", None)
    if any(x in bas for x in _COUPE):   # avant le refus : git ajoute « failed to push some refs »
        return "en_retard", "connexion coupée par le distant : arrivé ou non, à relire (%s)" % _propre(erreur)
    if any(x in bas for x in _REJETE):
        return "refuse", "le distant a des commits que ce poste n'a pas : jamais écrasé, à regarder"
    if any(x in bas for x in _IDENT):
        return "refuse", "identification refusée par le distant (%s)" % _propre(erreur)
    if any(x in bas for x in _RESEAU):
        return "en_retard", "distant injoignable : la sauvegarde reste sur le poste (%s)" % _propre(erreur)
    return "refuse", _propre(erreur) or "git push a échoué"


BRANCHE = "main"


def _schema(url):
    """`https`, `http`, `file` (adresse file:// ou chemin), ou autre chose (ssh…)."""
    m = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*)://", url or "")
    if m:
        return m.group(1).lower()
    if re.match(r"^[^@:/\s]+@[^:]+:", url or ""):
        return "ssh"
    return "file"


def _meme_adresse(a, b):
    """Deux adresses du même dépôt, au `.git` final, à la barre finale et à la casse de l'hôte près."""
    def norme(u):
        u = (u or "").strip().rstrip("/")
        u = u[:-4] if u.endswith(".git") else u
        m = re.match(r"^([a-z]+://)([^/]+)(.*)$", u, re.IGNORECASE)
        return (m.group(1).lower() + m.group(2).lower() + m.group(3)) if m else os.path.normcase(u)
    return norme(a) == norme(b)


def _journal(depot, entree):
    """Une ligne par tentative d'envoi, dans le dossier git du dépôt local : hors de ce qui part."""
    try:
        with open(os.path.join(_gitdir(depot), JOURNAL_ENVOIS), "a", encoding="utf-8", newline="\n") as h:
            h.write(json.dumps(entree, ensure_ascii=False, sort_keys=True) + "\n")
    except OSError:
        pass


def envoyer(depot, url=None, vu=None, maison=None, schemas=("https",)):
    """Pousse la branche de la sauvegarde vers l'adresse donnée, refspec explicite, jamais
    forcé. Refuse : un distant lisible sans identifiant (public), une origine réglée qui
    diffère de l'adresse, un crochet git posé, un dépôt changé hors de la sauvegarde, un
    commit qui ne vient pas d'elle, un poste sans listes locales. Au premier envoi (branche
    distante absente), exige `vu` : l'empreinte de l'arbre que l'humain a vu, égale à celle
    qui part. L'identification est celle que l'application a réglée dans la configuration
    locale du dépôt : rien n'est reçu ici."""
    depot = os.path.abspath(depot)
    out = {"format": 1, "depot": depot, "etat": None, "commit": None, "arbre": None, "raison": None,
           "prive": None, "premier": None, "distant": None, "bloque": [], "pousse": False}
    quand = datetime.datetime.now().isoformat(timespec="seconds")

    def fin(etat, raison=None, fichiers=None):
        out.update(etat=etat, raison=raison)
        if os.path.isdir(os.path.join(depot, ".git")):
            _journal(depot, {"quand": quand, "url": _propre(url or ""), "etat": etat, "raison": raison,
                             "commit": out["commit"], "arbre": out["arbre"], "premier": out["premier"],
                             "pousse": out["pousse"], "fichiers": fichiers})
        return out

    if not os.path.isdir(os.path.join(depot, ".git")):
        return fin("refuse", "pas un dépôt de sauvegarde : `preparer --go` d'abord")
    etrangeres = cles_locales_refusees(depot)
    if etrangeres:
        return fin("refuse", "la configuration locale du dépôt porte des réglages non admis (%s) : à retirer"
                   % ", ".join(etrangeres))
    commit = _git(depot, "rev-parse", "--verify", "-q", "HEAD").stdout.strip()
    if not commit:
        return fin("rien", "aucune sauvegarde à envoyer")
    out["commit"], out["arbre"] = commit, _arbre(depot)
    if not mentions(maison):
        return fin("refuse", "listes locales absentes (~/.claude/harnais-sauvegarde-mentions) : sans elles, "
                             "le contrôle de ce qui part serait vide")
    if not url:
        return fin("refuse", "adresse du dépôt distant absente : c'est l'application qui la donne (--url)")
    if _schema(url) not in schemas:
        return fin("refuse", "seule une adresse https est acceptée : sa visibilité se mesure")
    origine = _git(depot, "remote", "get-url", "origin").stdout.strip()
    if origine and not _meme_adresse(origine, url):
        return fin("refuse", "l'origine réglée dans le dépôt local n'est pas l'adresse demandée : à regarder")
    poses = crochets(depot)
    if poses:
        return fin("refuse", "un crochet git est posé dans le dépôt de sauvegarde (%s) : à retirer" % ", ".join(poses))
    if _changes(depot):
        return fin("refuse", "le dépôt de sauvegarde a des changements qui ne viennent pas de la sauvegarde : à regarder")
    try:
        with open(os.path.join(_gitdir(depot), TRACE_PREPARER), encoding="ascii") as h:
            trace = h.read().strip()
    except OSError:
        trace = ""
    if not trace:
        return fin("refuse", "la dernière préparation n'est pas allée au bout : refaire l'aperçu")
    if trace != commit:
        return fin("refuse", "le dernier commit du dépôt local ne vient pas de la sauvegarde : à regarder")
    if _git(depot, "symbolic-ref", "--short", "-q", "HEAD").stdout.strip() != BRANCHE:
        return fin("refuse", "le dépôt local n'est pas sur sa branche « %s »" % BRANCHE)
    public = _lecture_anonyme(url)
    out["prive"] = None if public is None else (not public)
    if public:
        return fin("refuse", "le dépôt distant se lit sans identification : il est public, envoi refusé")
    try:
        lu = subprocess.run(["git", "-C", depot, "ls-remote", "--heads", url, "refs/heads/" + BRANCHE],
                            capture_output=True, text=True, encoding="utf-8", errors="replace",
                            stdin=subprocess.DEVNULL, env=_env_envoi(), timeout=60)
    except subprocess.TimeoutExpired:
        return fin("en_retard", "le distant n'a pas répondu en une minute : la sauvegarde reste sur le poste")
    if lu.returncode:
        etat, raison = _classe(lu.returncode, lu.stdout, lu.stderr)
        return fin(etat if etat != "ok" else "refuse", raison)
    distant = (lu.stdout.split() or [""])[0]
    out["premier"], out["distant"] = not distant, distant or None
    if distant and _git(depot, "merge-base", "--is-ancestor", distant, commit).returncode:
        return fin("refuse", "le distant a des commits que ce poste n'a pas : jamais écrasé, à regarder")
    try:
        _note_envoi(depot, distant or None)   # le distant vient d'être relu : il fait foi
        if distant == commit:
            return fin("rien", "le distant a déjà ce commit")
        if _parents(depot, commit) != ([distant] if distant else []):
            return fin("refuse", "des préparations intermédiaires partiraient avec celle-ci : refaire l'aperçu")
        out["bloque"] = scanne(depot, distant, commit + "^{tree}", maison)
        message = _git_sur(depot, "cat-file", "commit", commit)
    except (OSError, ValueError) as e:
        return fin("refuse", "ce qui partirait n'a pas pu être relu : %s" % _propre(str(e)))
    if coffre.cles(message) or any(m.search(message) for m in mentions(maison)):
        out["bloque"].append({"chemin": "(message du commit)", "liste": "secret ou mention du poste"})
    if out["bloque"]:
        return fin("refuse", "%d élément(s) de ce qui partirait sont interdits par les listes du jour : refaire l'aperçu"
                   % len(out["bloque"]))
    if vu and vu != out["arbre"]:
        return fin("refuse", "ce qui a été vu n'est plus ce qui partirait : refaire l'aperçu")
    if out["premier"] and not vu:
        return fin("a_voir", "premier envoi : l'historique git est définitif, ce qui part doit être vu d'abord")
    try:   # noté AVANT : une réponse perdue se voit, et rien n'est refondu sans relire le distant
        _note_envoi(depot, distant or None, commit)
    except OSError as e:
        return fin("refuse", "l'envoi n'a pas pu être noté, rien n'est parti : %s" % e)
    out["pousse"] = True   # dès ici, « rien n'est parti » ne se dit plus sans relire le distant
    try:   # le commit relu, nommé : pas une branche qui aurait bougé depuis
        r = subprocess.run(["git", "-C", depot, "push", "--porcelain", url,
                            "%s:refs/heads/%s" % (commit, BRANCHE)], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                           env=_env_envoi(), timeout=180)
    except subprocess.TimeoutExpired:
        return fin("en_retard", "le distant n'a pas répondu en 3 minutes : arrivé ou non, à relire")
    etat, raison = _classe(r.returncode, r.stdout, r.stderr)
    fichiers = None
    if etat in ("ok", "rien"):
        _note_envoi(depot, commit)
        fichiers = [x for x in _git(depot, "diff", "--name-only", "-z", distant, commit).stdout.split("\0") if x] \
            if distant else _contenu(depot)
    return fin(etat, raison, fichiers)


def _terminal_envoyer(r):
    dit = {"ok": "envoyé", "rien": "rien à envoyer", "en_retard": "en retard", "refuse": "refusé",
           "a_voir": "à voir d'abord"}
    print("%s%s" % (dit.get(r["etat"], r["etat"]), (" — " + r["raison"]) if r.get("raison") else ""))
    if r.get("commit"):
        print("commit %s, arbre %s" % (r["commit"][:12], (r.get("arbre") or "")[:12]))


AIDE = (
    "harnais sauvegarde inventaire [--racine R] [--json]\n"
    "harnais sauvegarde preparer   --racine R --depot-local D --agents a,b [--tete-distante C|aucune] [--go] [--json]\n"
    "harnais sauvegarde restaurer  --depuis D --racine R [--agents a,b] [--go] [--json]\n"
    "harnais sauvegarde envoyer    --depot-local D --url https://… [--vu ARBRE] [--json]\n\n"
    "inventaire : ce que la sauvegarde emporterait, agent par agent, et ce qui reste sur le\n"
    "poste avec sa raison. preparer : recopie les agents nommés (leur clé, dite par\n"
    "l'inventaire ; `compte` pour le compte) dans le dépôt local, en retire les autres,\n"
    "et tient ce qui n'est pas encore parti en un seul commit ; --tete-distante : la tête du\n"
    "distant, relue, demandée après un envoi dont la réponse s'est perdue.\n"
    "restaurer : remet une sauvegarde sur ce poste. À blanc sans --go. envoyer : pousse la\n"
    "branche main du dépôt local vers l'adresse donnée, jamais forcé ; un distant public,\n"
    "un crochet git posé, un commit qui ne vient pas de la sauvegarde sont refusés ; au\n"
    "premier envoi, --vu doit porter l'arbre montré à l'humain (`arbre` de preparer).\n")


def main(args):
    if not args or "-h" in args or "--help" in args:
        sys.stdout.write(AIDE)
        return 0 if args else 2
    verbe = args[0]
    if verbe not in ("inventaire", "preparer", "restaurer", "envoyer"):
        sys.stderr.write("harnais sauvegarde : verbe inconnu « %s » (inventaire, preparer, restaurer, envoyer)\n" % verbe)
        return 2
    import vue
    if verbe == "envoyer":
        depot = vue.valeur(args, "--depot-local")
        if not depot:
            sys.stderr.write("harnais sauvegarde envoyer : --depot-local est requis\n")
            return 2
        r = envoyer(vue.developpe(depot), vue.valeur(args, "--url"), vue.valeur(args, "--vu"))
        if "--json" in args:
            sys.stdout.write(json.dumps(r, ensure_ascii=True) + "\n")
        else:
            _terminal_envoyer(r)
        return 0 if r["etat"] in ("ok", "rien") else 1
    racine = vue.valeur(args, "--racine")
    racine = vue.resous(vue.developpe("~/Agentic" if racine is None else racine))
    if not vue.est_dir(racine):
        sys.stderr.write("harnais sauvegarde : racine introuvable : %s\n" % racine)
        return 2
    en_json, go = "--json" in args, "--go" in args
    try:
        if verbe == "inventaire":
            r = inventaire(racine)
            montre = terminal
        elif verbe == "preparer":
            depot, agents = vue.valeur(args, "--depot-local"), vue.valeur(args, "--agents")
            if not depot or agents is None:
                sys.stderr.write("harnais sauvegarde preparer : --depot-local et --agents sont requis\n")
                return 2
            r = preparer(racine, vue.developpe(depot), _cles(agents), go=go,
                         tete_distante=vue.valeur(args, "--tete-distante"))
            montre = _terminal_preparer
        else:
            depot = vue.valeur(args, "--depuis")
            if not depot or not vue.est_dir(vue.developpe(depot)):
                sys.stderr.write("harnais sauvegarde restaurer : --depuis <dépôt de sauvegarde> est requis\n")
                return 2
            agents = vue.valeur(args, "--agents")
            r = restaurer(vue.developpe(depot), racine, _cles(agents) or None, go=go)
            montre = _terminal_restaurer
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        if en_json:
            sys.stdout.write(json.dumps(dict({"format": 1, "erreur": str(e)}, **({"code": e.code} if hasattr(e, "code") else {})),
                                        ensure_ascii=True) + "\n")
        else:
            sys.stderr.write("harnais sauvegarde %s : %s\n" % (verbe, e))
        return 1
    if en_json:
        sys.stdout.write(json.dumps(r, ensure_ascii=True) + "\n")
    else:
        montre(r)
    return 0
