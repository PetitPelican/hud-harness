# -*- coding: utf-8 -*-
"""CE QUI ATTEND DANS LA FILE HUD (demande de l'humain, 25/12/2026).

HUD retient les messages et n'en livre qu'un quand l'agent est libre : l'agent
concluait et proposait de pousser alors que la suite attendait. HUD écrit
`~/.agent-cockpit/files/<session>.json` — {"paused": bool, "messages": [débuts]} —
à chaque changement, et le supprime quand la file est vide.

Dit au message reçu, et à TOUTE fin de tour (un message mis en file pendant le
tour n'était pas dans la ligne du début), une relance par tour, file en pause
comprise. L'humain : « qu'en fin de tour il sache si il lui reste de choses à
faire avant de pousser par exemple ». Les débuts de message
sont cités : ils ne sont pas encore livrés, ce ne sont pas des ordres. fail-open.
"""
import json
import os
import re

import socle

MONTRES, LONG, TAILLE = 3, 100, 65536
_SID = re.compile(r"^[A-Za-z0-9-]{8,64}$")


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


def garde(sid, chemin, etat_dir):
    """Le renvoi de fin de tour, une fois par tour, ou None."""
    l = ligne(sid)
    if l is None:
        return None
    import neuf
    tour = neuf.dernier_tour(chemin) or l
    temoin = os.path.join(etat_dir, sid + ".file-hud")
    try:
        with open(temoin, encoding="utf-8") as h:
            if h.read() == tour:
                return None
    except (OSError, ValueError):
        pass
    try:
        os.makedirs(etat_dir, exist_ok=True)
        with open(temoin, "w", encoding="utf-8") as h:
            h.write(tour)
    except OSError:
        return None
    return ("attente : %s\n\nAvant de rendre la main : ne dis pas que tout est fini et ne propose ni de "
            "pousser, ni de livrer, ni de publier. Redis ta fin de tour en une ou deux lignes : ce "
            "qui est fait, ce qui reste." % l)
