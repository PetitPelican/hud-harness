# -*- coding: utf-8 -*-
"""MONTER UN ATELIER sur une machine neuve — pas un projet, la couche au-dessus.

    <racine>/CLAUDE.md      la MÉTHODE, héritée par tout agent d'un sous-dossier
    <racine>/<cto>/         le poste du CTO, harnais posé, dépôt git

REMPLACE `agentic-init.py` LE 11/09/2026, ET CE N'EST PAS UN PORTAGE. Le
script ne tournait plus nulle part : il exigeait d'être lancé depuis un
clone du starter et déléguait à `agentic-upgrade.py`, retiré depuis que
`harnais adopte` pose un projet en un geste. Livré par le paquet, il
s'arrêtait à la première ligne (« Ce script doit vivre dans un clone du
starter »). On garde donc ce qu'il FAISAIT — deux fichiers de rôle, puis
le harnais sur le poste du CTO — et on délègue la seconde moitié à
`adopte`, au lieu d'en écrire une seconde copie.

POURQUOI LE SOCLE NE « PRÉVAUT » PAS. Un `CLAUDE.md` parent n'écrase pas
celui d'un projet : les deux sont lus, le plus précis l'emporte. Le socle
porte l'invariant, le projet ajoute son rôle par-dessus.

**À blanc par défaut.** `--go` pour écrire. Rien n'est jamais écrasé.

POUR UNE APPLICATION (30/12/2026). `--sans-poste` n'écrit rien hors de la racine : la
fiche de la machine (`~/.claude/CLAUDE.md`) est lue par toutes les sessions de la
personne, on ne la pose pas à son insu. `--json` rend une seule ligne : ce qui est
posé, déjà là, ou manqué. Le code de sortie est relu SUR LE DISQUE, avec ou sans
`--json` : 0 tout y est, 1 il manque quelque chose, 2 demande refusée.

Les gabarits se lisent à l'appel, dans `skills/agentic-init/templates/` du paquet.
"""
import contextlib
import io
import json
import os
import sys

import adopte

FORMAT = 1


def _gabarit(nom):
    ici = os.path.dirname(os.path.abspath(__file__))
    chemin = os.path.join(os.path.dirname(ici), "skills", "agentic-init", "templates", nom)
    # `newline=""` : aucun saut de ligne n'est traduit, le fichier se pose tel qu'il est.
    with open(chemin, encoding="utf-8", newline="") as f:
        return f.read()


def valeur(args, cle):
    it = iter(args)
    for a in it:
        if a == cle:
            return next(it, None)
        if a.startswith(cle + "="):
            return a[len(cle) + 1:]
    return None


def developpe(p):
    maison = os.environ.get("HOME")
    if maison is None:
        maison = os.environ.get("USERPROFILE")
    if p == "~" and maison is not None:
        return maison
    if p.startswith("~/") and maison is not None:
        return os.path.join(maison, p[2:])
    return p


def pose(texte, dst, go, faits, ignores, echecs):
    """Pose un gabarit, jamais par-dessus un fichier existant. Rend ce qui a été
    fait ou ignoré, pour le rapport."""
    if os.path.exists(dst):
        ignores.append("Existe déjà, non écrasé : %s" % dst)
        return
    faits.append("Créer %s" % dst)
    if go:
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "w", encoding="utf-8", newline="") as f:
                f.write(texte)
        except OSError as e:
            echecs.append((dst, adopte._oserr(e)))


def _p(s=""):
    sys.stdout.write(s + "\n")


def _attendus(racine, cto, poste):
    """Ce qui doit exister à la fin. Relu sur le disque : c'est lui qui dit si c'est fait."""
    ici = [os.path.join(cto, *p.split("/")) for p in (
        "CLAUDE.md", ".git/HEAD", ".claude/settings.json", "brain/fact/base.md",
        "brain/mind/state.md", "brain/mind/todo.md", "docs/decisions.md")]
    return ([poste] if poste else []) + [os.path.join(racine, "CLAUDE.md")] + ici


def _branche(cto):
    """Le paquet est-il activé dans les réglages du CTO ?"""
    try:
        with open(os.path.join(cto, ".claude", "settings.json"), encoding="utf-8-sig") as f:
            return json.load(f)["enabledPlugins"][adopte.PAQUET] is True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _inconnues(args):
    """Les mots de la ligne de commande que personne ne lit : une faute de frappe sur
    `--sans-poste` écrirait hors de la racine sans le dire."""
    connus, avec_valeur, reste, saute = ("--go", "--apply", "--json", "--sans-poste"), (
        "--racine", "--cto", "--utilisateur"), [], False
    for a in args:
        if saute:
            saute = False
        elif a in avec_valeur:
            saute = True
        elif a not in connus and not a.startswith(tuple(c + "=" for c in avec_valeur)):
            reste.append(a)
    return reste


def main(args):
    if "--json" not in args or "-h" in args or "--help" in args:
        return _monte(args)[0]
    tampon = io.StringIO()
    with contextlib.redirect_stdout(tampon), contextlib.redirect_stderr(tampon):
        rc, r = _monte(args)
    sys.stdout.write(json.dumps(r) + "\n")
    return rc


def _monte(args):
    """Rend `(code, résultat)` ; le texte pour l'humain est écrit au passage."""
    if any(a == "-h" or a == "--help" for a in args):
        _p("harnais atelier-monte [--racine R] [--cto NOM] [--utilisateur PRÉNOM]\n"
           "                      [--sans-poste] [--json] [--go]\n\n"
           "Monte un atelier : la méthode à la racine, le poste du CTO avec son rôle et le\n"
           "harnais. À blanc par défaut ; `--go` écrit. Rien n'est jamais écrasé.\n"
           "--sans-poste : rien hors de la racine (pas de ~/.claude/CLAUDE.md).\n"
           "--json : une ligne, ce qui est posé, déjà là ou manqué ; code 1 s'il manque quelque chose.")
        return 0, None
    go = any(a == "--go" or a == "--apply" for a in args)
    racine = valeur(args, "--racine")
    if racine is None:
        racine = "~/Agentic"
    racine = developpe(racine)
    nom_cto = valeur(args, "--cto")
    if nom_cto is None:
        # « CTO », pas « cto » : c'est l'adresse que lit le verrou des consignes
        # (consignes.CTO) et celle des outils du poste. Un PC monté en
        # minuscules donnait un CTO qui n'avait le droit d'écrire aucun CLAUDE.md.
        nom_cto = "CTO"
    qui = valeur(args, "--utilisateur")
    qui = qui.strip() if qui is not None else ""
    if not qui:
        qui = "l'utilisateur"
    cto = os.path.join(racine, nom_cto)
    maison = developpe("~")
    poste = None
    if "--sans-poste" not in args and maison != "~":
        poste = os.path.join(maison, ".claude", "CLAUDE.md")
    attendus = _attendus(racine, cto, poste)
    avant = {p for p in attendus if os.path.exists(p)}
    droit = lambda p: p.replace("\\", "/")  # noqa: E731
    r = {"format": FORMAT, "ok": True, "go": go, "racine": droit(racine), "cto": droit(cto),
         "poses": [], "deja": [droit(p) for p in attendus if p in avant], "echecs": []}

    inconnues = _inconnues(args)
    if inconnues:
        raison = "option inconnue : %s" % ", ".join(inconnues)
        sys.stderr.write("harnais atelier-monte : %s\n" % raison)
        r.update(ok=False, echecs=[{"quoi": "la demande", "raison": raison}])
        return 2, r

    _p("Atelier — montage")
    _p("Racine      : %s" % racine)
    _p("CTO         : %s" % cto)
    _p("Mode        : %s" % ("ÉCRITURE" if go else "À BLANC"))
    _p()

    faits, ignores, echecs = [], [], []
    if not os.path.exists(racine):
        faits.append("Créer la racine %s" % racine)
        if go:
            try:
                os.makedirs(racine, exist_ok=True)
            except OSError as e:
                echecs.append((racine, adopte._oserr(e)))
    # 0. L'ÉTAGE 1, la machine : posé « À REMPLIR » s'il manque, jamais écrasé.
    if poste:
        pose(_gabarit("poste-CLAUDE.md").replace("[UTILISATEUR]", qui),
             poste, go, faits, ignores, echecs)
    # 1. L'ÉTAGE 2, les consignes communes, à la racine. C'est l'artefact portable.
    pose(_gabarit("foundation-CLAUDE.md").replace("[UTILISATEUR]", qui),
         os.path.join(racine, "CLAUDE.md"), go, faits, ignores, echecs)
    # 2. Le poste du CTO. Son rôle seulement — la méthode, il l'hérite.
    pose(_gabarit("cto-CLAUDE.md").replace("[UTILISATEUR]", qui),
         os.path.join(cto, "CLAUDE.md"), go, faits, ignores, echecs)
    # 3. Un dépôt git, AVANT le harnais : `adopte` n'en crée pas, et sans lui
    #    les gardes de commit sont inertes — un garde inerte ne dit pas qu'il
    #    l'est.
    depot = os.path.join(cto, ".git", "HEAD")
    if os.path.exists(depot):
        ignores.append("Dépôt git déjà présent dans %s" % cto)
    else:
        faits.append("git init dans %s (sans lui, les gardes de commit sont inertes)" % cto)
        if go:
            import subprocess
            try:
                os.makedirs(cto, exist_ok=True)
                p = subprocess.run(["git", "init", "-q", "-b", "main"], cwd=cto,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if p.returncode:
                    echecs.append((depot, "git init : " + p.stderr.decode("utf-8", "replace").strip()))
            except OSError as e:
                echecs.append((depot, "git init : " + adopte._oserr(e)))

    _p("Fait :")
    _p("- Rien" if not faits else "\n".join("- %s" % m for m in faits))
    _p()
    _p("Ignorés (non écrasés) :")
    _p("- Aucun" if not ignores else "\n".join("- %s" % m for m in ignores))
    _p()

    # 4. Le harnais sur le poste du CTO : un projet comme un autre, dont le
    #    produit se trouve être l'atelier. `adopte` pose sa mémoire et branche
    #    le paquet — à blanc s'il est à blanc.
    _p("── harnais du CTO (harnais adopte) %s" % ("─" * 30))
    if not os.path.isdir(cto) and not go:
        _p("(le dossier n'existe pas encore : `adopte` le posera à l'écriture)")
    a = [cto]
    if go:
        a.append("--go")
    rc = 0
    if go and not os.path.exists(depot):
        # Sans dépôt ici, `adopte` remonterait au dépôt du dessus, s'il y en a un, et
        # poserait le harnais chez un autre.
        _p("(non posé : le dossier du CTO n'a pas de dépôt git)")
    elif os.path.isdir(cto):
        erreurs = io.StringIO()
        try:
            with contextlib.redirect_stderr(erreurs):
                rc = adopte.main(a) or 0
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 1
        sys.stderr.write(erreurs.getvalue())
        if rc:
            echecs.append((cto, erreurs.getvalue().strip() or "`harnais adopte` rend le code %s" % rc))
    _p("─" * 65)
    _p()

    _p("À faire ensuite :")
    _p("- REMPLIR la mémoire du CTO : le cap dans `brain/fact/base.md`, l'état et ce qui "
       "attend dans `brain/mind/`. Tant qu'ils portent « À REMPLIR », le briefing le dit.")
    _p("- LE SOCLE de la racine ne porte QUE la méthode. Le poste (comptes, sessions, "
       "réseau, mémoire vive) va dans ~/.claude/CLAUDE.md ; le rôle et les règles métier, dans le "
       "CLAUDE.md de chaque projet.")
    _p("- LA PREUVE : dans une session ouverte DANS le dossier du CTO, un briefing doit "
       "s'afficher au démarrage. Un hook qu'on n'a pas vu se déclencher n'est pas un hook vérifié.")
    _p("- LA SUITE : pour chaque projet, `harnais adopte` dans son dossier.")

    if not go:
        _p("\nÀ blanc seulement. Relancer avec --go pour écrire.")
        r.update(ok=not echecs, echecs=[{"quoi": droit(q), "raison": x} for q, x in echecs])
        return rc, r
    # LE DISQUE FAIT FOI, pas ce que chaque étape croit avoir fait.
    nommes = {q for q, _ in echecs}
    echecs += [(p, "absent après la pose") for p in attendus
               if not os.path.exists(p) and p not in nommes]
    if os.path.exists(os.path.join(cto, ".claude", "settings.json")) and not _branche(cto):
        echecs.append((os.path.join(cto, ".claude", "settings.json"), "le paquet n'y est pas activé"))
    r.update(ok=not echecs, echecs=[{"quoi": droit(q), "raison": x} for q, x in echecs],
             poses=[droit(p) for p in attendus if p not in avant and os.path.exists(p)])
    if echecs:
        _p("\nL'ATELIER N'EST PAS EN PLACE. Il manque :\n%s\n\nCorriger, puis relancer la même commande : "
           "ce qui est déjà posé reste." % "\n".join("- %s : %s" % e for e in echecs))
        return 1, r
    # La passe-main. Elle vient EN DERNIER et se voit : la mémoire auto d'un
    # agent est indexée sur le CHEMIN de travail, donc tout ce qui
    # s'apprendrait depuis la racine serait rangé sous une clé que le CTO
    # n'ouvrira jamais.
    barre = "─" * 72
    _p("\n%s\n  L'ATELIER EST EN PLACE. CETTE SESSION N'A PLUS D'OBJET.\n\n"
       "Avant de la fermer, remplir la mémoire de `%s` : cette session est la seule\n"
       "à savoir ce qui vient d'être monté.\n\n"
       "Puis OUVRIR UNE NOUVELLE SESSION DANS :\n      %s\n\n"
       "Pourquoi changer de dossier, et pas continuer ici :\n"
       "· le paquet est activé dans SES réglages — ici ses hooks sont inertes ;\n"
       "· son CLAUDE.md porte le rôle du CTO — ici on ne lit que la méthode ;\n"
       "· la mémoire auto est indexée sur le CHEMIN, et ne se déplace pas.\n\n"
       "C'est de là que se montent les projets, un par un.\n%s" % (barre, nom_cto, cto, barre))
    return 0, r
