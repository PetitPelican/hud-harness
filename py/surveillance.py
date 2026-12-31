# -*- coding: utf-8 -*-
"""SURVEILLANCE INTERROMPUE PAR UNE RELANCE — PostToolUse + Stop + SessionStart (N° 13).

Active uniquement si `HARNAIS_SURVEILLANCE=1` ou `surveillance: oui` dans
`fact/rules.md` (filtrable par `surveillance-agents:`).

Quand un agent lance une surveillance EN FOND (`Monitor`, `Bash` avec
`run_in_background: true` qui guette un contrôle/CI, ou `run_command` asynchrone),
cette surveillance meurt en silence si le processus redémarre (même en reprenant
le MÊME `session_id` via `source: resume` dans HUD).

Zéro démon permanent :
  · `apres_outil(entree)` enregistre chaque surveillance de fond active (liste
    multi-entrées) dans `~/.claude/harnais/surveillance/<agent>.json`.
    Une commande synchrone (`--watch` sans `run_in_background`) est déjà finie
    au moment de `PostToolUse` : elle n'est pas enregistrée.
  · `nettoie_terminees(ancre, transcript_path)` (appelé en `Stop`) retire les
    surveillances terminées normalement (notification de fin dans le transcript).
  · `au_demarrage(ancre, session_id, source="")` (appelé au `SessionStart`) :
    hors `source == "compact"`, toute surveillance encore ouverte a été tuée par
    le redémarrage du processus (même avec un `session_id` identique) → alerte
    immédiate et nettoyage.

Python 3.9+ uniquement.
"""
import json
import os
import re
import time

import production as P
import socle

_SUIVI_CMD = re.compile(
    r"(?:--watch\b|gh\s+(?:pr\s+checks|run\s+watch|run\s+view|pr\s+view)\b|"
    r"(?:sleep|while).*(?:gh\s+pr|gh\s+run|vercel|testflight|ci\b|checks?\b))",
    re.I,
)
_TOOL_USE_FIN = re.compile(
    r"<tool-use-id>([^<\s]+)</tool-use-id>|Task id \"([^\"]+)\" finished",
    re.I,
)


def actif(depart):
    if str(os.environ.get("HARNAIS_SURVEILLANCE") or "").strip().lower() in ("1", "oui", "yes", "true", "on"):
        return True
    try:
        import memoire
        r = memoire.resous(depart)
        if r.fact is None:
            return False
        ent = P._entete(os.path.join(r.fact, "rules.md"))
        if str(ent.get("surveillance") or "").strip().lower() not in ("1", "oui", "yes", "true", "on"):
            return False
        agents = ent.get("surveillance-agents", "")
        if not agents:
            return True
        qui = P.agent_appelant(depart).lower()
        return qui in [a.strip().lower() for a in agents.split(",") if a.strip()]
    except Exception:
        return False


def _slug(nom):
    return "".join(c if (c.isascii() and (c.isalnum() or c in "_-")) else "-" for c in (nom or "agent"))


def _fichier(ancre):
    nom = os.path.basename(os.path.normpath(ancre or os.getcwd()))
    return os.path.join(socle.socle(), "surveillance", _slug(nom) + ".json")


def _lit_liste(chemin):
    try:
        with open(chemin, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict) and data.get("cmd"):
        return [data]
    return []


def _ecrit_liste(chemin, items):
    try:
        if not items:
            if os.path.isfile(chemin):
                os.remove(chemin)
            return
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False)
    except OSError:
        pass


def _est_surveillance_fond(d):
    """Rend `(cle, description)` si cet appel lance une surveillance EN FOND, sinon None."""
    outil = d.get("tool_name") or ""
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    cle = str(d.get("tool_use_id") or "")
    if outil == "Monitor":
        cmd = str(ti.get("command") or ti.get("description") or "Monitor").strip()
        return (cle or cmd[:60]), ("Monitor : " + cmd)[:120]
    if outil in ("Bash", "run_command"):
        cmd = str(ti.get("command") or ti.get("CommandLine") or "").strip()
        if not cmd:
            return None
        en_fond = bool(ti.get("run_in_background")) or (
            isinstance(ti.get("WaitMsBeforeAsync"), int) and ti["WaitMsBeforeAsync"] <= 1000
        )
        if en_fond and _SUIVI_CMD.search(cmd):
            return (cle or cmd[:60]), cmd[:120]
    return None


def apres_outil(entree):
    """Appelé depuis `journal.py` (`PostToolUse`). Silencieux et fail-open."""
    if not isinstance(entree, str):
        return
    bas = entree.lower()
    if ("monitor" not in bas and "run_in_background" not in bas
            and "waitmsbeforeasync" not in bas and "taskstop" not in bas
            and "manage_task" not in bas):
        return
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    if not isinstance(d, dict):
        return
    ancre = os.environ.get("CLAUDE_PROJECT_DIR") or d.get("cwd") or os.getcwd()
    if not actif(ancre):
        return
    outil = d.get("tool_name") or ""
    if outil in ("TaskStop", "manage_task"):
        # Un arrêt explicite de tâche ne retire QUE la tâche ciblée (jamais tout le registre)
        ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
        if outil == "TaskStop" or str(ti.get("Action") or "").lower() == "kill":
            cible_id = str(ti.get("task_id") or ti.get("TaskId") or ti.get("tool_use_id") or "").strip()
            if cible_id:
                termine(ancre, cible_id)
        return
    trouve = _est_surveillance_fond(d)
    if not trouve:
        return
    cle, cible = trouve
    session = str(d.get("session_id") or "")
    # Capture un éventuel task_id retourné dans tool_response (pour TaskStop / manage_task)
    rep = d.get("tool_response")
    rep_txt = json.dumps(rep, ensure_ascii=False) if isinstance(rep, (dict, list)) else str(rep or "")
    m_tid = re.search(r'(?:task[_\s-]?id["\s:=]+)([A-Za-z0-9_/-]+)', rep_txt, re.I)
    task_id = m_tid.group(1) if m_tid else ""
    chemin = _fichier(ancre)
    items = [x for x in _lit_liste(chemin) if x.get("cle") != cle]
    entry = {
        "cle": cle,
        "session_id": session,
        "cmd": cible,
        "quand": int(time.time()),
    }
    if task_id:
        entry["task_id"] = task_id
    items.append(entry)
    _ecrit_liste(chemin, items[-10:])


def termine(ancre, cle=None):
    """Efface une surveillance (par `cle` ou `task_id`), ou toutes si `cle` est None."""
    chemin = _fichier(ancre)
    if cle is None:
        _ecrit_liste(chemin, [])
        return
    items = [x for x in _lit_liste(chemin) if x.get("cle") != cle and x.get("task_id") != cle]
    _ecrit_liste(chemin, items)


def a_une_active(ancre):
    """True si au moins une surveillance active est enregistrée pour cet agent."""
    if not actif(ancre):
        return False
    return bool(_lit_liste(_fichier(ancre)))


def nettoie_terminees(ancre, transcript_path=None):
    """Appelé en `Stop` : retire UNIQUEMENT les surveillances dont l'identifiant
    (`<tool-use-id>` ou `Task id "..." finished`) apparaît terminé dans le transcript."""
    if not actif(ancre):
        return
    chemin = _fichier(ancre)
    items = _lit_liste(chemin)
    if not items or not isinstance(transcript_path, str) or not os.path.isfile(transcript_path):
        return
    try:
        with open(transcript_path, "rb") as f:
            taille = os.fstat(f.fileno()).st_size
            f.seek(max(0, taille - 400000))
            brut = f.read().decode("utf-8", "replace")
    except (OSError, ValueError):
        return
    finis = set()
    for m in _TOOL_USE_FIN.finditer(brut):
        ident = (m.group(1) or m.group(2) or "").strip()
        if ident:
            finis.add(ident)
    if not finis:
        return
    restantes = [x for x in items if x.get("cle") not in finis and x.get("task_id") not in finis]
    if len(restantes) != len(items):
        _ecrit_liste(chemin, restantes)


def au_demarrage(ancre, session_id="", source=""):
    """Appelé au `SessionStart`. Hors `compact`, toute surveillance encore
    ouverte dans le registre a été tuée par la relance (même si `session_id`
    est identique sous HUD `source: resume`). Alerte et nettoie."""
    if not actif(ancre):
        return None
    if source == "compact":
        return None
    chemin = _fichier(ancre)
    items = _lit_liste(chemin)
    if not items:
        return None
    _ecrit_liste(chemin, [])
    if len(items) == 1:
        return (
            "surveillance : une surveillance lancée avant la relance a été interrompue "
            "(« %s »). Vérifie son état ou relance-la si elle sert encore."
            % items[0].get("cmd", "?")
        )
    liste = " ; ".join("« %s »" % x.get("cmd", "?") for x in items[:5])
    return (
        "surveillance : %d surveillances lancées avant la relance ont été interrompues (%s). "
        "Vérifie leur état ou relance celles qui servent encore."
        % (len(items), liste)
    )
