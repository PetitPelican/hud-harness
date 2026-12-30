# -*- coding: utf-8 -*-
"""LA TODO SE VIDE TOUTE SEULE (1.4.1).

Mesuré sur 16 agents le 30/12/2026 : 1 100 tâches ouvertes, 1 700 finies jamais
sorties, un seul agent ayant lancé le rangement. La fin de tour demandait que la
todo ait bougé : une ligne de plus suffisait, rien n'en faisait partir une.

· À L'OUVERTURE D'UNE SESSION (`tient`) : le fini part dans `todo-fait.md`, comme
  par `harnais parcours range --go` ; ce qui n'a pas bougé depuis DORT_J jours part
  dans `todo-sommeil.md`. Mot pour mot : rien n'est effacé.
· EN FIN DE TOUR (`trop`, renvoi B23) : au-delà de MAX ouvertes, une liste qui a
  encore grandi est renvoyée. Une liste déjà trop longue qui ne grandit pas passe.

« Bouger » se mesure au texte : chaque tâche est notée le jour où elle est vue
pour la première fois sous cette forme. La changer, ou changer sa case, la réveille ;
la déplacer, non. Il faut aussi que l'agent ait été ouvert VUE_J jours depuis : après
deux semaines d'absence, sa liste l'attend entière. Un chantier (section « Parcours ») dort ou veille d'un bloc, et
compte pour une tâche. Ne dorment jamais : une étape ou une tâche `[>]`, une
question à l'humain, un `?constat`, un repère `cible`.
"""
import datetime
import hashlib
import os
import re

import parcours

MAX = 15
DORT_J = 14
VUE_J = 5              # et vue autant de jours d'ouverture : une absence n'endort rien
NOM = "todo-sommeil.md"
ENTETE = ("# En sommeil\n\nTâches sans mouvement depuis %d jours. Pour en reprendre une, la remettre "
          "dans la todo.\n" % DORT_J)

MSG_B23 = (
    "attente : `{ou_todo}` compte {n} tâches ouvertes, {max} au plus, et la liste a encore grandi. "
    "Une liste que personne ne peut lire ne dit plus ce qui reste à faire.\n"
    "\n"
    "Avant de rendre la main, ramène-la à {vise} ou moins : coche ce qui est fini (vérifié, pas "
    "supposé), réunis les lignes d'un même sujet, déplace ce qui attendra dans `todo-sommeil.md`, "
    "à côté. Un chantier « Parcours » compte pour une seule tâche.\n")


def _humains():
    noms = [d.strip() for d in os.environ.get("ATTENTE_DESTINATAIRES", "user").split(",") if d.strip()]
    return re.compile(r"(?<!\S)@(?:%s)\b" % "|".join(re.escape(d) for d in noms or ["user"]), re.I)


def _unites(l):
    """Ce qui vit ou dort d'un bloc : `(début, fin, cases, texte)` — chaque chantier,
    et chaque tâche hors chantier."""
    secs = parcours.sections_parcours(l)
    blocs = list(parcours._blocs(l))
    for a, b in secs:
        while b > a + 1 and not l[b - 1].strip():
            b -= 1
        yield a, b, [c for i, _, c in blocs if a <= i < b], "\n".join(l[a:b])
    for i, j, c in blocs:
        if not any(a <= i < b for a, b in secs):
            yield i, j, [c], "\n".join(l[i:j])


def _ouverte(cases):
    return any(c not in "xX" for c in cases)


def ouvertes(texte):
    l = texte.replace("\r\n", "\n").split("\n")
    return sum(1 for _, _, cases, _ in _unites(l) if _ouverte(cases))


def _empreinte(t):
    return hashlib.sha256(re.sub(r"\s+", " ", t).strip().encode("utf-8")).hexdigest()[:16]


def endort(texte, vues, jour):
    """Rend `(reste, endormies, vues)` : la todo sans ce qui dort, les morceaux
    sortis, et le relevé `[premier jour vu, dernier jour vu, nombre de jours]` de chaque
    tâche ouverte."""
    l = texte.split("\n")
    humains = _humains()
    neuves, dort = {}, []
    for a, b, cases, bloc in _unites(l):
        if not _ouverte(cases):
            continue
        cle = _empreinte(bloc)
        auj = jour.isoformat()
        try:
            debut, dernier, nb = vues[cle]
            age = (jour - datetime.date.fromisoformat(debut)).days
            nb = int(nb) + (dernier != auj)
        except (KeyError, TypeError, ValueError):
            debut, age, nb = auj, 0, 1
        if (age >= DORT_J and nb >= VUE_J and ">" not in cases
                and not humains.search(bloc) and not parcours._GARDEE.search(bloc)):
            dort.append((a, b, bloc))
        else:
            neuves[cle] = [debut, auj, nb]
    sort = {k for a, b, _ in dort for k in range(a, b)}
    reste = "\n".join(x for k, x in enumerate(l) if k not in sort)
    if dort:
        reste = re.sub(r"\n{3,}", "\n\n", reste)
    # Les chantiers en dernier : une tâche libre écrite après un chantier en passerait
    # pour une étape.
    dort.sort(key=lambda d: (d[2].startswith("#"), d[0]))
    return reste, [t for _, _, t in dort], neuves


def _releve(todo):
    """Par todo, pas par dossier de départ : le briefing et la fin de tour ne le
    résolvent pas pareil en équipe."""
    import socle
    return os.path.join(socle.socle(), "todo", "%s.json" % parcours._cle(os.path.dirname(os.path.abspath(todo))))


def _lis_releve(todo):
    import json
    try:
        with open(_releve(todo), encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):
        return {}
    return v if isinstance(v, dict) else {}


def _ecris_releve(todo, v):
    import socle
    f = _releve(todo)
    os.makedirs(os.path.dirname(f), exist_ok=True)
    socle.ecrire_json(f, v)


def _ajoute(chemin, entete, titre, morceaux, nl):
    avant = parcours._lis(chemin).replace("\r\n", "\n") if os.path.isfile(chemin) else entete
    t = avant.rstrip("\n") + "\n\n## %s\n\n%s\n" % (titre, "\n".join(morceaux))
    parcours._ecris(chemin, t.replace("\n", nl))


def tient(todo, jour=None):
    """À l'ouverture : range le fini, endort l'immobile. Rend la ligne à dire à
    l'agent, ou None si rien n'est parti."""
    if not os.path.isfile(todo):
        return None
    jour = jour or datetime.date.today()
    brut = parcours._lis(todo)
    nl = "\r\n" if "\r\n" in brut else "\n"
    reste, faites, _ = parcours.range_todo(brut.replace("\r\n", "\n"))
    v = _lis_releve(todo)
    vues = v.get("vues") if isinstance(v.get("vues"), dict) else {}
    reste, dort, vues = endort(reste, vues, jour)
    if faites or dort:
        # LES ARCHIVES D'ABORD : une coupure entre les deux double une tâche, elle
        # n'en perd pas. Et si la todo a changé entre-temps, on la laisse.
        if parcours._lis(todo) != brut:
            return None
        dossier = os.path.dirname(todo)
        if faites:
            _ajoute(os.path.join(dossier, "todo-fait.md"),
                    "# Fait — sorti de la todo par `harnais parcours range`\n",
                    "Sorti le %s" % jour.isoformat(), faites, nl)
        if dort:
            _ajoute(os.path.join(dossier, NOM), ENTETE,
                    "Mises en sommeil le %s" % jour.isoformat(), dort, nl)
        parcours._ecris(todo, reste.replace("\n", nl))
    _ecris_releve(todo, {"format": 1, "vues": vues, "ouvertes": ouvertes(reste)})
    if not faites and not dort:
        return None
    dit = []
    if faites:
        dit.append("%d finie(s) vers `todo-fait.md`" % len(faites))
    if dort:
        dit.append("%d sans mouvement depuis %d jours vers `todo-sommeil.md`" % (len(dort), DORT_J))
    return "todo rangée à l'ouverture : %s. Relis-la avant de l'écrire." % " ; ".join(dit)


def trop(todo, texte):
    """Le nombre d'ouvertes et le but, si la liste dépasse MAX ET a grandi depuis le
    dernier relevé ; sinon None. Le relevé suit : un même excès n'est dit qu'une fois."""
    n = ouvertes(texte)
    v = _lis_releve(todo)
    base = v.get("ouvertes")
    if not isinstance(base, int) or isinstance(base, bool):
        base = n                    # jamais relevée : on part de ce qui est là
    if n != v.get("ouvertes"):
        v["format"] = 1
        v["ouvertes"] = n
        _ecris_releve(todo, v)
    return (n, max(MAX, base)) if n > MAX and n > base else None
