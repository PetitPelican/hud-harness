# -*- coding: utf-8 -*-
"""GARDE D'ATTENTE PASSIVE EN FIN DE TOUR — hook Stop (N° 1).

Active uniquement si `HARNAIS_ATTENTE_PASSIVE=1` ou `attente-passive: oui` dans
`fact/rules.md` (filtrable par `attente-passive-agents:`).

Si l'agent termine son tour sur une attente passive de contrôle/CI/relecture
alors qu'une tâche libre (ni gelée, ni bloquée, ni dépendante, ni `@user`) est
faisable dans sa todo, renvoie le tour UNE fois (`stop_hook_active` évite toute
boucle). Ne renvoie JAMAIS si un travail de fond / `Monitor` tourne dans ce tour
ou si des boutons viennent d'être posés à l'humain.

Python 3.9+ uniquement.
"""
import json
import os
import re

import production as P

# Formulations réelles d'attente passive en fin de tour (CI, contrôles, relecture, build)
_MOTIF_ATTENTE = re.compile(
    r"(?:"
    r"\b(?:j['’]attends|en\s+attente|j['’]attends\s+le\s+retour|je\s+reste\s+en\s+attente)\b.{0,80}?"
    r"\b(?:ci|contr[ôo]les?|run|build|v[ée]rification|tests?|essais?|workflow|relecture|retour|fusion|testflight|d[ée]ploiement)\b"
    r"|\b(?:ci|contr[ôo]les?|run|tests?|essais?|build)\s+(?:en\s+cours|tournent|tourne|lanc[ée]s?)\b"
    r"|\b(?:je\s+(?:reviens|reprends|encha[îi]ne|te\s+pr[ée]viens)|on\s+encha[îi]ne)\s+(?:d[èe]s\s+que|une\s+fois|quand|apr[èe]s)\b"
    r"|\b(?:rien\s+d['’]autre\s+[àa]\s+faire\s+en\s+attendant|pause\s+en\s+attendant)\b"
    r")",
    re.I | re.S,
)

# Exclusions sur une tâche `[ ]` pour qu'elle soit réellement libre
_TACHE_NON_LIBRE = re.compile(
    r"(?:@\w+|\?constat\b|\bgel[ée]e?s?\b|\ben\s+pause\b|\bbloqu[ée]e?s?\b|"
    r"\ben\s+attente\b|\battend(?:re|s|ant)?\b|\bd[ée]pend\s+de\b|\bapr[èe]s\s+(?:la\s+|le\s+|l['’])?|"
    r"\bd[èe]s\s+que\b|\bsi\s+besoin\b|\bplus\s+tard\b)",
    re.I,
)


def actif(depart):
    if str(os.environ.get("HARNAIS_ATTENTE_PASSIVE") or "").strip().lower() in ("1", "oui", "yes", "true", "on"):
        return True
    try:
        import memoire
        r = memoire.resous(depart)
        if r.fact is None:
            return False
        ent = P._entete(os.path.join(r.fact, "rules.md"))
        if str(ent.get("attente-passive") or "").strip().lower() not in ("1", "oui", "yes", "true", "on"):
            return False
        agents = ent.get("attente-passive-agents", "")
        if not agents:
            return True
        qui = P.agent_appelant(depart).lower()
        return qui in [a.strip().lower() for a in agents.split(",") if a.strip()]
    except Exception:
        return False


def travail_de_fond_dans_tour(transcript_path):
    """True si le tour courant a lancé un `Monitor` ou une commande de fond."""
    if not isinstance(transcript_path, str) or not os.path.isfile(transcript_path):
        return False
    try:
        with open(transcript_path, "rb") as f:
            taille = os.fstat(f.fileno()).st_size
            f.seek(max(0, taille - 1500000))
            brut = f.read().decode("utf-8", "replace")
    except (OSError, ValueError):
        return False
    for l in reversed(brut.splitlines()):
        try:
            e = json.loads(l)
        except (ValueError, RecursionError):
            continue
        if not isinstance(e, dict):
            continue
        # Borne de début de tour (Claude ou Antigravity)
        if e.get("type") == "user" or (e.get("source") == "USER_EXPLICIT" and e.get("type") == "USER_INPUT"):
            return False
        # Format Antigravity
        for tc in e.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            nom = tc.get("name") or ""
            args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
            if nom == "Monitor":
                return True
            if nom == "run_command" and isinstance(args.get("WaitMsBeforeAsync"), int) and args["WaitMsBeforeAsync"] <= 1000:
                return True
        # Format Claude Code
        msg = e.get("message") if isinstance(e.get("message"), dict) else {}
        for bloc in msg.get("content") or []:
            if not isinstance(bloc, dict) or bloc.get("type") != "tool_use":
                continue
            nom = bloc.get("name") or ""
            inp = bloc.get("input") if isinstance(bloc.get("input"), dict) else {}
            if nom == "Monitor":
                return True
            if nom == "Bash" and inp.get("run_in_background"):
                return True
    return False


def premiere_tache_libre(texte_todo):
    """Libellé de la première tâche `[ ]` vraiment faisable dans la todo, ou None."""
    for l in (texte_todo or "").splitlines():
        m = re.match(r"^\s*-\s*\[\s\]\s*(.+?)\s*$", l)
        if not m:
            continue
        corps = m.group(1)
        if _TACHE_NON_LIBRE.search(corps):
            continue
        return corps[:90]
    return None


def garde(depart, message, texte_todo, transcript_path=None, boutons_poses=False):
    """Rend un motif de renvoi (str) ou None."""
    if boutons_poses or not actif(depart):
        return None
    if not isinstance(message, str) or not _MOTIF_ATTENTE.search(message):
        return None
    if travail_de_fond_dans_tour(transcript_path):
        return None
    libre = premiere_tache_libre(texte_todo)
    if not libre:
        return None
    return (
        "attente-passive : tu rends la main en attendant un contrôle alors qu'une tâche libre "
        "est faisable dans ta todo : « %s ». Enchaîne sur cette tâche au lieu d'attendre à vide "
        "(ou lance une surveillance en fond si tout le reste est réellement bloqué)."
        % libre
    )
