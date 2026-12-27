"""Une conversation neuve entre deux chantiers, sur UN CLIC de l'humain (24/12/2026).

Claude Code n'a ni réglage ni crochet pour repartir de zéro : il faut taper `/clear`.
La garde de fin de tour s'en charge en deux temps :
  - un chantier VU OUVERT dans cette conversation se ferme : elle fait poser la question ;
  - l'humain a répondu oui dans le tour : un passeur détaché attend le repos et tape.
Rien sur la foi de l'agent : le oui se lit dans la conversation. Un état absent vaut
« on ne touche à rien » (30/11 : cinq conversations remises à zéro).
Essai sur les seuls dossiers listés dans `~/.claude/harnais-neuf-pilotes`, un par ligne.
"""

import glob
import hashlib
import json
import os
import subprocess
import sys
import time

import socle

ENTETE = "Neuf"
OUI = "Oui, repartir neuf"
NON = "Non, garder celle-ci"
ATTENTE_MAX = 900

MSG = (
    "neuf : le chantier « %s » est fini. Vérifie que l'état et la todo disent où tu en es "
    "puis laisse ta passation (`harnais passation \"où j'en suis, ce qui reste, ce qui attend "
    "l'humain, ce qu'il ne faut pas refaire\"`), puis pose à l'humain UNE question aux "
    "boutons (AskUserQuestion), en-tête « " + ENTETE + " », question « Chantier terminé : je "
    "repars d'une conversation neuve pour le prochain ? L'actuelle reste conservée. Motif → périmètre », deux "
    "voies exactement : « " + OUI + " » et « " + NON + " ». Sur oui, rends la main en une "
    "ligne : la conversation neuve s'ouvre seule. Ne tape rien toi-même.")


def pilote(dossier):
    try:
        with open(os.path.join(socle.maison(), ".claude", "harnais-neuf-pilotes"), encoding="utf-8") as f:
            liste = [os.path.realpath(os.path.expanduser(l.strip())) for l in f if l.strip()]
    except (OSError, ValueError):
        return False
    return os.path.realpath(dossier) in liste


def chantier_fini(todo_texte, temoin):
    """Le nom du chantier qui vient de se fermer, ou None. `temoin` retient le chantier
    vu ouvert dans cette conversation ; sans lui, un parcours fini ne demande rien."""
    import briefing
    p = briefing.etapes_todo(todo_texte or "")
    ouvert = p is not None and any(e["etat"] not in ("x", "X") for e in p[1])
    try:
        with open(temoin, encoding="utf-8") as f:
            vu = f.read().strip()
    except (OSError, ValueError):
        vu = ""
    nom = ((p[0] or "todo") if p else "").strip()
    if ouvert and (not vu or vu == nom):
        try:
            with open(temoin, "w", encoding="utf-8") as f:
                f.write(nom)
        except OSError:
            pass
        return None
    if not vu:
        return None
    try:
        os.remove(temoin)          # une fois par chantier
    except OSError:
        return None
    return vu


def _entrees(chemin):
    """Les dernières entrées du journal de session, de la plus récente à la plus ancienne."""
    try:
        with open(chemin, "rb") as f:
            taille = os.fstat(f.fileno()).st_size
            f.seek(max(0, taille - 3000000))
            brut = f.read().decode("utf-8", "replace")
    except (OSError, ValueError, TypeError):
        return
    for l in reversed(brut.split("\n")):
        try:
            e = json.loads(l)
        except ValueError:
            continue
        if isinstance(e, dict):
            yield e


def _ouvre_un_tour(e):
    """Un message qui n'est ni un résultat d'outil, ni un renvoi de garde."""
    import attente
    p = e.get("attachment")       # arrivé PENDANT le tour, de l'humain ou d'un pair
    if isinstance(p, dict) and p.get("type") == "queued_command":
        return p.get("commandMode") == "prompt"
    if e.get("type") != "user" or e.get("isCompactSummary"):
        return False
    m = e.get("message")
    c = m.get("content") if isinstance(m, dict) else None
    if isinstance(c, list) and c and all(isinstance(x, dict) and x.get("type") == "tool_result"
                                         for x in c):
        return False
    return not attente.renvoi_de_garde(c)


def oui_dans_le_tour(chemin):
    """L'identité de la réponse « oui » donnée dans le tour en cours, ou None. Un message
    arrivé depuis (humain ou pair) ferme le tour : la demande ne tient plus."""
    for e in _entrees(chemin):
        r = e.get("toolUseResult")
        if isinstance(r, dict) and isinstance(r.get("answers"), dict):
            for q in r.get("questions") or []:
                if q.get("header") == ENTETE:
                    if r["answers"].get(q.get("question")) == OUI:
                        return str(e.get("uuid") or e.get("timestamp") or "oui")
                    return None
        if _ouvre_un_tour(e):
            return None
    return None


def dernier_tour(chemin):
    """L'identité du dernier message qui a ouvert un tour."""
    for e in _entrees(chemin):
        if _ouvre_un_tour(e):
            return e.get("uuid")
    return None


def session(sid):
    """Le fichier d'état de la conversation `sid` : {name, status, …}, ou None."""
    conf = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    for f in glob.glob(os.path.join(glob.escape(conf), "sessions", "*.json")):
        try:
            with open(f, encoding="utf-8") as h:
                d = json.load(h)
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and d.get("sessionId") == sid:
            return d
    return None


def seule(s):
    """La frappe vise un NOM : on ne tape que si cette conversation est dans un panneau et
    qu'aucune autre conversation vivante, d'aucun compte, ne porte le même."""
    if not s.get("tmux"):
        return False
    confs = {os.environ.get("CLAUDE_CONFIG_DIR") or "", os.path.join(socle.maison(), ".claude"),
             os.path.join(socle.maison(), ".claude-pro")}
    autres = set()
    for conf in filter(None, confs):
        for f in glob.glob(os.path.join(glob.escape(conf), "sessions", "*.json")):
            try:
                with open(f, encoding="utf-8") as h:
                    d = json.load(h)
                if (str(d.get("name", "")).lower() == str(s.get("name", "")).lower()
                        and d.get("sessionId") != s.get("sessionId")):
                    os.kill(int(d["pid"]), 0)
                    autres.add(d.get("sessionId"))
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
    return not autres


def outil():
    p = os.path.expanduser("~/.local/bin/claude-agents")
    return p if os.access(p, os.X_OK) else None


def passe(sid, chemin, etat=session, taper=None, dors=time.sleep, delai=ATTENTE_MAX, pas=3, unique=seule):
    """Attend le repos puis tape `/clear`. Rend ce qui s'est passé. S'abstient si la
    conversation a changé, si un message est arrivé, ou si le repos ne vient pas."""
    tour = dernier_tour(chemin)
    for _ in range(max(1, delai // pas)):
        dors(pas)
        s = etat(sid)
        if not s or not s.get("name"):
            return "abandon : conversation introuvable"
        if dernier_tour(chemin) != tour:
            return "abandon : un message est arrivé"
        if s.get("status") == "idle":
            if not unique(s):
                return "abandon : impossible de viser cette conversation seule"
            if taper is None:
                o = outil()
                if o is None:
                    return "abandon : l'outil qui tape n'est pas sur ce poste"
                code = subprocess.call([o, "dis", s["name"], "/clear"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                code = taper(s["name"])
            return "tapé" if code == 0 else "échec de la frappe (%s)" % code
    return "abandon : pas de repos en %d s" % delai


def lance(sid, chemin):
    """Le passeur part détaché : la fin de tour ne l'attend pas."""
    subprocess.Popen([sys.executable, os.path.abspath(__file__), sid, chemin],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def garde(dossier, todo_texte, sid, chemin, etat_dir, lanceur=lance):
    """Appelée à chaque fin de tour. Rend le message de renvoi, ou None."""
    if not sid or not chemin or not pilote(dossier):
        return None
    oui = oui_dans_le_tour(chemin)
    if oui:
        fait = os.path.join(etat_dir, sid + ".neuf-fait")
        marque = hashlib.sha1(oui.encode()).hexdigest()[:16]
        try:
            with open(fait, encoding="utf-8") as f:
                if f.read().strip() == marque:
                    return None
        except (OSError, ValueError):
            pass
        with open(fait, "w", encoding="utf-8") as f:
            f.write(marque)
        lanceur(sid, chemin)
        return None
    nom = chantier_fini(todo_texte, os.path.join(etat_dir, sid + ".neuf-ouvert"))
    return MSG % nom if nom else None


if __name__ == "__main__":
    issue = passe(sys.argv[1], sys.argv[2])
    try:
        with open(os.path.join(socle.socle(), "attente", "neuf.log"), "a", encoding="utf-8") as f:
            f.write("%s %s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), sys.argv[1][:8], issue))
    except OSError:
        pass
