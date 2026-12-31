# -*- coding: utf-8 -*-
"""LE GARDE DES DEMANDES DE FUSION — hook PreToolUse (Bash), N° 5 et N° 6.

Active uniquement si le projet (en-tête de `fact/rules.md`) ou l'agent (variables
`HARNAIS_PR_*`) le demande. Zéro coût hors `gh pr create` et `gh pr ready`.

  · N° 6 (`pr-brouillon: oui` / `HARNAIS_PR_BROUILLON=1`) :
      - `gh pr create` exige `--draft` (`-d`) ;
      - `gh pr ready` exige l'étiquette `pr-label-relu` (`HARNAIS_PR_LABEL_RELU`)
        ET un commentaire `<label> <sha>` liant la relecture au commit exact.
        La tête est acceptée si elle correspond à ce SHA, ou si tous les commits
        suivants sont de simples réunions de la branche de base (2 parents, pas
        juste le titre). Si `gh` échoue ou que la relecture est illisible :
        fail-open AVEC avertissement visible par l'agent (`additionalContext`).
  · N° 5 (`pr-max: N` / `HARNAIS_PR_MAX=N`) :
      - au passage `gh pr ready`, compte les demandes PRÊTES (non brouillons)
        ouvertes portant le même préfixe de branche (`io/`, `po/`, `ops/`…),
        hors motifs exclus (`*/journal`, `jetable/`). Si >= N : refus avec la
        liste des numéros ouverts.

Python 3.9+ uniquement.
"""
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys

import production as P

_EXCLUS_DEFAUT = ("*/journal", "jetable/*")
_MERGE_BASE = re.compile(
    r"^Merge\s+(?:remote-tracking\s+)?branch\s+['\"]?(?:origin/)?([^'\"\s]+)['\"]?\s+into\s+",
    re.I,
)


def _vrai(val):
    return str(val or "").strip().lower() in ("1", "oui", "yes", "true", "on")


def _agent_filtre(depart, liste_agents):
    if not liste_agents:
        return True
    qui = P.agent_appelant(depart).lower()
    autorises = [a.strip().lower() for a in liste_agents.split(",") if a.strip()]
    return not autorises or qui in autorises


def _gh_bin():
    """Résout `gh` même si le PATH minimal d'un crochet omet Homebrew."""
    trouve = shutil.which("gh")
    if trouve:
        return trouve
    for cand in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh"):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return "gh"


def reglage(depart):
    """Dictionnaire de réglage actif pour cet agent, ou None si inactif."""
    ent = {}
    try:
        import memoire
        r = memoire.resous(depart)
        if r.fact is not None:
            ent = P._entete(os.path.join(r.fact, "rules.md"))
    except Exception:
        ent = {}

    # Brouillon obligatoire + étiquette de relecture (N° 6)
    brouillon = _vrai(os.environ.get("HARNAIS_PR_BROUILLON"))
    filtre_b = _agent_filtre(depart, ent.get("pr-brouillon-agents", ""))
    if not brouillon and _vrai(ent.get("pr-brouillon")) and filtre_b:
        brouillon = True
    label = (os.environ.get("HARNAIS_PR_LABEL_RELU") or (ent.get("pr-label-relu") if filtre_b else "") or "").strip()
    relecteur = (os.environ.get("HARNAIS_PR_RELECTEUR") or ent.get("pr-relecteur") or "le relecteur").strip()

    # Plafond de PR prêtes par préfixe (N° 5)
    pr_max = 0
    raw_max = os.environ.get("HARNAIS_PR_MAX")
    if raw_max is None and ent.get("pr-max") and _agent_filtre(depart, ent.get("pr-max-agents", ent.get("pr-brouillon-agents", ""))):
        raw_max = ent.get("pr-max")
    try:
        pr_max = int(raw_max) if raw_max is not None and str(raw_max).strip() else 0
    except ValueError:
        pr_max = 0

    raw_ex = os.environ.get("HARNAIS_PR_EXCLUS") or ent.get("pr-exclus") or ""
    exclus = tuple(x.strip() for x in raw_ex.split(",") if x.strip()) or _EXCLUS_DEFAUT

    if not brouillon and not label and pr_max <= 0:
        return None
    return {
        "brouillon": brouillon,
        "label": label,
        "relecteur": relecteur,
        "pr_max": pr_max,
        "exclus": exclus,
    }


def _gh_json(args, cwd, timeout=6):
    try:
        o = subprocess.run([_gh_bin()] + list(args), cwd=cwd, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        return None, "GitHub injoignable (%s)" % e
    if o.returncode != 0:
        err = o.stderr.decode("utf-8", "replace").strip().splitlines()
        return None, "`gh` a échoué (%s)" % (err[0][:120] if err else "code %d" % o.returncode)
    try:
        return json.loads(o.stdout.decode("utf-8", "replace")), None
    except ValueError:
        return None, "réponse JSON illisible de `gh`"


def _prefixe(branche):
    if not isinstance(branche, str) or "/" not in branche:
        return ""
    return branche.split("/", 1)[0] + "/"


def _est_exclue(branche, motifs):
    if not isinstance(branche, str):
        return False
    for m in motifs:
        if fnmatch.fnmatch(branche, m) or (m.endswith("/") and branche.startswith(m)):
            return True
    return False


def _sha_relu_dans_commentaires(comments, label):
    """Dernier SHA (7-40 hex) associé à `<label>` dans les commentaires de la PR, ou None."""
    if not isinstance(comments, list) or not label:
        return None
    motif = re.compile(r"\b" + re.escape(label) + r"\b[\s:]+([0-9a-f]{7,40})\b", re.I)
    dernier = None
    for c in comments:
        corps = c.get("body") if isinstance(c, dict) else (c if isinstance(c, str) else "")
        for m in motif.finditer(corps or ""):
            dernier = m.group(1).lower()
    return dernier


def _est_reunion_base(commit, base_ref):
    """Vrai si `commit` est une simple réunion de `base_ref` :
    exige 2 parents quand `parents` est fourni (API GitHub), sinon repli sur le titre."""
    if not isinstance(commit, dict):
        return False
    parents = commit.get("parents")
    if isinstance(parents, list):
        if len(parents) < 2:
            return False
        # Deux parents + message cohérent avec la base (ou absence de titre explicite)
        msg = (commit.get("messageHeadline") or (commit.get("commit") or {}).get("message") or "").splitlines()[0] if (commit.get("messageHeadline") or (commit.get("commit") or {}).get("message")) else ""
        if not msg:
            return True
        m = _MERGE_BASE.match(msg.strip())
        if m:
            return (m.group(1) or "").lower() == (base_ref or "").lower()
        # GitHub « Merge branch 'dev' into … » ou « Merge remote-tracking… »
        return ("merge" in msg.lower() and (base_ref or "").lower() in msg.lower())
    # Repli si `parents` non renseigné
    msg = (commit.get("messageHeadline") or "").strip()
    m = _MERGE_BASE.match(msg)
    return bool(m and (m.group(1) or "").lower() == (base_ref or "").lower())


def _lit_commits_api(cwd, num, depot):
    """Lit les commits de la PR avec leurs `parents` via l'API GitHub (paginé)."""
    if not num:
        return None
    slug_repo = depot if (depot and "/" in depot) else "{owner}/{repo}"
    data, _ = _gh_json(["api", "--paginate", "repos/%s/pulls/%s/commits" % (slug_repo, num)], cwd)
    return data if isinstance(data, list) else None


def _verifie_ready(dossier, demande, depot, cfg, lit_pr=None, lit_commits=None, lit_ouvertes=None):
    """Rend `("deny", motif)` ou `("warn", motif)` ou `None`."""
    # Lecture de la PR cible
    if lit_pr is None:
        cmd_v = ["pr", "view"]
        if demande:
            cmd_v.append(demande)
        if depot:
            cmd_v += ["-R", depot]
        cmd_v += ["--json", "number,headRefName,baseRefName,headRefOid,labels,commits,comments"]
        pr, err = _gh_json(cmd_v, dossier)
        if pr is None:
            return ("warn", "demande-pr : relecture/plafond non vérifiés (%s) — commande laissée passer." % err)
    else:
        pr = lit_pr(dossier, demande, depot)
        if pr is None:
            return ("warn", "demande-pr : relecture/plafond non vérifiés (GitHub injoignable) — commande laissée passer.")
    if not isinstance(pr, dict):
        return ("warn", "demande-pr : réponse PR illisible — commande laissée passer.")

    num = pr.get("number")
    branche = pr.get("headRefName") or ""
    base_ref = pr.get("baseRefName") or "dev"
    head_oid = (pr.get("headRefOid") or "").lower()

    # --- N° 6 : étiquette de relecture + SHA relu ---
    label = cfg["label"]
    if label:
        labels = [l.get("name", "") for l in (pr.get("labels") or []) if isinstance(l, dict)]
        if label not in labels:
            return ("deny", (
                "demande-pr : la demande #%s ne porte pas l'étiquette `%s` exigée avant "
                "`gh pr ready`. Demande la relecture à %s (qui pose `%s` et commente "
                "`%s <sha complet>`). Si %s ne répond pas ou est indisponible, demande "
                "l'exception à l'humain aux boutons."
                % (num or "?", label, cfg["relecteur"], label, label, cfg["relecteur"])
            ))

        sha_relu = _sha_relu_dans_commentaires(pr.get("comments") or [], label)
        if not sha_relu:
            return ("deny", (
                "demande-pr : la demande #%s porte l'étiquette `%s` mais aucun commentaire "
                "`%s <sha>` ne lie la relecture au commit relu. Demande à %s d'écrire "
                "`%s <sha complet>` sur la demande avant `gh pr ready`."
                % (num or "?", label, label, cfg["relecteur"], label)
            ))

        # Si la tête est exactement le commit relu -> bon !
        if not (head_oid and (head_oid == sha_relu or head_oid.startswith(sha_relu))):
            # Sinon, vérifie les commits qui suivent `sha_relu`
            commits = lit_commits(dossier, num, depot) if lit_commits is not None else _lit_commits_api(dossier, num, depot)
            if not isinstance(commits, list):
                commits = pr.get("commits") if isinstance(pr.get("commits"), list) else None
            if not isinstance(commits, list) or not commits:
                return ("warn", "demande-pr : liste des commits illisible pour #%s — vérifie à la main que la tête correspond bien au commit relu `%s`." % (num or "?", sha_relu[:8]))

            idx = None
            for i, c in enumerate(commits):
                oid = ((c.get("sha") or c.get("oid") or "") if isinstance(c, dict) else "").lower()
                if oid and (oid == sha_relu or oid.startswith(sha_relu)):
                    idx = i
            if idx is None:
                return ("deny", (
                    "demande-pr : le commit relu `%s` ne figure plus dans l'historique de la "
                    "demande #%s (réécriture ou nouveau code poussé). Redemande la relecture "
                    "à %s avant `gh pr ready`."
                    % (sha_relu[:8], num or "?", cfg["relecteur"])
                ))
            for c in commits[idx + 1:]:
                if not _est_reunion_base(c, base_ref):
                    oid = ((c.get("sha") or c.get("oid") or "?") if isinstance(c, dict) else "?")[:8]
                    msg = (c.get("messageHeadline") or ((c.get("commit") or {}).get("message") or "").splitlines()[0] if isinstance(c, dict) else "")
                    return ("deny", (
                        "demande-pr : un commit (`%s`, « %s ») suit le commit relu `%s` "
                        "(et n'est pas une simple réunion à 2 parents de `%s`). Redemande la "
                        "relecture à %s avant `gh pr ready` (ou préviens l'humain aux boutons "
                        "si %s ne répond pas)."
                        % (oid, msg[:60], sha_relu[:8], base_ref, cfg["relecteur"], cfg["relecteur"])
                    ))

    # --- N° 5 : plafond de demandes PRÊTES par préfixe de branche ---
    pr_max = cfg["pr_max"]
    pref = _prefixe(branche)
    if pr_max > 0 and pref and not _est_exclue(branche, cfg["exclus"]):
        if lit_ouvertes is None:
            cmd_l = ["pr", "list", "--state", "open", "--json", "number,headRefName,isDraft", "--limit", "100"]
            if depot:
                cmd_l += ["-R", depot]
            ouvertes, err = _gh_json(cmd_l, dossier)
            if ouvertes is None:
                return ("warn", "demande-pr : plafond de PR non vérifié (%s) — commande laissée passer." % err)
        else:
            ouvertes = lit_ouvertes(dossier, depot)
        if isinstance(ouvertes, list):
            pretes = []
            for item in ouvertes:
                if not isinstance(item, dict) or item.get("isDraft"):
                    continue
                if item.get("number") == num:
                    continue
                b = item.get("headRefName") or ""
                if b.startswith(pref) and not _est_exclue(b, cfg["exclus"]):
                    pretes.append("#%s (%s)" % (item.get("number"), b))
            if len(pretes) >= pr_max:
                return ("deny", (
                    "demande-pr : %d demandes prêtes déjà ouvertes pour le préfixe `%s` (plafond : %d) : %s. "
                    "Fusionne, corrige ou ferme l'une d'elles avant de passer la #%s en prête."
                    % (len(pretes), pref, pr_max, ", ".join(pretes[:5]), num or "?")
                ))
    return None


def _demande_arg(args):
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-R", "--repo"):
            i += 2
            continue
        if not a.startswith("-"):
            return a
        i += 1
    return ""


def analyse(cmd, base, cfg, lit_pr=None, lit_commits=None, lit_ouvertes=None):
    """Rend `("deny"|"warn", motif)` ou None."""
    if not isinstance(cmd, str) or "gh" not in cmd.lower() or "pr" not in cmd.lower():
        return None
    jetons = P._jetons(cmd)
    cwd, i, n = base, 0, len(jetons)
    while i < n:
        t = jetons[i]
        if t.lower() in ("cd", "pushd") and i + 1 < n and not jetons[i + 1].startswith("-"):
            cwd = P._resoudre(cwd, jetons[i + 1])
            i += 2
            continue
        fin = i + 1
        while fin < n and jetons[fin] not in P.FINS:
            fin += 1
        tete = i
        while tete < fin and P._programme(jetons[tete]) != "gh":
            tete += 1
        if tete < fin:
            mots, depot = P._sans_depot(jetons[tete + 1:fin])
            if mots[:2] == ["pr", "create"] and not ({"--help", "-h"} & set(mots)):
                if cfg["brouillon"] and not ({"--draft", "-d"} & set(mots[2:])):
                    return ("deny", (
                        "demande-pr : sur ce projet, toute demande s'ouvre d'abord en brouillon "
                        "pour que la relecture passe avant les contrôles longs. Relance avec "
                        "`--draft` (`gh pr create --draft …`), puis passe-la prête après relecture."
                    ))
            elif mots[:2] == ["pr", "ready"] and not ({"--help", "-h", "--undo"} & set(mots)):
                demande = _demande_arg(mots[2:])
                res = _verifie_ready(cwd, demande, depot, cfg, lit_pr, lit_commits, lit_ouvertes)
                if res:
                    return res
        i = fin + 1
    return None


def juge(d, lit_pr=None, lit_commits=None, lit_ouvertes=None):
    if not isinstance(d, dict) or d.get("tool_name") != "Bash":
        return None
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    cmd = ti.get("command")
    if not isinstance(cmd, str) or "gh" not in cmd.lower() or "pr" not in cmd.lower():
        return None
    base = d.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    depart = os.environ.get("CLAUDE_PROJECT_DIR") or base
    cfg = reglage(depart)
    if cfg is None:
        return None
    return analyse(cmd, base, cfg, lit_pr, lit_commits, lit_ouvertes)


def main(entree):
    bas = entree.lower()
    if "gh" not in bas or ("create" not in bas and "ready" not in bas):
        return
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    res = juge(d)
    if res is not None:
        genre, motif = res
        if genre == "deny":
            sys.stdout.write(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": motif,
            }}, ensure_ascii=False) + "\n")
        elif genre == "warn":
            sys.stdout.write(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": motif,
            }}, ensure_ascii=False) + "\n")
