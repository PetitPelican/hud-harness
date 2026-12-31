# -*- coding: utf-8 -*-
"""SURVEILLANCE INTERROMPUE PAR UNE RELANCE — PostToolUse + SessionStart (N° 13).

Quand un agent lance une surveillance en fond (`Monitor`, `gh pr checks --watch`,
`gh run watch`, ou une commande de fond qui guette un contrôle/CI), cette
surveillance meurt en silence si la session redémarre.

Zéro démon permanent :
  · `apres_outil(entree)` note la surveillance active dans `~/.claude/harnais/surveillance/<agent>.json`.
  · `au_demarrage(ancre, session_id)` vérifie au `SessionStart` si une surveillance
    d'une session précédente traîne encore, l'annonce aussitôt à l'agent et nettoie.

Python 3.9+ uniquement.
"""
import json
import os
import re
import time

import socle

_SUIVI_CMD = re.compile(
    r"(?:--watch\b|gh\s+(?:pr\s+checks|run\s+watch|run\s+view|pr\s+view)\b|"
    r"(?:sleep|while).*(?:gh\s+pr|gh\s+run|vercel|testflight|ci\b|checks?\b))",
    re.I,
)


def _slug(nom):
    return "".join(c if (c.isascii() and (c.isalnum() or c in "_-")) else "-" for c in (nom or "agent"))


def _fichier(ancre):
    nom = os.path.basename(os.path.normpath(ancre or os.getcwd()))
    return os.path.join(socle.socle(), "surveillance", _slug(nom) + ".json")


def _est_surveillance(d):
    """Rend une description courte si cet appel d'outil surveille un contrôle, sinon None."""
    outil = d.get("tool_name") or ""
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    if outil == "Monitor":
        cmd = str(ti.get("command") or ti.get("description") or "Monitor").strip()
        return ("Monitor : " + cmd)[:120]
    if outil in ("Bash", "run_command"):
        cmd = str(ti.get("command") or ti.get("CommandLine") or "").strip()
        if not cmd:
            return None
        en_fond = bool(ti.get("run_in_background")) or (
            isinstance(ti.get("WaitMsBeforeAsync"), int) and ti["WaitMsBeforeAsync"] <= 1000
        )
        if "--watch" in cmd or "run watch" in cmd:
            return cmd[:120]
        if en_fond and _SUIVI_CMD.search(cmd):
            return cmd[:120]
    return None


def apres_outil(entree):
    """Appelé depuis `journal.py` (`PostToolUse`). Silencieux et fail-open."""
    if not isinstance(entree, str):
        return
    bas = entree.lower()
    if ("monitor" not in bas and "watch" not in bas and "run_in_background" not in bas
            and "waitmsbeforeasync" not in bas):
        return
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    if not isinstance(d, dict):
        return
    cible = _est_surveillance(d)
    if not cible:
        return
    ancre = os.environ.get("CLAUDE_PROJECT_DIR") or d.get("cwd") or os.getcwd()
    session = str(d.get("session_id") or "")
    chemin = _fichier(ancre)
    try:
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        socle.ecrire_json(chemin, {
            "session": session,
            "cible": cible,
            "heure": time.strftime("%H:%M"),
            "ts": int(time.time()),
        })
    except OSError:
        pass


def au_demarrage(ancre, session_id):
    """Appelé depuis `briefing.py` au `SessionStart`. Rend l'alerte ou None."""
    chemin = _fichier(ancre)
    if not os.path.isfile(chemin):
        return None
    try:
        with open(chemin, encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(v, dict):
        return None
    anc_session = str(v.get("session") or "")
    # Même session : pas une relance.
    if anc_session and session_id and anc_session == str(session_id):
        return None
    cible = str(v.get("cible") or "").strip()
    heure = str(v.get("heure") or "??:??")
    try:
        os.remove(chemin)
    except OSError:
        pass
    if not cible:
        return None
    return (
        "surveillance interrompue par la relance (posée à %s) : `%s`. "
        "Une surveillance en fond ne survit pas à une relance — vérifie son état maintenant "
        "ou relance-la."
        % (heure, cible)
    )
