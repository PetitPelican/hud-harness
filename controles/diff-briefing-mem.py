"""La branche que les douze cas précédents ne touchaient PAS : la ligne
« mémoire à ranger ».

Elle ne s'allume que si `~/.claude/projects/<chemin slugifié>/memory/` existe —
la clé est le CHEMIN, donc un projet copié dans le scratchpad n'a pas de
mémoire, et la branche restait éteinte des deux côtés. Une comparaison qui ne
touche jamais un chemin de code ne dit rien de ce chemin.

Les dates sont masquées une par une — `<auj>`, `<auj-40>` — pour qu'un témoin
daté ne cesse pas de valoir à minuit sans qu'un chiffre faux puisse s'y cacher.
`--gel` le refait avec le programme d'aujourd'hui.

On fabrique donc la mémoire À L'ADRESSE du bac à sable, avec un ménage vieux de
40 jours et des notes jamais servies. Elle est retirée à la fin.
"""
import json, os, re, shutil, subprocess, pathlib, sys, datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import temoins

S = pathlib.Path(sys.argv[1])/"bfmem"
temoins.efface(S); S.mkdir(parents=True)
DEPOT = pathlib.Path(__file__).resolve().parent.parent
RS = os.environ.get("HARNAIS_BIN") or str(DEPOT/"bin/harnais")
AUJ = datetime.date.today()

d = S/"projet"; d.mkdir()
g = lambda *a: subprocess.run(["git","-C",str(d)]+list(a), capture_output=True, text=True)
g("init","-q","-b","main"); g("config","user.name","M"); g("config","user.email","m@x")
(d/"brain/fact").mkdir(parents=True); (d/"brain/mind").mkdir()
(d/"brain/fact/base.md").write_text("---\ncap: un cap\n---\n\n## Nature\n")
(d/"brain/mind/state.md").write_text(f"---\nmaj: {AUJ.isoformat()}\nsante: verte\njalon: J\n---\n")
(d/"brain/mind/todo.md").write_text("- [ ] @user **Une question ? 1 / 2**\n")
g("add","-A"); g("commit","-q","-m","socle")

# La clé de Claude Code : un tiret par caractère non alphanumérique, jamais fondus.
slug = "".join(c if c.isalnum() and c.isascii() else "-"
               for c in str(d.resolve()))
# LA MAISON EST CELLE DU BAC (21/12/2026). Le contrôle écrivait sa mémoire
# fabriquée dans le VRAI `~/.claude/projects/` du poste, et le briefing y lisait
# le compte de celui qui lance le banc (ses réglages) : un
# même code rendait un bloc différent selon le poste.
MAISON = S/"maison"
mem = MAISON/".claude/projects"/slug/"memory"
temoins.efface(mem.parent); mem.mkdir(parents=True)
for i in range(5):
    (mem/f"note-{i}.md").write_text(f"# note {i}\n")
(mem/"MEMORY.md").write_text("- index\n")
vieux = (AUJ - datetime.timedelta(days=40)).isoformat()
usage = {"_depuis": vieux, "_menage": vieux,
         "note-0": {"vu": AUJ.isoformat(), "n": 3},
         "note-1": {"vu": vieux, "n": 1},
         "note-2": {"epingle": True, "vu": vieux, "n": 1}}
ref = json.dumps(usage, ensure_ascii=False, indent=1, sort_keys=True)
(mem/".usage.json").write_text(ref)

def lance(argv):
    e = dict(os.environ); e["CLAUDE_PROJECT_DIR"] = str(d)
    e["HOME"] = e["USERPROFILE"] = str(MAISON)
    e.pop("CLAUDE_PLUGIN_DATA", None)
    entree = json.dumps({"hook_event_name": "SessionStart", "cwd": str(d),
                         "session_id": "s"})
    r = subprocess.run(argv, cwd=str(d), input=entree, capture_output=True, text=True, env=e)
    try:    return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
    except Exception: return None

GEL  = temoins.gel_demande()
ARGV = [RS, "briefing"]
# Le programme comparé doit avoir DÉMARRÉ avant qu'on juge quoi que ce soit :
# un lanceur mort rend une sortie qu'on confondrait avec un verdict (23/09/2026).
temoins.exige_que_ca_demarre(ARGV)

a = lance(ARGV)
apres = (mem/".usage.json").read_bytes().decode("utf-8")

MASQUE = [(str(S), "<bac>"), (slug, "<slug>"), (vieux, "<auj-40>"),
          (AUJ.isoformat(), "<auj>")]
ligne_mem = [x for x in (a or "").splitlines() if x.startswith("mémoire:")]
alertes = []
if not ligne_mem:
    alertes.append("TÉMOIN RATÉ — la branche « mémoire à ranger » ne s'est PAS "
                   "allumée : ce contrôle ne dit rien d'elle.")

produit = {"briefing-servi": a or "(aucun)", "usage-reecrit": apres}

if GEL:
    if alertes:
        temoins.efface(mem.parent)
        raise SystemExit("GEL REFUSÉ :\n  " + "\n  ".join(alertes))
    cas = [("briefing-servi", "mémoire fabriquée : 5 notes, ménage vieux de 40 j",
            produit["briefing-servi"]),
           ("usage-reecrit", "le registre après passage du hook",
            produit["usage-reecrit"])]
    f = temoins.fige("briefing-mem", cas, ("briefing-servi", "usage-reecrit"),
                     [DEPOT/"py/briefing.py", DEPOT/"py/usage.py"], MASQUE)
    temoins.efface(mem.parent)
    print("témoin figé :", f)
    sys.exit(0)

ecarts, ligne = temoins.compare("briefing-mem", produit, MASQUE)
ecarts = alertes + ecarts
print("%s · %s" % (ligne, ligne_mem[0] if ligne_mem else "AUCUNE ligne mémoire"))
print()
print("\n\n".join(ecarts) or "ÉCARTS : AUCUN — même ligne servie, même registre réécrit")
temoins.efface(mem.parent)
sys.exit(1 if ecarts else 0)
