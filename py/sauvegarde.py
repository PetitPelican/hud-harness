# -*- coding: utf-8 -*-
"""LA SAUVEGARDE DE L'ATELIER — lot 1 : l'inventaire à blanc (22/12/2026).

Mesuré le 22/12 sur un poste de 44 agents : 31 n'avaient aucune copie distante,
et la mémoire du compte (`~/.claude/projects/*/memory`) n'était dans aucun git.
La sauvegarde emportera, dans un dépôt privé, la forme et la mémoire de chaque
agent ; ce lot dit seulement CE QU'ELLE EMPORTERAIT, sans rien écrire ni envoyer.

Une liste blanche, pas une liste noire : un fichier hors de la liste ne part pas.
Dans la liste, un fichier reste sur le poste, avec sa raison, s'il est un fichier
de secrets, s'il porte une clé en clair (jugée par le coffre : la sorte et
l'empreinte sont dites, jamais la valeur), s'il est trop gros ou binaire.

    harnais sauvegarde inventaire [--racine R] [--json]

Ce lot ne choisit pas les agents : le choix, agent par agent, vient au lot 2, et
aucun agent ne partira sans avoir été choisi.
"""
import datetime
import glob
import json
import os
import sys

import coffre
import socle

# Au-delà, un fichier n'est pas une mémoire (un journal, un export) : il reste sur le poste.
MAX_OCTETS = 1024 * 1024

FICHIERS_AGENT = ("CLAUDE.md", "AGENTS.md", ".claude/settings.json", "docs/decisions.md")
DOSSIERS_AGENT = (".claude/agents", ".claude/skills", ".claude/commands", ".claude/hooks",
                  ".claude/rules", "brain", "fact", "mind")
LOCAUX_AGENT = (".claude/settings.local.json", "CLAUDE.local.md")

FICHIERS_COMPTE = (".claude/CLAUDE.md", ".claude/settings.json")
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


def juge(base, p):
    """`(fichier, None)` s'il part, `(None, raison)` s'il reste sur le poste."""
    rel = _rel(base, p)
    if os.path.islink(p) or not _dedans(base, p):
        return None, "lien vers un autre dossier : ne part pas"
    if coffre.fichier_secret(rel):
        return None, "fichier de secrets"
    try:
        taille = os.path.getsize(p)
    except OSError:
        return None, "illisible"
    if taille > MAX_OCTETS:
        return None, "trop gros (%d Ko, au plus %d Ko)" % (taille // 1024, MAX_OCTETS // 1024)
    try:
        with open(p, "rb") as h:
            brut = h.read()
    except OSError:
        return None, "illisible"
    if b"\x00" in brut:
        return None, "binaire : pas une mémoire lisible"
    try:
        texte = brut.decode("utf-8")
    except UnicodeDecodeError:
        return None, "binaire : pas une mémoire lisible"
    vues = coffre.cles(texte)
    if vues:
        return None, "clé en clair : " + ", ".join("%s (empreinte %s)" % (s, e) for s, _, e in vues)
    return {"chemin": rel, "octets": taille}, None


def _unite(nom, sorte, dossier, fichiers, dossiers, locaux, extra=()):
    garde, exclus = [], []
    for p in _candidats(dossier, fichiers, dossiers, exclus) + list(extra):
        f, raison = juge(dossier, p)
        if f:
            garde.append(f)
        else:
            exclus.append({"chemin": _rel(dossier, p), "raison": raison})
    for loc in locaux:
        if os.path.isfile(os.path.join(dossier, *loc.split("/"))):
            exclus.append({"chemin": loc, "raison": LOCAL})
    garde.sort(key=lambda f: f["chemin"])
    return {"nom": nom, "sorte": sorte, "dossier": dossier, "fichiers": garde,
            "exclus": exclus, "octets": sum(f["octets"] for f in garde)}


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


def inventaire(racine, maison=None):
    maison = maison or socle.maison()
    unites = [_unite(nom, sorte, dossier, FICHIERS_AGENT, DOSSIERS_AGENT, LOCAUX_AGENT)
              for nom, sorte, dossier in _agents(racine)]
    memoires = [os.path.relpath(m, maison).replace("\\", "/")
                for m in sorted(glob.glob(os.path.join(maison, ".claude", "projects", "*", "memory")))]
    compte = _unite("Compte", "compte", maison, FICHIERS_COMPTE, DOSSIERS_COMPTE + tuple(memoires), LOCAUX_COMPTE)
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


def _ko(n):
    return "%d Ko" % max(1, round(n / 1024)) if n else "0 Ko"


def terminal(inv):
    t = inv["total"]
    print("Sauvegarde de l'atelier — inventaire à blanc (%s)" % inv["quand"])
    print("%d unités, %d fichiers, %s ; %d restent sur le poste. Rien n'est écrit ni envoyé.\n"
          % (t["unites"], t["fichiers"], _ko(t["octets"]), t["exclus"]))
    for u in inv["unites"]:
        print("%-28s %-7s %4d fichiers  %8s" % (u["nom"], u["sorte"], len(u["fichiers"]), _ko(u["octets"])))
        for e in u["exclus"]:
            print("    reste : %s — %s" % (e["chemin"], e["raison"]))
    print("\nJamais emportés :")
    for j in inv["jamais"]:
        print("  - " + j)


def main(args):
    if not args or "-h" in args or "--help" in args:
        sys.stdout.write(
            "harnais sauvegarde inventaire [--racine R] [--json]\n\n"
            "Ce que la sauvegarde de l'atelier emporterait : la forme et la mémoire de chaque\n"
            "agent et du compte, fichier par fichier, et ce qui reste sur le poste avec sa\n"
            "raison. À blanc : rien n'est écrit, rien n'est envoyé.\n")
        return 0 if args else 2
    if args[0] != "inventaire":
        sys.stderr.write("harnais sauvegarde : verbe inconnu « %s » (seul « inventaire » existe)\n" % args[0])
        return 2
    import vue
    racine = vue.valeur(args, "--racine")
    racine = vue.resous(vue.developpe("~/Agentic" if racine is None else racine))
    if not vue.est_dir(racine):
        sys.stderr.write("harnais sauvegarde : racine introuvable : %s\n" % racine)
        return 2
    inv = inventaire(racine)
    if "--json" in args:
        sys.stdout.write(json.dumps(inv, ensure_ascii=True) + "\n")
    else:
        terminal(inv)
    return 0
