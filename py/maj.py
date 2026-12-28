# -*- coding: utf-8 -*-
"""`harnais maj` — le paquet à la version du marché, pour les dossiers nommés.

Fait pour un programme (le bouton « Les mettre à jour » d'un tableau de bord)
autant que pour une main : un dossier après l'autre, un état pour chacun, et
« fait » seulement après avoir RELU le registre — le CLI, lui, répond « déjà à
jour » à tort dans une équipe « un dossier par agent » (voir `aligne`).

    harnais maj A B                  à blanc : ce qui serait fait
    harnais maj A B --go --json    fait, et rend une ligne JSON

    --voulue X.Y.Z      refuse si le marché porte une autre version : on n'installe
                        que ce qui a été montré
    --sans-rafraichir   ne relit pas le marché (il vient de l'être)
    --claude CHEMIN     le CLI à utiliser ; sinon celui du processus

LA SORTIE : `format`, `voulue`, `go`, `copie_registre`, puis `dossiers`, chacun
avec `dossier`, `portee`, `avant`, `voulue`, `apres`, `etat`, `raison`. `aussi` nomme
les inscriptions NON demandées que le CLI a fait bouger (`dossier`, `avant`, `apres`) :
dans une équipe, mettre à jour un agent fait monter un voisin de dépôt (mesuré le
28/12/2026, CLI 2.1.326).
`etat` : a_faire | fait | rien | refuse | echec.
LE CODE : 0 tout va bien · 1 au moins un refus ou un échec · 2 rien n'a pu
commencer (`erreur` dit pourquoi).

CE QU'ELLE NE FAIT PAS : savoir si un agent travaille. Une session garde la
version avec laquelle elle a démarré ; elle prend la nouvelle à son redémarrage.
Décider quand relancer revient à qui la lance.

DURÉES : 120 s au plus pour rafraîchir, 120 s au plus par dossier. Au-delà, le
CLI et ses enfants sont arrêtés, et un registre laissé illisible est remis.
"""
import datetime
import json
import os
import shutil
import signal
import subprocess
import tempfile

import aligne
import socle
import verrou
from aligne import PAQUET, _canon, _cle

FORMAT = 1
MARCHE = PAQUET.split("@")[1]
DELAI = 120
EN_COURS = "déjà en cours : une autre mise à jour écrit le registre"


class Impossible(Exception):
    """Rien n'a pu commencer : code 2."""


def cli(args, dossier, delai=None):
    """(code, texte) du CLI ; code None si le délai est passé. La sortie va dans
    un fichier : par un tuyau, un enfant oublié retiendrait la lecture."""
    options = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" \
        else {"start_new_session": True}
    with tempfile.TemporaryFile() as s:
        p = subprocess.Popen(args, cwd=dossier, stdin=subprocess.DEVNULL, stdout=s,
                             stderr=subprocess.STDOUT, **options)
        try:
            code = p.wait(timeout=DELAI if delai is None else delai)
        except subprocess.TimeoutExpired:
            arrete(p)
            code = None
        s.seek(0)
        return code, s.read().decode("utf-8", "replace")


def arrete(p):
    """Le processus ET ses enfants."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    if p.poll() is None:
        p.kill()
    p.wait()


def _dit(texte):
    """La dernière ligne non vide de ce que le CLI a répondu, en clair."""
    lignes = [l.strip() for l in texte.splitlines() if l.strip()]
    if not lignes:
        return "sans message"
    try:
        v = json.loads(lignes[-1])
        for k in ("error", "message", "reason"):
            if isinstance(v.get(k), str):
                return v[k][:300]
    except (ValueError, AttributeError):
        pass
    return lignes[-1][:300]


def lit_registre(f):
    with open(f, encoding="utf-8") as h:
        v = json.load(h)
    e = v["plugins"][PAQUET]
    if not isinstance(e, list):
        raise ValueError("inscriptions du paquet illisibles")
    return v, e


def version_du_marche(f):
    """La version que porte la copie locale du marché, à côté du registre."""
    connus = os.path.join(os.path.dirname(f), "known_marketplaces.json")
    try:
        with open(connus, encoding="utf-8") as h:
            ou = json.load(h)[MARCHE]["installLocation"]
        with open(os.path.join(ou, ".claude-plugin", "plugin.json"), encoding="utf-8") as h:
            return str(json.load(h)["version"])
    except (OSError, ValueError, KeyError, TypeError) as x:
        raise Impossible("marché « %s » illisible sur ce poste (%s)" % (MARCHE, type(x).__name__))


def declare(dossier):
    """Le paquet est-il allumé ici ? Le réglage local l'emporte sur celui du projet."""
    vu = None
    for nom in ("settings.json", "settings.local.json"):
        try:
            with open(os.path.join(dossier, ".claude", nom), encoding="utf-8-sig") as h:
                v = json.load(h)["enabledPlugins"][PAQUET]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        vu = v
    return vu is True


def inscriptions(entrees, dossier):
    c = _canon(dossier)
    return [e for e in entrees if isinstance(e, dict) and isinstance(e.get("projectPath"), str)
            and _canon(e["projectPath"]) == c]


def examine(entrees, dossier, voulue):
    """La ligne d'un dossier, avant toute écriture."""
    r = {"dossier": dossier, "portee": None, "avant": None, "voulue": voulue, "apres": None,
         "etat": "refuse", "raison": None}
    siennes = inscriptions(entrees, dossier)
    if len(siennes) == 1:
        r["portee"], r["avant"] = siennes[0].get("scope"), siennes[0].get("version")
        r["apres"] = r["avant"]
    if not os.path.isdir(dossier):
        r["raison"] = "dossier introuvable"
    elif not declare(dossier):
        r["raison"] = "ce dossier ne déclare pas le paquet"
    elif not siennes:
        r["raison"] = "aucune inscription du paquet pour ce dossier"
    elif len(siennes) > 1:
        r["raison"] = "%d inscriptions pour ce dossier (%s) : à démêler à la main" % (
            len(siennes), ", ".join(str(e.get("scope")) for e in siennes))
    elif r["portee"] not in ("project", "local"):
        r["raison"] = "portée « %s » : pas celle d'un dossier" % r["portee"]
    elif r["avant"] == voulue:
        if os.path.isdir(siennes[0].get("installPath") or ""):
            r["etat"] = "rien"
        else:
            r["raison"] = "inscrit en %s, mais son code n'est pas sur la machine : à réinstaller" % voulue
    elif _cle(r["avant"]) > _cle(voulue):
        r["raison"] = "inscrit en %s, plus récent que le marché (%s)" % (r["avant"], voulue)
    else:
        r["etat"] = "a_faire"
    return r


def versions(entrees):
    """{(dossier canonisé, portée): (dossier écrit, version)} de toutes les inscriptions."""
    return {(_canon(e["projectPath"]) if e.get("projectPath") else None, e.get("scope")):
            (e.get("projectPath"), e.get("version")) for e in entrees if isinstance(e, dict)}


def en_place(entrees, dossier, voulue):
    siennes = inscriptions(entrees, dossier)
    return len(siennes) == 1 and siennes[0].get("version") == voulue \
        and os.path.isdir(siennes[0].get("installPath") or "")


def met_a_jour(claude, f, r):
    """Un dossier à faire : le CLI, puis le registre relu, puis au besoin l'alignement."""
    with open(f, "rb") as h:
        sain = h.read()
    try:
        code, texte = cli([claude, "plugin", "update", PAQUET, "--scope", r["portee"], "--json"],
                          r["dossier"])
    except OSError as x:
        r["etat"], r["raison"] = "echec", "CLI impossible à lancer (%s)" % x
        return
    try:
        v, entrees = lit_registre(f)
    except (OSError, ValueError, KeyError, TypeError):
        aligne.remplace(f, sain)
        r["etat"], r["raison"] = "echec", "le CLI a laissé un registre illisible : remis comme avant ce dossier"
        return
    if code == 0 and not en_place(entrees, r["dossier"], r["voulue"]):
        # « déjà à jour » à tort : le code est là, seule l'inscription ne suit pas.
        siennes = inscriptions(entrees, r["dossier"])
        modele = next((e for e in entrees if isinstance(e, dict) and e.get("version") == r["voulue"]
                       and os.path.isdir(e.get("installPath") or "")), None)
        if modele and len(siennes) == 1:
            aligne.recopie(siennes[0], modele)
            aligne.ecrit(f, v)
            _, entrees = lit_registre(f)
    siennes = inscriptions(entrees, r["dossier"])
    r["apres"] = siennes[0].get("version") if len(siennes) == 1 else None
    if en_place(entrees, r["dossier"], r["voulue"]):
        r["etat"], r["raison"] = "fait", None
    elif code is None:
        r["etat"], r["raison"] = "echec", "pas fini en %d s : arrêté" % DELAI
    else:
        r["etat"], r["raison"] = "echec", "le CLI répond (code %d) : %s" % (code, _dit(texte))


def rafraichit(claude, ici):
    """None, ou pourquoi le marché n'a pas pu être relu."""
    try:
        code, texte = cli([claude, "plugin", "marketplace", "update", MARCHE, "--json"], ici)
    except OSError as x:
        raise Impossible("CLI impossible à lancer (%s)" % x)
    if code == 0:
        return None
    return "marché non rafraîchi : " + ("pas fini en %d s" % DELAI if code is None else _dit(texte))


def lance(dossiers, go, claude, voulue, rafraichir):
    f = aligne.registre()
    b = {"format": FORMAT, "voulue": None, "go": go, "copie_registre": None, "dossiers": [], "aussi": []}

    def tous(etat, raison, entrees=()):
        for d in dossiers:
            r = examine(entrees, d, b["voulue"])
            r["etat"], r["raison"] = etat, raison
            b["dossiers"].append(r)
        return b

    try:
        _, entrees = lit_registre(f)
    except (OSError, ValueError, KeyError, TypeError) as x:
        raise Impossible("registre illisible ou sans %s (%s)" % (PAQUET, type(x).__name__))
    if (go or rafraichir) and not claude:
        raise Impossible("CLI `claude` introuvable : donner --claude CHEMIN")
    if rafraichir:
        rate = rafraichit(claude, os.path.dirname(os.path.abspath(f)))
        if rate:
            b["voulue"] = voulue
            return tous("echec", rate, entrees)
    b["voulue"] = version_du_marche(f)
    if voulue and voulue != b["voulue"]:
        return tous("refuse", "le marché porte la %s, pas la %s demandée" % (b["voulue"], voulue), entrees)
    _, entrees = lit_registre(f)
    b["dossiers"] = [examine(entrees, d, b["voulue"]) for d in dossiers]
    if not go:
        return b
    for r in b["dossiers"]:
        if r["etat"] != "a_faire":
            continue
        if b["copie_registre"] is None:
            b["copie_registre"] = f + ".avant-maj-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            shutil.copy2(f, b["copie_registre"])
        try:
            met_a_jour(claude, f, r)
        except Exception as x:          # un dossier qui casse n'arrête pas les suivants
            r["etat"], r["raison"] = "echec", "%s : %s" % (type(x).__name__, x)
    demandes, avant = {_canon(d) for d in dossiers}, versions(entrees)
    try:
        apres = versions(lit_registre(f)[1])
    except (OSError, ValueError, KeyError, TypeError) as x:
        raise Impossible("registre illisible après la mise à jour (%s) ; copie : %s"
                         % (type(x).__name__, b["copie_registre"]))
    b["aussi"] = [{"dossier": ou, "avant": avant.get(c, (None, None))[1], "apres": v}
                  for c, (ou, v) in apres.items()
                  if c[0] not in demandes and avant.get(c, (None, None))[1] != v]
    return b


def _arguments(args):
    dossiers, o = [], {"go": False, "json": False, "claude": None, "voulue": None, "rafraichir": True}
    it = iter(args)
    for a in it:
        if a == "--go":
            o["go"] = True
        elif a == "--json":
            o["json"] = True
        elif a == "--sans-rafraichir":
            o["rafraichir"] = False
        elif a in ("--claude", "--voulue"):
            o[a[2:]] = next(it, None)
            if not o[a[2:]]:
                raise Impossible("%s attend une valeur" % a)
        elif a.startswith("-"):
            raise Impossible("option inconnue : %s" % a)
        else:
            d = os.path.abspath(a)
            if _canon(d) not in {_canon(x) for x in dossiers}:
                dossiers.append(d)
    if not dossiers:
        raise Impossible("aucun dossier nommé")
    return dossiers, o


def trouve_cli(donne):
    if donne:
        c = donne if os.path.isfile(donne) else shutil.which(donne)
        if not c:
            raise Impossible("CLI introuvable : %s" % donne)
        return c
    import relecture
    return relecture.executable()


def montre(b):
    if b.get("erreur"):
        print("maj : " + b["erreur"])
        return
    for r in b["dossiers"]:
        print("%-8s %s  %s -> %s%s" % (r["etat"], r["dossier"], r["avant"] or "—", r["voulue"],
                                       "  — " + r["raison"] if r["raison"] else ""))
    for a in b["aussi"]:
        print("aussi    %s  %s -> %s  — pas demandé : le CLI l'a fait monter avec son voisin"
              % (a["dossier"] or "(portée user)", a["avant"] or "—", a["apres"]))
    if b["copie_registre"]:
        print("copie du registre : " + b["copie_registre"])
    if any(r["etat"] == "fait" for r in b["dossiers"]):
        print("chaque agent prend la version à son prochain redémarrage")
    elif not b["go"] and any(r["etat"] == "a_faire" for r in b["dossiers"]):
        print("à blanc : rien d'écrit — `--go` pour mettre à jour")


def main(args):
    en_json = "--json" in args
    try:
        dossiers, o = _arguments(args)
        claude = trouve_cli(o["claude"])
        suite = (dossiers, o["go"], claude, o["voulue"], o["rafraichir"])
        if not (o["go"] or o["rafraichir"]):
            b = lance(*suite)
        else:
            f = aligne.registre()
            if not os.path.isfile(f):
                raise Impossible("registre absent (%s)" % f)
            with verrou.pris(f + aligne.VERROU) as tenu:
                b = lance(*suite) if tenu else {
                    "format": FORMAT, "aussi": [], "voulue": o["voulue"], "go": o["go"], "copie_registre": None,
                    "dossiers": [{"dossier": d, "portee": None, "avant": None, "voulue": o["voulue"],
                                  "apres": None, "etat": "refuse", "raison": EN_COURS} for d in dossiers]}
        code = 1 if any(r["etat"] in ("refuse", "echec") for r in b["dossiers"]) else 0
    except (Impossible, OSError) as x:
        b, code = {"format": FORMAT, "erreur": str(x), "dossiers": []}, 2
    if en_json:
        print(socle.json_python(b))
    else:
        montre(b)
    return code
