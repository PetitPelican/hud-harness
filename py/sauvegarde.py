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
    harnais sauvegarde preparer   --racine R --depot-local D --agents a,b [--go] [--json]
    harnais sauvegarde restaurer  --depuis D --racine R [--agents a,b] [--go] [--json]

`preparer` recopie les agents choisis dans le dépôt local et y fait un commit ;
`restaurer` remet un dépôt de sauvegarde sur un poste. Les deux sont à blanc sans
`--go`. Aucun agent ne part sans être nommé par `--agents` (le choix de l'humain,
dans HUD). L'envoi vers un distant n'est pas ici : il attend la décision de
l'humain sur la sortie des données.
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


def mentions(maison=None):
    """Les mentions que ce poste interdit de sauvegarder, en motifs. Elles viennent d'un
    réglage local, jamais du code : le paquet est public, la politique est celle du poste."""
    p = os.path.join(maison or socle.maison(), *MENTIONS)
    try:
        with open(p, encoding="utf-8") as h:
            lignes = h.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    return [re.compile(r"(?<!\w)%s(?!\w)" % re.escape(x.strip()), re.IGNORECASE)
            for x in lignes if x.strip() and not x.lstrip().startswith("#")]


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


def inventaire(racine, maison=None):
    maison = maison or socle.maison()
    motifs = mentions(maison)
    unites = [_unite(nom, sorte, _rel(racine, dossier), dossier, FICHIERS_AGENT, DOSSIERS_AGENT,
                     LOCAUX_AGENT, motifs, memoire_auto(maison, dossier))
              for nom, sorte, dossier in _agents(racine)]
    compte = _unite("Compte", "compte", COMPTE, maison, FICHIERS_COMPTE, DOSSIERS_COMPTE, LOCAUX_COMPTE, motifs)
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


def _git(depot, *a):
    return subprocess.run(["git", "-C", depot] + list(a), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=120)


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


def preparer(racine, depot, choisis, maison=None, go=False):
    """Recopie les unités choisies dans le dépôt local et y fait un commit (`go`), ou dit
    ce qui serait fait. Une unité non choisie n'est ni lue ni retirée du dépôt."""
    maison = maison or socle.maison()
    depot = os.path.abspath(depot)
    for interdit in (racine, maison and os.path.join(maison, ".claude")):
        if interdit and _dedans(interdit, depot):
            raise ValueError("le dépôt de sauvegarde ne peut pas être dans %s" % interdit)
    out = {"format": 1, "depot": depot, "go": bool(go), "unites": [], "inconnus": [],
           "commit": None, "rien_de_neuf": True, "rien_coche": not choisis}
    if not choisis:
        return out
    inv = inventaire(racine, maison)
    par_cle = {u["cle"]: u for u in inv["unites"]}
    out["inconnus"] = [c for c in choisis if c not in par_cle]
    motifs = mentions(maison)
    ancien = _lis_manifeste(depot)
    neuf = {"format": 1, "unites": dict(ancien["unites"]), "paquets": ancien.get("paquets", [])}
    a_ecrire, a_retirer = [], []
    for cle in [c for c in choisis if c in par_cle]:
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
        a_retirer += [pre + "/" + x for x in retires]
        neuf["unites"][cle] = {"nom": u["nom"], "sorte": u["sorte"], "fichiers": retenus}
        if cle == COMPTE:
            neuf["paquets"] = u.get("paquets", [])
        out["unites"].append({"cle": cle, "nom": u["nom"], "sorte": u["sorte"], "retenus": retenus,
                              "ecartes": ecartes, "retires": retires})
    if not go:
        out["rien_de_neuf"] = None   # à blanc : on ne le sait qu'en écrivant
        return out
    _ouvre_depot(depot)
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
    r = _git(depot, "add", "-A")
    if r.returncode:
        raise ValueError("git add a échoué : %s" % r.stderr.strip())
    if not _git(depot, "status", "--porcelain").stdout.strip():
        return out
    quand = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    noms = ", ".join(x["nom"] for x in out["unites"])
    r = _git(depot, *(_identite(depot) + ["commit", "-q", "-m", "Sauvegarde du %s : %s" % (quand, noms)]))
    if r.returncode:
        raise ValueError("git commit a échoué : %s" % (r.stderr.strip() or r.stdout.strip()))
    out["commit"] = _git(depot, "rev-parse", "HEAD").stdout.strip()
    out["rien_de_neuf"] = False
    return out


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


AIDE = (
    "harnais sauvegarde inventaire [--racine R] [--json]\n"
    "harnais sauvegarde preparer   --racine R --depot-local D --agents a,b [--go] [--json]\n"
    "harnais sauvegarde restaurer  --depuis D --racine R [--agents a,b] [--go] [--json]\n\n"
    "inventaire : ce que la sauvegarde emporterait, agent par agent, et ce qui reste sur le\n"
    "poste avec sa raison. preparer : recopie les agents nommés (leur clé, dite par\n"
    "l'inventaire ; `compte` pour le compte) dans le dépôt local et y fait un commit.\n"
    "restaurer : remet une sauvegarde sur ce poste. À blanc sans --go. Rien n'est envoyé.\n")


def main(args):
    if not args or "-h" in args or "--help" in args:
        sys.stdout.write(AIDE)
        return 0 if args else 2
    verbe = args[0]
    if verbe not in ("inventaire", "preparer", "restaurer"):
        sys.stderr.write("harnais sauvegarde : verbe inconnu « %s » (inventaire, preparer, restaurer)\n" % verbe)
        return 2
    import vue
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
            r = preparer(racine, vue.developpe(depot), _cles(agents), go=go)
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
            sys.stdout.write(json.dumps({"format": 1, "erreur": str(e)}, ensure_ascii=True) + "\n")
        else:
            sys.stderr.write("harnais sauvegarde %s : %s\n" % (verbe, e))
        return 1
    if en_json:
        sys.stdout.write(json.dumps(r, ensure_ascii=True) + "\n")
    else:
        montre(r)
    return 0
