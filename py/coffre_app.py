# -*- coding: utf-8 -*-
"""LE COFFRE DE L'APPLICATION — le dépôt de sauvegarde et le coffre de HUD hors d'atteinte des agents (1.3.0).

POURQUOI (avis de sécurité des 27-28/12/2026, trou relevé par HUD le 28/12). La sauvegarde
des mémoires part vers un dépôt privé avec un jeton que HUD garde dans le coffre du
système, et que son assistant d'identification git (`git-identifiant.ps1`, déclaré dans
la configuration locale du dépôt de sauvegarde) lit au moment de l'envoi. Un agent qui
lance une commande git dans ce dépôt (`git credential fill`, un `push` vers un autre
dépôt) ferait sortir le jeton ; un agent qui écrit dans ce dépôt ferait sortir son
fichier au prochain envoi ; un agent qui lit le coffre aurait le jeton.

CE QU'ELLE REFUSE, aux appels d'outils des agents seulement (les processus de HUD ne
passent pas par elle) :
  · toute commande (Bash, PowerShell) qui vise le dossier de sauvegarde de HUD
    (`<données>/sauvegarde`, données = `~/.agent-cockpit` ou `COCKPIT_HOME`) ;
  · toute exécution ou mention de `git-identifiant.ps1` ;
  · toute commande qui nomme les entrées du coffre de HUD (`HUD/github-…`), ou qui lit
    le coffre de Windows (PasswordVault) ou le trousseau pour HUD ;
  · toute lecture, recherche ou écriture par les outils de fichiers dans ce dossier.

UNE GARDE PARTIELLE, PAS UNE FRONTIÈRE (même avis, c.3) : un processus du même compte peut
toujours lire le coffre. Elle rend la tentative visible et refusée ; elle ne remplace ni
la portée du jeton (un seul dépôt privé) ni sa révocation.
"""
import json
import os
import re
import sys

FIN = (" Le dépôt de sauvegarde et le coffre de HUD sont hors d'atteinte des agents "
       "(avis de sécurité, 27/12/2026) : la sauvegarde se prépare et s'envoie depuis l'onglet "
       "Sauvegarde de HUD. Ne contourne pas cette garde ; si tu en as besoin, dis-le à l'humain.")

INDICES = ("agent-cockpit", "cockpit_home", "git-identifiant", "hud/github", "hud\\\\github",
           "passwordvault", "find-generic-password", "find-internet-password", "cmdkey")

OUTILS_FICHIERS = {"Read": "file_path", "Edit": "file_path", "Write": "file_path", "MultiEdit": "file_path",
                   "NotebookEdit": "notebook_path", "Grep": "path", "Glob": "path"}


def _norme(texte):
    return (texte or "").replace("\\\\", "/").replace("\\", "/").lower()


def dossiers(env=None):
    """Les dossiers de sauvegarde de HUD à protéger, normalisés (minuscules, barres droites)."""
    env = os.environ if env is None else env
    maison = env.get("USERPROFILE") or env.get("HOME") or os.path.expanduser("~")
    vus = [os.path.join(maison, ".agent-cockpit", "sauvegarde")]
    if env.get("COCKPIT_HOME"):
        vus.append(os.path.join(env["COCKPIT_HOME"], "sauvegarde"))
    return [_norme(os.path.abspath(v)).rstrip("/") for v in vus]


def _dans(chemin, cwd, env):
    if not isinstance(chemin, str) or not chemin:
        return False
    p = chemin if os.path.isabs(chemin) else os.path.join(cwd or os.getcwd(), chemin)
    n = _norme(os.path.abspath(os.path.expanduser(p)))
    if "/.agent-cockpit/sauvegarde/" in n + "/":
        return True
    return any(n == d or n.startswith(d + "/") for d in dossiers(env))


def _commande(cmd, env):
    """Le motif d'un refus pour une commande, ou None."""
    t = _norme(cmd)
    if "git-identifiant" in t:
        return "l'assistant d'identification git de HUD (`git-identifiant.ps1`) ne se lance ni ne se lit"
    if re.search(r"hud/github-(jeton|app)", t):
        return "les entrées du coffre de HUD ne se nomment pas dans une commande"
    if "passwordvault" in t:
        return "le coffre de Windows (PasswordVault) ne se lit pas par une commande d'agent"
    if re.search(r"\bcmdkey\b", t) and re.search(r"\bhud\b", t):
        return "le coffre de Windows ne se lit pas pour HUD"
    if re.search(r"find-(generic|internet)-password", t) and re.search(r"\bhud\b", t):
        return "le trousseau ne se lit pas pour HUD"
    sauvegarde = re.search(r"\bsauvegarde\b", t)
    if sauvegarde and (".agent-cockpit" in t or "cockpit_home" in t):
        return "le dossier de sauvegarde de HUD ne se touche pas par une commande (git compris)"
    if sauvegarde and any(d in t for d in dossiers(env)):
        return "le dossier de sauvegarde de HUD ne se touche pas par une commande (git compris)"
    return None


def juge(d, env=None):
    """Le motif du refus (`str`), ou None."""
    if not isinstance(d, dict):
        return None
    outil = d.get("tool_name")
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    if outil in ("Bash", "PowerShell"):
        cmd = ti.get("command")
        raison = _commande(cmd, env) if isinstance(cmd, str) else None
    elif outil in OUTILS_FICHIERS:
        chemin = ti.get(OUTILS_FICHIERS[outil])
        raison = None
        if _dans(chemin, d.get("cwd"), env):
            raison = "le dossier de sauvegarde de HUD ne se lit ni ne s'écrit par un outil d'agent"
        elif outil == "Glob" and isinstance(ti.get("pattern"), str) and "/.agent-cockpit/sauvegarde" in _norme(ti["pattern"]):
            raison = "le dossier de sauvegarde de HUD ne se parcourt pas"
    else:
        return None
    return None if raison is None else "coffre de l'application : %s.%s" % (raison, FIN)


def main(entree, outils=None):
    """Écrit le refus et rend True si la charge vise le coffre de l'application."""
    bas = _norme(entree)
    if not any(m.replace("\\\\", "/") in bas for m in INDICES) and not any(d in bas for d in dossiers()):
        return False
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return False
    if outils is not None and (not isinstance(d, dict) or d.get("tool_name") not in outils):
        return False
    motif = juge(d)
    if motif is None:
        return False
    sys.stdout.write(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": motif,
    }}, ensure_ascii=False) + "\n")
    return True
