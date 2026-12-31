# -*- coding: utf-8 -*-
"""ORDRE DE PRIORITÉ UNIQUE — briefing + garde Stop sans contredire N° 1 (N° 4).

Lit `fact/priorites.md` (ou `HARNAIS_PRIORITES_FICHIER`) quand il existe :
  ## <Agent>
  1. [>] Titre priorité 1
  2. [ ] Titre priorité 2

  · Au briefing (`ligne_briefing`) : récite `priorite: #1 <titre>` (ou `#1 … (en attente) -> #2 …`).
  · En fin de tour (`garde_stop`) : rappelle l'ordre SI ET SEULEMENT SI la priorité #1
    est active (NI `[~]`, NI `(en attente)`), que la todo travaille `[>]` sur une autre
    priorité (#2+), et que le message n'évoque ni une attente de #1 ni une panne grave.
    Si #1 est en attente, AUCUN renvoi (cohérent avec N° 1).

Python 3.9+ uniquement.
"""
import os
import re

import production as P

_SECTION = re.compile(r"^##\s+(.+?)\s*$")
_ITEM = re.compile(r"^\s*(?:\d+\.|[-*])\s*(?:\[([ xX>~])\]\s*)?(.+?)\s*$")
_EN_ATTENTE = re.compile(r"\ben\s+attente\b|\battend\s+(?:la\s+ci|le\s+contr|retour|relecture)\b", re.I)
_URGENCE = re.compile(r"\b(?:panne|incident|urgent|production\s+cass|bloquant)\b", re.I)


def _fichier(depart):
    perso = (os.environ.get("HARNAIS_PRIORITES_FICHIER") or "").strip()
    if perso:
        return perso if os.path.isfile(perso) else None
    try:
        import memoire
        r = memoire.resous(depart)
        if r.fact is not None:
            p = os.path.join(r.fact, "priorites.md")
            return p if os.path.isfile(p) else None
    except Exception:
        return None
    return None


def _agent_nom(depart):
    return (os.environ.get("HARNAIS_AGENT_NOM") or P.agent_appelant(depart) or "").strip()


def liste_pour(depart):
    """Liste de `(etat, titre, en_attente)` pour cet agent, dans l'ordre, ou []."""
    chemin = _fichier(depart)
    if not chemin:
        return []
    try:
        with open(chemin, encoding="utf-8") as f:
            lignes = f.read().splitlines()
    except (OSError, ValueError):
        return []
    qui = _agent_nom(depart).lower()
    if not qui:
        return []
    dans = False
    out = []
    for l in lignes:
        m = _SECTION.match(l)
        if m:
            titre_sec = m.group(1).strip().lower()
            dans = (titre_sec == qui or qui.endswith(" " + titre_sec) or titre_sec.endswith(" " + qui))
            continue
        if not dans:
            continue
        it = _ITEM.match(l)
        if it:
            etat = (it.group(1) or " ").lower()
            if etat == "x":
                continue
            texte = it.group(2).strip()
            att = (etat == "~") or bool(_EN_ATTENTE.search(texte))
            out.append((etat, texte, att))
    return out


def ligne_briefing(depart):
    """Ligne courte à réciter au briefing, ou None."""
    items = liste_pour(depart)
    if not items:
        return None
    _, t1, att1 = items[0]
    if att1 and len(items) >= 2:
        return "priorite: #1 %s (en attente) -> #2 %s" % (t1[:70], items[1][1][:70])
    return "priorite: #1 %s" % t1[:90]


def _mots_cles(texte):
    return {w for w in re.findall(r"[a-zA-ZÀ-ÿ0-9]{4,}", (texte or "").lower())}


def garde_stop(depart, texte_todo, dernier_msg):
    """Motif de renvoi si l'agent a dérivé hors priorité #1 alors que #1 n'est pas en attente."""
    items = liste_pour(depart)
    if len(items) < 2:
        return None
    _, t1, att1 = items[0]
    if att1:
        return None  # #1 est en attente : passer à #2 est exactement ce qu'on veut (N° 1)
    if _URGENCE.search(dernier_msg or "") or _EN_ATTENTE.search(dernier_msg or ""):
        return None
    # Cherche la tâche [>] en cours dans la todo
    encours = [l for l in (texte_todo or "").splitlines() if re.match(r"^\s*-\s*\[>\]", l)]
    if not encours:
        return None
    m1 = _mots_cles(t1)
    if any(len(m1 & _mots_cles(l)) >= 2 for l in encours):
        return None
    # Vérifie si l'agent est clairement passé sur #2+
    for rang, (_, ti, _) in enumerate(items[1:], start=2):
        mi = _mots_cles(ti)
        if mi and any(len(mi & _mots_cles(l)) >= 2 for l in encours):
            return (
                "priorites : ta tâche en cours porte sur la priorité #%d (« %s ») alors que la "
                "priorité #1 (« %s ») n'est pas marquée en attente. Reviens sur #1, ou marque #1 "
                "en attente (`[~]`) si un contrôle ou un pair la bloque."
                % (rang, ti[:60], t1[:60])
            )
    return None
