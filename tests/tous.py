#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LES ESSAIS, UN PROCESSUS PAR FICHIER, PLUSIEURS À LA FOIS.

    python tests/tous.py                    tous les fichiers
    python tests/tous.py memoire parcours   seulement ceux-là
    python tests/tous.py --files 3          trois à la fois

Aucun essai n'est sauté pour aller plus vite. Un fichier ROUGE en parallèle est
rejoué SEUL : rouge encore, c'est un échec ; vert seul, il est dit « instable »
et compte comme un échec aussi — un essai qui dépend de ses voisins est un défaut.

LE BATTEMENT DES ESSAIS NE VA PAS DANS CELUI DU POSTE (28/12/2026) : des
centaines de dossiers d'essais s'étaient mêlés aux vrais agents dans
`~/.claude/battement`.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

ICI = pathlib.Path(__file__).resolve().parent


def joue(f, env):
    debut = time.time()
    try:
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(ICI), "-p", f.name],
                           cwd=str(ICI.parent), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        sortie, code = r.stdout.decode("utf-8", "replace"), r.returncode
    except OSError as e:
        sortie, code = str(e), 1
    m = re.search(r"^Ran (\d+) test", sortie, re.M)
    n = int(m.group(1)) if m else 0
    s = re.search(r"skipped=(\d+)", sortie)
    # Zéro essai trouvé n'est pas un succès : le fichier ne s'est pas chargé.
    return {"nom": f.stem[5:], "n": n, "sautes": int(s.group(1)) if s else 0,
            "ok": code == 0 and n > 0, "duree": time.time() - debut, "sortie": sortie}


def choisis(args):
    """`(fichiers, inconnus)` — les plus gros d'abord : le plus long ne finit pas seul."""
    fichiers = sorted(ICI.glob("test_*.py"), key=lambda f: -f.stat().st_size)
    if not args:
        return fichiers, set()
    noms = {pathlib.Path(a).stem for a in args}
    voulus = {n[5:] if n.startswith("test_") else n for n in noms}
    return ([f for f in fichiers if f.stem[5:] in voulus],
            voulus - {f.stem[5:] for f in fichiers})


def main(args):
    a_la_fois = max(1, min(6, (os.cpu_count() or 2) // 2))
    if "--files" in args:
        i = args.index("--files")
        a_la_fois = max(1, int(args[i + 1]))
        args = args[:i] + args[i + 2:]
    fichiers, inconnus = choisis(args)
    if inconnus:
        print("aucun essai de ce nom : " + ", ".join(sorted(inconnus)))
        return 2
    debut = time.time()
    d = tempfile.mkdtemp(prefix="harnais-battement-")
    try:
        env = dict(os.environ, PYTHONUTF8="1", HARNAIS_BATTEMENT=d)
        with ThreadPoolExecutor(a_la_fois) as p:
            res = list(p.map(lambda f: joue(f, env), fichiers))
        instables = {r["nom"] for f, r in zip(fichiers, res) if not r["ok"] and joue(f, env)["ok"]}
    finally:
        shutil.rmtree(d, ignore_errors=True)
    for r in sorted(res, key=lambda r: -r["duree"])[:8]:
        print("%6.1f s  %4d  %s" % (r["duree"], r["n"], r["nom"]))
    rouges = [r for r in res if not r["ok"]]
    for r in rouges:
        etat = "INSTABLE (vert joué seul)" if r["nom"] in instables else "ROUGE"
        print("\n══ %s : %s\n%s" % (r["nom"], etat, "\n".join(r["sortie"].splitlines()[-40:])))
        if os.environ.get("GITHUB_ACTIONS"):
            # Le journal d'une passe ne se lit que connecté ; une annotation, sans compte.
            quoi = [l for l in r["sortie"].splitlines() if re.match(r"(FAIL|ERROR): |\w*(Error|Exception)\b", l)]
            print("::error title=%s (%s)::%s" % (r["nom"], etat, "%0A".join(
                l.replace("%", "%25")[:300] for l in quoi[:20]) or "aucun détail"))
    print("\n%d essais, %d sautés, %d fichiers, %d en échec dont %d instable(s) — %.0f s, %d à la fois"
          % (sum(r["n"] for r in res), sum(r["sautes"] for r in res), len(res), len(rouges),
             len(instables), time.time() - debut, a_la_fois))
    return 1 if rouges else 0


if __name__ == "__main__":
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
