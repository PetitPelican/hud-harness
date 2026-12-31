# -*- coding: utf-8 -*-
"""LE FILET — les refus que l'hôte tient lui-même, quand nos gardes ne démarrent pas.

Sous OpenCode comme sous Antigravity, une garde qui ne se charge pas laisse tout
passer. Les deux savent refuser un fichier par leurs propres réglages : on y écrit
les fichiers de secrets du coffre. Un filet, pas un remplaçant. Mesuré le 31/12/2026 :

  OpenCode 2.6.7     notre module cassé, l'interdit tient (lecture, commande, sous-agent,
                     outil de code) ; un projet ne le lève pas. Passent : une commande à
                     joker et l'outil de recherche — `recherche.py` les juge, s'il tourne.
  Antigravity 1.6.7  ni joker ni expression : un nom seul vaut à la racine du projet, pas
                     dessous. Interdire de lire interdit d'écrire : la liste reste courte.

Le fichier de réglages est à l'humain : on n'y ajoute et n'en retire que NOS lignes,
notées à part ; un fichier qu'on ne sait pas relire n'est jamais récrit.
"""
import json
import os
import sys

import coffre

HOTES = ("opencode", "antigravity")
SUITES = (".local", ".production", ".development", ".test", ".staging")
CLES_SSH = tuple("id_" + n for n in ("rsa", "dsa", "ecdsa", "ed25519", "ecdsa_sk", "ed25519_sk"))
# Ce qui affiche un fichier entier ; `grep -oE` (les noms seuls), `cp`, `source` restent permis.
AFFICHENT = ("cat", "head", "tail", "less", "more", "bat", "type", "gc", "Get-Content")


def _maison():
    return os.environ.get("HOME") or os.environ.get("USERPROFILE") or os.path.expanduser("~")


def fichier(hote):
    """Le fichier de réglages de l'hôte où vont nos interdits."""
    if hote == "opencode":
        import opencode
        # Avec un `opencode.jsonc` à côté, OpenCode additionne les deux (mesuré).
        return os.path.join(opencode.dossier_opencode(), "opencode.json")
    return os.path.join(_maison(), ".gemini", "antigravity-cli", "settings.json")


def present(hote):
    return os.path.isdir(os.path.dirname(fichier(hote)))


def regles(hote):
    """Nos interdits, dans la forme de l'hôte, tirés de la liste du coffre."""
    if hote == "opencode":
        def interdit(cible, effet="deny"):
            return {"action": "tool.use", "resource": cible, "effect": effet}
        noms = [".env", ".env.*"] + sorted(coffre.NOMS_SECRETS) + list(CLES_SSH)
        noms += ["client_secret*.json"] + ["*" + s for s in coffre.SUFFIXES_SECRETS]
        out = []
        for n in noms:
            out += [interdit("read:" + n)] + ([] if n.startswith("*") else [interdit("read:*/" + n)])
        out += [interdit("read:*/" + d) for d in (".aws/credentials", ".secret/*", ".secrets/*")]
        # Le dernier qui parle gagne : les gabarits se rouvrent après.
        out += [interdit("read:*.env" + s, "allow") for s in coffre.SANS_VALEURS]
        for p in AFFICHENT:
            out += [interdit("shell:%s *.env%s" % (p, s)) for s in ("",) + SUITES]
        return out
    maison = _maison().replace("\\", "/").rstrip("/")
    noms = [".env"] + [".env" + s for s in SUITES]
    out = ["read_file(%s)" % n for n in noms + ["credentials.json", "token.pickle", ".netrc",
                                                ".git-credentials"]]
    out += ["read_file(%s/%s)" % (maison, n) for n in
            [".aws/credentials", ".netrc", ".git-credentials", ".npmrc", ".pypirc"]
            + [".ssh/" + c for c in CLES_SSH]]
    out += ["command(%s %s)" % (p, n) for p in ("cat", "type", "Get-Content") for n in noms]
    return out


def _liste(j, hote, creer=False):
    """La liste des interdits dans les réglages lus ; ValueError si la forme surprend."""
    if hote == "opencode":
        parent, cle = j, "policies"
    else:
        parent, cle = (j.setdefault("permissions", {}) if creer else j.get("permissions", {})), "deny"
    if not isinstance(parent, dict):
        raise ValueError("« permissions » n'a pas la forme attendue")
    liste = parent.setdefault(cle, []) if creer else parent.get(cle, [])
    if not isinstance(liste, list):
        raise ValueError("« %s » n'a pas la forme attendue" % cle)
    return liste


def _lit(chemin):
    try:
        with open(chemin, encoding="utf-8-sig") as f:
            texte = f.read()
    except FileNotFoundError:
        return {}
    j = json.loads(texte) if texte.strip() else {}
    if not isinstance(j, dict):
        raise ValueError("ce n'est pas un objet JSON")
    return j


def _ecrit(chemin, j):
    chemin = os.path.realpath(chemin)   # un lien reste un lien
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    neuf = chemin + ".harnais-neuf"
    with open(neuf, "w", encoding="utf-8", newline="\n") as f:
        json.dump(j, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(neuf, chemin)


def _registre(hote):
    import socle
    return os.path.join(socle.partage("filet"), hote + ".json")


def _notees(hote):
    """Ce que nous avons ajouté la dernière fois : rien d'autre ne se retire."""
    r = _lit(_registre(hote)).get("regles")
    return r if isinstance(r, list) else []


def etat(hote):
    """« posé », « à mettre à jour », « absent »."""
    liste = _liste(_lit(fichier(hote)), hote)
    la = sum(1 for r in regles(hote) if r in liste)
    return "posé" if la == len(regles(hote)) else ("à mettre à jour" if la else "absent")


def change(hote, retire=False):
    """Pose nos interdits (ou les retire) sans toucher aux lignes de l'humain."""
    chemin = fichier(hote)
    j = _lit(chemin)                    # illisible : ValueError, et rien n'est écrit
    liste, notees = _liste(j, hote, creer=True), _notees(hote)
    for r in notees:
        if r in liste:
            liste.remove(r)
    miennes = [] if retire else [r for r in regles(hote) if r not in liste]
    liste.extend(miennes)
    # Le registre d'abord : une coupure entre les deux laisse des lignes notées en
    # trop, qu'on retirera, jamais des lignes à nous qu'on ne reconnaît plus.
    _ecrit(_registre(hote), {"regles": notees + [r for r in miennes if r not in notees]})
    if not liste:                       # ne pas laisser de coquille vide derrière nous
        if hote == "opencode":
            del j["policies"]
        else:
            del j["permissions"]["deny"]
            if not j["permissions"]:
                del j["permissions"]
    if j:
        _ecrit(chemin, j)
    elif os.path.isfile(chemin):
        os.remove(chemin)
    _ecrit(_registre(hote), {"regles": miennes})


def main(args):
    """`harnais filet [opencode|antigravity] [--go] [--retire]` : à blanc sans `--go`."""
    go, retire = "--go" in args, "--retire" in args
    voulus = [a for a in args if not a.startswith("-")]
    inconnus = [a for a in voulus if a not in HOTES]
    if inconnus:
        sys.stderr.write("harnais filet : hôte inconnu « %s » (%s)\n" % (inconnus[0], ", ".join(HOTES)))
        return 2
    code = 0
    for hote in voulus or HOTES:
        if not present(hote):
            sys.stdout.write("%-12s pas installé sur ce poste\n" % hote)
            continue
        try:
            if go:
                change(hote, retire)
            dit = etat(hote)
        except (OSError, ValueError) as e:
            sys.stdout.write("%-12s réglages illisibles, rien n'est écrit : %s (%s)\n"
                             % (hote, fichier(hote), e))
            code = 1
            continue
        sys.stdout.write("%-12s filet %s (%s)\n" % (hote, dit, fichier(hote)))
        if not retire and dit != "posé":
            code = 1
    return code
