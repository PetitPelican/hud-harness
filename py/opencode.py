# -*- coding: utf-8 -*-
"""LE TRADUCTEUR OPENCODE — les gardes du paquet sous un troisième hôte.

OpenCode ne sait pas lancer un crochet en ligne de commande : il charge un module
TypeScript. `opencode/harnais.ts` est ce module, le plus mince possible : il
relève ce qu'OpenCode sait et le passe ici, puis applique la réponse. Tout ce qui
se juge se juge en Python, avec les MÊMES gardes que sous Claude Code, choisies
dans le même `hooks/hooks.json` : une seule liste à tenir.

Mesuré sur OpenCode 2.6.7 :
  · avant un outil, une exception refuse le geste — sous-agents et outil de code
    (`execute`) compris : leurs gestes passent par le même moment ;
  · « demander à l'humain » est accepté SANS PERSONNE en mode `--auto`, en une
    dizaine de millisecondes : le module tient pour un refus un accord rendu
    plus vite qu'un humain ne clique ;
  · un module qui ne se charge pas laisse TOUT passer sans un mot : d'où le
    témoin de chargement, que `harnais opencode` relit ;
  · il n'y a pas de fin de tour à refuser : le module renvoie un message quand
    une garde de fin de tour le demande.

La conversation se lit chez Claude dans un journal ; ici elle est récrite à
chaque fois sous la même forme, depuis ce qu'OpenCode garde en mémoire. Ce que
l'agent aurait écrit dans ce fichier est donc effacé avant d'être lu.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import antigravity

HOTE = "opencode"
# L'outil d'OpenCode → l'outil que nos gardes connaissent.
OUTILS = {"shell": "Bash", "read": "Read", "grep": "Grep", "write": "Write", "edit": "Edit",
          "subagent": "Agent", "question": "AskUserQuestion", "webfetch": "WebFetch",
          "websearch": "WebSearch"}
RENVOI = "Stop hook feedback"
# Ce que seul cet hôte demande : il ne lit ni les droits refusés ni les gardes du projet.
PROPRES = {"PreToolUse": ("droits", "crochets-projet"), "Stop": ("crochets-projet",)}
VOCABULAIRE = ("Tu tournes sous OpenCode, gardé par le harnais. Quand le harnais dit « aux boutons » "
               "ou AskUserQuestion, ton outil est `question` ; « sous-agent » ou Agent, c'est "
               "`subagent` ; Bash, c'est `shell`.")


def _racine():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ── la charge ───────────────────────────────────────────────────────────
def _arguments(outil, args):
    """Les arguments d'OpenCode sous les noms de Claude Code."""
    ti = dict(args)
    if outil in ("Read", "Write", "Edit"):
        ti["file_path"] = args.get("path") or args.get("filePath") or ""
        if outil == "Edit":
            ti["old_string"] = args.get("oldString") or ""
            ti["new_string"] = args.get("newString") or ""
            ti["replace_all"] = bool(args.get("replaceAll"))
    elif outil == "Grep":
        ti["glob"] = args.get("include")
        ti["output_mode"] = "content"
        if ti["glob"] is None:
            del ti["glob"]
    elif outil == "Agent":
        ti["subagent_type"] = args.get("agent") or ""
    elif outil == "AskUserQuestion":
        ti["questions"] = [dict(q, multiSelect=bool(q.get("multiple")))
                           for q in args.get("questions") or [] if isinstance(q, dict)]
    return ti


def entree(d, transcription=""):
    """Ce que le module relève, dans la forme que Claude Code donne à un crochet."""
    moment = d.get("moment") or ""
    out = {"hook_event_name": moment, "session_id": d.get("session") or "",
           "cwd": d.get("dossier") or os.getcwd(), "hote": HOTE}
    if transcription:
        out["transcript_path"] = transcription
    nom = d.get("outil")
    if nom:
        args = d.get("args") if isinstance(d.get("args"), dict) else {}
        outil = OUTILS.get(nom, nom)
        out["tool_name"] = outil
        out["outil_hote"] = nom
        out["tool_input"] = _arguments(outil, args)
        out["tool_use_id"] = d.get("appel") or ""
        if moment == "PostToolUse":
            out["tool_response"] = d.get("resultat") or ""
        if outil == "Bash" and isinstance(args.get("workdir"), str) and args["workdir"]:
            out["cwd"] = args["workdir"]
    if moment == "UserPromptSubmit":
        out["prompt"] = d.get("message") or ""
    if moment == "SessionStart":
        out["source"] = "startup"
    if moment == "Stop":
        out["stop_hook_active"] = bool(d.get("renvois"))
        dernier = dernier_message(d.get("conversation"))
        if dernier:
            out["last_assistant_message"] = dernier
    return out


# ── la conversation ─────────────────────────────────────────────────────
def _date(ms):
    if not isinstance(ms, (int, float)):
        return ""
    t = datetime.datetime.fromtimestamp(ms / 1000.0, datetime.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _texte(contenu):
    return "\n".join(x.get("text", "") for x in contenu or []
                     if isinstance(x, dict) and isinstance(x.get("text"), str))


def dernier_message(conversation):
    for m in reversed(conversation or []):
        if isinstance(m, dict) and m.get("type") == "assistant":
            t = _texte([x for x in m.get("content") or [] if isinstance(x, dict) and x.get("type") == "text"])
            if t.strip():
                return t
    return ""


def lignes(conversation):
    """La conversation d'OpenCode, ligne à ligne, comme Claude Code tient son journal.
    Seul un message de type `user` est une parole de l'humain ; un renvoi du harnais
    et tout message ajouté par l'hôte sont marqués `isMeta`."""
    out = []
    for m in conversation or []:
        if not isinstance(m, dict):
            continue
        quand = _date((m.get("time") or {}).get("created"))
        if m.get("type") == "assistant":
            blocs, resultats = [], []
            for x in m.get("content") or []:
                if not isinstance(x, dict):
                    continue
                if x.get("type") == "text":
                    blocs.append({"type": "text", "text": x.get("text", "")})
                elif x.get("type") == "tool":
                    etat = x.get("state") or {}
                    brut = etat.get("input") if isinstance(etat.get("input"), dict) else {}
                    outil = OUTILS.get(x.get("name"), x.get("name"))
                    blocs.append({"type": "tool_use", "id": x.get("id"), "name": outil,
                                  "input": _arguments(outil, brut)})
                    if etat.get("status") in ("completed", "error"):
                        rate = etat.get("status") == "error"
                        resultats.append({"type": "tool_result", "tool_use_id": x.get("id"),
                                          "is_error": rate,
                                          # Une question rejetée n'est pas une réponse de l'humain.
                                          "content": "" if rate and outil == "AskUserQuestion"
                                          else _texte(etat.get("content"))})
            out.append({"type": "assistant", "timestamp": quand, "entrypoint": "cli",
                        "message": {"role": "assistant", "content": blocs}})
            if resultats:
                out.append({"type": "user", "timestamp": quand, "entrypoint": "cli",
                            "message": {"role": "user", "content": resultats}})
        elif isinstance(m.get("text"), str) and m["text"]:
            ligne = {"type": "user", "timestamp": quand, "entrypoint": "cli",
                     "message": {"role": "user", "content": m["text"]}}
            if m.get("type") != "user" or m["text"].startswith(RENVOI):
                ligne["isMeta"] = True
            out.append(ligne)
    return out


def ecrit_journal(d):
    """Récrit le journal de la session et rend son chemin ; "" sans conversation."""
    import socle
    conversation = d.get("conversation")
    if not isinstance(conversation, list):
        return ""
    nom = re.sub(r"[^\w-]", "", str(d.get("racine") or d.get("session") or "session"))[:80]
    dossier = os.path.join(socle.partage("opencode"), "journaux")
    os.makedirs(dossier, exist_ok=True)
    chemin = os.path.join(dossier, nom + ".jsonl")
    with open(chemin, "w", encoding="utf-8", newline="\n") as f:
        for ligne in lignes(conversation):
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    return chemin


# ── les gardes ──────────────────────────────────────────────────────────
def gardes(moment, outil):
    """[(sous-commande, délai)] : celles de `hooks/hooks.json`, plus celles de cet hôte."""
    with open(os.path.join(_racine(), "hooks", "hooks.json"), encoding="utf-8") as f:
        groupes = json.load(f)["hooks"].get(moment) or []
    out = []
    for g in groupes:
        motif = g.get("matcher") or ""
        if outil and motif and not re.match(r"(?:%s)$" % motif, outil):
            continue
        for h in g.get("hooks") or []:
            sous = antigravity._sous(h.get("command"))
            if sous:
                out.append((sous, int(h.get("timeout") or 30)))
    out.extend((sous, 30) for sous in PROPRES.get(moment, ()))
    return out


def _environnement(dossier):
    env = dict(os.environ)
    for k, v in antigravity.env_reglages(dossier).items():
        env.setdefault(k, v)
    env.update(CLAUDE_PROJECT_DIR=dossier, HARNAIS_HOTE=HOTE, HARNAIS_TRADUIT="1",
               CLAUDE_PLUGIN_ROOT=_racine(), PYTHONIOENCODING="utf-8")
    return env


def _lance(sous, charge, env, dossier, limite):
    """(verdict, motif, contexte) d'une garde rejouée au format Claude."""
    cmd = [sys.executable, "-S", "-E", os.path.join(_racine(), "py", "main.py"), sous]
    try:
        r = subprocess.run(cmd, input=json.dumps(charge, ensure_ascii=False).encode("utf-8"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=limite,
                           cwd=dossier if os.path.isdir(dossier) else None)
        sorti, erreur, code = (r.stdout.decode("utf-8", "replace"),
                               r.stderr.decode("utf-8", "replace"), r.returncode)
    except (subprocess.TimeoutExpired, OSError) as e:
        sorti, erreur, code = "", "%s: %s" % (type(e).__name__, e), 1
    moment = charge["hook_event_name"]
    if moment == "PreToolUse" and sous in antigravity.FERMEES and code not in (0, 2):
        return "deny", antigravity.panne(sous, erreur), ""
    verdict, motif, contexte = antigravity._lit(sorti)
    if verdict in ("deny", "block") or code == 2:
        return "deny", motif or erreur.strip() or contexte or "refusé par le harnais", ""
    return verdict, motif, contexte


def _annonce(dossier):
    """Ce qu'OpenCode ne charge pas seul : `.claude/rules/`, la mémoire automatique
    de Claude Code, les refus des réglages. Les `CLAUDE.md`, il les lit lui-même."""
    import droits
    maison = os.environ.get("HOME") or os.environ.get("USERPROFILE") or ""
    morceaux = [VOCABULAIRE]
    regles = []
    for racine in (maison, dossier):
        if racine:
            regles.extend(antigravity._regles_dossier(os.path.join(racine, ".claude", "rules")))
    for f in regles:
        try:
            with open(f, encoding="utf-8") as h:
                morceaux.append("── %s ──\n%s" % (f, h.read(antigravity.CONSIGNES_MAX).strip()))
        except (OSError, ValueError):
            continue
    morceaux.append(antigravity.memoire(dossier, maison))
    morceaux.append(droits.annonce(dossier, maison))
    return "\n\n".join(m for m in morceaux if m)


def juge(d):
    """La réponse au module : `decision` (deny, ask ou None), `motif`, `contexte`, `renvoi`."""
    moment = d.get("moment") or ""
    dossier = d.get("dossier") or os.getcwd()
    if moment == "Chargement":
        note_chargement(dossier)
        return {"decision": None, "motif": "", "contexte": "", "renvoi": ""}
    charge = entree(d, ecrit_journal(d))
    env = _environnement(dossier)
    reponse = {"decision": None, "motif": "", "contexte": "", "renvoi": ""}
    contextes, renvois = [], []
    liste = gardes(moment, charge.get("tool_name"))
    # Ensemble, comme Claude Code lance les crochets d'un même moment : un geste
    # attend la plus lente, pas leur somme.
    with ThreadPoolExecutor(max_workers=max(1, len(liste))) as groupe:
        avis = list(groupe.map(lambda g: _lance(g[0], charge, env, dossier, g[1]), liste))
    for verdict, motif, contexte in avis:
        if contexte:
            contextes.append(contexte)
        if moment == "PreToolUse":
            if verdict == "deny" and reponse["decision"] != "deny":
                reponse.update(decision="deny", motif=motif)
            elif verdict == "ask" and reponse["decision"] is None:
                reponse.update(decision="ask", motif=motif)
        elif verdict == "deny":
            renvois.append(motif)
    if moment == "SessionStart":
        contextes.append(_annonce(dossier))
    reponse["contexte"] = "\n\n".join(contextes)
    if moment == "Stop" and renvois:
        reponse["renvoi"] = "%s:\n%s" % (RENVOI, "\n\n".join(renvois))
    return reponse


def pont(texte):
    """`harnais opencode-pont` : une charge du module sur l'entrée, la réponse en JSON."""
    d = json.loads(texte)
    sys.stdout.write(json.dumps(juge(d), ensure_ascii=True) + "\n")


# ── la pose ─────────────────────────────────────────────────────────────
A_COPIER = ("py", "bin", "hooks", "opencode", "skills", ".claude-plugin")
CHARGEUR = "// Posé par `harnais opencode --go` ; `harnais opencode --retire --go` l'enlève.\n" \
           "export { default } from \"../harnais/opencode/harnais.ts\"\n"


def dossier_opencode():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "opencode")


def _version(racine):
    try:
        with open(os.path.join(racine, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            return str(json.load(f).get("version") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def temoin():
    """Ce que le module a écrit à son dernier chargement, ou None."""
    import socle
    try:
        with open(os.path.join(socle.partage("opencode"), "temoin.json"), encoding="utf-8") as f:
            j = json.load(f)
        return j if isinstance(j, dict) else None
    except (OSError, ValueError):
        return None


def note_chargement(dossier):
    """Le témoin : le module s'est chargé ET Python lui répond."""
    import socle
    d = socle.partage("opencode")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "temoin.json"), "w", encoding="utf-8") as f:
        json.dump({"quand": datetime.datetime.now().isoformat(timespec="seconds"),
                   "version": _version(_racine()), "dossier": dossier}, f, ensure_ascii=False)


def posee():
    """La version copiée chez OpenCode, "" si le harnais n'y est pas posé."""
    d = dossier_opencode()
    if not os.path.isfile(os.path.join(d, "plugins", "harnais.ts")):
        return ""
    return _version(os.path.join(d, "harnais")) or "?"


def pose(source=None):
    """Copie le paquet chez OpenCode et écrit le chargeur. La copie précédente
    est remplacée d'un bloc ; le chargeur s'écrit en dernier."""
    source = os.path.abspath(source or _racine())
    d = dossier_opencode()
    cible, neuf = os.path.join(d, "harnais"), os.path.join(d, "harnais.neuf")
    if os.path.normcase(source) == os.path.normcase(os.path.abspath(cible)):
        raise ValueError("la copie ne se repose pas sur elle-même")
    shutil.rmtree(neuf, ignore_errors=True)
    for nom in A_COPIER:
        shutil.copytree(os.path.join(source, nom), os.path.join(neuf, nom),
                        ignore=shutil.ignore_patterns("__pycache__"))
    # `harnais <commande>` dans le shell d'un agent sous Windows sans Git Bash.
    with open(os.path.join(neuf, "bin", "harnais.cmd"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write('@echo off\n"%s" "%%~dp0..\\py\\main.py" %%*\n' % sys.executable)
    with open(os.path.join(neuf, "python.txt"), "w", encoding="utf-8") as f:
        f.write(sys.executable + "\n")
    shutil.rmtree(cible, ignore_errors=True)
    os.replace(neuf, cible)
    os.makedirs(os.path.join(d, "plugins"), exist_ok=True)
    with open(os.path.join(d, "plugins", "harnais.ts"), "w", encoding="utf-8", newline="\n") as f:
        f.write(CHARGEUR)


def retire():
    d = dossier_opencode()
    try:
        os.remove(os.path.join(d, "plugins", "harnais.ts"))
    except OSError:
        pass
    shutil.rmtree(os.path.join(d, "harnais"), ignore_errors=True)


def main(args):
    """`harnais opencode [--go] [--retire]` : l'état du harnais chez OpenCode ;
    `--go` le pose (ou l'enlève avec `--retire`). À blanc sans `--go`."""
    go, d = "--go" in args, dossier_opencode()
    avant, ici = posee(), _version(_racine())
    if "--retire" in args:
        if go:
            retire()
        sys.stdout.write("harnais %s (%s)\n" % ("retiré d'OpenCode" if go else "À RETIRER d'OpenCode", d))
        return 0
    if go:
        pose()
        sys.stdout.write("harnais %s posé chez OpenCode (%s) : tous les agents OpenCode de ce compte, "
                         "dès maintenant pour un serveur OpenCode déjà ouvert.\n" % (ici, d))
        return 0
    if not avant:
        sys.stdout.write("harnais absent d'OpenCode. `harnais opencode --go` pose la %s dans %s.\n" % (ici, d))
        return 1
    t = temoin()
    sys.stdout.write("harnais %s posé chez OpenCode (ici : %s).\n" % (avant, ici))
    if not t:
        sys.stdout.write("JAMAIS CHARGÉ : aucune session ne l'a encore chargé. S'il y en a eu une, "
                         "le branchement est en panne et rien n'est gardé.\n")
        return 1
    sys.stdout.write("dernier chargement : %s, version %s, dans %s\n"
                     % (t.get("quand"), t.get("version"), t.get("dossier")))
    return 0 if t.get("version") == avant else 1
