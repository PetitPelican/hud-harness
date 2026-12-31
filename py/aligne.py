# -*- coding: utf-8 -*-
"""`harnais aligne` — les agents d'un même dépôt sur la version posée.

LE DÉFAUT QU'ELLE CONTOURNE (CLI de Claude Code, mesuré le 28/10/2026 et
retrouvé ailleurs le 24/11) : dans une équipe « un dossier par agent »
(`agents/OPS`, `agents/PO`, `agents/QA` dans un même dépôt),
`claude plugin update harnais@atelier --scope project` ne met à jour que le
premier dossier. Pour les suivants il répond « déjà à jour », sort sans erreur,
et le registre (`~/.claude/plugins/installed_plugins.json`) garde leur ancienne
version : il a lu l'entrée du premier.

CE QU'ELLE FAIT : dans le registre, chaque entrée de portée projet du paquet
qui partage son dépôt git avec une entrée plus récente reçoit la version de
celle-ci (`installPath`, `version`, `gitCommitSha`). Seulement si le code de
cette version est bien en cache sur la machine. À blanc par défaut ; `--go`
écrit, après une copie du registre à côté de lui.

    harnais aligne                 tout le registre, à blanc
    harnais aligne agents/PO --go  ces dossiers seulement, et écrire

L'inscription de portée « user » suit aussi, sur la plus récente des projets :
elle sert tout dossier qui déclare le paquet sans y être inscrit, et aucune mise
à jour `--scope project` ne la touche. Oubliée le 14 puis le 17/12/2026, elle
servait la 0.19.27 pendant que le parc passait en 0.20.9. Jamais quand des
dossiers sont nommés.

Un agent prend la version à son prochain redémarrage, jamais au message suivant : une
session garde celle avec laquelle elle a démarré. Un seul écrivain du registre à la
fois, `harnais maj` compris.
Antigravity suit aussi : là où le paquet y est posé, sa copie est reposée à la
version la plus récente (25/12/2026 — sans cela elle restait à sa première pose).

`HARNAIS_INSCRIPTIONS` impose le registre, `HARNAIS_AGY` la commande `agy` (essais).
"""
import datetime
import json
import os
import shutil
import subprocess
import sys

import socle
import verrou

PAQUET = "harnais@atelier"
VERROU = ".verrou-harnais"


def registre():
    return os.environ.get("HARNAIS_INSCRIPTIONS") or os.path.join(
        socle.maison(), ".claude", "plugins", "installed_plugins.json")


def remplace(f, octets):
    """Écrit le registre d'un seul geste : jamais un fichier à moitié écrit."""
    tmp = f + ".harnais.tmp"
    with open(tmp, "wb") as h:
        h.write(octets)
    os.replace(tmp, f)


def ecrit(f, v):
    remplace(f, (json.dumps(v, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def recopie(e, modele):
    """L'inscription `e` prend la version de `modele`."""
    for k in ("installPath", "version", "gitCommitSha"):
        if k in modele:
            e[k] = modele[k]
    e["lastUpdated"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _cle(v):
    out = []
    for x in str(v or "").split("."):
        try:
            out.append(int(x))
        except ValueError:
            out.append(-1)
    return tuple(out)


def _canon(p):
    return os.path.normcase(os.path.realpath(p))


def depot(dossier):
    """La racine du dépôt git qui porte `dossier`, ou le dossier lui-même."""
    try:
        o = subprocess.run(["git", "-C", dossier, "rev-parse", "--show-toplevel"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
        if o.returncode == 0 and o.stdout.strip():
            return _canon(o.stdout.decode("utf-8", "replace").strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return _canon(dossier)


def plan(entrees, cibles=None, depot_de=depot):
    """[(entrée, modèle)] à aligner, et [lignes à dire] pour ce qui ne peut pas l'être."""
    projets = [e for e in entrees if isinstance(e, dict) and e.get("scope") == "project"
               and isinstance(e.get("projectPath"), str)]
    groupes = {}
    for e in projets:
        groupes.setdefault(depot_de(e["projectPath"]), []).append(e)
    voulus = None if cibles is None else {_canon(c) for c in cibles}
    a_faire, dits = [], []
    for _, groupe in sorted(groupes.items()):
        modele = max(groupe, key=lambda e: _cle(e.get("version")))
        for e in groupe:
            if voulus is not None and _canon(e["projectPath"]) not in voulus:
                continue
            if _cle(e.get("version")) >= _cle(modele.get("version")):
                continue
            if not os.path.isdir(modele.get("installPath") or ""):
                dits.append("%s : %s, mais le code de la %s n'est pas en cache (%s) — non aligné"
                            % (e["projectPath"], e.get("version"), modele.get("version"),
                               modele.get("installPath")))
                continue
            a_faire.append((e, modele))
    if voulus is None and projets:
        modele = max(projets, key=lambda e: _cle(e.get("version")))
        for e in entrees:
            if not isinstance(e, dict) or e.get("scope") != "user" \
                    or _cle(e.get("version")) >= _cle(modele.get("version")):
                continue
            if not os.path.isdir(modele.get("installPath") or ""):
                dits.append("portée user : %s, mais le code de la %s n'est pas en cache (%s) — non alignée"
                            % (e.get("version"), modele.get("version"), modele.get("installPath")))
                continue
            a_faire.append((e, modele))
    if voulus is not None:
        connus = {_canon(e["projectPath"]) for e in projets}
        for c in sorted(voulus - connus):
            dits.append("%s : aucune inscription du paquet en portée projet — "
                        "lancer d'abord `claude plugin install harnais@atelier --scope project` ici" % c)
    return a_faire, dits


def sous_antigravity(entrees):
    """(version posée chez Antigravity, version voulue, son code) s'il est en retard,
    ou None. Seulement là où le paquet y a déjà été posé : on ne l'installe pas."""
    try:
        with open(os.path.join(socle.maison(), ".gemini", "config", "plugins", "harnais",
                               ".antigravity-plugin", "plugin.json"), encoding="utf-8") as h:
            posee = str(json.load(h)["version"])
        modele = max((e for e in entrees if isinstance(e, dict) and e.get("installPath")),
                     key=lambda e: _cle(e.get("version")))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if _cle(posee) >= _cle(modele.get("version")) or not os.path.isdir(modele["installPath"]):
        return None
    return posee, str(modele["version"]), modele["installPath"]


def commande_agy():
    """La commande `agy` : imposée, sur le PATH, ou à l'une des places de son installateur."""
    m = socle.maison()
    places = [os.path.join(m, ".local", "bin"), os.path.join(m, ".gemini", "bin")]
    return os.environ.get("HARNAIS_AGY") or shutil.which("agy") \
        or shutil.which("agy", path=os.pathsep.join(places)) or "agy"


def pose_antigravity(code):
    agy = commande_agy()
    try:
        return subprocess.run([agy, "plugin", "install", code], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def sous_opencode(entrees):
    """Même règle pour OpenCode, qui tient lui aussi sa copie du paquet."""
    import opencode
    posee = opencode.posee()
    try:
        modele = max((e for e in entrees if isinstance(e, dict) and e.get("installPath")),
                     key=lambda e: _cle(e.get("version")))
    except (ValueError, TypeError):
        return None
    if not posee or _cle(posee) >= _cle(modele.get("version")) \
            or not os.path.isfile(os.path.join(modele["installPath"], "py", "opencode.py")):
        return None
    return posee, str(modele["version"]), modele["installPath"]


def pose_opencode(code):
    """La nouvelle version se repose elle-même : ses fichiers, sa liste."""
    try:
        return subprocess.run([sys.executable, os.path.join(code, "py", "main.py"), "opencode", "--go"],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=120).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def main(args):
    f = registre()
    if "--go" not in args or not os.path.isfile(f):
        return _aligne(args, f)
    with verrou.pris(f + VERROU) as tenu:
        if not tenu:
            print("aligne : une autre mise à jour écrit le registre — rien fait")
            return 1
        return _aligne(args, f)


def _aligne(args, f):
    go = "--go" in args
    cibles = [os.path.abspath(a) for a in args if a != "--go"] or None
    try:
        with open(f, encoding="utf-8") as h:
            v = json.load(h)
        entrees = v["plugins"][PAQUET]
    except (OSError, ValueError, KeyError, TypeError):
        print("aligne : registre illisible ou sans %s (%s) — rien à faire" % (PAQUET, f))
        return 1
    a_faire, dits = plan(entrees, cibles)
    agy = None if cibles else sous_antigravity(entrees)
    oc = None if cibles else sous_opencode(entrees)
    if oc:
        print("%-60s %s -> %s" % ("(OpenCode : toutes les sessions)", oc[0], oc[1]))
    if agy:
        print("%-60s %s -> %s" % ("(Antigravity : toutes les sessions agy)", agy[0], agy[1]))
    for e, m in a_faire:
        print("%-60s %s -> %s" % (e.get("projectPath") or "(portée user : tout dossier non inscrit)",
                                  e.get("version"), m.get("version")))
    for d in dits:
        print("⚠ " + d)
    if agy and go:
        if not pose_antigravity(agy[2]):
            dits.append("Antigravity : la %s n'a pas pu être posée (`agy plugin install %s`)" % (agy[1], agy[2]))
            print("⚠ " + dits[-1])
    if oc and go:
        if not pose_opencode(oc[2]):
            dits.append("OpenCode : la %s n'a pas pu être posée (`harnais opencode --go`)" % oc[1])
            print("⚠ " + dits[-1])
    if (agy or oc) and go and not a_faire:
        return 0 if not dits else 1
    if not a_faire and not agy and not oc:
        print("rien à aligner")
        return 0 if not dits else 1
    if not go:
        print("à blanc : rien d'écrit — `--go` pour écrire, agents arrêtés")
        return 0
    jour = datetime.datetime.now()
    sauve = f + ".avant-aligne-" + jour.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(f, sauve)
    for e, m in a_faire:
        recopie(e, m)
    ecrit(f, v)
    print("écrit (%d entrée(s)) ; copie : %s" % (len(a_faire), sauve))
    print("chaque agent prend la version à son prochain redémarrage")
    return 0
