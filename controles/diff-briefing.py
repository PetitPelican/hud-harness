"""LE BRIEFING D'ENTRÉE, RELU CONTRE SON TÉMOIN FIGÉ.

C'est le seul hook qui INJECTE : une régression ne se verrait pas en refus mais
en texte servi à l'agent, c'est-à-dire nulle part. On compare donc le bloc
entier, au caractère près, chemins annoncés compris.

Les bacs sont fabriqués : seul, à plusieurs, en équipe avec son carnet, sans
faits, réglages illisibles ou absents, et les quatre états d'une cible.

    python3 controles/diff-briefing.py <dossier de travail>
    python3 controles/diff-briefing.py <dossier de travail> --gel   refait le témoin

`--gel` fige ce que rend le programme D'AUJOURD'HUI : à relire dans le `git diff`
du témoin avant de le commiter, c'est la seule preuve que l'écart était voulu.
"""
import datetime, json, os, pathlib, re, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import temoins

S = pathlib.Path(sys.argv[1])/"bf"
temoins.efface(S); S.mkdir(parents=True)
DEPOT = pathlib.Path(__file__).resolve().parent.parent
RS = os.environ.get("HARNAIS_BIN") or str(DEPOT/"bin/harnais")
ARGV = [RS, "briefing"]
DATA = S/"plugindata"; (DATA/"attente").mkdir(parents=True)
MAISON = S/"maison"; MAISON.mkdir()
AUJ = datetime.date.today().isoformat()


def ecrire(p, t):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t)


def bac(nom, forme="mono", settings="ok", cible=None, sans_faits=False, a_la_racine=False):
    """`mono` : brain/ ; `multi` : brain/ et deux agents ; `equipe` : la mémoire
    est le dossier du projet, un dossier par agent, et un carnet commun."""
    d = S/nom; d.mkdir(parents=True)
    g = lambda *a: subprocess.run(["git","-C",str(d)]+list(a), capture_output=True, text=True)
    g("init","-q","-b","main"); g("config","user.name","M"); g("config","user.email","m@x")
    agent = d if forme == "mono" else d/"agents/ios"
    faits = d/"fact" if forme == "equipe" else d/"brain/fact"
    esprit = {"mono": d/"brain/mind", "multi": d/"brain/mind/ios", "equipe": agent}[forme]
    if not sans_faits:
        ecrire(faits/"base.md", "---\ncap: aller là-bas\n---\n\n## Nature\n## Où on va\n")
        ecrire(faits/"stack.md", "## Les outils\n## Les comptes\n")
        # Le seul gabarit d'adoption : une fiche jamais remplie ne se liste pas.
        ecrire(faits/"rules.md", "## Ce qu'on ne franchit pas\n")
    ecrire(esprit/"state.md", f"---\nmaj: {AUJ}\nsante: verte\njalon: J1\n---\n")
    ecrire(esprit/"todo.md",
           "- [ ] !haut @user ?constat **Une question ? 1 / 2**\n"
           "- [ ] @dehors attendre\n- [ ] !bas @user une broutille\n")
    if forme == "multi":
        ecrire(d/"brain/mind/web/state.md", "---\nmaj: 2020-01-01\n---\n")
    if forme == "equipe":
        ecrire(d/"agents/web/state.md", "---\nmaj: 2020-01-01\n---\n")
        q = datetime.datetime.now() - datetime.timedelta(hours=2)
        ecrire(d/("shared/%s-Un-Pair.md" % q.strftime("%Y-%m")),
               "# Carnet d'équipe — Un Pair\n\n"
               "## %s %s · Un Pair · abouti · mesuré\n"
               "Une entrée fabriquée, avec ses trois marqueurs\n"
               "↗ ios : une transmission qui t'est adressée.\n"
               "↻ machine :: echo ATTENDU :: ^ATTENDU$\n"
               "↩ aaaaaaaaaaaa\n"
               % (q.strftime("%Y-%m-%d"), q.strftime("%H:%M")))
        ecrire(d/"shared/.etat/confiance.json", "{}\n")
    if settings == "ok":
        ecrire(agent/".claude/settings.json",
               json.dumps({"permissions":{"defaultMode":"bypassPermissions",
                           "allow":["Bash(ls*)"],"deny":["Bash(rm*)"]}}))
    elif settings == "casse":
        ecrire(agent/".claude/settings.json", "{ pas du json")
    elif settings == "sans-deny":
        ecrire(agent/".claude/settings.json", json.dumps({"permissions":{"allow":[]}}))
    if cible:
        ecrire(DATA/"attente"/(agent.name + ".cible"), cible)
    g("add","-A"); g("commit","-q","-m","socle")
    return d, (d if a_la_racine else agent)


def lance(cwd, projet_dir, evenement="SessionStart"):
    e = dict(os.environ)
    e["CLAUDE_PROJECT_DIR"] = str(projet_dir)
    e["CLAUDE_PLUGIN_DATA"] = str(DATA)
    # LE BAC N'A PAS LA MAISON DU POSTE (21/12/2026) : sinon le briefing lit le
    # compte de celui qui lance le banc, et le bloc change d'un poste à l'autre.
    e["HOME"] = e["USERPROFILE"] = str(MAISON)
    entree = json.dumps({"hook_event_name": evenement, "cwd": str(projet_dir),
                         "session_id": "sess-diff"})
    r = subprocess.run(ARGV, cwd=str(cwd), input=entree, capture_output=True, text=True, env=e)
    s = r.stdout.strip()
    if not s: return None
    try:
        return json.loads(s)["hookSpecificOutput"]["additionalContext"]
    except Exception:
        return {"BRUT": s[:400]}


CAS = [("mono simple",       bac("mono")),
       ("multi-agents",      bac("multi", "multi")),
       ("équipe + carnet",   bac("equipe", "equipe")),
       ("racine d'équipe",   bac("racine", "equipe", a_la_racine=True)),
       ("réglages cassés",   bac("cass", settings="casse")),
       ("aucun deny",        bac("nodeny", settings="sans-deny")),
       ("aucun settings",    bac("nosett", settings="rien")),
       ("sans faits",        bac("nofact", sans_faits=True))]
for v in ("TIENT", "TOMBÉ", "SANS", "MUET"):
    CAS.append((f"cible {v}", bac("cib"+v.replace("É","E"),
        cible=f"{v}\t2026-09-08\t4\tla phrase de la cible")))

# Le programme doit avoir DÉMARRÉ avant qu'on juge quoi que ce soit : un lanceur
# mort rend une sortie qu'on confondrait avec un verdict (23/09/2026).
temoins.exige_que_ca_demarre(ARGV)

ecarts, produit, parle, muet = [], {}, 0, 0
for nom, (d, agent) in CAS:
    a = lance(d, agent)
    if a is None: muet += 1
    else: parle += 1
    if isinstance(a, str):
        for forme, jeton in temoins.graphies(d, "<D>"):
            a = a.replace(forme, jeton)
    produit[nom] = a

# LE CAS `UserPromptSubmit` : muet en régime établi, parlant si un fichier bouge.
d, agent = bac("ups")
lance(d, agent)                                       # première injection
sil = lance(d, agent, "UserPromptSubmit")
produit["UserPromptSubmit-en-regime-etabli"] = "muet" if sil is None else "parle"

print(f"témoins : {parle} briefings servis, {muet} silences — "
      f"UserPromptSubmit muet en régime établi : {sil is None}"
      + ("" if parle and sil is None else "   ← TÉMOIN RATÉ"))
print()

MASQUE = temoins.graphies(S, "<bac>") + [(AUJ, "<auj>")]


def heure_du_passage(texte, cote):
    """L'entrée du carnet fabriqué date de `maintenant − 2 h` : son jour et son
    empreinte changent selon l'heure où l'on joue. Le jour n'est masqué que s'il
    est JUSTE côté programme, pour qu'une date fausse reste un écart."""
    if not isinstance(texte, str):
        return texte
    texte = re.sub(r"↩ [0-9a-f]{6,12}", "↩ <empreinte>", texte)
    attendu = (datetime.datetime.now() - datetime.timedelta(hours=2)).strftime("%m-%d")
    return re.sub(r"(\d\d-\d\d) · Un Pair · ",
                  lambda m: m.group(0) if cote == "produit" and m.group(1) != attendu
                  else "<jour-2h> · Un Pair · ", texte)


if temoins.gel_demande():
    if not parle or sil is not None:
        raise SystemExit("GEL REFUSÉ : témoin manquant")
    f = temoins.fige("briefing", [(n, "bac fabriqué", v) for n, v in produit.items()],
                     ("mono simple", "équipe + carnet"),
                     [DEPOT/"py/briefing.py", DEPOT/"py/memoire.py"], MASQUE)
    print("témoin figé :", f)
    sys.exit(0)

e2, ligne = temoins.compare("briefing", produit, MASQUE, normalise=heure_du_passage)
ecarts += e2
print(ligne)
print()
print("\n\n".join(ecarts) or "ÉCARTS : AUCUN sur %d cas + le silence" % len(CAS))
sys.exit(1 if (ecarts or not parle or sil is not None) else 0)
