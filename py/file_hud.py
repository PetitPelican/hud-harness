# -*- coding: utf-8 -*-
"""CE QUI ATTEND DANS LA FILE HUD (demande de l'humain, 25/12/2026).

HUD retient les messages et n'en livre qu'un quand l'agent est libre : l'agent
concluait et proposait de pousser alors que la suite attendait. HUD écrit
`~/.agent-cockpit/files/<session>.json` — {"paused": bool, "messages": [débuts]} —
à chaque changement, et le supprime quand la file est vide.

Dit au message reçu, et en fin de tour, une relance par tour, file en pause
comprise. L'humain : « qu'en fin de tour il sache si il lui reste de choses à
faire avant de pousser par exemple ». Donc renvoyé dans deux cas : une demande
qu'il ne connaît pas encore, ou une fin qui conclut ou propose de pousser. Une fin
qui dit ce qui est fait et ce qui reste passe (29/12/2026 : elle était renvoyée
aussi). Les débuts de message sont cités : ils ne sont pas encore livrés, ce ne
sont pas des ordres. fail-open.

PENDANT LE TOUR AUSSI (29/12/2026). Un tour de 35 minutes, des messages en attente
depuis la cinquième : rien ne le disait, et l'agent est allé les lire dans la base de
HUD. Une demande neuve se dit après un outil, une seule fois, si la file n'est pas en
pause. Porté par les crochets `journal` (Bash, PowerShell) et `usage` (Read) : un
crochet de plus coûterait un démarrage de Python à chaque outil.
"""
import json
import os
import re
import time

import socle

MONTRES, LONG, TAILLE = 3, 100, 65536
_SID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
_LIVRER = r"(?:pousser?|publier?|livrer?|d[ée]ployer?)\b"
# Une fin qui conclut, ou qui propose de pousser. « Reste : publier » n'en est pas une.
_CONCLUT = re.compile(
    r"\btout\s+est\s+(?:fini|termin[ée]|fait|boucl[ée]|pr[êe]t)\b"
    r"|\bc['’]est\s+(?:fini|termin[ée]|boucl[ée])\b"
    r"|\b(?:plus\s+rien|rien\s+d['’]autre|rien)\s+[àa]\s+faire\b|\bil\s+ne\s+reste\s+(?:plus\s+)?rien\b"
    r"|\bpr[êe]te?s?\s+[àa]\s+(?:[êe]tre\s+)?(?:pouss|publi|livr|d[ée]ploy)"
    r"|\b(?:je|on|tu)\s+peu[xt]\s+" + _LIVRER +
    r"|\b(?:je|on)\s+" + _LIVRER + r"(?:[^?\n.]|\.(?=\d)){0,120}\?", re.I)


def lis(sid):
    """(en_pause, [messages]) pour cette conversation, ou None."""
    if not isinstance(sid, str) or not _SID.match(sid):
        return None
    p = os.path.join(socle.maison(), ".agent-cockpit", "files", sid + ".json")
    try:
        with open(p, encoding="utf-8") as h:
            d = json.loads(h.read(TAILLE))
    except (OSError, ValueError, RecursionError):
        return None
    m = d.get("messages") if isinstance(d, dict) else None
    if not isinstance(m, list):
        return None
    m = [" ".join(x.split())[:LONG] for x in m if isinstance(x, str) and x.strip()]
    return (d.get("paused") is True, m) if m else None


def ligne(sid):
    """La ligne à dire à l'agent, ou None."""
    f = lis(sid)
    if f is None:
        return None
    pause, m = f
    debuts = " · ".join("« %s »" % x for x in m[:MONTRES])
    return ("file HUD : %d message(s) de l'humain pas encore livré(s)%s, débuts : %s. Ne les traite "
            "pas avant leur arrivée ; tant qu'il en reste, ne conclus pas et ne propose pas de pousser."
            % (len(m), " (file en pause)" if pause else "", debuts))


def en_attente(sid):
    """Vrai si rendre la main fait partir une demande de l'humain."""
    f = lis(sid)
    return f is not None and not f[0]


def _dossier():
    return os.path.join(socle.socle(), "file-hud")


def _neuves(sid, messages):
    """Celles jamais dites à cette conversation, marquées dites. La création
    exclusive du témoin départage deux crochets lancés ensemble."""
    import hashlib          # 7 ms : payées seulement quand la file n'est pas vide
    out = []
    for m in messages:
        cle = hashlib.sha256(m.encode("utf-8", "replace")).hexdigest()[:16]
        try:
            os.makedirs(_dossier(), exist_ok=True)
            with open(os.path.join(_dossier(), "%s.%s" % (sid, cle)), "x", encoding="utf-8"):
                pass
        except OSError:
            continue        # déjà dite, ou témoin impossible : jamais à chaque outil
        out.append(m)
    return out


def _purge(jours=7):
    try:
        for n in os.listdir(_dossier()):
            p = os.path.join(_dossier(), n)
            if os.path.getmtime(p) < time.time() - jours * 86400:
                os.remove(p)
    except OSError:
        pass


def au_message(sid):
    """La ligne du début de tour ; ce qu'elle dit ne se redira pas pendant le tour."""
    f = lis(sid)
    if f is None:
        return None
    _purge()
    _neuves(sid, f[1])
    return ligne(sid)


def apres_outil(entree):
    """La sortie d'un crochet PostToolUse, ou None. Sans le dossier de HUD, rien
    n'est lu."""
    if not os.path.isdir(os.path.join(socle.maison(), ".agent-cockpit", "files")):
        return None
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return None
    # Un sous-agent porte la conversation de son parent, et ne rend pas la main.
    if not isinstance(d, dict) or "agent_id" in d or "agent_type" in d:
        return None
    sid = d.get("session_id")
    f = lis(sid)
    if f is None or f[0]:
        return None
    neuves = _neuves(sid, f[1])
    if not neuves:
        return None
    return json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse", "additionalContext":
        "file HUD : %d demande(s) de l'humain attendent la fin de ton tour, dont : %s. Finis l'étape "
        "en cours, note la suite dans la todo et rends la main : elles partiront aussitôt. Ne va pas "
        "les lire ailleurs, et ne les traite pas avant leur arrivée."
        % (len(f[1]), " · ".join("« %s »" % x for x in neuves[:MONTRES]))}}, ensure_ascii=False)


def _entrees(chemin):
    """Les dernières entrées du journal de session, de la plus récente à la plus ancienne."""
    try:
        with open(chemin, "rb") as f:
            taille = os.fstat(f.fileno()).st_size
            f.seek(max(0, taille - 3000000))
            brut = f.read().decode("utf-8", "replace")
    except (OSError, ValueError, TypeError):
        return
    for l in reversed(brut.split("\n")):
        try:
            e = json.loads(l)
        except ValueError:
            continue
        if isinstance(e, dict):
            yield e


def _ouvre_un_tour(e):
    """Un message qui n'est ni un résultat d'outil, ni un renvoi de garde."""
    import attente
    p = e.get("attachment")       # arrivé PENDANT le tour, de l'humain ou d'un pair
    if isinstance(p, dict) and p.get("type") == "queued_command":
        return p.get("commandMode") == "prompt"
    if e.get("type") != "user" or e.get("isCompactSummary"):
        return False
    m = e.get("message")
    c = m.get("content") if isinstance(m, dict) else None
    if isinstance(c, list) and c and all(isinstance(x, dict) and x.get("type") == "tool_result"
                                         for x in c):
        return False
    return not attente.renvoi_de_garde(c)


def dernier_tour(chemin):
    """L'identité du dernier message qui a ouvert un tour."""
    for e in _entrees(chemin):
        if _ouvre_un_tour(e):
            return e.get("uuid")
    return None


def garde(sid, chemin, etat_dir, message):
    """Le renvoi de fin de tour, une fois par tour, ou None : une demande inconnue de
    l'agent, ou un `message` qui conclut ou propose de pousser."""
    f, l = lis(sid), ligne(sid)
    if f is None or l is None:      # HUD peut vider la file entre les deux lectures
        return None
    tour = dernier_tour(chemin) or l
    temoin = os.path.join(etat_dir, sid + ".file-hud")
    try:
        with open(temoin, encoding="utf-8") as h:
            if h.read() == tour:
                return None
    except (OSError, ValueError):
        pass
    if not _neuves(sid, f[1]) and not _CONCLUT.search(message):
        return None
    try:
        os.makedirs(etat_dir, exist_ok=True)
        with open(temoin, "w", encoding="utf-8") as h:
            h.write(tour)
    except OSError:
        return None
    return ("attente : %s\n\nAvant de rendre la main : ne dis pas que tout est fini et ne propose ni de "
            "pousser, ni de livrer, ni de publier. Redis ta fin de tour en une ou deux lignes : ce "
            "qui est fait, ce qui reste." % l)
