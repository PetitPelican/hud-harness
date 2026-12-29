# -*- coding: utf-8 -*-
"""`harnais profil` — donner à un agent en place le profil d'une autre fiche.

POURQUOI (29/12/2026) : un profil se choisissait à la création, puis se changeait à
la main, en sept endroits. Et la fiche importée par `@` depuis l'extérieur du
dossier de l'agent n'est PAS chargée au démarrage (mesuré, CLI 2.1.326) ; une copie
dans `.claude/rules/profil.md` l'est. Cette copie est tenue par le paquet : elle
nomme sa source et son empreinte, elle se rafraîchit, on ne la corrige jamais.

    harnais profil D                            l'état
    harnais profil D --vers qa                  l'aperçu, rien n'est écrit
    harnais profil D --vers qa --go --empreinte E   écrire ce que l'aperçu a montré
    harnais profil D --annule [--go]            revenir à l'état d'avant
    harnais profil D --rafraichir [--go]        la copie de la fiche, seule

    --json            une réponse JSON (format 1), même en refus
    --fiches DOSSIER  où sont les fiches ; sinon à côté de la fiche actuelle, puis
                      `claude-profils/` dans un dossier parent ou `~/Agentic/`
    --agent-arrete    l'appelant a arrêté l'agent : ne pas en juger d'après l'heure
                      de sa dernière écriture

CE QUI CHANGE : la copie de la fiche, les savoir-faire, les outils refusés, les
sous-agents que la fiche nomme (`sous-agents:`), les variables (`env:`).
CE QUI NE CHANGE JAMAIS : la mémoire, le code, les savoir-faire propres à l'agent, et
les phrases écrites à la main ; celles qui parlent du métier sont MONTRÉES
(`a_relire`). Le modèle, l'effort et le contexte sont rendus à l'appelant : c'est lui
qui lance l'agent.

LE CODE DE SORTIE : 0 fait ou aperçu · 1 refus, `code` et `message` disent pourquoi.
"""
import base64
import collections
import datetime
import hashlib
import json
import os
import re
import sys
import time

import outils
import savoir_faire
import socle
import verrou

FORMAT = 1
COPIE = os.path.join(".claude", "rules", "profil.md")
REPOS = 120          # secondes sans écriture dans ses conversations
_MARQUE = re.compile(r"^<!-- harnais profil · source : (.+?) · empreinte : ([0-9a-f]{64}) -->\n", re.M)


class Refus(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


# ── la fiche ────────────────────────────────────────────────────────────────

def _lis(p):
    """Le texte, fins de ligne `\\n`, ou None."""
    try:
        with open(p, encoding="utf-8-sig") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def entete(texte):
    """L'en-tête d'une fiche : {clé: texte, liste ou table}. Un commentaire (` #`) tombe."""
    m = outils._ENTETE.match(texte or "")
    rendu, cle = {}, None
    for brut in (m.group(1).split("\n") if m else []):
        l = re.sub(r"(^|\s)#.*$", "", brut).rstrip()
        if not l.strip():
            continue
        k = re.match(r"([\w-]+)\s*:\s*(.*)$", l)
        if k:
            cle, v = k.group(1), k.group(2).strip().strip("'\"")
            en_ligne = re.match(r"\[(.*)\]$", v)
            rendu[cle] = [x.strip("'\"") for x in outils._coupe(en_ligne.group(1))] if en_ligne \
                else {} if v in ("", "{}") else v
            continue
        if cle is None:
            continue
        item = re.match(r"\s+-\s+(.+)$", l)
        paire = re.match(r"\s+([\w-]+)\s*:\s*(.*)$", l)
        if item:
            if not isinstance(rendu[cle], list):
                rendu[cle] = []
            rendu[cle].append(item.group(1).strip("'\" "))
        elif paire and isinstance(rendu[cle], dict):
            rendu[cle][paire.group(1)] = paire.group(2).strip("'\" ")
    return rendu


def _table(v):
    return v if isinstance(v, dict) else {}


def _tilde(p):
    m = os.path.normcase(os.path.realpath(socle.maison()))
    r = os.path.realpath(p)
    if os.path.normcase(r).startswith(m + os.sep):
        return "~/" + r[len(m) + 1:].replace("\\", "/")
    return r.replace("\\", "/")


def _empreinte(texte):
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def copie_de(source):
    """Le texte à poser chez l'agent : la fiche, sa source et son empreinte."""
    texte = _lis(source)
    m = outils._ENTETE.match(texte or "")
    if m is None:
        return None
    return "%s<!-- harnais profil · source : %s · empreinte : %s -->\n%s" % (
        texte[:m.end()], _tilde(source), _empreinte(texte), texte[m.end():])


def pose(dossier):
    """(source, état) de la copie posée chez l'agent, ou (None, None) sans copie.
    état : a_jour | perimee | modifiee (corrigée à la main) | sans_source."""
    texte = _lis(os.path.join(dossier, COPIE))
    m = _MARQUE.search(texte or "")
    if m is None:
        return None, None
    source = m.group(1)
    if source.startswith("~/"):
        source = os.path.join(socle.maison(), source[2:])
    source = os.path.normpath(source)
    if _empreinte(texte[:m.start()] + texte[m.end():]) != m.group(2):
        return source, "modifiee"
    attendue = copie_de(source)
    if attendue is None:
        return source, "sans_source"
    return source, "a_jour" if attendue == texte else "perimee"


def _nom_fiche(f):
    return str(entete(_lis(f)).get("profil") or os.path.splitext(os.path.basename(f))[0])


def metiers(dossier):
    """Les fiches de MÉTIER de l'agent. Un complément (ni classe, ni outils, ni
    savoir-faire : une règle d'équipe citée en plus) n'est pas un profil."""
    return [f for f in outils.fiches_de(dossier)
            if {"classe", "outils", "competences"} & set(entete(_lis(f)))]


def _dossier_des_fiches(dossier, actuelles, impose):
    if impose:
        candidats = [impose]
    else:
        candidats = [os.path.dirname(f) for f in actuelles]
        d = os.path.dirname(dossier)
        while True:
            candidats.append(os.path.join(d, "claude-profils"))
            if os.path.dirname(d) == d:
                break
            d = os.path.dirname(d)
        candidats.append(os.path.join(socle.maison(), "Agentic", "claude-profils"))
    return next((os.path.realpath(c) for c in candidats if os.path.isdir(c)), None)


def _fiche_voulue(nom, ou):
    if ou is None:
        raise Refus("profil_inconnu", "aucun dossier de fiches trouvé (`--fiches DOSSIER`)")
    f = os.path.join(ou, nom + ".md")
    if not re.match(r"[a-z0-9][a-z0-9-]*$", nom) or entete(_lis(f)).get("profil") != nom:
        raise Refus("profil_inconnu", "aucune fiche « %s » dans %s" % (nom, ou))
    return f


# ── l'état d'un chemin : absent, lien, fichier ──────────────────────────────

def _cible(p):
    """La cible d'un lien ou d'une jonction, ou None."""
    try:
        c = os.readlink(p)
    except (OSError, ValueError):
        return None
    return c[4:] if c.startswith("\\\\?\\") else c


def _etat(p):
    c = _cible(p)
    if c is not None:
        return {"lien": os.path.normpath(os.path.join(os.path.dirname(p), c))}
    if os.path.isdir(p):
        return {"dossier": True}
    try:
        with open(p, "rb") as f:
            return {"fichier": base64.b64encode(f.read()).decode("ascii")}
    except FileNotFoundError:
        return {}


def _pareil(a, b):
    if "lien" in a and "lien" in b:
        return os.path.normcase(os.path.realpath(a["lien"])) == os.path.normcase(os.path.realpath(b["lien"]))
    return a == b


def _texte(t):
    return {"fichier": base64.b64encode(t.encode("utf-8")).decode("ascii")}


def _lie(cible, p):
    if os.name == "nt":
        import _winapi                       # un lien demande un privilège, une jonction non
        _winapi.CreateJunction(cible, p)
    else:
        os.symlink(cible, p)


def _mets(p, etat):
    """Amène `p` à `etat`. Jamais un vrai dossier effacé."""
    if _pareil(_etat(p), etat):
        return
    if _cible(p) is not None:
        os.rmdir(p) if os.name == "nt" and os.path.isdir(p) else os.unlink(p)
    elif os.path.isdir(p):
        raise OSError("%s est un vrai dossier" % p)
    if "lien" in etat:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if os.path.exists(p):
            os.unlink(p)
        _lie(etat["lien"], p)
    elif "fichier" in etat:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".harnais-tmp"
        with open(tmp, "wb") as f:
            f.write(base64.b64decode(etat["fichier"]))
        os.replace(tmp, p)
    elif os.path.exists(p):
        os.unlink(p)


# ── le calcul ───────────────────────────────────────────────────────────────

def _reglages(dossier):
    p = os.path.join(dossier, ".claude", "settings.json")
    if not os.path.exists(p):
        return p, {}
    try:
        v = json.loads(_lis(p) or "")
    except ValueError:
        v = None
    if not isinstance(v, dict) or not isinstance(v.get("env", {}), dict) \
            or not isinstance(v.get("permissions", {}), dict):
        raise Refus("reglages_illisibles", "%s ne se lit pas : rien n'est touché" % p)
    return p, v


def _savoirs(dossier, anciennes, nouvelle, ou, gestes):
    """Les savoir-faire : seuls les liens que l'ancienne fiche posait s'en vont."""
    chez = os.path.join(dossier, ".claude", "skills")
    biblio = savoir_faire.bibliotheque()
    avant = savoir_faire.competences_de(anciennes)
    apres = savoir_faire.competences_de([nouvelle])
    try:
        presents = sorted(os.listdir(chez))
    except OSError:
        presents = []
    par_nom = {n.lower(): n for n in presents}
    racines = [os.path.normcase(os.path.realpath(r)) + os.sep for r in [biblio, ou] if r]
    r = {"ajoutes": [], "retires": [], "gardes": [], "absents": []}
    for bas, n in sorted(par_nom.items()):
        c = _cible(os.path.join(chez, n))
        de_la_fiche = c is not None and any(
            os.path.normcase(os.path.realpath(os.path.join(chez, c))).startswith(x) for x in racines)
        if bas in avant and bas not in apres and de_la_fiche:
            r["retires"].append(n)
            gestes[os.path.join(chez, n)] = {}
        else:
            r["gardes"].append(n)
    for bas, chemin in sorted(apres.items()):
        if bas in par_nom:
            continue
        cible = chemin if os.path.isabs(chemin) else os.path.join(biblio, chemin)
        nom = os.path.basename(chemin.rstrip("/\\"))
        if not os.path.isfile(os.path.join(cible, "SKILL.md")):
            r["absents"].append(nom)
            continue
        r["ajoutes"].append(nom)
        gestes[os.path.join(chez, nom)] = {"lien": os.path.realpath(cible)}
    return r


def _experts(fiche):
    """{nom de fichier: texte} des sous-agents que la fiche nomme : `sous-agents:`, une
    liste de dossiers lus à côté d'elle."""
    rendu = {}
    liste = entete(_lis(fiche)).get("sous-agents")
    for d in liste if isinstance(liste, list) else []:
        d = os.path.join(os.path.dirname(fiche), d)
        for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if n.endswith(".md"):
                rendu[n] = _lis(os.path.join(d, n))
    return {n: t for n, t in rendu.items() if t is not None}


def _sous_agents(dossier, anciennes, nouvelle, gestes):
    chez = os.path.join(dossier, ".claude", "agents")
    avant = {}
    for f in anciennes:
        avant.update(_experts(f))
    apres = _experts(nouvelle)
    r = {"ajoutes": [], "retires": []}
    for n, t in sorted(avant.items()):
        # Un sous-agent retouché chez l'agent est à lui : il reste.
        if n not in apres and _lis(os.path.join(chez, n)) == t:
            r["retires"].append(n[:-3])
            gestes[os.path.join(chez, n)] = {}
    for n, t in sorted(apres.items()):
        if not os.path.exists(os.path.join(chez, n)):
            r["ajoutes"].append(n[:-3])
            gestes[os.path.join(chez, n)] = _texte(t)
    return r


def _consignes(dossier, noms, gestes):
    """Les lignes qui ne font que désigner l'ancienne fiche s'en vont ; tout le reste est
    à l'humain, et ce qui parle du métier lui est montré."""
    a_relire = []
    ou = "|".join(re.escape(n) for n in noms) or r"(?!)"
    seule = re.compile(r"^\s*(?:@\S*claude-profils[/\\](?:%s)\.md|Ton métier : `[^`]*?(?:%s)\.md`\.?)\s*$" % (ou, ou))
    parle = re.compile(r"^\W*(?:Tu es|Ton métier|Tes métiers)\b|(?<![\w-])(?:%s)\.md\b|\bprofil (?:%s)\b" % (ou, ou), re.I)
    for nom in ("CLAUDE.md", "CLAUDE.local.md"):
        p = os.path.join(dossier, nom)
        try:
            with open(p, encoding="utf-8", newline="") as f:
                lignes = f.read().splitlines(True)
        except (OSError, UnicodeDecodeError):
            continue
        restent = [l for l in lignes if not seule.match(l)]
        if restent != lignes:
            gestes[p] = _texte("".join(restent))
        a_relire += [{"fichier": nom, "ligne": i, "texte": l.strip()[:200]}
                     for i, l in enumerate(restent, 1) if parle.search(l)]
    regles = os.path.join(dossier, ".claude", "rules")
    for n in sorted(os.listdir(regles)) if os.path.isdir(regles) else []:
        if re.match(r"metier-.+\.md$", n, re.I):
            t = (_lis(os.path.join(regles, n)) or "").strip().split("\n")[0]
            a_relire.append({"fichier": ".claude/rules/" + n, "ligne": 1, "texte": t[:200]})
    return a_relire


def _outils(dossier, nouvelle, reglages):
    r = {"ouverts": [], "refuses": [], "gardes_recents": []}
    types = outils.types_de(_lis(nouvelle))
    if types is None:
        return r
    ou, projet = outils.declaration_de(dossier)
    if projet is None:
        raise Refus("reglages_illisibles", "%s ne se lit pas : rien n'est touché" % ou)
    perms = reglages.setdefault("permissions", {})
    p = outils.plan(types, projet, os.path.basename(dossier), outils._liste(perms.get("deny")))
    p, retenus = outils.garde_des_appels(p, outils.appels(dossier), outils._liste(projet.get("jamais")))
    if p.ajoutes or p.rouverts:
        perms["deny"] = p.deny
    if not perms:
        del reglages["permissions"]
    return {"ouverts": p.rouverts, "refuses": p.ajoutes, "gardes_recents": retenus}


def _variables(anciennes, nouvelle, reglages):
    avant = {}
    for f in anciennes:
        avant.update(_table(entete(_lis(f)).get("env")))
    apres = _table(entete(_lis(nouvelle)).get("env"))
    env = dict(reglages.get("env") or {})
    if (env.get("HARNAIS_PROFIL") == "expert") != (apres.get("HARNAIS_PROFIL") == "expert"):
        raise Refus("memoire_expert", "l'un des deux profils range sa mémoire en « expert », l'autre non : "
                                      "la mémoire doit être convertie d'abord")
    retirees = sorted(k for k, v in avant.items() if k not in apres and env.get(k) == v)
    ajoutees = sorted(k for k, v in apres.items() if env.get(k) != v)
    for k in retirees:
        del env[k]
    env.update({k: apres[k] for k in ajoutees})
    if retirees or ajoutees:
        reglages["env"] = env
        if not env:
            del reglages["env"]
    return {"ajoutees": ajoutees, "retirees": retirees}


def _nombre(v):
    return int(v) if str(v).isdigit() else None


def _resume(fiche):
    e = entete(_lis(fiche))
    return {"titre": e.get("titre") or None, "modele": e.get("modele") or None,
            "effort": e.get("effort") or None, "classe": e.get("classe") or None,
            "fenetre": _nombre(e.get("fenetre-compactage"))}


def _vide():
    return {"savoirs": {"ajoutes": [], "retires": [], "gardes": [], "absents": []},
            "outils": {"ouverts": [], "refuses": [], "gardes_recents": []},
            "sous_agents": {"ajoutes": [], "retires": []},
            "variables": {"ajoutees": [], "retirees": []}, "a_relire": []}


def calcule(dossier, vers, fiches=None):
    """(rapport, gestes). `gestes` : {chemin: état voulu}. Rien n'est écrit."""
    anciennes = metiers(dossier)
    ou = _dossier_des_fiches(dossier, anciennes, fiches)
    nouvelle = _fiche_voulue(vers, ou)
    noms = [_nom_fiche(f) for f in anciennes]
    gestes = collections.OrderedDict()
    p_reglages, reglages = _reglages(dossier)
    origine = json.dumps(reglages, sort_keys=True)
    if pose(dossier)[1] == "modifiee":
        raise Refus("modifie_depuis", "la copie de la fiche (%s) a été corrigée à la main : reporter la "
                                      "correction dans la fiche, puis effacer la copie" % COPIE.replace("\\", "/"))
    r = {"variables": _variables(anciennes, nouvelle, reglages),
         "outils": _outils(dossier, nouvelle, reglages),
         "savoirs": _savoirs(dossier, anciennes, nouvelle, ou, gestes),
         "sous_agents": _sous_agents(dossier, anciennes, nouvelle, gestes),
         "a_relire": _consignes(dossier, noms + [vers], gestes)}
    if json.dumps(reglages, sort_keys=True) != origine:
        gestes[p_reglages] = _texte(json.dumps(reglages, ensure_ascii=False, indent=2) + "\n")
    gestes[os.path.join(dossier, COPIE)] = _texte(copie_de(nouvelle))
    gestes = collections.OrderedDict((p, e) for p, e in gestes.items() if not _pareil(_etat(p), e))
    r.update(avant="+".join(noms) or None, apres=vers, fiche=_resume(nouvelle))
    marque = [r, [[p, _etat(p), e] for p, e in gestes.items()]]
    r["empreinte"] = _empreinte(json.dumps(marque, sort_keys=True))[:16]
    return r, gestes


# ── écrire, prouver, annuler ────────────────────────────────────────────────

def _journal(dossier):
    d = os.path.join(socle.partage("harnais-profils"), socle.cle_memoire(os.path.realpath(dossier)))
    return os.path.join(d, "dernier.json")


def _dernier(dossier):
    try:
        v = json.loads(_lis(_journal(dossier)) or "null")
    except ValueError:
        return None
    return v if isinstance(v, dict) and v.get("format") == FORMAT else None


def au_travail(dossier):
    """Une conversation de l'agent a été écrite il y a moins de REPOS secondes."""
    racine = os.environ.get("HARNAIS_TRANSCRIPTS") or os.path.join(socle.maison(), ".claude", "projects")
    d = os.path.join(racine, socle.cle_memoire(os.path.realpath(dossier)))
    try:
        return any(time.time() - e.stat().st_mtime < REPOS
                   for e in os.scandir(d) if e.name.endswith(".jsonl"))
    except OSError:
        return False


def _remets(etats):
    """Ramène chaque chemin à l'état donné ; rend ceux qui ne sont pas revenus."""
    rates = []
    for p, e in etats:
        try:
            _mets(p, e)
        except OSError:
            pass
        if not _pareil(_etat(p), e):
            rates.append(p)
    return rates


def _pose_tout(gestes):
    """Tout, ou rien : au premier raté, ce qui était posé est remis."""
    avant = [(p, _etat(p)) for p in gestes]
    try:
        for p, e in gestes.items():
            _mets(p, e)
            if not _pareil(_etat(p), e):
                raise OSError("%s relu différent de ce qui a été écrit" % p)
    except OSError as x:
        rates = _remets(avant)
        raise Refus("echec_pose", "%s — %s" % (x, "l'état d'avant n'est PAS revenu pour : " + ", ".join(rates)
                                               if rates else "l'état d'avant a été remis"))
    return avant


def change(dossier, vers, go=False, empreinte=None, fiches=None, arrete=False):
    r, gestes = calcule(dossier, vers, fiches)
    if not go:
        return r
    if not arrete and au_travail(dossier):
        raise Refus("agent_au_travail", "l'agent a écrit il y a moins de deux minutes : l'arrêter d'abord "
                                        "(`--agent-arrete` si c'est fait)")
    if empreinte != r["empreinte"]:
        raise Refus("apercu_perime", "l'agent ou la fiche a changé depuis l'aperçu, ou `--empreinte` manque : "
                                     "relire l'aperçu")
    if not gestes:
        return r
    j = _journal(dossier)
    avant = [[p, _etat(p)] for p in gestes]
    os.makedirs(os.path.dirname(j), exist_ok=True)
    ancien = _lis(j)
    # Le journal d'abord : un arrêt brutal au milieu de la pose reste réparable.
    socle.ecrire_json(j, {"format": FORMAT, "jour": datetime.datetime.now().isoformat(timespec="seconds"),
                          "rapport": r, "avant": avant, "apres": [[p, e] for p, e in gestes.items()]})
    if _dernier(dossier) is None:
        raise Refus("echec_pose", "le journal d'annulation ne s'écrit pas (%s) : rien n'est touché" % j)
    try:
        _pose_tout(gestes)
    except Refus:
        if ancien is None:
            os.unlink(j)
        else:
            with open(j, "w", encoding="utf-8", newline="") as f:
                f.write(ancien)
        raise
    return r


def annule(dossier, go=False, arrete=False):
    d = _dernier(dossier)
    if d is None:
        raise Refus("rien_a_annuler", "aucun changement de profil à annuler ici")
    change_a_la_main = [p for (p, a), (_, b) in zip(d["avant"], d["apres"])
                        if not _pareil(_etat(p), a) and not _pareil(_etat(p), b)]
    if change_a_la_main:
        raise Refus("modifie_depuis", "modifié depuis le changement, l'annuler l'écraserait : "
                    + ", ".join(os.path.relpath(p, dossier).replace("\\", "/") for p in change_a_la_main))
    v = d["rapport"]
    r = _vide()
    r["savoirs"].update(ajoutes=v["savoirs"]["retires"], retires=v["savoirs"]["ajoutes"])
    r["outils"].update(ouverts=v["outils"]["refuses"], refuses=v["outils"]["ouverts"])
    r["sous_agents"] = {"ajoutes": v["sous_agents"]["retires"], "retires": v["sous_agents"]["ajoutes"]}
    r["variables"] = {"ajoutees": v["variables"]["retirees"], "retirees": v["variables"]["ajoutees"]}
    r.update(avant=v["apres"], apres=v["avant"], fiche=None, empreinte=None)
    if go:
        if not arrete and au_travail(dossier):
            raise Refus("agent_au_travail", "l'agent a écrit il y a moins de deux minutes : l'arrêter d'abord "
                                            "(`--agent-arrete` si c'est fait)")
        _pose_tout(collections.OrderedDict((p, e) for p, e in d["avant"]))
        os.unlink(_journal(dossier))
        fiches = metiers(dossier)
        r["fiche"] = _resume(fiches[0]) if fiches else None
    return r


def rafraichis(dossier, go=False):
    """La copie de la fiche au texte de sa source. Rend son état d'AVANT ; une copie
    corrigée à la main ou sans source ne bouge pas."""
    source, etat = pose(dossier)
    if go and etat == "perimee":
        p, voulu = os.path.join(dossier, COPIE), _texte(copie_de(source))
        _mets(p, voulu)
        d = _dernier(dossier)                    # rafraîchir n'empêche pas d'annuler
        if d is not None:
            d["apres"] = [[q, voulu if q == p else e] for q, e in d["apres"]]
            socle.ecrire_json(_journal(dossier), d)
    return etat


def a_l_ouverture(dossier):
    """Au début d'une session : la copie suit sa fiche, et l'agent l'apprend. Ses
    consignes sont déjà chargées à ce moment, d'où la relecture demandée."""
    ou = COPIE.replace("\\", "/")
    avant = rafraichis(dossier, go=True)
    return {"perimee": "ta fiche de profil a changé, sa copie vient d'être remise à jour : relis %s" % ou,
            "modifiee": "%s a été corrigé à la main : cette copie ne suit plus sa fiche. La correction va dans "
                        "la fiche (à qui tient les profils), puis la copie s'efface" % ou,
            "sans_source": "la fiche dont %s est la copie a disparu : la copie reste, elle ne suit plus rien" % ou,
            }.get(avant)


def etat(dossier):
    fiches = metiers(dossier)
    r = _vide()
    r.update(avant="+".join(_nom_fiche(f) for f in fiches) or None, apres=None, empreinte=None,
             fiche=_resume(fiches[0]) if fiches else None)
    return r


# ── la commande ─────────────────────────────────────────────────────────────

def _dis(r):
    if not r["ok"]:
        print("REFUS (%s) : %s" % (r["code"], r["message"]))
        return
    print("%s : %s%s" % (r["dossier"], r["avant"] or "sans profil", " → %s" % r["apres"] if r["apres"] else ""))
    if r["copie"]:
        print("  copie de la fiche : %s" % r["copie"])
    for cle, titre in (("savoirs", "savoir-faire"), ("outils", "outils"), ("sous_agents", "sous-agents"),
                       ("variables", "variables")):
        for k, v in r[cle].items():
            if v and k != "gardes":
                print("  %s %s (%d) : %s" % (titre, k.replace("_", " "), len(v), ", ".join(v)))
    for x in r["a_relire"]:
        print("  à relire : %s ligne %d — %s" % (x["fichier"], x["ligne"], x["texte"]))
    if r["empreinte"] and not r["go"]:
        print("à blanc : rien d'écrit — pour écrire, agent arrêté : `--go --empreinte %s`" % r["empreinte"])
    elif r["go"]:
        print("écrit — l'agent prend son profil à son prochain démarrage")


def main(args):
    args, options = list(args), {}
    for nom in ("--vers", "--empreinte", "--fiches"):
        if nom in args:
            i = args.index(nom)
            if i + 1 >= len(args) or args[i + 1].startswith("--"):
                sys.stderr.write("profil : `%s` attend une valeur\n" % nom)
                return 2
            options[nom] = args[i + 1]
            del args[i:i + 2]
    drapeaux = {a for a in args if a.startswith("--")}
    dossiers = [a for a in args if not a.startswith("--")]
    inconnus = drapeaux - {"--go", "--json", "--annule", "--rafraichir", "--agent-arrete"}
    gestes = [g for g in ("--vers" if "--vers" in options else None,
                          "--annule" if "--annule" in drapeaux else None,
                          "--rafraichir" if "--rafraichir" in drapeaux else None) if g]
    if inconnus or len(dossiers) > 1 or len(gestes) > 1:
        sys.stderr.write("profil : %s\n" % (
            "option inconnue " + ", ".join(sorted(inconnus)) if inconnus else
            "un seul dossier à la fois" if len(dossiers) > 1 else "un seul geste à la fois"))
        return 2
    dossier = os.path.realpath(dossiers[0] if dossiers else os.getcwd())
    go, arrete = "--go" in drapeaux, "--agent-arrete" in drapeaux
    r = {"format": FORMAT, "ok": True, "go": go and bool(gestes), "code": None, "message": None,
         "dossier": dossier.replace("\\", "/"), "avant": None, "apres": None, "empreinte": None, "fiche": None}
    r.update(_vide())
    try:
        if not (os.path.isdir(os.path.join(dossier, ".claude")) or os.path.isfile(os.path.join(dossier, "CLAUDE.md"))):
            raise Refus("dossier_invalide", "%s n'est pas le dossier d'un agent" % dossier)
        if not gestes:
            r.update(etat(dossier))
        elif gestes == ["--rafraichir"]:
            rafraichis(dossier, go)
            r.update(etat(dossier))
        else:
            verrouille = socle.partage("harnais-profils")
            os.makedirs(verrouille, exist_ok=True)
            with verrou.pris(os.path.join(verrouille, "verrou")) as tenu:
                if not tenu:
                    raise Refus("echec_pose", "un autre changement de profil est en cours : rien n'est touché")
                r.update(annule(dossier, go, arrete) if gestes == ["--annule"] else
                         change(dossier, options["--vers"], go, options.get("--empreinte"),
                                options.get("--fiches"), arrete))
    except Refus as x:
        r.update(ok=False, go=False, code=x.code, message=str(x))
    r["copie"] = pose(dossier)[1]
    r["annulable"] = _dernier(dossier) is not None
    r["redemarrage"] = r["ok"] and r["go"]
    if "--json" in drapeaux:
        print(json.dumps(r))
    else:
        _dis(r)
    return 0 if r["ok"] else 1
