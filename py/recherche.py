# -*- coding: utf-8 -*-
"""LA RECHERCHE LARGE — fouiller un dossier affiche aussi les lignes de ses secrets.

Le coffre jugeait le fichier NOMMÉ : `grep KEY .env` était refusé, `grep -r KEY .`
et l'outil de recherche sans chemin passaient, et rendaient la même ligne avec sa
valeur (mesuré le 31/12/2026 sous OpenCode ; vrai sous les trois hôtes).

On ne refuse pas toute recherche : seulement celle qui AFFICHERAIT une ligne d'un
fichier de secrets. La garde rejoue donc le motif, sur ces fichiers-là et eux
seuls, et ne dit jamais que le nom du fichier. Ce qui n'est pas fouillé par
l'outil (ignoré par Git, caché, exclu par un filtre) ne compte pas.

Limites connues : le parcours s'arrête après DUREE secondes, les dossiers proches
de la racine d'abord ; `cd ailleurs && grep -r` se juge depuis le dossier de départ.
"""
import fnmatch
import os
import re
import subprocess
import time

DUREE = 3.0
TAILLE = 1000000        # au-delà, on ne rejoue pas le motif : le fichier compte
SAUTES = {".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__", ".next",
          ".turbo"}
# Un `type` de ripgrep qui ne contient aucun fichier de secrets.
TYPES_SANS = {"js", "ts", "tsx", "jsx", "py", "python", "rust", "go", "java", "css", "html", "md",
              "markdown", "sql", "c", "cpp", "cs", "csharp", "php", "ruby", "swift", "kotlin"}
_CLASSES = {"space": r"\s", "digit": r"\d", "alpha": "a-zA-Z", "alnum": "a-zA-Z0-9",
            "upper": "A-Z", "lower": "a-z", "word": r"\w", "xdigit": "0-9a-fA-F",
            "blank": r" \t", "punct": r"!-/:-@\[-`{-~"}


def _reel(chemin, cwd):
    """Le chemin tel que ce système l'ouvre (`/c/x` de Git Bash compris)."""
    p = os.path.expanduser(chemin or ".")
    m = re.match(r"^/([A-Za-z])(/.*)?$", p) if os.name == "nt" else None
    if m:
        p = m.group(1) + ":" + (m.group(2) or "/")
    return os.path.normpath(os.path.join(cwd or os.getcwd(), p))


def motif(texte, simple=False, casse=True, litteral=False):
    """Le motif en expression Python ; None s'il ne se traduit pas (tout compte alors).
    `simple` : la syntaxe de `grep` sans `-E`, où `\\|` alterne et `|` est une lettre."""
    if litteral:
        texte = "|".join(re.escape(l) for l in texte.split("\n"))
    else:
        if simple:
            texte = re.sub(r"\\([|(){}+?])|([|(){}+?])",
                           lambda m: m.group(1) or "\\" + m.group(2), texte)
        texte = re.sub(r"\[:(\w+):\]", lambda m: _CLASSES.get(m.group(1), m.group(0)), texte)
    try:
        return re.compile(texte, 0 if casse else re.I)
    except (re.error, OverflowError, RecursionError):
        return None


def _touche(chemin, expr, inverse=False):
    """La recherche rendrait-elle une ligne de ce fichier ?"""
    try:
        if os.path.getsize(chemin) > TAILLE:
            return True
        with open(chemin, "rb") as f:
            brut = f.read()
    except OSError:
        return False
    if not brut.strip() or b"\0" in brut:
        return False                    # vide, ou binaire : l'outil n'en montre pas les lignes
    if expr is None or inverse:
        return True
    texte = brut.decode("utf-8", "replace")
    return bool(expr.search(texte)) or any(expr.search(l) for l in texte.splitlines())


def _garde(rel, globs):
    """Le filtre de l'outil retient-il ce fichier ? Le dernier filtre qui parle gagne."""
    if not globs:
        return True
    retenu = all(neg for neg, _ in globs)
    for neg, g in globs:
        g = g.replace("\\", "/")
        base = g.lstrip("/").replace("**/", "")
        if g.endswith("/"):
            base += "*"
        cible = rel if "/" in base else rel.rsplit("/", 1)[-1]
        if any(fnmatch.fnmatchcase(cible, v) for v in _accolades(base)):
            retenu = not neg
    return retenu


def _accolades(g):
    m = re.search(r"\{([^{}]*)\}", g)
    if not m:
        return [g]
    return [v for x in m.group(1).split(",") for v in _accolades(g[:m.start()] + x + g[m.end():])]


def _git(chemin, *args):
    try:
        return subprocess.run(["git", "-C", os.path.dirname(chemin)] + list(args)
                              + ["--", os.path.basename(chemin)], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=10).returncode
    except (OSError, subprocess.TimeoutExpired):
        return None


def secret_montre(racine, expr, cwd=None, globs=(), ignores=False, caches=True, suivis=False,
                  inverse=False, sans=()):
    """Le premier fichier de secrets dont la recherche afficherait une ligne, ou None.
    `ignores` : l'outil fouille aussi ce que Git ignore ; `caches` : les fichiers
    cachés aussi ; `suivis` : seulement ce que Git suit ; `sans` : dossiers exclus."""
    import coffre
    depart = _reel(racine, cwd)
    if not os.path.isdir(depart):
        return None
    fin, file = time.monotonic() + DUREE, [depart]
    while file and time.monotonic() < fin:
        d = file.pop(0)
        try:
            entrees = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError:
            continue
        for e in entrees:
            if not caches and e.name.startswith("."):
                continue
            try:
                dossier, fichier = e.is_dir(follow_symlinks=False), e.is_file(follow_symlinks=False)
            except OSError:
                continue
            if dossier:
                if e.name not in SAUTES and not any(fnmatch.fnmatchcase(e.name, s) for s in sans):
                    file.append(e.path)
                continue
            if not fichier or not coffre.fichier_secret(e.path):
                continue
            if not _garde(os.path.relpath(e.path, depart).replace(os.sep, "/"), globs):
                continue
            if not _touche(e.path, expr, inverse):
                continue
            if suivis and _git(e.path, "ls-files", "--error-unmatch") != 0:
                continue
            if not suivis and not ignores and _git(e.path, "check-ignore", "-q", "--no-index") == 0:
                continue
            return os.path.relpath(e.path, depart).replace(os.sep, "/")
    return None


def outil(ti, cwd=None):
    """L'outil de recherche (Claude Code, OpenCode, Antigravity), en mode contenu."""
    if ti.get("type") in TYPES_SANS:
        return None
    g = ti.get("glob")
    # Les virgules d'une accolade ne séparent pas deux filtres.
    brut = re.split(r"\s+|,(?![^{]*\})", g) if isinstance(g, str) else []
    globs = [(x.startswith("!"), x.lstrip("!")) for x in brut if x.strip("!")]
    p = ti.get("pattern")
    expr = motif(p, casse=not (ti.get("-i") or ti.get("CaseInsensitive"))) if isinstance(p, str) else None
    chemin = ti.get("path")
    return secret_montre(chemin if isinstance(chemin, str) else "", expr, cwd, globs)


_VALEUR_COURTE = "ABCmefgtTjMrEd"


def _decoupe(prog, args):
    """(drapeaux, {option: [valeurs]}, mots) d'une ligne `grep` ou `rg`."""
    # Chez grep, `-r`, `-E`, `-T`, `-g`… sont de simples drapeaux.
    prend = _VALEUR_COURTE if prog == "rg" else "ABCmefdD"
    longues = {"--include", "--exclude", "--exclude-dir", "--glob", "--iglob", "--type", "--type-not",
               "--regexp", "--file", "--max-count", "--context", "--after-context",
               "--before-context", "--max-depth", "--threads", "--encoding", "--replace",
               "--sort", "--color", "--colors", "--max-columns"}
    noms = {"e": "--regexp", "f": "--file", "g": "--glob", "t": "--type"}
    drapeaux, valeurs, mots, i = set(), {}, [], 0
    while i < len(args):
        a = args[i]
        i += 1
        if a == "--":
            mots.extend(args[i:])
            break
        if a.startswith("--"):
            nom, egal, v = a.partition("=")
            # `--color` seul ne prend rien ; les autres lisent le mot d'après.
            if not egal and nom in longues and nom != "--color" and i < len(args):
                v, i = args[i], i + 1
            if egal or nom in longues:
                valeurs.setdefault(nom, []).append(v)
            else:
                drapeaux.add(nom)
        elif a.startswith("-") and len(a) > 1:
            for k, c in enumerate(a[1:], 1):
                if c in prend:
                    v = a[k + 1:]
                    if not v and i < len(args):
                        v, i = args[i], i + 1
                    valeurs.setdefault(noms.get(c, c), []).append(v)
                    break
                drapeaux.add(c + c if c == "u" and "u" in drapeaux else c)
        else:
            mots.append(a)
    return drapeaux, valeurs, mots


def commande(prog, args, cwd=None):
    """`grep -r`, `rg`, `git grep` (prog « git grep ») : le secret qu'elle montrerait."""
    dr, val, mots = _decoupe(prog, args)
    if prog in ("grep", "egrep", "fgrep") and not dr & {"r", "R", "--recursive",
                                                        "--dereference-recursive"}:
        return None
    if prog == "rg" and ("--files" in dr or set(val.get("--type", ())) & TYPES_SANS):
        return None
    if val.get("--file"):
        exprs = [None]
    else:
        motifs = val.get("--regexp") or mots[:1]
        if not val.get("--regexp"):
            mots = mots[1:]
        if not motifs:
            return None
        simple = prog in ("grep", "git grep") and not dr & {"E", "P", "--extended-regexp",
                                                            "--perl-regexp"}
        casse = not dr & {"i", "--ignore-case", "S", "--smart-case"}
        exprs = [motif(m, simple, casse, prog == "fgrep" or bool(dr & {"F", "--fixed-strings"}))
                 for m in motifs]
    globs = [(g.startswith("!"), g.lstrip("!")) for n in ("--glob", "--iglob") for g in val.get(n, ())]
    globs += [(False, g) for g in val.get("--include", ())] + [(True, g) for g in val.get("--exclude", ())]
    reglages = {"grep": {"ignores": True}, "git grep": {"suivis": True}}.get(
        "grep" if prog in ("egrep", "fgrep") else prog)
    if reglages is None:                # rg : ni les cachés ni les ignorés, sauf demande
        tout = "uu" in dr
        reglages = {"ignores": tout or bool(dr & {"u", "--no-ignore", "--unrestricted"}),
                    "caches": tout or bool(dr & {".", "--hidden"})}
    if prog == "git grep":              # `':!nom'` et `':(exclude)nom'` : des filtres, pas des dossiers
        hors = [re.match(r"^:(?:!|\^|\(exclude\))/?(.+)$", m) for m in mots]
        globs += [(True, h.group(1)) for h in hors if h]
        mots = [m for m, h in zip(mots, hors) if not h]
    for racine in [m for m in mots if m != "--"] or ["."]:
        for e in exprs:
            f = secret_montre(racine, e, cwd, globs, inverse=bool(dr & {"v", "--invert-match"}),
                              sans=[s.rstrip("/") for s in val.get("--exclude-dir", ())], **reglages)
            if f:
                return f
    return None
