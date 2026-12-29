"""Les savoir-faire de Claude Code, recopiés là où Antigravity les lit.

Antigravity ne suit ni lien ni dossier hors du projet : ceux d'un agent
(`.claude/skills`) et ceux du poste (`~/.claude/skills`) lui restaient invisibles.
On en tient des copies, refaites à chaque début de session. Une copie porte une
marque ; ce qui n'en porte pas est à quelqu'un et n'est jamais touché."""
import hashlib
import os
import shutil
import subprocess
import sys

import socle

MARQUE = ".harnais-copie"
TROP_GROS = 20 * 1024 * 1024


def _fiches(dossier):
    """[(chemin relatif, chemin)] d'un savoir-faire, liens suivis, sans la marque."""
    out, vus = [], set()
    for ou, sous, noms in os.walk(dossier, followlinks=True):
        reel = os.path.realpath(ou)
        if reel in vus:
            sous[:] = []
            continue
        vus.add(reel)
        sous[:] = sorted(s for s in sous if s not in (".git", "__pycache__", "node_modules"))
        for n in sorted(noms):
            f = os.path.join(ou, n)
            if n != MARQUE and os.path.isfile(f):
                out.append((os.path.relpath(f, dossier), f))
    return out


def _empreinte(dossier):
    h, poids = hashlib.sha256(), 0
    for rel, f in _fiches(dossier):
        with open(f, "rb") as g:
            corps = g.read(TROP_GROS + 1)
        poids += len(corps)
        if poids > TROP_GROS:
            return None
        h.update(("%s\0%d\0" % (rel, len(corps))).encode("utf-8", "surrogateescape"))
        h.update(corps)
    return h.hexdigest()


def _copie(source, cible):
    neuf = cible + ".neuf"
    shutil.rmtree(neuf, ignore_errors=True)
    for rel, f in _fiches(source):
        g = os.path.join(neuf, rel)
        os.makedirs(os.path.dirname(g), exist_ok=True)
        shutil.copy2(f, g)
    with open(os.path.join(neuf, MARQUE), "w", encoding="utf-8") as h:
        h.write("copie tenue par le harnais, refaite depuis %s : ne pas modifier ici\n" % source)
    shutil.rmtree(cible, ignore_errors=True)
    os.replace(neuf, cible)


def recopie(source, cible):
    """(copiés, retirés, laissés) : noms. `laissés` = à quelqu'un d'autre, ou trop gros."""
    faits, retires, laisses = [], [], []
    if os.path.realpath(source) == os.path.realpath(cible):
        return faits, retires, laisses
    attendus = {}
    if os.path.isdir(source):
        for nom in sorted(os.listdir(source)):
            s = os.path.realpath(os.path.join(source, nom))
            if os.path.isfile(os.path.join(s, "SKILL.md")):
                attendus[nom] = s
    for nom, s in attendus.items():
        c = os.path.join(cible, nom)
        try:
            voulu = _empreinte(s)
            a_nous = os.path.isfile(os.path.join(c, MARQUE))
            present = os.path.lexists(c)
            if voulu is None or (present and not a_nous and (os.path.islink(c) or _empreinte(c) != voulu)):
                laisses.append(nom)
                continue
            if a_nous and _empreinte(c) == voulu:
                continue
            os.makedirs(cible, exist_ok=True)
            _copie(s, c)
            faits.append(nom)
        except OSError:
            laisses.append(nom)
    if os.path.isdir(cible):
        for nom in sorted(os.listdir(cible)):
            c = os.path.join(cible, nom)
            if nom not in attendus and os.path.isfile(os.path.join(c, MARQUE)) and not os.path.islink(c):
                shutil.rmtree(c, ignore_errors=True)
                retires.append(nom)
    return faits, retires, laisses


def _hors_de_git(cible):
    """Les copies restent hors de git, par l'exclusion locale du dépôt."""
    if not os.path.isdir(cible):
        return
    def git(*a):
        return subprocess.run(["git", "-C", cible] + list(a), capture_output=True, text=True,
                              timeout=5).stdout.strip()
    try:
        racine, f = git("rev-parse", "--show-toplevel"), git("rev-parse", "--git-path", "info/exclude")
        if not racine or not f:
            return
        f = f if os.path.isabs(f) else os.path.join(cible, f)
        import memoire
        if not memoire.dossier_info(f):
            return
        deja = ""
        if os.path.isfile(f):
            with open(f, encoding="utf-8") as h:
                deja = h.read()
        neufs = []
        for nom in sorted(os.listdir(cible)):
            if os.path.isfile(os.path.join(cible, nom, MARQUE)):
                rel = os.path.relpath(os.path.realpath(os.path.join(cible, nom)), os.path.realpath(racine))
                ligne = "/" + "".join("\\" + x if x in "*?[\\" else x for x in rel.replace(os.sep, "/")) + "/"
                if ligne not in deja.splitlines():
                    neufs.append(ligne)
        if neufs:
            with open(f, "a", encoding="utf-8") as h:
                h.write(("" if not deja or deja.endswith("\n") else "\n") + "\n".join(neufs) + "\n")
    except (OSError, subprocess.SubprocessError):
        pass


def tient(dossier):
    """Met à jour les copies du poste et, si le dossier est inscrit au paquet, les
    siennes. Rend des lignes à dire (vide : rien n'a changé)."""
    import projet_crochets
    maison = socle.maison()
    paires = [("poste", os.path.join(maison, ".claude", "skills"),
               os.path.join(maison, ".gemini", "config", "skills"))]
    if projet_crochets.inscrit(dossier):
        paires.append(("agent", os.path.join(dossier, ".claude", "skills"),
                       os.path.join(dossier, ".agents", "skills")))
    dit = []
    for qui, source, cible in paires:
        faits, retires, laisses = recopie(source, cible)
        if qui == "agent":
            _hors_de_git(cible)
        if faits or retires or laisses:
            dit.append("%s : %d recopié(s), %d retiré(s)%s" % (
                qui, len(faits), len(retires),
                ", laissé(s) tel(s) quel(s) : " + ", ".join(laisses) if laisses else ""))
    return dit


def main(args=None):
    dossier = os.path.abspath(args[0]) if args else os.getcwd()
    dit = tient(dossier)
    print("\n".join(dit) if dit else "savoir-faire à jour")
    return 0
