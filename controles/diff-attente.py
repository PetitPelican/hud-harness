"""LA FIN DE TOUR, RELUE CONTRE SON TÉMOIN FIGÉ.

Trois choses comparées par cas, et pas une :

  · le CODE DE SORTIE (2 = l'agent est renvoyé au travail) ;
  · le MESSAGE, au caractère près — un garde qui mord avec la mauvaise phrase
    apprend le mauvais geste ;
  · tous les FICHIERS D'ÉTAT écrits, à l'octet.

    python3 controles/diff-attente.py <dossier de travail> [--gel]

Il faut des blocages ET des passages : un hook qui ne fait rien se compare égal
à lui-même. Les cas se jouent en parallèle, chacun dans son bac.
"""
import json, os, re, subprocess, pathlib, sys, datetime
from concurrent.futures import ThreadPoolExecutor

S = pathlib.Path(sys.argv[1])/"att"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import temoins
temoins.efface(S); S.mkdir(parents=True)
RS = os.environ.get("HARNAIS_BIN") or str(pathlib.Path(__file__).resolve().parent.parent/"bin/harnais")
AUJ = datetime.date.today().isoformat()
RECHUTES = "# Avant d'affirmer\n\n- **Une question de contrôle ?**\n\n<!-- ÉCRITURE\nrègle\n-->\n"

T0 = 1700000000        # une date fixe, la même à chaque passage

def dater(d, n):
    """Pose la date du todo à T0 + n. Le code, lui, reste 10 s plus tard quand
    il doit paraître plus récent."""
    t = d/"brain/mind/todo.md"
    os.utime(t, (T0 + n, T0 + n))

def ecrire(p, t):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t)

def monte(nom, todo, *, code=None, deporte=False, carnet=False, zones=None,
          consigne=None, fact_touche=False, vieux_todo=False):
    """Un bac par cas : dépôt et dossier d'état du harnais."""
    base = S/nom; base.mkdir(parents=True)
    d = base/"projet"; d.mkdir()
    data = base/"data"; (data/"attente").mkdir(parents=True)
    ecrire(data/"rechutes.md", RECHUTES)
    g = lambda *a, **kw: subprocess.run(["git","-C",str(kw.get("c", d))]+list(a),
                                        capture_output=True, text=True)
    g("init","-q","-b","main"); g("config","user.name","M"); g("config","user.email","m@x")
    ecrire(d/"brain/fact/base.md", "---\ncap: un cap\n---\n\n## Nature\nx\n"
           + (("\n## Consigne\n%s\n" % consigne) if consigne else ""))
    mind = d/"brain/mind"
    ecrire(mind/"state.md", "---\nmaj: %s\nsante: verte\njalon: J\n---\n" % AUJ)
    ecrire(mind/"todo.md", todo)
    if deporte:                  # `brain/` a son propre dépôt
        subprocess.run(["git","-C",str(d/"brain"),"init","-q","-b","main"],capture_output=True)
        for k,v in (("user.name","M"),("user.email","m@x")):
            subprocess.run(["git","-C",str(d/"brain"),"config",k,v],capture_output=True)
        subprocess.run(["git","-C",str(d/"brain"),"add","-A"],capture_output=True)
        subprocess.run(["git","-C",str(d/"brain"),"commit","-q","-m","x"],capture_output=True)
    if carnet:
        esp = d/"brain/workspace"
        (esp/".etat").mkdir(parents=True)
        ecrire(esp/"LISEZMOI.md", "x\n")
        if zones: ecrire(esp/"ZONES", zones)
    ecrire(d/"src/a.ts", "const a = 1\n")
    g("add","-A"); g("commit","-q","-m","socle")
    if code:
        ecrire(d/"src/a.ts", code)
    if fact_touche and deporte:
        ecrire(d/"brain/fact/base.md", "---\ncap: changé\n---\n")
    if code and not vieux_todo:      # le todo suit le code
        ecrire(mind/"todo.md", todo)
    os.utime(mind/"todo.md", (T0, T0))
    if code:
        # le code paraît plus récent que le todo — c'est ce que la garde lit
        os.utime(d/"src/a.ts", (T0 + 10, T0 + 10))
        if not vieux_todo:
            os.utime(mind/"todo.md", (T0 + 20, T0 + 20))
    return d, data

# DEUX GARDES ÉPROUVÉES AILLEURS (`tests/test_parcours_controle.py`), tenues hors
# du chemin des autres : B20 (« du travail sans étape ») est portée comme déjà
# dite, et le repère de tête du tour précédent est avancé au HEAD courant, pour
# que B1 ne morde que sur le fichier et non sur le commit.
B20_DITE = "attente/sess-1.sans-etape"
B20_TETE = "attente/sess-1.tete-etape"


def lance(d, data):
    (data/"attente").mkdir(parents=True, exist_ok=True)
    (data/B20_DITE).write_text("1")
    rep = data/B20_TETE
    if rep.exists():
        h = subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"],
                           capture_output=True, text=True).stdout.strip()
        if h:
            rep.write_text(h)
    e = dict(os.environ)
    e["CLAUDE_PLUGIN_DATA"] = str(data)
    e["CLAUDE_PROJECT_DIR"] = str(d)
    # AUCUN VRAI JUGE PENDANT LES CONTRÔLES : chaque passage lancerait une
    # douzaine d'appels réels au relecteur.
    e["HARNAIS_RELECTURE_SIMULEE"] = "1"
    e.pop("CLAUDE_PLUGIN_ROOT", None)
    r = subprocess.run([RS, "attente"], cwd=str(d), input=json.dumps({"session_id":"sess-1"}),
                       capture_output=True, text=True, env=e)
    return r.returncode, r.stderr

def etat_fichiers(data):
    out = {}
    for p in sorted((data/"attente").rglob("*")):
        if p.is_file():
            # En `/` partout : sous Windows le nom sortait en `attente\x`, et
            # tout l'état différait du témoin pour un séparateur (28/10/2026).
            out[p.relative_to(data).as_posix()] = p.read_text(errors="replace")
    return out

TODO_OK = ("- [ ] !haut @user **Une question ? oui / non**\n"
           "      oui → on fait ceci.\n"
           "      non → on fait cela.\n"
           "      motif → périmètre\n"
           "      fini quand → tu vois la page en ligne.\n")
TODO_CONSTAT_SANS = ("- [ ] !haut @user ?constat **La page manque ? oui / non**\n"
                     "      oui → on la crée.\n      non → on ferme.\n"
                     "      motif → production\n"
                     "      fini quand → tu la vois.\n")
TODO_CONSTAT_KO = (TODO_CONSTAT_SANS.rstrip("\n")
                   + "\n      ↻ machine :: echo rien-du-tout :: ^ATTENDU$\n")
TODO_CONSTAT_OK = (TODO_CONSTAT_SANS.rstrip("\n")
                   + "\n      ↻ machine :: echo ATTENDU :: ^ATTENDU$\n")
TODO_MAUVAIS = "- [ ] !haut @user **Le service est cassé**\n      un constat, pas une question.\n"
TODO_COCHE = ("- [x] Réparer l'inscription\n      ↗ PO : c'est réparé.\n\n" + TODO_OK)

# LES GESTES ENTRE DEUX TOURS. Cinq gardes sur onze sont INACCESSIBLES à un
# second tour identique : la garde s'arrête net si la date du todo n'a pas
# bougé, et tout ce qui suit — la forme, la liste de contrôle,
# les constats tombés, l'acharnement — vit après cette barrière. Le carnet, lui,
# demande un commit entre les deux. Un contrôle qui ne les traverse jamais ne
# dit RIEN d'elles, et c'est exactement l'erreur qu'il est censé attraper.
def touche(d, n):                    # même contenu, date neuve
    t = d/"brain/mind/todo.md"
    t.write_text(t.read_text()); dater(d, n)
def remplace(txt):
    def f(d, n):
        t = d/"brain/mind/todo.md"
        t.write_text(txt); dater(d, n)
    return f
def commit_src(d, n=0):
    (d/"src"/"b.ts").write_text("const b = 1\n")
    subprocess.run(["git","-C",str(d),"add","-A"], capture_output=True)
    subprocess.run(["git","-C",str(d),"commit","-q","-m","travail"], capture_output=True)

TODO_AUTRE = ("- [ ] !haut @user **Une AUTRE question ? oui / non**\n"
              "      oui → on fait ceci.\n      non → on fait cela.\n"
              "      motif → cap\n"
              "      fini quand → tu vois la page.\n")

def question(n):
    """Une question NEUVE à chaque tour : c'est ce qui rearme la garde des
    rechutes, qui ne compte que les affirmations jamais vues."""
    return ("- [ ] !haut @user **Question numéro %d ? oui / non**\n"
            "      oui → on fait ceci.\n      non → on fait cela.\n"
            "      motif → cap\n"
            "      fini quand → tu vois la page.\n" % n)

CAS = [
 ("code sans todo",      dict(todo=TODO_OK, code="const a = 2\n", vieux_todo=True)),
 ("todo à jour",         dict(todo=TODO_OK)),
 ("constat sans rejeu",  dict(todo=TODO_CONSTAT_SANS)),
 ("constat qui tient",   dict(todo=TODO_CONSTAT_OK)),
 ("constat qui tombe",   dict(todo=TODO_CONSTAT_KO)),
 ("ligne mal formée",    dict(todo=TODO_MAUVAIS)),
 ("carnet, zone touchée",dict(todo=TODO_OK, deporte=True, carnet=True, zones="src/*")),
 ("faits déportés",      dict(todo=TODO_OK, deporte=True, fact_touche=True)),
 ("cible tombée",        dict(todo=TODO_OK, consigne="Zéro page cassée.\n↻ machine :: echo non :: ^oui$")),
 ("cible sans mesure",   dict(todo=TODO_OK, consigne="Zéro page cassée.")),
]

# (nom, réglages, gestes entre les tours) — un tour de plus par geste.
CAS_MULTI = [
 ("constat tombé 2×", dict(todo=TODO_CONSTAT_KO), [touche]),
 ("liste de contrôle",dict(todo=TODO_OK), [remplace(TODO_OK + TODO_AUTRE)]),
 ("acharnement",      dict(todo=TODO_OK, consigne="Zéro page cassée.\n↻ machine :: echo non :: ^oui$"),
                      [touche, touche]),
 ("carnet non versé", dict(todo=TODO_OK, deporte=True, carnet=True, zones="src/*"), [commit_src]),
 # LE PLAFOND DES RECHUTES, DE PART ET D'AUTRE, À L'UNITÉ. Cinq tours, une
 # question NEUVE à chacun : la garde doit mordre trois fois puis se taire.
 # LE DERNIER TOUR DOIT LUI AUSSI PORTER UNE QUESTION NEUVE. Au premier essai,
 # il ne faisait que dater le fichier : la garde ne se déclenchait donc pas, et
 # le tour d'après le seuil n'était jamais joué. Un cas qui s'arrête AVANT le
 # seuil ressemble en tout point à un cas qui le franchit sans dommage.
 # Sans ce cas, le corpus traversait la garde sans jamais toucher son seuil —
 # mesuré le 10/09/2026 en portant le plafond de 3 à 4 : les témoins figés
 # n'ont RIEN vu. Une garde traversée n'est pas une garde éprouvée.
 ("rechutes, le plafond", dict(todo=question(1)),
  [remplace(question(2)), remplace(question(3)), remplace(question(4)),
   remplace(question(5))]),
]

def etat_normalise(d, data):
    """LES FICHIERS D'ÉTAT, RENDUS COMPARABLES À UN TÉMOIN FIGÉ.

    Trois d'entre eux ne peuvent PAS être figés à l'octet, et les figer quand
    même reviendrait à mesurer le bac à sable :
    · `blocages.log` porte un horodatage → on garde les colonnes stables ;
    · `.tete` porte l'empreinte de `HEAD`, propre à chaque dépôt jetable ;
    · `.pousse` porte la date du fichier todo, propre à chaque bac.
    Pour les deux derniers on fige le VERDICT — « il porte bien le HEAD de son
    dépôt » — et pas la valeur. Un témoin qui garderait la valeur échouerait au
    prochain bac, c'est-à-dire toujours, et on apprendrait à l'ignorer.

    Le relecteur est éprouvé à part (`relecteur.py`) : ses deux fichiers sortent
    de la comparaison.
    """
    f = etat_fichiers(data)
    for k in ("attente/projet.relu", "attente/relectures.log", B20_DITE, B20_TETE):
        f.pop(k, None)
    tete = subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    td = d/"brain/mind/todo.md"
    att = "%.0f" % td.stat().st_mtime if td.exists() else "(pas de todo)"
    out = {}
    for k in sorted(f):
        v = f[k]
        if k.endswith("blocages.log"):
            out[k] = [l.split("\t")[1:4] for l in v.splitlines()]
        elif k.endswith(".tete"):
            out[k] = "porte le HEAD de son dépôt" if v.strip() == tete else "HEAD ÉTRANGER : %r" % v
        elif k.endswith(".pousse"):
            out[k] = "porte la date de son todo" if v == att else "DATE ÉTRANGÈRE : %r" % v
        else:
            out[k] = v
    return out

GEL = temoins.gel_demande()
# Le programme doit avoir DÉMARRÉ avant qu'on juge quoi que ce soit : le code 2
# d'un lanceur mort se lirait comme un blocage (mesuré le 23/09/2026).
temoins.exige_que_ca_demarre([RS, "attente"])


def joue(cas):
    """Deux passages au moins : beaucoup de gardes ne mordent qu'au second."""
    nom, kw, gestes = cas if len(cas) == 3 else cas + ((),)
    d, data = monte(re.sub(r"\W+", "_", nom), **kw)
    out = {}
    for tour in range(len(gestes) + 2) if gestes else (1, 2):
        if gestes and tour > 0:
            (gestes[tour - 1] if tour - 1 < len(gestes) else touche)(d, tour * 100)
        code, msg = lance(d, data)
        out["%s · tour %d" % (nom, tour)] = {"code": code, "message": msg.replace(str(d), "<D>")}
    out["%s · état" % nom] = etat_normalise(d, data)
    return out


ecarts, produit = [], {}
with ThreadPoolExecutor(6) as pool:
    for out in pool.map(joue, CAS + CAS_MULTI):
        produit.update(out)
codes = [v["code"] for n, v in produit.items() if not n.endswith(" · état")]
bloc = codes.count(2); passe = len(codes) - bloc

# CE QUE LE CONTRÔLE A VRAIMENT TRAVERSÉ. Sans ce compte, « aucun écart » se lit
# comme « les onze gardes sont portées », alors que six seulement avaient été
# atteintes au premier essai.
vues = set()
for f in S.glob("*/data/attente/blocages.log"):
    for l in f.read_text().splitlines():
        c = l.split("\t")
        if len(c) >= 3: vues.add(c[2])
# LA LISTE DES GARDES QUE CE BANC ÉPROUVE, et rien d'autre. Elle se compare au
# code : le 23/09/2026, il portait QUATORZE gardes et cette liste en
# nommait ONZE. Le contrôle affichait donc « 11/11 » — vert, complet, faux. Un
# dénominateur écrit en dur ne peut pas signaler ce qu'il ignore.
TOUTES = {"B1-code-sans-todo","B5-carnet",
          "B6-faits","B7-constat-sans-rejeu","B9-tombe","B10-rechutes",
          "B11-acharnement","B13-poser"}
# CE QUE CE BANC N'ÉPROUVE PAS, ET QUI SE DIT AU LIEU DE SE TAIRE. Les deux
# suivants existent dans le programme et aucun cas ne les déclenche ici. Les
# omettre de `TOUTES` rendait le verdict vert en les ignorant — c'est la forme
# exacte du défaut que ce fichier est censé attraper. Les y mettre ferait
# échouer un contrôle qui, par ailleurs, mesure bien. On les DÉCLARE donc :
# « pas mesuré » n'est ni « bon » ni « mauvais », et les trois se ressemblent en
# sortie.
SANS_BANC = {"B4-cible", "B12-contredit", "B15-synchro"}  # B15 : controles/synchro.sh
manque = TOUTES - vues
if manque:
    ecarts.append("GARDES JAMAIS ATTEINTES, donc jamais comparées : "
                  + ", ".join(sorted(manque)))
print("gardes traversées : %d/%d — %s"
      % (len(vues & TOUTES), len(TOUTES), ", ".join(sorted(vues & TOUTES))))
# ÉPROUVÉES AILLEURS, ET LA DÉCLARATION SE VÉRIFIE (21/12/2026) : chaque garde
# nomme le fichier qui l'éprouve et un repère qui doit s'y trouver. Une
# déclaration dont le repère a disparu redevient un écart : sinon cette table
# deviendrait la liste où l'on range ce qu'on ne veut plus voir.
_DEPOT = pathlib.Path(__file__).resolve().parent.parent
AILLEURS = {
    "B16-local":      ("controles/faits-experts.sh", "B16-local"),
    "B17-commande":   ("tests/test_attente.py", "class EssaisB17"),
    "B17-refus-auto": ("tests/test_attente.py", "test_un_refus_du_mode_auto_tu_est_rappele_une_fois"),
    "B19-boutons":    ("tests/test_attente.py", "questions_en_clair"),
    "B20-sans-etape": ("tests/test_parcours_controle.py", "class SansEtape"),
    "B21-faits-candidats": ("tests/test_faits.py", "def test_B21_la_fin_de_tour_exige_la_question_une_fois"),
    "B22-etat-a-la-cloture": ("tests/test_etat.py", "def test_B22_la_cloture_sans_etat_renvoie_une_fois_par_session"),
    "B23-todo-deborde": ("tests/test_todo_vivante.py", "def test_la_fin_de_tour_renvoie_une_liste_qui_deborde"),
    "B25-boite": ("tests/test_boite.py", "def test_un_message_arrive_pendant_le_tour_est_remis_a_la_fin"),
    "B24-file-hud": ("tests/test_file_hud.py", "def test_toute_fin_de_tour_dit_ce_qui_reste_une_fois_par_tour"),
}
for _g, (_f, _rep) in sorted(AILLEURS.items()):
    _p = _DEPOT/_f
    if not _p.is_file() or _rep not in _p.read_text(encoding="utf-8"):
        ecarts.append("GARDE DÉCLARÉE ÉPROUVÉE AILLEURS, SANS PREUVE : %s — « %s » "
                      "introuvable dans %s" % (_g, _rep, _f))
# Le code est la source, pas cette liste : si un garde neuf apparaît sans être
# rangé dans l'une des trois, on le dit plutôt que de l'ignorer.
#
# LA SOURCE EST `py/`. Le détecteur a lu un temps un fichier disparu et se taisait :
# cinq gardes (B16 à B19) n'étaient ni éprouvées ici ni déclarées. Une source introuvable, ou qui ne montre pas
# les gardes que ce banc traverse, est désormais un écart : un détecteur aveugle
# ne rend pas un vert.
_sources = sorted((_DEPOT/"py").glob("*.py"))
_codes = set()
for _s in _sources:
    _codes |= set(re.findall(r'"(B\d+-[a-z-]+)"', _s.read_text(encoding="utf-8")))
if not _codes or not TOUTES <= _codes:
    ecarts.append("DÉTECTEUR AVEUGLE : la source des gardes (py/*.py) ne montre pas "
                  "les gardes que ce banc traverse — manquent : "
                  + (", ".join(sorted(TOUTES - _codes)) or "toutes"))
else:
    _inconnus = _codes - TOUTES - SANS_BANC - set(AILLEURS)
    if _inconnus:
        ecarts.append("GARDES DU PROGRAMME ABSENTS DE CE BANC ET NON DÉCLARÉS : "
                      + ", ".join(sorted(_inconnus))
                      + " — les ajouter à TOUTES s'ils sont éprouvés ici, à AILLEURS "
                        "avec leur preuve, à SANS_BANC sinon")
    print("  source des gardes : %d code(s) dans py/, éprouvés ailleurs : %s"
          % (len(_codes), ", ".join(sorted(AILLEURS))))
if SANS_BANC:
    print("  jamais éprouvés par ce banc, donc NI bons NI mauvais : %s"
          % ", ".join(sorted(SANS_BANC)))
print(f"témoins : {bloc} blocages et {passe} passages"
      + ("" if bloc and passe else "   ← TÉMOIN RATÉ"))
if not (bloc and passe):
    ecarts.append("LE BANC N'A PAS MORDU : %d blocage(s), %d passage(s) — il en faut "
                  "au moins un de chaque" % (bloc, passe))

MASQUE = [(str(S), "<bac>")]


def chemins_en_slash(v):
    """SOUS WINDOWS, UN CHEMIN DU BAC S'ÉCRIT EN `\\` : le masque le remplaçait
    par `<bac>` mais laissait la suite en `\\rs_x\\data\\…`, et chaque cas qui
    cite un fichier différait du témoin (mesuré le 28/10/2026). On écrit la
    suite du chemin en `/`, comme sur le Mac où le témoin est figé. Le masque
    lui-même ne suffit pas : le témoin passe la sortie en JSON AVANT de
    masquer, et les `\\` y sont doublés — `<bac>` est donc posé ici."""
    if isinstance(v, str):
        return re.sub(re.escape(str(S)) + r"[^\s\"'`»)]*",
                      lambda m: "<bac>" + m.group(0)[len(str(S)):].replace("\\", "/"), v)
    if isinstance(v, dict):
        return {k: chemins_en_slash(x) for k, x in v.items()}
    if isinstance(v, list):
        return [chemins_en_slash(x) for x in v]
    return v


if os.name == "nt":
    produit = {k: chemins_en_slash(v) for k, v in produit.items()}
if GEL:
    if ecarts:
        raise SystemExit("GEL REFUSÉ :\n  " + "\n  ".join(ecarts))
    f = temoins.fige("attente", [(n, "bac fabriqué", v) for n, v in produit.items()],
                     ("code sans todo · tour 1", "todo à jour · tour 1"),
                     [_DEPOT/"py/attente.py"], MASQUE)
    print("témoin figé :", f)
    sys.exit(0)

e2, ligne = temoins.compare("attente", produit, MASQUE)
ecarts = ecarts + e2
print(ligne)
print()
print("\n\n".join(ecarts[:14]) or f"ÉCARTS : AUCUN sur {len(CAS)+len(CAS_MULTI)} cas")
if len(ecarts) > 14: print(f"\n… et {len(ecarts)-14} autres écarts")
sys.exit(1 if ecarts else 0)
