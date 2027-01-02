# -*- coding: utf-8 -*-
"""`harnais memoire` — vue unifiée (Faits · Esprit · Leçons) d'un agent.

Lecture seule, zéro effet de bord. Résout en un seul appel la mémoire d'un
dossier de projet ou d'agent (seul `brain/` ou équipe `fact/` + `agents/`),
les faits proposés en attente, l'état, la liste de tâches, le carnet récent et
les leçons de méthode avec leurs pondérations (niveau, nature, confiance,
état actif / dormant / à archiver / archivé).

Conçu pour être consommé par une interface (`--json`) sans qu'elle ait à
dupliquer la logique de résolution ni les règles de pondération du harnais.
"""
import datetime
import json
import os
import re
import sys

import briefing
import curateur
import faits
import memoire
import nature
import socle


AIDE = """Vue unifiée de la mémoire d'un agent (Faits · Esprit · Leçons), en lecture seule.

    harnais memoire [chemin]          résumé lisible dans le terminal
    harnais memoire [chemin] --json   sortie JSON structurée pour l'interface"""

_TITRE_MD = re.compile(r"^\s*#\s+(.+?)\s*$")
_SECTION_MD = re.compile(r"^\s*##\s+(.+?)\s*$")
_TACHE_OUVERTE = re.compile(r"^\s*-\s*\[\s*[ >~?!]\s*\]")
_PARCOURS = re.compile(r"^\s*##\s*Parcours\s*[—–-]\s*(.+?)\s*$")
_DATE_LIGNE = re.compile(r"(?:maj|révisé|revise|modifié|modifie)\s*:\s*(\d{4}-\d{2}-\d{2})", re.I)


def _lis(chemin):
    try:
        with open(chemin, "rb") as f:
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def _taille(chemin):
    try:
        return os.stat(chemin).st_size
    except OSError:
        return 0


def _mtime_iso(chemin):
    try:
        ts = os.stat(chemin).st_mtime
        return datetime.date.fromtimestamp(ts).strftime("%Y-%m-%d")
    except OSError:
        return None


def _titre_et_sections(texte, defaut):
    titre = None
    sections = []
    for l in texte.splitlines():
        if titre is None:
            m = _TITRE_MD.match(l)
            if m:
                titre = m.group(1).strip()
                continue
        ms = _SECTION_MD.match(l)
        if ms:
            sections.append(ms.group(1).strip())
    return titre or defaut, sections


def _maj_fiche(texte, chemin):
    e = briefing.entete(texte)
    m = briefing.champ(e, "maj")
    if m:
        return m[:10]
    head = "\n".join(texte.splitlines()[:12])
    dm = _DATE_LIGNE.search(head)
    if dm:
        return dm.group(1)
    return _mtime_iso(chemin)


def _bloc_faits(res, dossier_agent):
    dossier = res.fact if res.fact and os.path.isdir(res.fact) else None
    fiches = []
    candidats = []
    if dossier:
        try:
            noms = sorted(n for n in os.listdir(dossier) if n.endswith(".md"))
        except OSError:
            noms = []
        lectures_data = faits.lis_lectures(dossier).get("fiches", {})
        for nom in noms:
            chemin = os.path.join(dossier, nom)
            if not os.path.isfile(chemin):
                continue
            texte = _lis(chemin)
            defaut = faits.TITRES.get(nom, os.path.splitext(nom)[0])
            titre, sections = _titre_et_sections(texte, defaut)
            maj = _maj_fiche(texte, chemin)
            j = briefing.jours(maj) if maj else None
            lec = lectures_data.get(nom) if isinstance(lectures_data.get(nom), dict) else {}
            conf = lec.get("conf")
            fiches.append({
                "nom": nom,
                "titre": titre,
                "chemin": chemin,
                "maj": maj,
                "jours": j,
                "perimee": bool(j is not None and j > int(nature.PEREMPTION_FAIT_J)),
                "taille": _taille(chemin),
                "sections": sections[:12],
                "lectures": lec.get("n") if isinstance(lec.get("n"), int) else 0,
                "derniere_lecture": lec.get("derniere") if isinstance(lec.get("derniere"), str) else None,
                "confiance": round(float(conf), 1) if isinstance(conf, (int, float)) and not isinstance(conf, bool) else None,
                "confiance_depart": nature.depart("mesuré", nature.Maison.Faits),
                "res": lec.get("res") if isinstance(lec.get("res"), int) else 0,
            })
        try:
            candidats = faits.en_attente(dossier, dossier_agent) or []
        except Exception:
            candidats = []
    return {
        "dossier": dossier,
        "fiches": fiches,
        "candidats": candidats,
    }


def _bloc_esprit(res):
    mind = res.mind if res.mind and os.path.isdir(res.mind) else None
    etat_path = os.path.join(mind, "state.md") if mind else None
    todo_path = os.path.join(mind, "todo.md") if mind else None

    etat = {"chemin": etat_path, "existe": False, "maj": None, "jours": None,
            "cap": None, "sante": None, "jalon": None, "lignes": 0}
    if etat_path and os.path.isfile(etat_path):
        t = _lis(etat_path)
        e = briefing.entete(t)
        maj = briefing.champ(e, "maj")
        etat = {
            "chemin": etat_path,
            "existe": True,
            "maj": maj,
            "jours": briefing.jours(maj) if maj else None,
            "cap": briefing.champ(e, "cap"),
            "sante": briefing.champ(e, "sante"),
            "jalon": briefing.champ(e, "jalon"),
            "lignes": len(t.splitlines()),
        }

    todo = {"chemin": todo_path, "existe": False, "ouvertes": 0, "plafond": 15, "parcours": None}
    if todo_path and os.path.isfile(todo_path):
        t = _lis(todo_path)
        ouvertes = 0
        parcours = None
        for l in t.splitlines():
            if _TACHE_OUVERTE.match(l):
                ouvertes += 1
            if parcours is None:
                mp = _PARCOURS.match(l)
                if mp:
                    parcours = mp.group(1).strip()
        todo = {
            "chemin": todo_path,
            "existe": True,
            "ouvertes": ouvertes,
            "plafond": 15,
            "parcours": parcours,
        }

    carnet_dir = res.workspace if res.workspace and os.path.isdir(res.workspace) else None
    carnet_fichiers = []
    if carnet_dir:
        try:
            noms = sorted((n for n in os.listdir(carnet_dir) if n.endswith(".md")), reverse=True)
        except OSError:
            noms = []
        agent_slug = re.sub(r"[^a-z0-9]+", "-", (res.nom_agent or "").lower()).strip("-")
        filtres = []
        for n in noms:
            if n.upper() in ("INDEX.MD", "LISEZMOI.MD"):
                continue
            if agent_slug and agent_slug in re.sub(r"[^a-z0-9]+", "-", n.lower()):
                filtres.append(n)
        cibles = filtres[:6] if filtres else [n for n in noms if n.upper() != "LISEZMOI.MD"][:6]
        for n in cibles:
            p = os.path.join(carnet_dir, n)
            if os.path.isfile(p):
                carnet_fichiers.append({
                    "nom": n,
                    "chemin": p,
                    "maj": _mtime_iso(p),
                    "taille": _taille(p),
                })

    return {
        "dossier": mind,
        "etat": etat,
        "todo": todo,
        "carnet": {
            "dossier": carnet_dir,
            "fichiers": carnet_fichiers,
        },
    }


def _dossier_lecons(depart):
    racine_mem = os.environ.get("CLAUDE_MEMOIRE_RACINE")
    candidats = []
    try:
        slug_proj = socle.cle_memoire(socle.dossier_de_la_memoire(depart))
        candidats.append(slug_proj)
    except Exception:
        pass
    try:
        slug_dir = socle.cle_memoire(os.path.realpath(depart))
        if slug_dir not in candidats:
            candidats.append(slug_dir)
    except Exception:
        pass
    for slug in candidats:
        mem = curateur.racine(slug)
        if os.path.isdir(mem):
            return mem
    if racine_mem and candidats:
        return curateur.racine(candidats[0])
    return curateur.racine(candidats[0]) if candidats else None


def _bloc_lecons(depart):
    mem = _dossier_lecons(depart)
    comptes = {"total": 0, "actives": 0, "dormantes": 0, "a_archiver": 0, "jamais": 0, "archivees": 0}
    if not mem or not os.path.isdir(mem):
        return {
            "dossier": mem,
            "index": None,
            "mesure_depuis": None,
            "mesure_jours": 0,
            "comptes": comptes,
            "notes": [],
        }

    u = curateur.usage(mem)
    depuis = curateur._as_str(u.get("_depuis"))
    depuis_j = curateur.jours(depuis) if depuis else 0
    if depuis_j is None:
        depuis_j = 0

    index_path = os.path.join(mem, "MEMORY.md")
    if not os.path.isfile(index_path):
        index_path = None

    try:
        noms = sorted(os.listdir(mem))
    except OSError:
        noms = []

    notes = []
    for nom_f in noms:
        stem, ext = os.path.splitext(nom_f)
        if ext != ".md" or stem.upper() == "MEMORY":
            continue
        chemin = os.path.join(mem, nom_f)
        if not os.path.isfile(chemin):
            continue
        h = curateur.entete(chemin)
        niv = curateur.niveau(chemin)
        declaree = h.get("nature")
        nat, _ = nature.de(nature.Maison.MemoireAuto, niv, declaree)
        e = u.get(stem)
        if not isinstance(e, dict):
            e = {}
        epinglee = curateur._as_bool(curateur._get(e, "epingle")) is True
        s_dorm, s_arch = curateur.seuils(e, niv, declaree)
        vu = curateur._as_str(curateur._get(e, "vu")) or None
        lectures = curateur._as_i64(curateur._get(e, "n")) or 0
        conf = curateur._as_f64(curateur._get(e, "conf"))
        conf_depart = nature.depart(niv or "", nature.Maison.MemoireAuto)
        d = curateur.jours(vu) if vu else None

        if epinglee:
            etat = "actif"
        elif vu is None:
            if float(depuis_j) >= s_arch:
                etat = "a_archiver"
            elif float(depuis_j) >= s_dorm:
                etat = "dormant"
            else:
                etat = "jamais"
        elif d is None:
            etat = "actif"
        elif float(d) >= s_arch:
            etat = "a_archiver"
        elif float(d) >= s_dorm:
            etat = "dormant"
        else:
            etat = "actif"

        cle_compte = {"actif": "actives", "dormant": "dormantes",
                      "a_archiver": "a_archiver", "jamais": "jamais"}[etat]
        comptes[cle_compte] += 1
        comptes["total"] += 1

        notes.append({
            "nom": stem,
            "titre": h.get("name") or stem,
            "description": h.get("description") or "",
            "chemin": chemin,
            "niveau": niv,
            "nature": nature.mot(nat),
            "confiance": round(conf, 1) if conf is not None else None,
            "confiance_depart": conf_depart,
            "lectures": lectures,
            "vu": vu,
            "jours": d,
            "epinglee": epinglee,
            "etat": etat,
            "dormant_j": int(round(s_dorm)),
            "archive_j": int(round(s_arch)),
        })

    # Notes archivées dans archive/
    arch_dir = os.path.join(mem, "archive")
    if os.path.isdir(arch_dir):
        try:
            arch_noms = sorted(n for n in os.listdir(arch_dir) if n.endswith(".md"))
        except OSError:
            arch_noms = []
        for nom_f in arch_noms:
            chemin = os.path.join(arch_dir, nom_f)
            if not os.path.isfile(chemin):
                continue
            stem = os.path.splitext(nom_f)[0]
            h = curateur.entete(chemin)
            niv = curateur.niveau(chemin)
            nat, _ = nature.de(nature.Maison.MemoireAuto, niv, h.get("nature"))
            comptes["archivees"] += 1
            comptes["total"] += 1
            notes.append({
                "nom": stem,
                "titre": h.get("name") or stem,
                "description": h.get("description") or "",
                "chemin": chemin,
                "niveau": niv,
                "nature": nature.mot(nat),
                "confiance": None,
                "confiance_depart": nature.depart(niv or "", nature.Maison.MemoireAuto),
                "lectures": 0,
                "vu": None,
                "jours": None,
                "epinglee": False,
                "etat": "archive",
                "dormant_j": None,
                "archive_j": None,
            })

    ordre_etat = {"actif": 0, "dormant": 1, "a_archiver": 2, "jamais": 3, "archive": 4}
    notes.sort(key=lambda x: (ordre_etat.get(x["etat"], 9), -(x["lectures"] or 0), x["nom"]))

    return {
        "dossier": mem,
        "index": index_path,
        "mesure_depuis": depuis,
        "mesure_jours": depuis_j,
        "comptes": comptes,
        "notes": notes,
    }


def donnees(depart):
    dossier = os.path.abspath(depart)
    res = memoire.resous(dossier)
    return {
        "forme": memoire.forme_mot(res.forme),
        "projet": res.projet,
        "agent": res.nom_agent or "",
        "dossier": dossier,
        "faits": _bloc_faits(res, dossier),
        "esprit": _bloc_esprit(res),
        "lecons": _bloc_lecons(dossier),
    }


def _affiche_texte(d):
    nom = d["agent"] or os.path.basename(d["dossier"].rstrip(os.sep)) or d["dossier"]
    print("Mémoire — %s (%s)" % (nom, d["forme"]))
    f = d["faits"]
    print("  Faits   : %d fiche(s), %d candidat(s) (%s)" % (
        len(f["fiches"]), len(f["candidats"]), f["dossier"] or "absent"))
    e = d["esprit"]
    et = e["etat"]
    td = e["todo"]
    print("  Esprit  : état %s (%d l.) · todo %d/%d (%s)" % (
        et["maj"] or "absent", et["lignes"], td["ouvertes"], td["plafond"],
        td["parcours"] or "sans parcours"))
    l = d["lecons"]
    c = l["comptes"]
    print("  Leçons  : %d total (%d actives, %d dormantes, %d à archiver, %d archivées)" % (
        c["total"], c["actives"], c["dormantes"], c["a_archiver"], c["archivees"]))


def main(args):
    args = list(args)
    if "-h" in args or "--help" in args:
        print(AIDE)
        return 0
    en_json = "--json" in args
    pos = [a for a in args if a != "--json"]
    depart = pos[0] if pos else (os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    d = donnees(depart)
    if en_json:
        sys.stdout.write(json.dumps(d, ensure_ascii=False) + "\n")
    else:
        _affiche_texte(d)
    return 0
