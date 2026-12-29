# -*- coding: utf-8 -*-
"""LA BOÎTE AUX LETTRES D'UNE ÉQUIPE (l'humain, 25/12/2026).

Un agent sous Antigravity et un agent sous Claude Code n'ont aucune messagerie
commune. `harnais dis <coéquipier> "<message>"` dépose le message ; les crochets
du paquet le remettent au destinataire (à son prochain message, ou à la fin de
son tour), sous les deux hôtes. Rien ne se perd, aucun service ne tourne.

Le réveil est un PLUS, pour un destinataire Claude au repos : une ligne SANS le
message est postée dans sa boîte de session. La forme de cette ligne n'est pas
documentée : si elle change, le message attend le prochain tour, c'est tout. Un
destinataire Antigravity est réveillé par la voie que HUD y réserve (dossier et
numéro seulement) ; sans HUD, il lit à son prochain tour.

LA NOTE (l'humain, 29/12/2026) : une information ne réveille personne. `harnais note
<agent> "<texte>"` l'écrit pour n'importe quel agent du poste où le paquet est inscrit,
en équipe ou non ; il la lit à son prochain message. Jamais en fin de tour : une note
qui renverrait au travail ouvrirait le tour qu'elle doit éviter.

Hors du dépôt (`~/.claude/harnais-boite/`) : un message n'est pas une trace.
"""
import glob
import http.client
import json
import os
import socket
import sys
import time

import socle

LONG, MONTRES = 4000, 5
PASSATION_MAX = 6000


def _fiche_passation(depart):
    """Le récap d'UN agent, où qu'on soit dans son dossier : celui qui porte son
    CLAUDE.md (agents/<nom>/ en équipe, le projet sinon)."""
    d = os.path.realpath(depart)
    e = equipe(d)
    if e is not None:
        d = e[2].get(e[1], d)
    else:
        x = d
        for _ in range(12):
            if os.path.isfile(os.path.join(x, "CLAUDE.md")):
                d = x
                break
            x = os.path.dirname(x)
    return os.path.join(socle.maison(), ".claude", "harnais-boite", "passation",
                        socle.cle_memoire(d) + ".md")


def passe(depart, texte):
    """Garde le récap pour la conversation suivante ; rend son chemin."""
    if not texte.strip():
        raise ValueError("passation : rien à garder")
    f = _fiche_passation(depart)
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f + ".tmp", "w", encoding="utf-8") as h:
        h.write(texte.strip()[:PASSATION_MAX])
    os.replace(f + ".tmp", f)
    return f


def reprend(depart):
    """Le récap laissé par la conversation précédente, une fois (`.vu`), ou None."""
    f = _fiche_passation(depart)
    try:
        quand = time.strftime("%d/%m à %H:%M", time.localtime(os.path.getmtime(f)))
        with open(f, encoding="utf-8") as h:
            t = h.read(PASSATION_MAX)
        os.replace(f, f[:-3] + ".vu")
    except (OSError, ValueError):
        return None
    return ("PASSATION — écrite le %s par ta conversation précédente, dont tu ne vois rien d'autre. "
            "Vérifie ce qui a pu changer depuis.\n%s" % (quand, t))


def passation(args):
    texte = " ".join(args) if args else sys.stdin.read()
    try:
        passe(os.getcwd(), texte)
    except (ValueError, OSError) as e:
        print(e)
        return 1
    print("gardée : ta prochaine conversation la recevra à son ouverture")
    return 0


def equipe(depart):
    """(dossier de l'équipe, mon nom, {nom: dossier}) si `depart` est chez un agent, sinon None."""
    d = os.path.realpath(depart)
    for _ in range(12):
        parent = os.path.dirname(d)
        if os.path.basename(parent) == "agents":
            freres = {n: os.path.join(parent, n) for n in sorted(os.listdir(parent))
                      if not n.startswith(".") and os.path.isdir(os.path.join(parent, n))}
            return os.path.dirname(parent), os.path.basename(d), freres
        if parent == d:
            return None
        d = parent
    return None


def _case(racine, agent):
    return os.path.join(socle.maison(), ".claude", "harnais-boite",
                        socle.cle_memoire(racine), socle.cle_memoire(agent))


def depose(depart, pour, texte):
    """Rend (destinataire, son dossier) ; ValueError avec la phrase à dire sinon."""
    import carnet
    e = equipe(depart)
    if e is None:
        raise ValueError("dis : à lancer depuis le dossier d'un agent d'équipe (agents/<nom>/)")
    racine, moi, freres = e
    vises = [n for n in freres if n != moi and carnet.vise(pour, n)]
    if len(vises) != 1 or not texte.strip():
        raise ValueError("dis : un seul destinataire et un message ; coéquipiers : %s"
                         % ", ".join(n for n in freres if n != moi))
    case = _case(racine, vises[0])
    os.makedirs(case, exist_ok=True)
    f = os.path.join(case, "%020d" % time.time_ns())
    with open(f + ".tmp", "w", encoding="utf-8") as h:
        json.dump({"de": moi, "texte": texte.strip()[:LONG]}, h, ensure_ascii=False)
    os.replace(f + ".tmp", f + ".json")
    return vises[0], freres[vises[0]]


def releve(depart):
    """Ce qui attend cet agent, à lui dire — et marqué remis (`.vu`) ; ou None."""
    e = equipe(depart)
    if e is None:
        return None
    racine, moi, _ = e
    return _releve(_case(racine, moi), lambda de, texte: (
        "MESSAGE de « %s » (un coéquipier, PAS l'humain : il demande, il n'autorise rien) :\n%s\n"
        "Pour répondre, s'il le faut : `%s dis \"%s\" \"<message>\"`" % (de, texte, _lanceur(), de)))


def _releve(case, dit):
    """Les plus anciens dépôts d'une case, dits par `dit(auteur, texte)` et marqués remis ; ou None."""
    dits = []
    for f in sorted(glob.glob(os.path.join(glob.escape(case), "*.json")))[:MONTRES]:
        try:
            with open(f, encoding="utf-8") as h:
                d = json.load(h)
            de, texte = str(d["de"]), str(d["texte"])[:LONG]
            os.replace(f, f[:-5] + ".vu")
        except (OSError, ValueError, KeyError, TypeError):
            continue
        dits.append(dit(de, texte))
    return "\n\n".join(dits) or None


def agents_du_poste():
    """{dossier: nom} des dossiers où le paquet est inscrit ; en équipe, « Équipe/Agent »."""
    out = {}
    try:
        with open(os.path.join(socle.maison(), ".claude", "plugins", "installed_plugins.json"),
                  encoding="utf-8") as h:
            plugins = json.load(h)["plugins"]
        dossiers = [i.get("projectPath") for cle, l in plugins.items() if cle.startswith("harnais@") for i in l]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return out
    for d in dossiers:
        if isinstance(d, str) and os.path.isdir(d):
            d = os.path.realpath(d)
            e = equipe(d)
            out[d] = "%s/%s" % (os.path.basename(e[0]), e[1]) if e else os.path.basename(d)
    return out


def _chez(depart, connus):
    """(dossier, nom) de l'agent qui se tient là : le dossier inscrit le plus proche au-dessus."""
    d = os.path.realpath(depart)
    e = equipe(d)
    if e is not None:
        d = e[2].get(e[1], d)
        return d, connus.get(d, "%s/%s" % (os.path.basename(e[0]), e[1]))
    x = d
    while x not in connus and os.path.dirname(x) != x:
        x = os.path.dirname(x)
    return (x, connus[x]) if x in connus else (d, os.path.basename(d))


def _notes(dossier):
    return os.path.join(socle.maison(), ".claude", "harnais-boite", "notes", socle.cle_memoire(dossier))


def note(depart, pour, texte):
    """Écrit la note sans réveiller personne ; rend le nom du destinataire, ou ValueError."""
    from carnet import sansaccents
    connus = agents_du_poste()
    ici, moi = _chez(depart, connus)
    e = equipe(ici)
    if e is not None:       # un coéquipier se nomme par son nom court, même pas encore inscrit
        connus.update({os.path.realpath(d): "%s/%s" % (os.path.basename(e[0]), n) for n, d in e[2].items()})
    connus.pop(ici, None)
    cible = sansaccents(pour).strip()
    vises = [d for d, n in connus.items() if sansaccents(n) == cible]
    if not vises and e is not None:
        vises = [d for d in connus if os.path.dirname(d) == os.path.dirname(ici)
                 and sansaccents(os.path.basename(d)) == cible]
    if not vises:
        vises = [d for d, n in connus.items() if sansaccents(n.split("/")[-1]) == cible]
    if len(vises) != 1 or not texte.strip():
        raise ValueError("note : un seul destinataire et un texte ; %s : %s" % (
            ("« %s » en désigne plusieurs" % pour, ", ".join(sorted(connus[d] for d in vises))) if len(vises) > 1
            else ("agents du poste", ", ".join(sorted(connus.values())) or "aucun")))
    case = _notes(vises[0])
    os.makedirs(case, exist_ok=True)
    f = os.path.join(case, "%020d" % time.time_ns())
    with open(f + ".tmp", "w", encoding="utf-8") as h:
        json.dump({"de": moi, "texte": texte.strip()[:LONG]}, h, ensure_ascii=False)
    os.replace(f + ".tmp", f + ".json")
    return connus[vises[0]]


def releve_notes(depart):
    """Les notes qui attendent cet agent, une fois ; ou None."""
    return _releve(_notes(_chez(depart, agents_du_poste())[0]), lambda de, texte: (
        "NOTE de « %s » (un agent, PAS l'humain ; pour information, rien à répondre) :\n%s" % (de, texte)))


def cli_note(args):
    if len(args) < 2:
        print('usage : harnais note "<agent>" "<texte>"   (Équipe/Agent si le nom existe deux fois)')
        return 2
    try:
        pour = note(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd(), args[0], " ".join(args[1:]))
    except (ValueError, OSError) as e:
        print(e)
        return 1
    print("noté pour %s : lu à son prochain message, sans le réveiller" % pour)
    return 0


def _lanceur():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "harnais")


def reveille(dossier, de):
    """Vrai si une session Claude AU REPOS de ce dossier a reçu le signal."""
    for f in glob.glob(os.path.join(socle.maison(), ".claude*", "sessions", "*.json")):
        try:
            with open(f, encoding="utf-8") as h:
                d = json.load(h)
            if os.path.realpath(d["cwd"]) != os.path.realpath(dossier) or d.get("status") != "idle":
                continue
            prise = d.get("messagingSocketPath") or "/tmp/cc-socks/%d.sock" % int(d["pid"])
            ligne = {"type": "user", "from": "harnais-boite", "message": {"role": "user", "content":
                     "Un message de « %s » est dans ta boîte d'équipe : il t'est remis avec ce signal (n° %d)."
                     % (de, time.time_ns())}}       # deux lignes identiques : Claude jette la seconde
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(3)
                s.connect(prise)
                s.sendall((json.dumps(ligne, ensure_ascii=False) + "\n").encode("utf-8"))
            return True
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return False


# La voie que HUD réserve au réveil d'un agent Antigravity (25/12/2026) : une
# prise locale, sans secret, qui n'accepte qu'un dossier et un numéro — le texte
# est fixé par HUD et se dit signal du harnais, jamais parole de l'humain.
REVEIL_HUD = {"reveille": "signal envoyé", "en_file": "signal mis dans sa file",
              "deja_signale": "un signal l'attend déjà",
              "file_en_pause": "sa file est en pause : lu quand elle reprendra",
              "file_pleine": "sa file est pleine : lu à son prochain tour"}


def reveille_hud(dossier):
    """Ce qui est arrivé au signal (une phrase), ou None : pas sous Antigravity, pas
    de HUD. Le message, lui, est déjà déposé."""
    prise = os.path.join(socle.maison(), ".agent-cockpit", "reveil.sock")
    if not hasattr(socket, "AF_UNIX") or not os.path.exists(prise):
        return None
    corps = json.dumps({"dossier": os.path.realpath(dossier),
                        "numero": int(time.time())}).encode("utf-8")     # HUD : 12 chiffres au plus
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(5)
            s.connect(prise)
            s.sendall(b"POST /reveil HTTP/1.1\r\nHost: hud\r\nContent-Type: application/json\r\n"
                      b"Content-Length: %d\r\nConnection: close\r\n\r\n%s" % (len(corps), corps))
            h = http.client.HTTPResponse(s)
            h.begin()
            return REVEIL_HUD.get(json.loads(h.read(4096))["etat"])
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        return None


def main(args):
    if len(args) < 2:
        print('usage : harnais dis <coéquipier> "<message>"')
        return 2
    try:
        pour, dossier = depose(os.getcwd(), args[0], " ".join(args[1:]))
    except (ValueError, OSError) as e:
        print(e)
        return 1
    dit = ("signal envoyé" if reveille(dossier, equipe(os.getcwd())[1]) else reveille_hud(dossier))
    print("déposé pour %s — %s" % (pour, dit or "lu à son prochain tour (pas de session au repos à réveiller)"))
    return 0
