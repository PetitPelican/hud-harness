# -*- coding: utf-8 -*-
"""UN GESTE REFUSÉ PAR LE MODE AUTO SE DIT À L'HUMAIN.

`PermissionDenied` ne permet pas de parler à l'agent au moment du refus : ce crochet
le NOTE, par session. La fin de tour (`attente`, B17) le lit, et renvoie l'agent une
seule fois, seulement si son message n'en dit rien (`en_parle`).

Version légère, décision de l'humain du 29/12/2026. L'ancienne réclamait les mots
« mode edit » : elle renvoyait un agent qui avait déjà tout dit, et le poussait à
demander un changement de mode que l'humain règle lui-même.

Ce crochet ne décide rien et ne bloque rien. Fail-open, toujours.
"""
import re

_EN_PARLE = re.compile(r"\brefus|\brefuse|\bbloqu|\bmode\s+(?:auto|edit|manuel)\b|\bpermission"
                       r"|\b(?:pas|non)\s+(?:été\s+)?autoris|\binterdi|\bdenied\b|\bblocked\b", re.I)


def en_parle(message):
    """Vrai si le message de fin de tour dit, d'une façon ou d'une autre, le refus."""
    return _EN_PARLE.search(message or "") is not None


def main(entree):
    import json
    import os
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    if not isinstance(d, dict):
        return
    import socle
    sid = d.get("session_id")
    session = "".join(c for c in (sid if isinstance(sid, str) else "x")
                      if (c.isascii() and c.isalnum()) or c == "_" or c == "-")[:64]
    outil = d.get("tool_name")
    raison = d.get("reason")
    ligne = {"outil": outil if isinstance(outil, str) else "?",
             "raison": (raison if isinstance(raison, str) else "")[:120]}
    dossier = os.path.join(socle.socle(), "attente")
    try:
        os.makedirs(dossier, exist_ok=True)
        with open(os.path.join(dossier, session + ".refus-auto"), "w", encoding="utf-8") as h:
            h.write(json.dumps(ligne, ensure_ascii=False))
    except OSError:
        return


def lis_et_consomme(dossier, session):
    """Le refus noté dans cette session, ou None. Le fichier est SUPPRIMÉ à la lecture :
    un refus ne rappelle sa consigne qu'une fois."""
    import json
    import os
    f = os.path.join(dossier, session + ".refus-auto")
    try:
        with open(f, encoding="utf-8") as h:
            brut = h.read()
    except OSError:
        return None
    try:
        os.remove(f)
    except OSError:
        pass
    try:
        d = json.loads(brut)
    except ValueError:
        return {"outil": "?", "raison": ""}
    return d if isinstance(d, dict) else {"outil": "?", "raison": ""}
