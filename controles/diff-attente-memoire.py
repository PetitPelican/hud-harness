"""LA RÉTRO-PROPAGATION, qu'aucun des dix-neuf cas ne touchait.

`resultat()` ne fait quelque chose que si `~/.claude/projects/<chemin
slugifié>/memory/.usage.json` existe ET porte un registre de lecture pour la
session. La clé est le CHEMIN : un bac à sable n'en a pas, donc le mécanisme
restait éteint des deux côtés — et une comparaison qui ne traverse jamais un
chemin de code ne dit rien de ce chemin.

Trois verdicts à couvrir, et ce sont trois multiplicateurs différents :
  · une garde qui mord      → échec MINEUR (0,92)
  · un constat qui TIENT    → succès (1,03)
  · deux TOMBÉ consécutifs  → échec (0,90)

On fabrique donc la mémoire à l'adresse du bac, on lance, on compare le fichier
à l'octet. `--gel` refait le témoin.
"""
import json, os, re, subprocess, pathlib, sys, datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import temoins

S = pathlib.Path(sys.argv[1])/"attmem"
temoins.efface(S); S.mkdir(parents=True)
DEPOT = pathlib.Path(__file__).resolve().parent.parent
RS = os.environ.get("HARNAIS_BIN") or str(DEPOT/"bin/harnais")
# La maison du bac : la mémoire fabriquée ne s'écrit pas dans celle du poste.
MAISON = S/"maison"
AUJ = datetime.date.today().isoformat()
T0 = 1700000000

def bac(nom, todo, niveaux, code=False):
    base = S/nom; base.mkdir(parents=True)
    d = base/"projet"; d.mkdir()
    data = base/"data"; (data/"attente").mkdir(parents=True)
    (data/"rechutes.md").write_text("# x\n\n- **une ligne**\n")
    g = lambda *a: subprocess.run(["git","-C",str(d)]+list(a), capture_output=True, text=True)
    g("init","-q","-b","main"); g("config","user.name","M"); g("config","user.email","m@x")
    for p, t in ((d/"brain/fact/base.md", "---\ncap: c\n---\n"),
                 (d/"brain/mind/state.md", "---\nmaj: %s\nsante: v\njalon: J\n---\n" % AUJ),
                 (d/"brain/mind/todo.md", todo), (d/"src/a.ts", "const a = 1\n")):
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t)
    g("add","-A"); g("commit","-q","-m","socle")
    if code:
        (d/"src/a.ts").write_text("const a = 2\n")
        os.utime(d/"src/a.ts", (T0+10, T0+10))
    os.utime(d/"brain/mind/todo.md", (T0, T0))
    # la mémoire auto, à l'ADRESSE du bac
    # La clé de Claude Code : un tiret par caractère non alphanumérique, jamais fondus.
    slug = "".join(c if c.isalnum() and c.isascii() else "-"
                   for c in str(d.resolve()))
    mem = MAISON/".claude/projects"/slug/"memory"
    mem.mkdir(parents=True)
    u = {"_depuis": AUJ, "_encours": {"sess-1": list(niveaux)}}
    for n in niveaux:
        (mem/(n+".md")).write_text("# %s\n\n> **%s** · 09/09/2026 — parce que\n" % (n, niveaux[n]))
        u[n] = {"vu": AUJ, "n": 2}
    (mem/".usage.json").write_text(json.dumps(u, ensure_ascii=False, indent=1, sort_keys=True))
    return d, data, mem

def lance(d, data):
    e = dict(os.environ); e["HOME"] = e["USERPROFILE"] = str(MAISON)
    e["CLAUDE_PLUGIN_DATA"] = str(data); e["CLAUDE_PROJECT_DIR"] = str(d)
    # AUCUN VRAI JUGE PENDANT LES CONTRÔLES : sans ça chaque passage
    # lancerait une douzaine dappels reels, et consommerait le plafond
    # journalier du relecteur avec des bacs a sable.
    e["HARNAIS_RELECTURE_SIMULEE"] = "1"
    e.pop("CLAUDE_PLUGIN_ROOT", None)
    r = subprocess.run([RS, "attente"], cwd=str(d), input=json.dumps({"session_id":"sess-1"}),
                       capture_output=True, text=True, env=e)
    return r.returncode, r.stderr

NIVEAUX = {"note-mesuree": "mesuré", "note-supposee": "supposé", "note-dite": "dit"}
TODO_OK = ("- [ ] !haut @user **Une question ? oui / non**\n      oui → ceci.\n"
           "      non → cela.\n      fini quand → tu vois.\n")
TODO_TIENT = ("- [ ] !haut @user ?constat **La page manque ? oui / non**\n      oui → ceci.\n"
              "      non → cela.\n      fini quand → tu vois.\n"
              "      ↻ machine :: echo ATTENDU :: ^ATTENDU$\n")

CAS = [("garde qui mord", dict(todo=TODO_OK, niveaux=NIVEAUX, code=True)),
       ("constat qui tient", dict(todo=TODO_TIENT, niveaux=NIVEAUX))]

GEL  = temoins.gel_demande()
temoins.exige_que_ca_demarre([RS, "attente"])

produit, alertes, bouge = {}, [], 0
for nom, kw in CAS:
    d, data, mem = bac(re.sub(r"\W+", "_", nom), **kw)
    avant = (mem/".usage.json").read_text()
    code, _ = lance(d, data)
    apres = (mem/".usage.json").read_text()
    if apres != avant:
        bouge += 1
    else:
        alertes.append("TÉMOIN RATÉ — [%s] la rétro-propagation n'a RIEN bougé : "
                       "ce contrôle ne dit rien d'elle." % nom)
    produit[nom] = {"code": code, "usage": apres}

MASQUE = [(str(S), "<bac>"), (AUJ, "<auj>")]
if GEL:
    if alertes:
        raise SystemExit("GEL REFUSÉ :\n  " + "\n  ".join(alertes))
    cas = [(n, {"todo": kw["todo"], "code_touche": bool(kw.get("code"))}, produit[n])
           for n, kw in CAS]
    f = temoins.fige("attente-mem", cas, ("garde qui mord", "constat qui tient"),
                     [DEPOT/"py/attente.py", DEPOT/"py/usage.py"], MASQUE)
    print("témoin figé :", f)
    sys.exit(0)

ecarts, ligne = temoins.compare("attente-mem", produit, MASQUE)
ecarts = alertes + ecarts
print("%s · %d/%d cas ont fait bouger la confiance" % (ligne, bouge, len(CAS)))
print()
print("\n\n".join(ecarts) or "ÉCARTS : AUCUN — mêmes chiffres, même fichier à l'octet")
sys.exit(1 if ecarts else 0)
