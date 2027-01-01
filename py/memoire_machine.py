# -*- coding: utf-8 -*-
"""LE GARDE DE MÉMOIRE MACHINE — hook PreToolUse (Bash).

Quand l'outil local `mac-memoire` est installé sur le poste, toute commande lourde
(compilation mobile/web, simulateur, émulateur, suite d'essais complète, base
jetable) doit passer par `mac-memoire lance --type <type> -- <commande>` afin de
partager le budget mémoire entre agents et machines de contrôle.

CE QU'IL FAIT :
  · Si `mac-memoire` est absent du poste (ou désactivé par `HARNAIS_MEMOIRE_OUTIL=0`),
    le garde se tait sans coût.
  · Les petites commandes et les commandes de lecture/arrêt (`simctl list`,
    `simctl shutdown`, `supabase stop`, `xcodebuild -version`, `git`, `python`…)
    ne sont jamais freinées.
  · Une commande lourde déjà passée par `mac-memoire lance` passe.
  · Une commande lourde lancée en direct est REFUSÉE aussitôt (jamais d'attente
    dans le hook PreToolUse) avec la commande préfixée prête à relancer.

Python 3.9+ uniquement.
"""
import json
import os
import shutil
import sys

import production as P

OUTIL = "mac-memoire"

# Pré-filtre rapide en minuscules : évite de découper 99 % des petites commandes.
MOTS_LOURDS = (
    "xcodebuild", "simctl", "emulator", "gradle", "expo", "swift", "build-local-ipa",
    "supabase", "docker", "colima", "next", "vite", "astro", "nuxt", "turbo", "cargo",
    "playwright", "vitest", "jest", "npm", "pnpm", "yarn",
)

ENVELOPPES = {"env", "nohup", "time", "command", "caffeinate", "nice", "ionice", "exec"}
ENVELOPPES_VAL = {"-u", "-C", "-n", "-t", "-s"}
XCODE_LECTURE = {"-version", "-showsdks", "-list", "-showbuildsettings", "-help", "-h", "-usage"}
GRADLE_LECTURE = {"--version", "-v", "--stop", "tasks", "--help", "-h"}
EMULATEUR_LECTURE = {"-version", "--version", "-list-avds", "-help", "-h"}
RUNNERS_JS = {"npx", "pnpx", "bunx"}
GESTIONNAIRES_JS = {"npm", "pnpm", "yarn"}
OPTIONS_JS_VAL = {"--filter", "-F", "-C", "--dir", "--prefix", "--cwd", "-w"}
SCRIPTS_BUILD = {"build", "build:web", "build:prod", "build:all"}
SCRIPTS_ESSAIS = {"test", "tests", "e2e", "test:e2e", "test:unit", "test:all", "test:ci"}


def outil_present():
    """Chemin de `mac-memoire` s'il est installé sur ce poste, sinon None."""
    cfg = os.environ.get("HARNAIS_MEMOIRE_OUTIL")
    if cfg is not None:
        v = cfg.strip()
        if not v or v.lower() in ("0", "non", "no", "false", "off"):
            return None
        return v if os.path.isfile(v) else None
    trouve = shutil.which(OUTIL)
    if trouve:
        return trouve
    local = os.path.expanduser("~/.local/bin/" + OUTIL)
    return local if os.path.isfile(local) and os.access(local, os.X_OK) else None


def _prog(jeton):
    return P._programme(jeton)


def _sans_enveloppes(mots):
    """Retire les affectations `VAR=val` et enveloppes neutres en tête de sous-commande."""
    i = 0
    n = len(mots)
    while i < n:
        m = mots[i]
        if "=" in m and not m.startswith("-") and m.split("=", 1)[0].replace("_", "").isalnum():
            i += 1
            continue
        p = _prog(m)
        if p in ENVELOPPES:
            i += 1
            while i < n and mots[i].startswith("-"):
                i += 2 if mots[i] in ENVELOPPES_VAL and i + 1 < n else 1
            continue
        if p == "timeout" and i + 1 < n:
            i += 2
            continue
        break
    return mots[i:]


def _est_lance(mots):
    """True si la sous-commande passe déjà par `mac-memoire lance ...`."""
    return bool(mots) and _prog(mots[0]) == OUTIL and len(mots) >= 2 and mots[1] == "lance"


def _est_prends(mots):
    """True si la sous-commande réserve une place durable via `mac-memoire prends ...`."""
    return bool(mots) and _prog(mots[0]) == OUTIL and len(mots) >= 2 and mots[1] == "prends"


def _classe_js(mots):
    """Classe une invocation npm/pnpm/yarn ou npx/pnpx, ou None."""
    p = _prog(mots[0])
    args = mots[1:]
    if p in RUNNERS_JS:
        # Ignore les options de npx/pnpx (-y, --yes, --no-install…)
        i = 0
        while i < len(args) and args[i].startswith("-"):
            i += 1
        return _classe_sous_commande(args[i:]) if i < len(args) else None

    if p not in GESTIONNAIRES_JS:
        return None
    # Parcourt les options avant la sous-commande (ex. `pnpm --filter web build`)
    i = 0
    while i < len(args):
        a = args[i]
        if a in OPTIONS_JS_VAL:
            i += 2
            continue
        if a.startswith("--filter=") or a.startswith("-F=") or a.startswith("--prefix="):
            i += 1
            continue
        if a.startswith("-"):
            i += 1
            continue
        break
    if i >= len(args):
        return None
    sub = args[i].lower()
    reste = args[i + 1:]
    if sub == "run" and reste:
        cible = reste[0].lower()
        if cible in SCRIPTS_BUILD:
            return ("lance", "build-web", None)
        if cible in SCRIPTS_ESSAIS:
            return ("lance", "essais", None)
        return None
    if sub == "exec" and reste:
        return _classe_sous_commande(reste)
    if sub in SCRIPTS_BUILD:
        return ("lance", "build-web", None)
    if sub in SCRIPTS_ESSAIS:
        return ("lance", "essais", None)
    if sub in ("next", "vite", "astro", "nuxt", "turbo", "playwright", "vitest", "jest",
               "expo", "supabase"):
        return _classe_sous_commande([sub] + reste)
    return None


def _profil_colima(args):
    """Nom du profil Colima (`--profile`/`-p`), ou `default`."""
    i, n = 0, len(args)
    while i < n:
        a = args[i]
        if a in ("--profile", "-p") and i + 1 < n and args[i + 1]:
            return args[i + 1]
        if a.startswith("--profile=") and len(a) > 10:
            return a[10:]
        if a.startswith("-p=") and len(a) > 3:
            return a[3:]
        i += 1
    return "default"


def _classe_sous_commande(mots):
    """Rend `(mode, type, temoin)` si la sous-commande est lourde, sinon None.
    `mode` vaut `"lance"` (premier plan) ou `"prends"` (service laissé en fond)."""
    mots = _sans_enveloppes(mots)
    if not mots or _est_lance(mots) or _est_prends(mots):
        return None
    p = _prog(mots[0])
    bas_args = [a.lower() for a in mots[1:]]

    # Émulateur Android (5 Go, premier plan)
    if p == "emulator":
        if any(a in EMULATEUR_LECTURE for a in bas_args):
            return None
        return ("lance", "emulateur", None)

    # Compilations mobiles (4 Go, premier plan)
    if p == "xcodebuild":
        if bas_args and all(a in XCODE_LECTURE for a in bas_args if a.startswith("-")) and any(
                a in XCODE_LECTURE for a in bas_args):
            return None
        return ("lance", "build-mobile", None)
    if p == "swift" and bas_args and bas_args[0] in ("build", "test"):
        return ("lance", "build-mobile", None)
    if p in ("gradle", "gradlew"):
        if any(a in GRADLE_LECTURE for a in bas_args):
            return None
        return ("lance", "build-mobile", None)
    if p == "expo" and bas_args and bas_args[0] in ("run:ios", "run:android", "prebuild"):
        return ("lance", "build-mobile", None)
    if "build-local-ipa" in p:
        return ("lance", "build-mobile", None)

    # Services laissés en fond : `prends --type ... --cle ... --temoin ... && <cmd>`
    if p == "xcrun" and len(bas_args) >= 2 and bas_args[0] == "simctl" and bas_args[1] == "boot":
        return ("prends", "simulateur", "Simulator")
    if p == "simctl" and bas_args and bas_args[0] == "boot":
        return ("prends", "simulateur", "Simulator")
    if p == "supabase" and bas_args and bas_args[0] == "start":
        return ("prends", "base-jetable", "supabase_db")
    if p == "colima" and bas_args and bas_args[0] == "start":
        profil = _profil_colima(bas_args[1:])
        kind = "metabase" if profil == "metabase" else "base-jetable"
        return ("prends", kind, "colima-%s" % profil)
    if p == "docker" and len(bas_args) >= 2 and bas_args[0] == "compose" and "up" in bas_args[1:]:
        detache = any(a in ("-d", "--detach") for a in bas_args[1:])
        return ("prends", "base-jetable", "docker") if detache else ("lance", "base-jetable", None)
    if p == "docker-compose" and "up" in bas_args:
        detache = any(a in ("-d", "--detach") for a in bas_args)
        return ("prends", "base-jetable", "docker") if detache else ("lance", "base-jetable", None)

    # Compilations web / Rust (3 Go, premier plan)
    if p in ("next", "vite", "astro", "nuxt") and bas_args and bas_args[0] == "build":
        return ("lance", "build-web", None)
    if p == "cargo" and bas_args:
        if bas_args[0] == "build":
            return ("lance", "build-web", None)
        if bas_args[0] == "test":
            return ("lance", "essais", None)
    if p == "turbo" and bas_args:
        cible = bas_args[1] if bas_args[0] == "run" and len(bas_args) >= 2 else bas_args[0]
        if cible in SCRIPTS_BUILD:
            return ("lance", "build-web", None)
        if cible in SCRIPTS_ESSAIS:
            return ("lance", "essais", None)

    # Suites d'essais lourdes (4 Go, premier plan)
    if p == "playwright" and bas_args and bas_args[0] == "test":
        return ("lance", "essais", None)
    if p in ("vitest", "jest"):
        if any(a in ("--version", "-v", "--help", "-h") for a in bas_args):
            return None
        return ("lance", "essais", None)

    # Outils JS (npm, pnpm, yarn, npx, pnpx, bunx)
    if p in GESTIONNAIRES_JS or p in RUNNERS_JS:
        return _classe_js(mots)

    return None


def lourde(cmd):
    """`(mode, type, temoin, extrait)` de la première sous-commande lourde non protégée, ou None."""
    if not isinstance(cmd, str) or not cmd.strip():
        return None
    bas = cmd.lower()
    if not any(m in bas for m in MOTS_LOURDS):
        return None
    jetons = P._jetons(cmd)
    i, n = 0, len(jetons)
    prends_precede = False
    while i < n:
        fin = i
        while fin < n and jetons[fin] not in P.FINS:
            fin += 1
        sous = jetons[i:fin]
        sep = jetons[fin] if fin < n else ""
        if sous:
            net = _sans_enveloppes(sous)
            if _est_prends(net):
                prends_precede = (sep == "&&")
                i = fin + 1
                continue
            if _est_lance(net):
                # Vérifie qu'on n'enveloppe pas un service de fond dans `lance` (place libérée trop tôt)
                if "--" in net:
                    apres = net[net.index("--") + 1:]
                    c = _classe_sous_commande(apres)
                    if c is not None and c[0] == "prends":
                        return (c[0], c[1], c[2], " ".join(apres)[:120])
                prends_precede = False
                i = fin + 1
                continue
            t = _classe_sous_commande(net)
            if t is not None:
                mode, kind, temoin = t
                if mode == "prends" and prends_precede:
                    prends_precede = False
                    i = fin + 1
                    continue
                return (mode, kind, temoin, " ".join(sous)[:120])
            prends_precede = False
        i = fin + 1
    return None


def juge(d):
    """Le motif de refus (`str`), ou None si la commande passe librement."""
    if not isinstance(d, dict) or d.get("tool_name") != "Bash":
        return None
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    cmd = ti.get("command")
    if not isinstance(cmd, str):
        return None
    if outil_present() is None:
        return None
    res = lourde(cmd)
    if res is None:
        return None
    mode, kind, temoin, extrait = res
    if mode == "prends":
        forme = "%s prends --type %s --cle %s --temoin %s && %s" % (OUTIL, kind, kind, temoin, extrait)
        return (
            "memoire-machine : démarrage de service en fond détecté (%s : `%s`). "
            "Ce poste partage sa mémoire via `%s` : une commande qui rend la main pendant que le "
            "service reste en mémoire doit réserver une place durable : `%s` "
            "(libérée automatiquement quand le processus disparaît ou via `%s rends %s`)."
            % (kind, extrait, OUTIL, forme, OUTIL, kind)
        )
    return (
        "memoire-machine : commande lourde détectée (%s : `%s`). "
        "Ce poste partage sa mémoire via `%s` : relance cette commande en la préfixant par "
        "`%s lance --type %s -- %s` (l'attente se fait dans la commande, jamais dans le hook ; "
        "si elle rend le code 124 après le délai maximal, préviens l'humain avec la liste des occupants)."
        % (kind, extrait, OUTIL, OUTIL, kind, extrait)
    )


def main(entree):
    bas = entree.lower()
    if not any(m in bas for m in MOTS_LOURDS):
        return
    try:
        d = json.loads(entree)
    except (ValueError, RecursionError):
        return
    motif = juge(d)
    if motif is not None:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": motif,
        }}, ensure_ascii=False) + "\n")
