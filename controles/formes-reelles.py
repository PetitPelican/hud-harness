#!/usr/bin/env python3
"""LA FORME DES PROJETS VIVANTS — et surtout, aucun ne doit être à cheval.

CE QUI SE JUGE :

  ① AMBIGU — l'ancienne organisation et `brain/` coexistent : le harnais refuse
     de choisir et ne sert aucune mémoire.
  ② RÉSIDU — un projet en `brain/` qui porte encore un ancien dossier, vide ou
     sans faits. Le résolveur ne le dit pas ambigu ; il se signale ici.

CE QUI SE COMPTE SANS SE REFUSER : un projet entier resté sur l'ancienne
organisation. Le harnais ne le lit plus et le lui dit ; le convertir appartient au
projet.

IL EST EN LECTURE SEULE. On peut le lancer n'importe quand.
"""
import json, pathlib, subprocess, sys
import os
from concurrent.futures import ThreadPoolExecutor

HOME = pathlib.Path.home()


def atelier():
    """L'ATELIER JUGÉ — la même source que le paquet, pas une adresse d'un poste.

    `harnais equipe-vue` prend `--racine`, et à défaut `~/Agentic`, la maison
    lue dans HOME puis USERPROFILE (`py/atelier.py`, `developpe`). Ce contrôle
    portait `~/Agentic` en dur : sur un poste dont l'atelier vit ailleurs, il
    tombait sur un dossier absent (mesuré le 20/12/2026). Un contrôle ne prend
    pas d'option : la racine explicite passe donc par `HARNAIS_ATELIER`, et le
    défaut reste celui du paquet."""
    brut = os.environ.get("HARNAIS_ATELIER")
    if brut:
        return pathlib.Path(brut)
    maison = os.environ.get("HOME") or os.environ.get("USERPROFILE") or str(HOME)
    return pathlib.Path(maison) / "Agentic"


ATELIER = atelier()
DEPOT = pathlib.Path(__file__).resolve().parent.parent
H = pathlib.Path(os.environ.get("HARNAIS_BIN") or DEPOT / "bin" / "harnais")
# `bin/harnais` est un script sh, que Windows ne lance pas seul (WinError 193) ;
# un relais désigné par HARNAIS_BIN, lui, se lance tel quel.
APPEL = (["sh", str(H)] if os.name == "nt" and not os.environ.get("HARNAIS_BIN")
         else [str(H)])

G, J, R, D, B, X = "\033[32m", "\033[33m", "\033[31m", "\033[2m", "\033[1m", "\033[0m"


def resolution(p):
    # Une minute : sur un poste chargé, lancer un programme prend plusieurs
    # secondes (6,6 s mesurées). Au-delà, le projet se dit sans réponse.
    try:
        r = subprocess.run(APPEL + ["resolution", str(p)],
                           capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return None
    if r.returncode != 0 or not r.stdout.strip():
        return None
    return json.loads(r.stdout)


def juge(p):
    """(forme, [motifs de refus]) pour un dossier de projet."""
    res = resolution(p)
    if res is None:
        return "?", ["le programme n'a pas répondu"]
    f, maux = res["forme"], []
    if f == "AMBIGUE":
        maux.append("l'ancien arbre et `brain/` coexistent — migration interrompue ?")
    if f == "brain":
        for vieux in (".fact", ".mind"):
            if (p / vieux).exists():
                maux.append("porte encore `%s/` à côté de `brain/`" % vieux)
    return f, maux


def main():
    if not H.exists():
        print("  %s⚠ le programme %s est introuvable — rien n'a été jugé%s" % (R, H, X))
        return 2

    # LE TÉMOIN, ET IL EST POSÉ AVANT DE JUGER QUOI QUE CE SOIT. Un contrôle qui
    # ne trouve jamais rien et un contrôle aveugle rendent tous les deux zéro.
    # On lui donne donc un arbre à CHEVAL, fabriqué exprès, et on exige qu'il le
    # voie. S'il ne le voit pas, le verdict sur les vrais projets ne vaut rien.
    # DEUX MÉTIERS, DONC DEUX TÉMOINS — plus un cas sain, sans quoi un juge qui
    # crie sur tout passerait les deux premiers.
    #
    # Mesuré le 10/09/2026 par l'audit (P2) : ce témoin n'exerçait que le cas
    # AMBIGU. Le cas RÉSIDU — un `brain/` qui traîne encore un `.mind/` — est
    # précisément celui que le RÉSOLVEUR ne signale pas et délègue ici : il rend
    # `brain` sans un mot, et c'est voulu, la forme se décide sur les FAITS.
    # Cette branche est donc la seule chose qui sépare un résidu vu d'un résidu
    # invisible, et rien ne la vérifiait.
    import tempfile
    epreuves = [
        ("AMBIGU — l'ancien arbre et `brain/` coexistent",
         (".fact", ".mind", "brain/fact", "brain/mind"), True),
        ("RÉSIDU — `brain/` porte encore un `.mind/`",
         ("brain/fact", "brain/mind", ".mind"), True),
        ("SAIN — `brain/` seul, rien ne doit être signalé",
         ("brain/fact", "brain/mind"), False),
    ]
    for quoi, dossiers, doit_crier in epreuves:
        with tempfile.TemporaryDirectory() as tmp:
            t = pathlib.Path(tmp)
            subprocess.run(["git", "init", "-q", "-b", "main", str(t)], capture_output=True)
            for d in dossiers:
                (t / d).mkdir(parents=True, exist_ok=True)
            _, maux = juge(t)
            if bool(maux) != doit_crier:
                print("  %s⚠ témoin RATÉ — %s : le contrôle %s. Son verdict sur les "
                      "vrais projets ne vaut rien.%s"
                      % (R, quoi, "n'a rien vu" if doit_crier else "crie sur un arbre sain", X))
                return 2

    # UN ATELIER ABSENT N'EST NI BON NI MAUVAIS : les témoins ci-dessus ont
    # prouvé le juge, mais aucun projet réel n'a été jugé — code 77.
    if not ATELIER.is_dir():
        print("PAS MESURÉ : aucun atelier à %s sur ce poste — le désigner par "
              "HARNAIS_ATELIER" % ATELIER)
        return 77
    projets = sorted([d for d in ATELIER.iterdir()
                      if d.is_dir() and not d.name.startswith(".")])
    if not projets:
        print("  %s⚠ aucun projet trouvé sous %s%s" % (R, ATELIER, X))
        return 2

    comptes, ecarts = {}, []
    print("\n  %sLA FORME DES PROJETS VIVANTS%s  —  %d examiné(s)\n"
          % (B, X, len(projets)))
    with ThreadPoolExecutor(4) as ex:
        juges = list(ex.map(juge, projets))
    for p, (f, maux) in zip(projets, juges):
        comptes[f] = comptes.get(f, 0) + 1
        coul = G if f == "brain" else (R if maux else (D if f in ("hors-depot", "sans-memoire") else J))
        print("  %s%-11s%s %s" % (coul, f, X, p.name))
        for m in maux:
            print("      %s%s%s" % (R, m, X))
            ecarts.append((p.name, m))

    print("\n  " + " · ".join("%s : %d" % (k, v) for k, v in sorted(comptes.items())))
    if ecarts:
        print("\n  %s%d projet(s) dans un état qu'aucun ne doit atteindre%s"
              % (R, len(ecarts), X))
        return 1
    anciens = comptes.get("ancienne", 0)
    print("  %s✓%s aucun projet à cheval%s" % (G, X,
          (" — %d resté(s) sur l'ancienne organisation, plus lu(s)" % anciens) if anciens else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
