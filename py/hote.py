# -*- coding: utf-8 -*-
"""CE QUE LES HÔTES ONT EN COMMUN — la base des traducteurs.

Nos gardes sont écrites pour Claude Code ; `antigravity.py` et `opencode.py` les
rejouent sous un autre hôte. Ce qui ne dépend d'aucun des deux vit ici : lancer une
garde, lire son verdict, dire sa panne, retrouver ce que Claude Code charge seul
(réglages, règles, mémoire). Un traducteur n'importe jamais l'autre : corriger l'un
ne peut pas casser l'autre. Un nouvel hôte part d'ici.
"""
import json
import os
import subprocess
import sys


def racine():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# Décision du 07/12/2026. Mesuré en session réelle (agy 1.5.18) : un crochet qui
# plante, dépasse son délai ou ne part pas LAISSE PASSER le geste. Les gardes de
# l'irréversible — Production, envois vers la branche principale, consignes —
# écrivent donc un refus quand elles ne peuvent pas juger. Les autres laissent
# passer : une panne ne doit pas arrêter tout un agent pour une lecture.
FERMEES = ("garde-commande", "consignes", "contournement", "production", "envoi", "crochets-projet")


def panne(sous, detail):
    """Le refus d'une garde qui n'a pas pu juger, dit pour que l'agent le rapporte."""
    lignes = [l.strip() for l in (detail or "").splitlines() if l.strip()]
    return ("harnais : la garde « %s » est en panne et n'a pas pu juger ce geste. Elle protège "
            "de l'irréversible : le geste est refusé par précaution. Ne le tente pas par un autre "
            "chemin ; dis-le à l'humain, avec ce détail : %s"
            % (sous, (lignes[-1] if lignes else "aucun")[:300]))


def lance(sous, charge, env, dossier, limite):
    """Rejoue la garde `sous` sur une charge au format Claude, dans un second Python :
    `(ce qu'elle a écrit, son erreur, son code)`."""
    cmd = [sys.executable, "-S", "-E", os.path.join(racine(), "py", "main.py"), sous]
    try:
        r = subprocess.run(cmd, input=json.dumps(charge, ensure_ascii=False).encode("utf-8"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=limite,
                           cwd=dossier if os.path.isdir(dossier) else None)
    except subprocess.TimeoutExpired:
        return "", "harnais : la garde « %s » n'a pas fini de juger en %d s." % (sous, limite), 1
    except OSError as e:
        return "", "harnais : la garde « %s » n'a pas pu partir (%s)." % (sous, e), 1
    return r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace"), r.returncode


def lit(sorti):
    """(verdict, motif, contexte) d'après ce qu'une garde a écrit pour Claude Code."""
    sorti = (sorti or "").strip()
    if not sorti:
        return None, "", ""
    try:
        j = json.loads(sorti)
    except (ValueError, RecursionError):
        return None, "", sorti          # du texte nu : un contexte, comme sous Claude Code
    if not isinstance(j, dict):
        return None, "", sorti
    hso = j.get("hookSpecificOutput") if isinstance(j.get("hookSpecificOutput"), dict) else {}
    verdict = hso.get("permissionDecision")
    motif = hso.get("permissionDecisionReason") or j.get("reason") or ""
    if j.get("decision") == "block":
        verdict = "block"
    contexte = hso.get("additionalContext") or j.get("systemMessage") or ""
    return verdict, motif if isinstance(motif, str) else "", contexte if isinstance(contexte, str) else ""


def sous_commande(commande):
    import re
    m = re.search(r'exec sh "\$b" ([\w-]+)', commande or "")
    return m.group(1) if m else None


CONSIGNES_MAX = 30000
_ENV_PREFIXES = ("HARNAIS_", "ATTENTE_", "CLAUDE_MEMOIRE_")
_ENV_RESERVEES = {"HARNAIS_HOTE", "HARNAIS_TRADUIT", "HARNAIS_PYTHON"}


def env_reglages(dossier, maison=None):
    """Variables `env` du harnais lues dans les réglages Claude (machine, projet, local).
    Antigravity ne lit pas `.claude/settings.json` : sans cela, `ATTENTE_DESTINATAIRES`,
    `HARNAIS_PROFIL`, `HARNAIS_PROJETS`… restent muets. Seuls les
    préfixes du harnais passent, jamais un secret ni une variable système."""
    if maison is None:
        maison = os.environ.get("HOME") or os.environ.get("USERPROFILE") or ""
    sources = []
    if maison:
        sources.append(os.path.join(maison, ".claude", "settings.json"))
    if dossier:
        sources.append(os.path.join(dossier, ".claude", "settings.json"))
        sources.append(os.path.join(dossier, ".claude", "settings.local.json"))
    out = {}
    for s in sources:
        try:
            with open(s, encoding="utf-8-sig") as f:
                j = json.load(f)
        except (OSError, ValueError, RecursionError):
            continue
        bloc = j.get("env") if isinstance(j, dict) else None
        if not isinstance(bloc, dict):
            continue
        for k, v in bloc.items():
            if (isinstance(k, str) and isinstance(v, str)
                    and k.startswith(_ENV_PREFIXES) and k not in _ENV_RESERVEES):
                out[k] = v
    return out


def regles_dossier(racine_rules):
    """Tous les `.md` d'un dossier `.claude/rules/`, triés de façon stable."""
    if not os.path.isdir(racine_rules):
        return []
    out = []
    for base, dirs, noms in os.walk(racine_rules):
        dirs.sort()
        for n in sorted(noms):
            if n.lower().endswith(".md"):
                out.append(os.path.join(base, n))
    return out


MEMOIRE_LIGNES, MEMOIRE_MAX = 200, 25000   # la part que Claude Code charge d'office


def memoire(dossier, maison):
    """La mémoire automatique que Claude Code tient pour ce dossier : son index,
    et où lire le reste. Antigravity ne la connaît pas."""
    import socle
    if not maison:
        return ""
    d = os.path.join(maison, ".claude", "projects",
                     socle.cle_memoire(socle.dossier_de_la_memoire(dossier)), "memory")
    try:
        with open(os.path.join(d, "MEMORY.md"), encoding="utf-8") as h:
            t = h.read(MEMOIRE_MAX).strip()
    except (OSError, ValueError):
        return ""
    if not t:
        return ""
    return ("MÉMOIRE AUTOMATIQUE de cet agent (dossier %s, partagé avec Claude Code : lis la note "
            "citée avant de t'y fier, écris-y tes leçons de la même façon).\n%s"
            % (d, "\n".join(t.split("\n")[:MEMOIRE_LIGNES])))
