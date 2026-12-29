# -*- coding: utf-8 -*-
"""`harnais mise-a-niveau` — COMPLÉTER UN PROJET DÉJÀ AU HARNAIS, SEUL OU EN ÉQUIPE.

Ce qui manque se pose, rien ne bouge et rien ne s'écrase : la base des faits,
l'état et la todo de chaque agent lancé, le carnet d'une équipe, le paquet
déclaré dans chaque dossier de lancement. Ce qui est de trop se NOMME : un
fichier que la méthode ne prévoit pas est un jugement de contenu, il appartient
au projet.

L'ANCIENNE ORGANISATION NE SE CONVERTIT PLUS ICI (1.4.0) : `message_ancienne` dit
quelle version le fait encore.

**À blanc par défaut**, `--apply` (ou `--go`) écrit. `--atelier <dossier>` fait le
diagnostic de tous les projets et n'écrit jamais.
"""
import datetime
import json
import os
import re
import sys

import adopte
import memoire
import socle
from memoire import Forme

V = "\x1b[32m"
R = "\x1b[31m"
J = "\x1b[33m"
B = "\x1b[1m"
D = "\x1b[2m"
X = "\x1b[0m"

# Ce que `brain/` a le droit de porter à sa racine. Le reste est NOMMÉ : seul le
# projet sait où il va. `.logs/` y est légitime quand `brain/` est un dépôt à part.
DANS_BRAIN = {"fact", "mind", "workspace", "local", ".git", ".gitignore", ".gitattributes",
              ".logs", ".DS_Store"}


def _p(s=""):
    sys.stdout.write(s + "\n")


def _lis(f):
    try:
        with open(f, encoding="utf-8", newline="") as h:
            return h.read()
    except (OSError, UnicodeDecodeError):
        return None


def _ecris(f, t):
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, "w", encoding="utf-8", newline="") as h:
        h.write(t)


def _dirs(d):
    try:
        return sorted(n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n)))
    except OSError:
        return []


class Plan(object):
    def __init__(self, r, racine):
        self.forme = r.forme
        self.racine = racine
        self.fact = r.fact
        self.un_dossier_par_agent = r.forme == Forme.Equipe
        a = os.path.join(racine, "agents")
        self.agents = [n for n in _dirs(a)          # les dossiers de lancement
                       if os.path.isfile(os.path.join(a, n, "CLAUDE.md"))
                       or os.path.isdir(os.path.join(a, n, ".claude"))]
        self.equipe = bool(self.agents) or self.un_dossier_par_agent
        self.reglages = []        # [(fichier, nouveau, quoi)]
        self.poses = []           # [(chemin, quoi, contenu)]
        self.dossiers = []        # [(chemin, quoi)]
        self.bloquants = []
        self.a_relire = []

    @property
    def travail(self):
        return bool(self.reglages or self.poses or self.dossiers)

    def court(self, p):
        return adopte.court(p, self.racine)

    def lancements(self):
        return [os.path.join(self.racine, "agents", a) for a in self.agents] if self.equipe else [self.racine]


def _expert(pl):
    return any(re.search(r'"HARNAIS_PROFIL"\s*:\s*"expert"', _lis(os.path.join(d, ".claude", n)) or "")
               for d in [pl.racine] + pl.lancements() for n in ("settings.json", "settings.local.json"))


def _verifie_faits(pl):
    """UN FICHIER DE TROP DANS LES FAITS BLOQUE : les faits ne s'écrivent qu'à la
    demande, et la méthode ne sait pas à quelle question celui-là répond."""
    if pl.fact is None or not os.path.isdir(pl.fact) or _expert(pl):
        return
    autorises = socle.faits_tous()
    for n in sorted(os.listdir(pl.fact)):
        if n.endswith(".md") and n not in autorises:
            pl.bloquants.append("`%s` n'est pas un fait de la méthode (%s). Le ranger d'abord : "
                                "dans `docs/` s'il est daté, sinon dans le fait qui lui répond."
                                % (pl.court(os.path.join(pl.fact, n)), ", ".join(autorises)))


def _plan_poses(pl):
    j = os.path.join
    base = pl.racine if pl.un_dossier_par_agent else j(pl.racine, "brain")
    fact = j(base, "fact")
    mind = j(base, "agents" if pl.un_dossier_par_agent else "mind")
    nom = os.path.basename(pl.racine.rstrip("/")) or "ce projet"
    jour = datetime.date.today().strftime("%Y-%m-%d")

    def pose(p, quoi, c):
        if not os.path.exists(p):
            pl.poses.append((p, quoi, c))

    # Une fiche naît avec son premier fait (lot 3.1) : seule la base est posée.
    pose(j(fact, "base.md"), "le cap, à remplir", adopte.base_md(nom))
    if pl.equipe:
        pose(j(fact, "roles.md"), "qui tient quoi, et les zones partagées", adopte.roles_md(pl.agents))
        for a in pl.agents:
            pose(j(mind, a, "state.md"), "l'état de %s" % a, adopte.state_md(jour))
            pose(j(mind, a, "todo.md"), "ce qui attend %s" % a, adopte.TODO_MD)
        ws = j(base, "shared" if pl.un_dossier_par_agent else "workspace")
        if not os.path.isdir(ws):
            pl.dossiers.append((j(ws, ".etat"), "le carnet d'équipe"))
    else:
        pose(j(mind, "state.md"), "où on en est aujourd'hui", adopte.state_md(jour))
        pose(j(mind, "todo.md"), "ce qui attend une décision", adopte.TODO_MD)

    # LE PAQUET DÉCLARÉ DANS CHAQUE DOSSIER DE LANCEMENT — et seulement là.
    for d in pl.lancements():
        f = j(d, ".claude", "settings.json")
        t = _lis(f)
        if t and t.strip():
            try:
                json.loads(t)
            except ValueError:
                pl.bloquants.append("`%s` n'est pas du JSON valide : le réparer d'abord" % pl.court(f))
                continue
        texte, manque = adopte.reglages(f)
        if manque:
            pl.reglages.append((f, texte, ", ".join(manque)))


def _plan_relire(pl):
    j = os.path.join
    if pl.un_dossier_par_agent:
        return
    brain = j(pl.racine, "brain")
    for n in sorted(os.listdir(brain)) if os.path.isdir(brain) else []:
        if n not in DANS_BRAIN:
            pl.a_relire.append("brain/%s : hors méthode, à ranger (docs/ si c'est daté, assets/ "
                               "si c'est livré)" % n)
    if not pl.equipe:
        return
    # UN ESPRIT SANS DOSSIER DE LANCEMENT — un agent retiré, ou lancé d'ailleurs.
    for n in sorted(set(_dirs(j(brain, "mind"))) - set(pl.agents)):
        pl.a_relire.append("brain/mind/%s/ n'a pas de dossier de lancement dans agents/ : "
                           "agent retiré, ou lancé d'ailleurs ? À décider." % n)
    if os.path.isfile(j(pl.racine, ".claude", "settings.json")):
        pl.a_relire.append(".claude/settings.json à la racine : inerte en équipe (seul le "
                           "dossier de lancement est lu). Le vider ou le retirer, à la main.")


def planifie(depart):
    """`(plan, None)`, ou `(None, lignes)` quand il n'y a rien à compléter ici."""
    r = memoire.resous(depart)
    if r.forme == Forme.Ancienne:
        return None, memoire.message_ancienne(r, r.racine or depart)
    if r.forme == Forme.Ambigue:
        return None, ["Ce projet porte `brain/` ET `%s/`, l'ancienne organisation : aucune n'est servie."
                      % adopte.court(r.projet, r.racine),
                      "Comparer les deux, retirer l'ancienne, puis relancer."]
    if r.racine is None:
        return None, ["aucun dépôt git au-dessus de %s" % depart]
    if r.forme == Forme.SansMemoire:
        return None, ["aucune mémoire : c'est `harnais adopte` qui pose le harnais"]
    pl = Plan(r, r.projet if r.forme == Forme.Equipe else r.racine)
    _verifie_faits(pl)
    _plan_poses(pl)
    _plan_relire(pl)
    return pl, None


def applique(pl):
    """Rend la liste des écarts d'après (vide = tenu)."""
    jour = datetime.date.today().strftime("%Y%m%d")
    for f, neuf, _q in pl.reglages:
        copie = "%s.avant-mise-a-niveau-%s" % (f, jour)
        if os.path.exists(f) and not os.path.exists(copie):
            with open(f, "rb") as a, open(copie, "wb") as b:
                b.write(a.read())
        _ecris(f, neuf)
    for p, _q, c in pl.poses:
        if not os.path.exists(p):
            _ecris(p, c)
    for d, _q in pl.dossiers:
        os.makedirs(d, exist_ok=True)

    # LES ASSERTIONS D'APRÈS, dans la même exécution.
    apres = memoire.resous(pl.racine)
    if apres.forme != pl.forme:
        return ["le résolveur, relancé, dit `%s` et non `%s`"
                % (memoire.forme_mot(apres.forme), memoire.forme_mot(pl.forme))]
    return [] if os.path.isfile(os.path.join(apres.fact, "base.md")) else ["la base des faits manque encore"]


def _affiche(pl):
    _p("  %-16s %s%s" % ("forme", memoire.forme_mot(pl.forme),
                         "  ·  équipe : " + ", ".join(pl.agents) if pl.equipe else "  ·  un agent"))
    for titre, note, lignes in (
            ("RÉGLAGES COMPLÉTÉS", "copie gardée à côté", [(f, q) for f, _n, q in pl.reglages]),
            ("À POSER", "jamais par-dessus un fichier",
             [(p, q) for p, q, _c in pl.poses] + pl.dossiers)):
        if lignes:
            _p("\n  %s%s (%d)%s %s— %s%s" % (B, titre, len(lignes), X, D, note, X))
            for p, q in lignes:
                _p("    %-40s %s%s%s" % (pl.court(p), D, q, X))
    if pl.a_relire:
        _p("\n  %sÀ RELIRE (%d)%s %s— rien n'y est touché : c'est du contenu%s" % (B, len(pl.a_relire), X, D, X))
        for x in pl.a_relire:
            _p("    · %s" % x)
    if pl.bloquants:
        _p("\n  %sBLOQUÉ — %d raison(s), rien ne sera écrit tant qu'elles tiennent :%s" % (R, len(pl.bloquants), X))
        for x in pl.bloquants:
            _p("    · %s" % x)


def _atelier(dossier):
    _p("\n  %sMISE À NIVEAU — DIAGNOSTIC DE L'ATELIER%s   %s%s%s" % (B, X, D, dossier, X))
    _p("  %s(rien n'est écrit ; chaque projet se complète seul)%s\n" % (D, X))
    _p("  %-24s %-12s %5s %5s %5s %5s" % ("projet", "forme", "régl.", "pose", "relir", "BLOQ"))
    a_faire = 0
    for n in sorted(os.listdir(dossier)):
        d = os.path.join(dossier, n)
        if not os.path.isdir(os.path.join(d, ".git")):
            continue
        pl, m = planifie(d)
        if pl is None:
            a_faire += memoire.resous(d).forme in (Forme.Ancienne, Forme.Ambigue)
            _p("  %-24s %s%s%s" % (n[:24], D, m[0], X))
            continue
        a_faire += bool(pl.travail or pl.bloquants)
        _p("  %-24s %-12s %5d %5d %5d %s%5d%s" % (
            n[:24], memoire.forme_mot(pl.forme), len(pl.reglages), len(pl.poses) + len(pl.dossiers),
            len(pl.a_relire), R if pl.bloquants else "", len(pl.bloquants), X if pl.bloquants else ""))
    _p("\n  %d projet(s) à reprendre. Le détail : `harnais mise-a-niveau <projet>`." % a_faire)
    return 0


def main(args):
    if "--atelier" in args:
        i = args.index("--atelier")
        d = args[i + 1] if i + 1 < len(args) else os.getcwd()
        return _atelier(os.path.abspath(os.path.expanduser(d)))
    depart = next((a for a in args if not a.startswith("--")), None) or os.getcwd()
    pl, m = planifie(depart)
    _p("\n  %sMISE À NIVEAU%s   %s%s%s" % (B, X, D, pl.racine if pl else depart, X))
    if pl is None:
        for l in m:
            _p("  %s%s%s" % (J, l, X))
        return 2 if memoire.resous(depart).forme in (Forme.Ancienne, Forme.Ambigue) else 1
    _affiche(pl)
    if pl.bloquants:
        _p("\n  %sRien n'a été écrit.%s" % (J, X))
        return 2
    if not pl.travail:
        _p("\n  %sDéjà à niveau.%s %s" % (V, X, "Reste à relire ce qui est nommé ci-dessus." if pl.a_relire else ""))
        return 0
    if "--apply" not in args and "--go" not in args:
        _p("\n  %sRien n'a été écrit.%s Relance avec %s--apply%s pour agir." % (J, X, B, X))
        return 0
    mal = applique(pl)
    _p()
    if mal:
        _p("  %s⚠ %d assertion(s) d'après ONT ÉCHOUÉ :%s" % (R, len(mal), X))
        for x in mal:
            _p("    · %s" % x)
        return 2
    _p("  %s✓ Fait.%s Relancer les agents un par un, puis `harnais equipe-vue --racine <atelier> "
       "--projet %s`." % (V, X, os.path.basename(pl.racine)))
    return 0
