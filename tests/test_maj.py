# -*- coding: utf-8 -*-
"""`harnais maj` (1.3.0) : le paquet à la version du marché, dossier par dossier.
Le CLI est un faux, lancé comme le vrai (un processus, ses enfants) : il écrit le
registre, ment, traîne ou casse selon ce que l'essai lui demande."""
import glob
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import aligne  # noqa: E402
import maj  # noqa: E402
import verrou  # noqa: E402

LANCEUR = os.path.join(os.path.dirname(__file__), "..", "bin", "harnais")
PAQUET = "harnais@atelier"

FAUX = r'''# -*- coding: utf-8 -*-
import json, os, sys, time
ici = os.path.dirname(os.path.abspath(__file__))
def lit(nom):
    with open(os.path.join(ici, nom), encoding="utf-8") as h:
        return json.load(h)
a = sys.argv[1:]
with open(os.path.join(ici, "journal"), "a", encoding="utf-8") as h:
    h.write(json.dumps([os.path.basename(os.getcwd()), a]) + "\n")
conduite = lit("conduite.json")
if "marketplace" in a:
    if conduite.get("marche") == "casse":
        print(json.dumps({"error": "reseau absent"})); sys.exit(1)
    if conduite.get("marche"):
        with open(os.path.join(ici, "marche", ".claude-plugin", "plugin.json"), "w") as h:
            json.dump({"version": conduite["marche"]}, h)
    sys.exit(0)
quoi = conduite.get(os.path.basename(os.getcwd()), "bien")
reg = os.path.join(ici, "installed_plugins.json")
if quoi == "ment":
    print(json.dumps({"message": "already at the latest version"})); sys.exit(0)
if quoi == "voisin":
    ou = [os.getcwd(), os.path.join(ici, "C")]
else:
    ou = [os.getcwd()]
if quoi == "refuse":
    print("Error: pas le droit"); sys.exit(1)
if quoi == "casse":
    open(reg, "w").write('{"version": 2, "plug'); sys.exit(1)
if quoi == "traine":
    time.sleep(3)
    open(os.path.join(ici, "survivant"), "w").close(); sys.exit(0)
v = lit("installed_plugins.json")
voulue = lit(os.path.join("marche", ".claude-plugin", "plugin.json"))["version"]
code = os.path.join(ici, "cache", voulue)
os.makedirs(code, exist_ok=True)
for e in v["plugins"]["harnais@atelier"]:
    if e.get("projectPath") and any(os.path.samefile(e["projectPath"], x) for x in ou) \
            and e["scope"] == a[a.index("--scope") + 1]:
        e.update(version=voulue, installPath=code, gitCommitSha="sha-" + voulue)
with open(reg, "w", encoding="utf-8") as h:
    json.dump(v, h)
'''


class Poste(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.t = os.path.realpath(t.name)
        self.reg = os.path.join(self.t, "installed_plugins.json")
        os.makedirs(os.path.join(self.t, "marche", ".claude-plugin"))
        os.makedirs(os.path.join(self.t, "cache", "0.1.0"))
        self.ecrit("marche/.claude-plugin/plugin.json", {"version": "0.2.0"})
        self.ecrit("known_marketplaces.json", {"atelier": {"installLocation": os.path.join(self.t, "marche")}})
        self.conduite()
        with open(os.path.join(self.t, "faux.py"), "w", encoding="utf-8") as h:
            h.write(FAUX)
        self.claude = os.path.join(self.t, "claude.cmd" if os.name == "nt" else "claude")
        with open(self.claude, "w", encoding="utf-8", newline="") as h:
            if os.name == "nt":
                h.write('@"%s" "%s" %%*\r\n' % (sys.executable, os.path.join(self.t, "faux.py")))
            else:
                h.write('#!/bin/sh\n"%s" "%s" "$@"\n' % (sys.executable, os.path.join(self.t, "faux.py")))
        os.chmod(self.claude, 0o755)
        self.entrees = []
        for nom in ("A", "B", "C"):
            self.dossier(nom)
        p = mock.patch.dict(os.environ, {"HARNAIS_INSCRIPTIONS": self.reg})
        p.start()
        self.addCleanup(p.stop)

    def ecrit(self, nom, v):
        with open(os.path.join(self.t, *nom.split("/")), "w", encoding="utf-8") as h:
            json.dump(v, h)

    def conduite(self, **k):
        self.ecrit("conduite.json", k)

    def dossier(self, nom, version="0.1.0", scope="project", declare=True, inscrit=True):
        d = os.path.join(self.t, nom)
        os.makedirs(os.path.join(d, ".claude"), exist_ok=True)
        if declare is not None:
            self.ecrit(nom + "/.claude/settings.json", {"enabledPlugins": {PAQUET: declare}})
        if inscrit:
            self.entrees.append({"scope": scope, "projectPath": d, "version": version,
                                 "installPath": os.path.join(self.t, "cache", version)})
        self.ecrit("installed_plugins.json",
                   {"version": 2, "plugins": {PAQUET: self.entrees, "autre@x": [{"scope": "user"}]}})
        return d

    def lance(self, *args, noms=("A",), claude=True):
        o = io.StringIO()
        with redirect_stdout(o):
            code = maj.main([os.path.join(self.t, n) for n in noms] + list(args) + ["--json"]
                            + (["--claude", self.claude] if claude else []))
        lignes = o.getvalue().strip().splitlines()
        self.assertEqual(len(lignes), 1, "une seule ligne JSON : %r" % lignes)
        b = json.loads(lignes[0])
        return code, b, {os.path.basename(r["dossier"]): r for r in b["dossiers"]}

    def versions(self):
        with open(self.reg, encoding="utf-8") as h:
            return {os.path.basename(e["projectPath"]): e["version"]
                    for e in json.load(h)["plugins"][PAQUET]}

    def appels(self):
        try:
            with open(os.path.join(self.t, "journal"), encoding="utf-8") as h:
                return [json.loads(l) for l in h]
        except OSError:
            return []

    def brut(self):
        with open(self.reg, "rb") as h:
            return h.read()


class ABlanc(Poste):
    def test_dit_et_n_ecrit_rien(self):
        avant = self.brut()
        code, b, d = self.lance()
        self.assertEqual((code, b["go"], b["voulue"], b["copie_registre"]), (0, False, "0.2.0", None))
        self.assertEqual((d["A"]["etat"], d["A"]["avant"], d["A"]["apres"]), ("a_faire", "0.1.0", "0.1.0"))
        self.assertEqual(self.brut(), avant)
        self.assertEqual(glob.glob(self.reg + ".avant-maj-*"), [])

    def test_rafraichit_le_marche_sauf_si_on_l_en_dispense(self):
        self.conduite(marche="0.3.0")
        self.assertEqual(self.lance("--sans-rafraichir")[1]["voulue"], "0.2.0")
        self.assertEqual(self.appels(), [])
        self.assertEqual(self.lance()[1]["voulue"], "0.3.0")

    def test_sans_rafraichir_se_passe_du_cli(self):
        with mock.patch.object(maj, "trouve_cli", return_value=None):
            self.assertEqual(self.lance("--sans-rafraichir", claude=False)[0], 0)
            self.assertEqual(self.lance(claude=False)[0], 2)


class Pose(Poste):
    def test_go_met_a_jour_et_relit(self):
        code, b, d = self.lance("--go", noms=("A", "B"))
        self.assertEqual((code, d["A"]["etat"], d["B"]["etat"], d["A"]["apres"]),
                         (0, "fait", "fait", "0.2.0"))
        self.assertEqual(self.versions(), {"A": "0.2.0", "B": "0.2.0", "C": "0.1.0"})
        with open(b["copie_registre"], encoding="utf-8") as h:
            self.assertEqual({e["version"] for e in json.load(h)["plugins"][PAQUET]}, {"0.1.0"})

    def test_deja_a_jour(self):
        self.lance("--go")
        n = len(self.appels())
        code, b, d = self.lance("--go", "--sans-rafraichir")
        self.assertEqual((code, d["A"]["etat"], b["copie_registre"]), (0, "rien", None))
        self.assertEqual(len(self.appels()), n)

    def test_la_portee_est_celle_de_l_inscription(self):
        self.dossier("L", scope="local")
        _, _, d = self.lance("--go", noms=("L",))
        self.assertEqual((d["L"]["portee"], d["L"]["etat"]), ("local", "fait"))
        self.assertIn(["L", ["plugin", "update", PAQUET, "--scope", "local", "--json"]], self.appels())

    def test_le_cli_dit_deja_a_jour_a_tort(self):
        self.conduite(B="ment")
        code, _, d = self.lance("--go", noms=("A", "B"))
        self.assertEqual((code, d["B"]["etat"], self.versions()["B"]), (0, "fait", "0.2.0"))
        self.assertEqual(self.versions()["C"], "0.1.0")

    def test_le_cli_ment_et_le_code_n_est_nulle_part(self):
        self.conduite(A="ment")
        code, _, d = self.lance("--go")
        self.assertEqual((code, d["A"]["etat"], self.versions()["A"]), (1, "echec", "0.1.0"))
        self.assertIn("latest version", d["A"]["raison"])

    def test_un_voisin_que_le_cli_fait_monter_est_nomme(self):
        self.conduite(A="voisin")
        code, b, d = self.lance("--go", noms=("A", "B"))
        self.assertEqual((code, d["A"]["etat"], d["B"]["etat"]), (0, "fait", "fait"))
        self.assertEqual([(os.path.basename(x["dossier"]), x["avant"], x["apres"]) for x in b["aussi"]],
                         [("C", "0.1.0", "0.2.0")])
        self.assertEqual(self.lance("--go", noms=("A",))[1]["aussi"], [])

    def test_un_echec_n_arrete_pas_les_suivants(self):
        self.conduite(A="refuse")
        code, _, d = self.lance("--go", noms=("A", "B"))
        self.assertEqual((code, d["A"]["etat"], d["B"]["etat"]), (1, "echec", "fait"))
        self.assertIn("pas le droit", d["A"]["raison"])

    def test_un_registre_casse_est_remis_sans_perdre_les_precedents(self):
        self.conduite(B="casse")
        code, _, d = self.lance("--go", noms=("A", "B", "C"))
        self.assertEqual((code, [d[x]["etat"] for x in "ABC"]), (1, ["fait", "echec", "fait"]))
        self.assertEqual(self.versions(), {"A": "0.2.0", "B": "0.1.0", "C": "0.2.0"})

    def test_trop_long_est_arrete_avec_ses_enfants(self):
        self.conduite(A="traine")
        with mock.patch.object(maj, "DELAI", 1):
            code, _, d = self.lance("--go", "--sans-rafraichir")
        self.assertEqual((code, d["A"]["etat"], self.versions()["A"]), (1, "echec", "0.1.0"))
        self.assertIn("arrêté", d["A"]["raison"])
        time.sleep(3)
        self.assertFalse(os.path.exists(os.path.join(self.t, "survivant")), "un enfant du CLI a survécu")


class Refus(Poste):
    def refuse(self, nom, mot, *args):
        avant = self.brut()
        code, _, d = self.lance("--go", *args, noms=(nom,))
        self.assertEqual((code, d[nom]["etat"]), (1, "refuse"))
        self.assertIn(mot, d[nom]["raison"])
        self.assertEqual(self.brut(), avant)

    def test_dossiers_qui_ne_sont_pas_a_mettre_a_jour(self):
        self.dossier("Eteint", declare=False)
        self.dossier("Muet", declare=None)
        self.dossier("SansInscription", inscrit=False)
        self.dossier("Double")
        self.dossier("Double", scope="local")
        self.dossier("Devant", version="0.10.0")
        for nom, mot in (("Absent", "introuvable"), ("Eteint", "ne déclare pas"), ("Muet", "ne déclare pas"),
                         ("SansInscription", "aucune inscription"), ("Double", "2 inscriptions"),
                         ("Devant", "plus récent")):
            with self.subTest(nom):
                self.refuse(nom, mot)

    def test_eteint_par_le_reglage_local(self):
        self.ecrit("A/.claude/settings.local.json", {"enabledPlugins": {PAQUET: False}})
        self.refuse("A", "ne déclare pas")

    def test_inscrit_mais_code_absent(self):
        self.dossier("Vide", version="0.2.0")
        self.refuse("Vide", "à réinstaller")

    def test_une_autre_version_que_celle_montree(self):
        self.conduite(marche="0.3.0")
        self.refuse("A", "0.3.0", "--voulue", "0.2.0")
        self.assertEqual(self.lance("--go", "--voulue", "0.3.0")[0], 0)

    def test_marche_injoignable(self):
        self.conduite(marche="casse")
        code, _, d = self.lance("--go")
        self.assertEqual((code, d["A"]["etat"], self.versions()["A"]), (1, "echec", "0.1.0"))
        self.assertIn("reseau absent", d["A"]["raison"])

    def test_deja_en_cours(self):
        with verrou.pris(self.reg + aligne.VERROU) as tenu:
            self.assertTrue(tenu)
            self.refuse("A", "déjà en cours")
            o = io.StringIO()
            with redirect_stdout(o):
                self.assertEqual(aligne.main(["--go"]), 1)
            self.assertIn("rien fait", o.getvalue())
        self.assertEqual(self.lance("--go")[0], 0)

    def test_le_verrou_tombe_avec_son_processus(self):
        p = subprocess.Popen([sys.executable, "-c",
                              "import sys,time; sys.path.insert(0, sys.argv[1]); import verrou\n"
                              "with verrou.pris(sys.argv[2]) as t:\n print(t, flush=True); time.sleep(60)",
                              os.path.dirname(maj.__file__), self.reg + aligne.VERROU],
                             stdout=subprocess.PIPE)
        self.addCleanup(p.stdout.close)
        self.assertEqual(p.stdout.readline().strip(), b"True")
        self.refuse("A", "déjà en cours")
        p.kill()
        p.wait()
        self.assertEqual(self.lance("--go")[0], 0)


class NePeutPasCommencer(Poste):
    def rate(self, *args, noms=("A",)):
        code, b, _ = self.lance(*args, noms=noms)
        self.assertEqual((code, b["dossiers"]), (2, []))
        return b["erreur"]

    def test_code_2(self):
        self.assertIn("aucun dossier", self.rate(noms=()))
        self.assertIn("option inconnue", self.rate("--forcer"))
        self.assertIn("--voulue", self.rate_sans_valeur())
        with open(self.reg, "w") as h:
            h.write("{")
        self.assertIn("registre illisible", self.rate("--go"))
        os.remove(self.reg)
        self.assertIn("registre absent", self.rate("--go"))

    def rate_sans_valeur(self):
        o = io.StringIO()
        with redirect_stdout(o):
            code = maj.main(["--json", self.t, "--voulue"])
        self.assertEqual(code, 2)
        return json.loads(o.getvalue())["erreur"]

    def test_cli_absent(self):
        o = io.StringIO()
        with redirect_stdout(o):
            code = maj.main([os.path.join(self.t, "A"), "--json", "--claude", os.path.join(self.t, "nulle-part")])
        self.assertEqual(code, 2)
        self.assertIn("introuvable", json.loads(o.getvalue())["erreur"])


class Lanceur(Poste):
    def test_par_le_lanceur(self):
        o = subprocess.run(["sh", LANCEUR, "maj", os.path.join(self.t, "A"), "--go", "--claude", self.claude],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ), timeout=60)
        s = o.stdout.decode("utf-8")
        self.assertEqual(o.returncode, 0, (s, o.stderr))
        self.assertIn("0.1.0 -> 0.2.0", s)
        self.assertIn("prochain redémarrage", s)


if __name__ == "__main__":
    unittest.main()
