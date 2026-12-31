# -*- coding: utf-8 -*-
"""GARDE D'ATTENTE PASSIVE EN FIN DE TOUR — hook Stop (N° 1).

Active uniquement si `HARNAIS_ATTENTE_PASSIVE=1` ou `attente-passive: oui` dans
`fact/rules.md` (filtrable par `attente-passive-agents:`).

Si l'agent termine son tour sur une attente passive de contrôle/CI/relecture
alors qu'une tâche libre (ni gelée, ni bloquée, ni dépendante, ni `@user`) est
faisable dans sa todo, renvoie le tour UNE fois (`stop_hook_active` évite toute
boucle). Ne renvoie JAMAIS si un travail de fond / `Monitor` tourne dans ce tour
(ou a été lancé dans un tour précédent et est encore actif) ou si des boutons
viennent d'être posés à l'humain.

Python 3.9+ uniquement.
"""
import json
import os
import re

import production as P
import surveillance

# Formulations réelles d'attente passive en fin de tour (1re et 3e personnes :
# « j'attends », « la demande 116 attend ses contrôles », « ses contrôles GitHub
# tournent », « contrôle en cours », « dès la fin des contrôles », etc.)
_MOTIF_ATTENTE = re.compile(
    r"(?:"
    r"\b(?:j['’]attends|en\s+attente|je\s+reste\s+en\s+attente)\b.{0,80}?"
    r"\b(?:ci|contr[ôo]les?|run|build|v[ée]rifications?|tests?|essais?|workflow|relecture|retour|fusion|testflight|d[ée]ploiement|file|passage)\b"
    r"|\battend(?:s|ent)?\b(?:\s+encore)?\s+(?:ses|leur|leurs|la|les|le|un|une|son|sa)?\s*"
    r"(?:dernier\s+|derniers\s+|prochain\s+|file\s+des?\s+)?"
    r"(?:contr[ôo]les?|v[ée]rifications?|passages?|relectures?|retours?|ci|build|tests?|essais?|file)\b"
    r"|\b(?:contr[ôo]les?|v[ée]rifications?|essais?|tests?|build|run|ci|passages?)\b"
    r"[^.\n]{0,45}?\b(?:en\s+cours|tournent|tourne|lanc[ée]s?|passe\s+[àa]\s+son\s+tour)\b"
    r"|\b(?:je\s+(?:reviens|reprends|encha[îi]ne|te\s+pr[ée]viens|fusionnerai|la\s+rejoue)|on\s+encha[îi]ne|partira)\b"
    r"[^.\n]{0,45}?\b(?:d[èe]s\s+(?:que|la\s+fin)|une\s+fois|quand|apr[èe]s\s+la\s+v[ée]rification|au\s+vert)\b"
    r"|\b(?:rien\s+d['’]autre\s+[àa]\s+faire\s+en\s+attendant|pause\s+en\s+attendant)\b"
    r")",
    re.I | re.S,
)

# Exclusions sur une tâche `[ ]` pour qu'elle soit réellement libre
_TACHE_NON_LIBRE = re.compile(
    r"(?:@\w+|\?constat\b|\bgel[ée]e?s?\b|\ben\s+pause\b|\bbloqu[ée]e?s?\b|"
    r"\ben\s+attente\b|\battend(?:re|s|ant)?\b|\bd[ée]pend\s+de\b|"
    r"\bapr[èe]s\s+(?:la\s+|le\s+|l['’])?|\bavant\s+les?\s+|\bquand\s+.{1,40}\bfini\b|"
    r"\bd[èe]s\s+que\b|\bsi\s+besoin\b|\bplus\s+tard\b|\bavec\s+[A-Z]\d|\bavec\s+(?:PO|OPS|QA|IO|DA)\b)",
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
    except (OSError, ValueError):
        return False


def _est_debut_tour_humain(e):
    """Vrai uniquement pour un vrai message utilisateur (jamais un `tool_result` Claude)."""
    if e.get("source") == "USER_EXPLICIT" and e.get("type") == "USER_INPUT":
        return True
    if e.get("type") == "user" and not e.get("isMeta"):
        msg = e.get("message") if isinstance(e.get("message"), dict) else {}
        c = msg.get("content")
        if isinstance(c, str):
            return True
        if isinstance(c, list):
            return not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c)
        return True
    return False


def travail_de_fond_dans_tour(transcript_path, depart=None):
    """True si le tour courant a lancé un `Monitor` ou une commande de fond,
    ou si une surveillance de fond d'un tour précédent est encore active."""
    if depart and surveillance.a_une_active(depart):
        return True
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
        # Borne de début de tour : uniquement un vrai message humain (jamais tool_result)
        if _est_debut_tour_humain(e):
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
    """Rend le texte de renvoi (Stop) ou None."""
    if not actif(depart):
        return None
    if boutons_poses:
        return None
    if not isinstance(message, str) or not message.strip():
        return None
    if not _MOTIF_ATTENTE.search(message):
        return None
    if travail_de_fond_dans_tour(transcript_path, depart=depart):
        return None
    libre = premiere_tache_libre(texte_todo)
    if not libre:
        return None
    return (
        "attente-passive : tu t'arrêtes en attendant un contrôle ou un retour alors qu'une "
        "tâche libre est faisable dans ta todo (« %s »).\n"
        "\n"
        "Ne reste pas à attendre : lance le contrôle en fond si tu veux le suivre, puis "
        "enchaîne sur cette tâche. Si elle est en fait bloquée ou dépendante, marque-la "
        "ainsi dans ta todo avant de rendre la main."
        % libre
    )
