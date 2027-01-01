# -*- coding: utf-8 -*-
"""Report automatique des todos d'une équipe vers le `plan.md` du responsable.

Sans tour d'agent, sans coût en jetons, sans garde bloquante :
- quand un agent marque `[x]` dans son `todo.md` une tâche dont le numéro
  d'étape figure en tête (`6.24`, `**6.24**`, `N3.1`, `C12`, `PA.1`, `4d`),
  la case `[ ]` ou `[>]` de même numéro passe à `[~]` dans le `plan.md` d'un
  pair et sa ligne `> maj : ...` est redatée ;
- jamais depuis `[~]` (souvent « en cours ou partiel » chez les agents) ;
- jamais `[x]` (la vérification reste au responsable du plan) ;
- ne touche jamais une case `[!]` (blocage), `[~]` ou `[x]` du plan ;
- une étape à plusieurs agents (`(A, B)`) attend qu'ils l'aient tous marquée `[x]` ;
- un numéro inconnu ou voisin (`1.1` contre `1.14`, `4` contre `4d`) ne touche rien.
"""
import datetime
import os
import re
import sys
import tempfile

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

# Identifiant d'étape :
#   - lettres + chiffres (ex. C12, N3.1, O0.2, PA.1)
#   - chiffres avec point ou suffixe lettre (ex. 6.24, 1.1, 1.14, 4d)
_ID = r"(?:[A-Za-z]{1,3}\.?\d+[A-Za-z]?(?:\.\d+[A-Za-z]?)*|\d+\.\d+[A-Za-z]?(?:\.\d+[A-Za-z]?)*|\d+[A-Za-z])"

# Ligne de todo marquée [x] uniquement ([~] = en cours ou partiel, ignoré)
_TODO_MARQUEE = re.compile(r"^\s*-\s*\[([xX])\]\s+(.*)$")
# Préfixes courants d'une tâche dans le harnais (!haut, @user, ?constat, etc.)
_TAGS_TETE = re.compile(r"^(?:(?:![A-Za-zÀ-ÿ0-9_-]+|@[A-Za-zÀ-ÿ0-9_-]+|\?[A-Za-zÀ-ÿ0-9_-]+)\s+)+")
# Numéro en tête de libellé (gras/code toléré), suivi d'un séparateur net (jamais chiffre, lettre, point ou slash)
_NUM_TETE = re.compile(
    r"^(?:\*\*|__|`)?(" + _ID + r")(?:\*\*|__|`)?(?![0-9A-Za-z./])"
)

# Ligne d'étape dans plan.md : `- [ ] 6.24 (OPS, PO) Libellé`
_PLAN_ETAPE = re.compile(
    r"^(\s*-\s*)\[([^\]])\](\s+(?:\*\*|__|`)?(" + _ID + r")(?:\*\*|__|`)?\s*\(([^)]+)\)(?:.*))$"
)
_MAJ_LIGNE = re.compile(r"^(>\s*maj\s*:\s*).*$", re.IGNORECASE)


def _dossier_agents(depart):
    """Trouve le dossier `agents/` de l'équipe à partir d'un chemin quelconque dedans."""
    if not depart:
        return None
    try:
        cur = os.path.abspath(depart)
    except OSError:
        return None
    if os.path.isfile(cur):
        cur = os.path.dirname(cur)
    for _ in range(8):
        if os.path.basename(cur) == "agents" and os.path.isdir(cur):
            return cur
        cand = os.path.join(cur, "agents")
        if os.path.isdir(cand):
            return cand
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def _todo_de(dossier_agent):
    """Chemin du `todo.md` d'un dossier d'agent (forme équipe ou `brain/mind/`)."""
    for rel in ("todo.md", os.path.join("mind", "todo.md"), os.path.join("brain", "mind", "todo.md")):
        p = os.path.join(dossier_agent, rel)
        if os.path.isfile(p):
            return p
    return None


def numeros_marques(texte):
    """Ensemble des numéros d'étape (en majuscules) marqués `[x]` en tête de tâche."""
    faits = set()
    for ligne in texte.splitlines():
        m = _TODO_MARQUEE.match(ligne)
        if not m:
            continue
        reste = _TAGS_TETE.sub("", m.group(2).strip()).lstrip()
        nm = _NUM_TETE.match(reste)
        if nm:
            faits.add(nm.group(1).upper())
    return faits


def _collecte_agents(dossier_agents):
    """Construit `(marques_par_nom, plans)` depuis tous les sous-dossiers de `agents/`."""
    dossiers = []
    try:
        for nom in sorted(os.listdir(dossier_agents)):
            if nom.startswith("."):
                continue
            chemin = os.path.join(dossier_agents, nom)
            if os.path.isdir(chemin):
                dossiers.append((nom, chemin))
    except OSError:
        return {}, []

    # Compte les noms courts (dernier mot) pour éviter toute ambiguïté
    courts = {}
    for nom, _ in dossiers:
        court = nom.split()[-1].lower()
        courts[court] = courts.get(court, 0) + 1

    marques = {}
    plans = []
    for nom, chemin in dossiers:
        plan = os.path.join(chemin, "plan.md")
        if os.path.isfile(plan):
            plans.append(plan)
        todo = _todo_de(chemin)
        if not todo:
            continue
        try:
            with open(todo, encoding="utf-8", errors="replace") as f:
                texte = f.read()
        except OSError:
            continue
        nums = numeros_marques(texte)
        marques[nom.lower()] = nums
        court = nom.split()[-1].lower()
        if courts.get(court) == 1:
            marques[court] = nums
    return marques, plans


def applique_au_texte(texte, marques_par_nom, horodatage=None):
    """Calcule `(nouveau_texte, etapes_reportees)` sans effet de bord.

    Ne passe jamais à `[x]`, ne recule jamais `[~]` ou `[x]`, attend tous les
    agents listés entre parenthèses.
    """
    lignes = texte.splitlines(True)
    reportees = []
    sortie = []
    for ligne in lignes:
        fin = "\n" if ligne.endswith("\n") else ""
        corps = ligne[:-1] if fin else ligne
        m = _PLAN_ETAPE.match(corps)
        if m:
            prefixe, case, suite, num, agents_brut = m.groups()
            if case in (" ", ">"):
                agents = [a.strip().lower() for a in agents_brut.split(",") if a.strip()]
                cle = num.upper()
                if agents and all(a in marques_par_nom and cle in marques_par_nom[a] for a in agents):
                    corps = "%s[~]%s" % (prefixe, suite)
                    reportees.append(num)
        sortie.append(corps + fin)

    if not reportees:
        return texte, []

    if horodatage is None:
        horodatage = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    final = []
    maj_fait = False
    for ligne in sortie:
        if not maj_fait:
            fin = "\n" if ligne.endswith("\n") else ""
            corps = ligne[:-1] if fin else ligne
            mm = _MAJ_LIGNE.match(corps)
            if mm:
                ligne = "%s%s%s" % (mm.group(1), horodatage, fin)
                maj_fait = True
        final.append(ligne)
    return "".join(final), reportees


def _ecrit_atomique(chemin, contenu):
    dossier = os.path.dirname(os.path.abspath(chemin))
    fd, tmp = tempfile.mkstemp(prefix=".plan-", suffix=".tmp", dir=dossier)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(contenu)
        os.replace(tmp, chemin)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def synchronise(depart=None, horodatage=None):
    """Synchronise les `plan.md` de l'équipe de `depart`. Rend `{plan: [numéros]}`."""
    dossier = _dossier_agents(depart or os.getcwd())
    if not dossier:
        return {}
    marques, plans = _collecte_agents(dossier)
    if not plans or not marques:
        return {}

    changements = {}
    for plan in plans:
        verrou = plan + ".lock"
        f_lock = None
        try:
            if fcntl is not None:
                f_lock = open(verrou, "w", encoding="utf-8")
                fcntl.flock(f_lock.fileno(), fcntl.LOCK_EX)
            with open(plan, encoding="utf-8", errors="replace") as f:
                texte = f.read()
            nouveau, rep = applique_au_texte(texte, marques, horodatage=horodatage)
            if rep and nouveau != texte:
                _ecrit_atomique(plan, nouveau)
                changements[plan] = rep
        except OSError:
            continue
        finally:
            if f_lock is not None:
                try:
                    fcntl.flock(f_lock.fileno(), fcntl.LOCK_UN)
                    f_lock.close()
                except OSError:
                    pass
                try:
                    os.unlink(verrou)
                except OSError:
                    pass
    return changements


def main(args):
    """CLI : `harnais report-plan [dossier]`."""
    cible = args[0] if args else os.getcwd()
    res = synchronise(cible)
    if not res:
        sys.stdout.write("report-plan : rien à reporter.\n")
        return 0
    for plan, nums in res.items():
        sys.stdout.write("report-plan : %s → [~] %s\n" % (plan, ", ".join(nums)))
    return 0
