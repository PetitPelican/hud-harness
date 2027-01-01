# -*- coding: utf-8 -*-
"""L'ACCUSÉ DE RÉCEPTION ENTRE AGENTS — hook PreToolUse (SendMessage, send_message de HUD).

Relevé du CTO, 22/12/2026 (équipes QA / PO / OPS) : un message à un autre agent
réveille son destinataire pour un tour complet ; s'il répond, ou si son rapport
revient à l'expéditeur, c'est un tour de plus. Un « merci, bien reçu » coûte donc
deux tours et n'apporte rien. Aucune règle ne l'interdisait ; une consigne ne
part pas toujours. La garde le refuse au moment de l'envoi, et dit où écrire à la
place : le carnet, la todo ou un fichier, qui se lisent sans réveiller personne.

CE QUI EST REFUSÉ : un message court (300 caractères au plus), sans « ? », dont il
ne reste presque rien une fois retirés les mots de remerciement, d'accord et de
politesse (« Merci, bien reçu », « OK, c'est noté », « Pris en compte »).

CE QUI PASSE : tout le reste — une action (« OK, lance le déploiement sur dev »),
une question, un fait qui change quelque chose (« Reçu. Le contrôle échoue sur… »),
un accusé envoyé « pour info » par HUD (`information: true` : il attend le tour
suivant du destinataire sans en ouvrir un), les autres outils. **fail-open** sur une entrée illisible : le message part.
"""
import json
import os
import re
import shlex
import sys

OUTILS = ("SendMessage", "mcp__cockpit__send_message")
LONGUEUR = 300
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)

_RELECTURE = re.compile(
    r"(?i)\b([àa]\s+relire|pour\s+relecture|demande\s+de\s+relecture|peux[- ]tu\s+relire"
    r"|relis\b|relecture\s+(demand[eé]e|pr[eê]te|requise|svp|de\s+la)"
    r"|pr[eê]te?\s+(pour|[àa])\s+(la\s+)?(relecture|v[eé]rif\w*|revue)"
    r"|[àa]\s+v[eé]rifier)\b"
)
_BLOCAGE = re.compile(
    r"(?i)\b(bloqu[eéè]e?s?|blocage|bloque(?:nt)?|coinc[eé]e?s?|impossible"
    r"|panne|incident|urgent|urgence|cass[eé]e?s?|bloquante?s?)\b"
)

# Les mots d'un accusé : remerciement, accord, réception.
_ACCUSE = set("""
merci mercis reçu recu reçus noté note notée notés notées ok okay d'accord daccord accord
parfait super top nickel génial entendu compris pris compte bien beaucoup vu lu bravo
impeccable excellent cool thanks thank you got it ack noted received great perfect
""".split())
# Les mots de liaison et de politesse qui les entourent.
_LIEN = set("""
je j'ai j'en c'est ce est de d' du des le la les l' un une ton ta tes mon ma mes votre vos
retour message côté rien à a ajouter pour ça cela tout toi vous et en effet bon oui très
mille encore ici m'en occupe of the for that
""".split())


def _message(d):
    if not isinstance(d, dict) or d.get("tool_name") not in OUTILS:
        return None
    ti = d.get("tool_input")
    if not isinstance(ti, dict):
        return None
    m = ti.get("message")
    return m if isinstance(m, str) else None


def est_accuse(texte):
    t = texte.strip()
    if not t or len(t) > LONGUEUR or "?" in t:
        return False
    mots = re.findall(r"[\w’']+", t.lower().replace("’", "'"))
    reste = [m for m in mots if m not in _ACCUSE and m not in _LIEN]
    return len(reste) <= 1 and any(m in _ACCUSE for m in mots)


def _trouve_rules(depart):
    base = depart or os.getcwd()
    try:
        import memoire
        res = memoire.resous(base)
        if res and res.fact:
            p = os.path.join(res.fact, "rules.md")
            if os.path.isfile(p):
                return p
    except OSError:
        pass
    try:
        cur = os.path.abspath(base)
    except OSError:
        return None
    for _ in range(8):
        for rel in (os.path.join("fact", "rules.md"), os.path.join("brain", "fact", "rules.md")):
            p = os.path.join(cur, rel)
            if os.path.isfile(p):
                return p
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def _relecteurs_carnet(depart):
    """Liste des relecteurs (en minuscules) déclarés par `relecture-par-carnet:` dans `fact/rules.md`."""
    rules = _trouve_rules(depart)
    if not rules:
        return []
    try:
        with open(rules, encoding="utf-8", errors="replace") as f:
            lignes = f.read().splitlines()
    except OSError:
        return []
    if not lignes or lignes[0].strip() != "---":
        return []
    for l in lignes[1:60]:
        if l.strip() == "---":
            break
        m = re.match(r"^\s*relecture-par-carnet\s*:\s*(.+?)\s*$", l, re.I)
        if m:
            val = m.group(1).strip()
            if val.lower() in ("non", "no", "false", "0", ""):
                return []
            return [x.strip().lower() for x in val.split(",") if x.strip()]
    return []


def _cible_relecteur(dest, relecteurs):
    if not relecteurs:
        return False
    if any(r in ("*", "oui", "true", "1") for r in relecteurs):
        return True
    if not dest or _UUID.match(dest.strip()):
        return True
    d = dest.strip().lower()
    court = d.split()[-1] if d.split() else d
    return d in relecteurs or court in relecteurs


def est_relecture_seule(texte):
    """Vrai si le message demande une relecture sans signaler de blocage."""
    if not isinstance(texte, str) or not texte.strip():
        return False
    if _BLOCAGE.search(texte):
        return False
    return bool(_RELECTURE.search(texte))


def _extrait_harnais_dis(cmd):
    """`(dest, message)` si `cmd` lance `harnais dis <dest> <msg>`, sinon `(None, None)`."""
    if not isinstance(cmd, str) or "dis" not in cmd:
        return None, None
    try:
        jetons = shlex.split(cmd)
    except ValueError:
        return None, None
    for i, j in enumerate(jetons):
        base = os.path.basename(j)
        if base in ("harnais", "harnais.cmd") and i + 3 < len(jetons) and jetons[i + 1] == "dis":
            return jetons[i + 2], " ".join(jetons[i + 3:])
    return None, None


def _pour_info(d):
    """HUD : `information: true` part avec le tour suivant du destinataire, sans en
    ouvrir un (décision de l'humain, 22/12/2026 : c'est ainsi qu'un accusé se dit)."""
    return d.get("tool_name") == "mcp__cockpit__send_message" and d["tool_input"].get("information") is True


def _motif_relecture(m, relecteurs):
    cible = relecteurs[0].upper() if relecteurs and relecteurs[0] not in ("*", "oui", "true", "1") else "QA"
    return (
        "relecture-par-carnet : « %s » demande une relecture par message direct, ce qui "
        "réveille %s hors de son tour en lot.\n\n"
        "N'envoie pas de message : écris une ligne au carnet d'équipe (`↗ %s : <n°> à relire`) "
        "et passe à la tâche suivante. Envoie un message direct seulement si tout est bloqué "
        "(et précise-le dans le message)."
        % (" ".join(m.split())[:120], cible, cible)
    )


def juge(d):
    """Le motif du refus (`str`), ou None pour laisser passer."""
    if not isinstance(d, dict):
        return None
    outil = d.get("tool_name")
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    depart = d.get("cwd") or os.getcwd()

    if outil == "Bash":
        dest, msg = _extrait_harnais_dis(ti.get("command"))
        if msg is None:
            return None
        relecteurs = _relecteurs_carnet(depart)
        if _cible_relecteur(dest, relecteurs) and est_relecture_seule(msg):
            return _motif_relecture(msg, relecteurs)
        return None

    m = _message(d)
    if m is None or _pour_info(d):
        return None
    if est_accuse(m):
        hud = outil == "mcp__cockpit__send_message"
        return (
            "accusé : « %s » n'est qu'un accusé de réception. Envoyé, il réveille l'agent pour un "
            "tour complet, puis son rapport te revient : deux tours pour rien (relevé du CTO, "
            "22/12/2026).\n\n"
            "N'envoie rien. Si tu as quelque chose à garder, écris-le là où il se lit sans réveil : "
            "le carnet d'équipe (`↗ agent : quoi` sous la tâche cochée), ta todo ou un fichier du "
            "dossier partagé. Un message ne part que pour une action à faire ou une question qui "
            "bloque, et il dit ce qu'il attend.%s"
            % (" ".join(m.split())[:120],
               "\n\nS'il doit quand même partir (l'accusé du rapport d'une fille), envoie-le "
               "« pour info » : `information: true`, il attendra le tour suivant du destinataire "
               "sans en ouvrir un." if hud else ""))
    relecteurs = _relecteurs_carnet(depart)
    dest = ti.get("to") if isinstance(ti.get("to"), str) else ""
    if _cible_relecteur(dest, relecteurs) and est_relecture_seule(m):
        return _motif_relecture(m, relecteurs)
    return None


def main(entree):
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    motif = juge(d)
    if motif is not None:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": motif,
        }}, ensure_ascii=False) + "\n")
