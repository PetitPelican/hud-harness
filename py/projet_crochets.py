"""Les gardes qu'un projet déclare pour Claude Code, jouées sous Antigravity.

Antigravity ne lit pas `.claude/settings.json` : une garde de Production ou de
branche y resterait muette, sans un mot. Ce module les joue (avant un outil, à la
fin d'un tour) avec la charge déjà traduite au format Claude.

Seulement pour un dossier INSCRIT au paquet : ce registre est à l'humain, pas au
dépôt. Ouvrir un dépôt inconnu ne doit rien faire exécuter."""
import json
import os
import re
import subprocess
import sys
import time

import socle

MOMENTS = ("PreToolUse", "Stop")
BUDGET = 55     # moins que le délai du manifeste : passé lui, l'hôte laisse passer


def inscrit(dossier):
    f = os.path.join(socle.maison(), ".claude", "plugins", "installed_plugins.json")
    try:
        with open(f, encoding="utf-8") as h:
            entrees = json.load(h)["plugins"]["harnais@atelier"]
        ici = os.path.realpath(dossier)
        return any(isinstance(e.get("projectPath"), str) and os.path.realpath(e["projectPath"]) == ici
                   for e in entrees)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def declares(dossier, moment, outil):
    """[(commande, délai)] des réglages du projet pour ce moment et cet outil."""
    out = []
    for nom in ("settings.json", "settings.local.json"):
        try:
            with open(os.path.join(dossier, ".claude", nom), encoding="utf-8-sig") as h:
                groupes = json.load(h)["hooks"][moment]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        for g in groupes if isinstance(groupes, list) else []:
            motif = (g.get("matcher") or "") if isinstance(g, dict) else ""
            if moment == "PreToolUse" and motif not in ("", "*"):
                try:
                    if not re.fullmatch(motif, outil):
                        continue
                except re.error:
                    pass        # motif illisible : la garde part, elle jugera
            for c in (g.get("hooks") or []) if isinstance(g, dict) else []:
                if isinstance(c, dict) and c.get("type") == "command" and c.get("command"):
                    out.append((c["command"], int(c.get("timeout") or 30)))
    return out


def juge(charge, dossier, budget=BUDGET):
    """(verdict, motif) : "deny" l'emporte sur "ask" ; (None, "") laisse passer.
    Une garde d'avant-outil qui ne peut pas juger refuse : elle protège d'un
    geste qu'on ne rattrape pas."""
    moment = charge.get("hook_event_name")
    fin, demande = time.monotonic() + budget, ""
    for commande, delai in declares(dossier, moment, charge.get("tool_name") or ""):
        nom = re.findall(r"[\w.-]+\.(?:py|mjs|js|sh)\b", commande)
        nom = nom[-1] if nom else commande[:60]
        try:
            r = subprocess.run(["sh", "-c", commande], input=json.dumps(charge).encode("utf-8"),
                               capture_output=True, cwd=dossier,
                               env=dict(os.environ, CLAUDE_PROJECT_DIR=dossier),
                               timeout=max(1, min(delai, fin - time.monotonic())))
            code, sorti = r.returncode, r.stdout.decode("utf-8", "replace")
            erreur = r.stderr.decode("utf-8", "replace").strip()
        except (OSError, subprocess.TimeoutExpired) as e:
            code, sorti, erreur = 1, "", type(e).__name__
        if code == 2:
            return "deny", erreur or "refusé par la garde du projet « %s »" % nom
        if code != 0:
            if moment != "PreToolUse":
                continue
            return "deny", ("la garde du projet « %s » est en panne et n'a pas pu juger : geste refusé "
                            "par précaution. Dis-le à l'humain : %s" % (nom, erreur[-300:] or "code %d" % code))
        try:
            j = json.loads(sorti.strip() or "{}")
            s = j.get("hookSpecificOutput") or {}
            verdict = s.get("permissionDecision") or j.get("decision")
            motif = s.get("permissionDecisionReason") or j.get("reason") or ""
        except (ValueError, AttributeError):
            continue
        if verdict in ("deny", "block"):
            return "deny", motif
        if verdict == "ask":
            demande = motif or "la garde « %s » demande ton accord" % nom
    return ("ask", demande) if demande else (None, "")


def main(entree):
    try:
        charge = json.loads(entree)
    except (ValueError, RecursionError):
        return 0
    if not isinstance(charge, dict):
        return 0
    moment = charge.get("hook_event_name")
    if charge.get("hote") not in ("antigravity", "opencode") or moment not in MOMENTS:
        return 0
    dossier = os.environ.get("CLAUDE_PROJECT_DIR") or charge.get("cwd") or os.getcwd()
    if not declares(dossier, moment, charge.get("tool_name") or ""):
        return 0
    if not inscrit(dossier):
        sys.stderr.write("harnais : ce dossier n'est pas inscrit au paquet, ses gardes ne sont pas jouées.\n")
        return 0
    verdict, motif = juge(charge, dossier)
    if verdict is None:
        return 0
    if moment == "Stop":
        print(json.dumps({"decision": "block", "reason": motif}))
    else:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "permissionDecision": verdict,
                                                 "permissionDecisionReason": motif}}))
    return 0
