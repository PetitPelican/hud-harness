# -*- coding: utf-8 -*-
"""Les essais de la garde de commit."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import env_windows  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))

import mind_guard
from mind_guard import (NOMS_MIND, aujourd_hui, autorise, champ, entete, est_du_code,
                        lot_courant, noms_fact, verifie_state)


class Essais(unittest.TestCase):

    def test_le_plafond_porte_sur_les_noms(self):
        """LE PLAFOND PORTE SUR LES NOMS, et il a deux mots distincts.

        La règle « jamais un 5ᵉ fichier de faits, jamais un 3ᵉ d'esprit, sans le
        demander » vivait dans le socle depuis toujours et n'était vérifiée
        NULLE PART : un `fact/extra.md` indexé passait sans un mot, le 10/09/2026.
        """
        for n in ["base.md", "architecture.md", "stack.md", "rules.md", "roles.md"]:
            self.assertIn(n, noms_fact(), "%s devrait être admis" % n)
        # CE QUE LE PLAFOND REFUSE — sinon on épingle une liste qui dit oui à tout.
        for n in ["extra.md", "notes.md", "base.txt", "Base.md"]:
            self.assertNotIn(n, noms_fact(), "%s devrait être refusé" % n)
        # `todo-fait.md` : l'archive que `harnais parcours range` écrit (lot 1.9).
        self.assertEqual(NOMS_MIND, ["state.md", "todo.md", "todo-fait.md", "todo-sommeil.md"])
        self.assertNotIn("belief.md", NOMS_MIND)

        # `fact-neuf` VAUT `fact-ok` — la hiérarchie, pas une clé partagée.
        # Sans elle la serrure ne s'ouvrirait jamais : `autorise()` ancre le mot
        # en FIN de commande, deux mots ne peuvent donc pas cohabiter.
        self.assertTrue(autorise("git commit -m x # fact-neuf", "fact-neuf"))
        self.assertFalse(autorise("git commit -m x # fact-ok", "fact-neuf"))
        # ET L'INVERSE RESTE FAUX : `fact-ok` n'autorise pas un 5ᵉ nom.
        self.assertFalse(autorise("git commit -m x # fact-neuf", "mind-neuf"))

    def test_l_echappatoire_se_lit_en_FIN_de_commande(self):
        self.assertTrue(autorise("git commit -m x # mind-ok", "mind-ok"))
        self.assertTrue(autorise("git commit -m x #fact-ok  ", "fact-ok"))
        self.assertTrue(autorise("git commit -m x # fact-ok\n", "fact-ok"))
        # LE DÉFAUT RÉPARÉ : une sous-chaîne n'importe où désarmait le garde.
        self.assertFalse(autorise("git checkout -b essai-fact-ok && git commit -m x", "fact-ok"))
        self.assertFalse(autorise("git commit -m 'répare fact-ok un jour'", "fact-ok"))
        self.assertFalse(autorise("git commit -m x", "mind-ok"))
        # UNE CLÉ, UNE SERRURE : `mind-ok` n'ouvre pas la serrure des faits.
        self.assertFalse(autorise("git commit -m x # mind-ok", "fact-ok"))

    def test_l_entete_se_lit_comme_le_tableau_de_bord(self):
        e = entete("---\nmaj: 2026-09-09\ncap: aller là   # un commentaire\n---\n\ntexte")
        self.assertEqual(champ(e, "maj"), "2026-09-09")
        self.assertEqual(champ(e, "cap"), "aller là")
        # TÉMOINS NÉGATIFS : pas d'en-tête, en-tête non fermé, texte nu.
        self.assertEqual(entete("texte sans en-tête"), [])
        self.assertEqual(entete("---\nmaj: x\n"), [])
        self.assertEqual(entete(""), [])

    def test_le_state_est_juge_sur_sa_structure_puis_sa_fraicheur(self):
        ok = "---\nmaj: %s\nsante: verte\njalon: x\n---\n" % aujourd_hui()
        self.assertEqual(verifie_state(ok), [])
        # structure : sans en-tête, le projet DISPARAÎT du tableau de bord
        m = verifie_state("rien")
        self.assertEqual(len(m), 1)
        self.assertEqual(m[0][0], "structure")
        # structure : champ manquant
        m = verifie_state("---\nmaj: %s\n---\n" % aujourd_hui())
        self.assertTrue(any(k == "structure" and "`sante:`" in v for k, v in m))
        # structure : date qui n'est pas une date
        m = verifie_state("---\nmaj: hier\nsante: v\njalon: x\n---\n")
        self.assertTrue(any(k == "structure" and "« hier »" in v for k, v in m))
        # fraîcheur : date valide mais pas celle du jour
        m = verifie_state("---\nmaj: 2020-01-01\nsante: v\njalon: x\n---\n")
        self.assertEqual(len(m), 1)
        self.assertEqual(m[0][0], "fraicheur")

    def test_le_harnais_de_l_agent_n_est_pas_du_code_projet(self):
        self.assertTrue(est_du_code("src/a.ts", ""))
        self.assertTrue(est_du_code("truc.py", ""))
        self.assertTrue(est_du_code("agents/ios/src/a.ts", "agents/ios/"))
        # LES DEUX JEUX DE PRÉFIXES, et c'est le défaut que ça répare :
        self.assertFalse(est_du_code("agents/ios/.claude/hooks/x.py", "agents/ios/"))
        self.assertFalse(est_du_code("brain/fact/base.md", ""))
        self.assertFalse(est_du_code("docs/decisions.md", ""))
        self.assertFalse(est_du_code(".logs/2026-09-09.md", ""))
        self.assertFalse(est_du_code("site/index.html", ""), "rendu généré")
        # L'espace des livrables (12/10/2026) : ce qu'un agent produit n'est pas du code.
        self.assertFalse(est_du_code("assets/requete.sql", ""))
        self.assertFalse(est_du_code("assets/OPS/analyse.ipynb", ""))
        self.assertFalse(est_du_code("agents/ops/assets/plan.py", "agents/ops/")
                         , "au pied d'un lot")
        self.assertFalse(est_du_code("assets/OPS/a.ts", "agents/ops/"), "à la racine du projet, vu d'un lot")
        # Témoins négatifs : seul le dossier de la RACINE est l'espace des livrables.
        self.assertTrue(est_du_code("src/assets/app.js", ""), "les assets d'un site restent du code")
        self.assertTrue(est_du_code("assets.py", ""), "un fichier n'est pas un dossier")
        self.assertTrue(est_du_code("agents/ops/src/assets/a.ts", "agents/ops/"))
        self.assertTrue(est_du_code("site/_content/a.py", ""), "mais son contenu, si")
        self.assertFalse(est_du_code("LISEZMOI.md", ""))


class Faits(unittest.TestCase):
    """Le garde des faits devant un vrai dépôt."""

    RACINE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

    def depot(self):
        p = os.path.realpath(tempfile.mkdtemp(prefix="mind-guard-"))
        self.addCleanup(shutil.rmtree, p, True)
        self.git(p, "init", "-q", "-b", "main")
        os.makedirs(os.path.join(p, "brain/fact"))
        os.makedirs(os.path.join(p, "brain/mind"))
        os.makedirs(os.path.join(p, "agents/ios"))
        for n in ("base", "architecture", "stack", "rules"):
            self.ecris(p, "brain/fact/%s.md" % n, "---\ncap: x\n---\n")
        self.ecris(p, "brain/mind/state.md", "---\nmaj: 2026-10-12\nsante: vert\njalon: x\n---\n")
        self.git(p, "add", "-A")
        self.git(p, "commit", "-qm", "init")
        return p

    def git(self, d, *a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t"] + list(a), cwd=d,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

    def ecris(self, d, f, t):
        with open(os.path.join(d, f), "a", encoding="utf-8") as h:
            h.write(t)

    def refus(self, cwd):
        """Le hook, lancé comme Claude Code le lance : (code, raison du refus ou None)."""
        maison = tempfile.mkdtemp(prefix="mind-guard-maison-")
        self.addCleanup(shutil.rmtree, maison, True)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": maison,
               "CLAUDE_PLUGIN_DATA": os.path.join(maison, "donnees"), "LANG": "C.UTF-8"}
        env = dict(env_windows.essentiel(), **env)
        entree = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git commit -m x"}})
        r = subprocess.run([sys.executable, os.path.join(self.RACINE, "py", "main.py"), "mind-guard"],
                           cwd=cwd, env=env, input=entree.encode("utf-8"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        sortie = r.stdout.decode("utf-8", "replace").strip()
        if not sortie:
            return r.returncode, None
        return r.returncode, json.loads(sortie)["hookSpecificOutput"]["permissionDecisionReason"]

    def test_l_archive_de_la_todo_se_commite(self):
        """Lot 1.9 : `todo-fait.md`, écrit par `harnais parcours range --go`, était
        refusé comme « fichier d'état que le socle ne prévoit pas »."""
        p = self.depot()
        self.ecris(p, "brain/mind/todo-fait.md", "# Fait\n\n- [x] une\n")
        self.git(p, "add", "-A")
        self.assertNotIn("ne prévoit pas", self.refus(p)[1] or "")
        # TÉMOIN : un autre nom reste refusé.
        self.ecris(p, "brain/mind/notes.md", "x\n")
        self.git(p, "add", "-A")
        self.assertIn("ne prévoit pas (notes.md)", self.refus(p)[1] or "")

    def test_une_tache_neuve_de_plus_de_mille_caracteres_est_refusee(self):
        """Lot 1.9 : la todo dit ce qui reste à faire, pas le récit. Une tâche
        déjà là avant ce commit n'est pas jugée (le rangement s'en charge)."""
        p = self.depot()
        vieille = "- [ ] vieille " + "mot " * 300 + "\n"
        self.ecris(p, "brain/mind/todo.md", "# todo\n\n" + vieille)
        self.git(p, "add", "-A")
        self.git(p, "commit", "-qm", "todo", "--no-verify")
        self.ecris(p, "brain/mind/todo.md", "- [ ] courte\n")
        self.git(p, "add", "-A")
        self.assertNotIn("1 000 caractères", self.refus(p)[1] or "", "TÉMOIN : l'ancienne passe")
        self.ecris(p, "brain/mind/todo.md", "- [ ] neuve " + "récit " * 200 + "\n      suite\n")
        self.git(p, "add", "-A")
        raison = self.refus(p)[1] or ""
        self.assertIn("1 000 caractères", raison)
        self.assertIn("neuve récit", raison)
        self.assertNotIn("vieille", raison)

    def test_l_echantillon_garde_les_n_premiers_puis_des_points_de_suite(self):
        self.assertEqual(mind_guard.echantillon(["a", "b", "c", "d"], 4), "a, b, c, d")
        self.assertEqual(mind_guard.echantillon(["a", "b", "c", "d", "e"], 4), "a, b, c, d, …")
        self.assertEqual(mind_guard.echantillon([], 4), "")

    def test_le_refus_cite_quatre_fichiers_de_faits_puis_des_points_de_suite(self):
        """Cinq fichiers de faits indexés : quatre cités, puis « … »."""
        p = self.depot()
        for n in ("base", "architecture", "stack", "rules", "roles"):
            self.ecris(p, "brain/fact/%s.md" % n, "x\n")
        self.git(p, "add", "-A")
        code, raison = self.refus(p)
        self.assertIsNotNone(raison, "le commit des faits doit être refusé")
        self.assertIn("ce commit modifie les faits "
                      "(brain/fact/architecture.md, brain/fact/base.md, brain/fact/roles.md, brain/fact/rules.md, …)", raison)
        self.assertNotIn("stack.md", raison.split("Ces fichiers")[0], "le cinquième n'est pas cité")

    def test_quatre_fichiers_de_faits_sont_cites_sans_points_de_suite(self):
        p = self.depot()
        for n in ("base", "architecture", "stack", "rules"):
            self.ecris(p, "brain/fact/%s.md" % n, "x\n")
        self.git(p, "add", "-A")
        code, raison = self.refus(p)
        self.assertIn("(brain/fact/architecture.md, brain/fact/base.md, brain/fact/rules.md, brain/fact/stack.md)", raison)

    def test_un_agent_de_lot_retrouve_les_faits_du_projet_au_dessus_de_lui(self):
        """Lancé depuis `agents/ios/`, toucher aux faits de la racine (`brain/fact/`) reste refusé
        (refus, `brain/fact/base.md`)."""
        p = self.depot()
        self.ecris(p, "brain/fact/base.md", "x\n")
        self.git(p, "add", "-A")
        code, raison = self.refus(os.path.join(p, "agents", "ios"))
        self.assertIsNotNone(raison, "depuis un lot, les faits de la racine ne sont plus gardés")
        self.assertIn("(brain/fact/base.md)", raison)

    def test_le_lot_se_lit_depuis_la_racine_avec_ou_sans_memoire(self):
        nu = os.path.realpath(tempfile.mkdtemp(prefix="mind-guard-nu-"))
        self.addCleanup(shutil.rmtree, nu, True)
        self.git(nu, "init", "-q", "-b", "main")
        os.makedirs(os.path.join(nu, "agents", "ios"))
        for p in (self.depot(), nu):
            agent = os.path.join(p, "agents", "ios")
            with mock.patch.object(mind_guard, "_cwd", lambda depart: depart):
                self.assertEqual(lot_courant(agent), "agents/ios/")
                self.assertEqual(lot_courant(p), "")

    def test_le_harnais_du_projet_modifie_depuis_un_lot_n_est_pas_du_code_pour_la_fin_de_tour(self):
        """Depuis `agents/ios/`, un `.claude/hooks/x.py` modifié à la RACINE est le harnais du projet,
        pas du code : la garde de fin de tour ne réclame pas de todo. Si le
        projet était pris pour le lot, ce fichier compterait comme code et le tour serait renvoyé."""
        p = os.path.realpath(tempfile.mkdtemp(prefix="mind-guard-lot-"))
        self.addCleanup(shutil.rmtree, p, True)
        self.git(p, "init", "-q", "-b", "main")
        for n in ("base", "architecture", "stack", "rules"):
            os.makedirs(os.path.join(p, "brain/fact"), exist_ok=True)
            self.ecris(p, "brain/fact/%s.md" % n, "cap: x\n")
        os.makedirs(os.path.join(p, "brain/mind/ios"))
        os.makedirs(os.path.join(p, ".claude/hooks"))
        self.ecris(p, "brain/mind/ios/state.md", "---\nmaj: 2026-10-12\nsante: vert\njalon: x\n---\n")
        self.ecris(p, "brain/mind/ios/todo.md", "# todo\n")
        os.makedirs(os.path.join(p, "agents/ios"))
        self.ecris(p, ".claude/hooks/x.py", "print(0)\n")
        self.git(p, "add", "-A")
        self.git(p, "commit", "-qm", "init")
        self.ecris(p, ".claude/hooks/x.py", "print(1)\n")
        recent = os.path.getmtime(os.path.join(p, "brain/mind/ios/todo.md")) + 10
        os.utime(os.path.join(p, ".claude/hooks/x.py"), (recent, recent))
        maison = tempfile.mkdtemp(prefix="mind-guard-maison-")
        self.addCleanup(shutil.rmtree, maison, True)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": maison,
               "CLAUDE_PLUGIN_DATA": os.path.join(maison, "donnees"), "LANG": "C.UTF-8"}
        env = dict(env_windows.essentiel(), **env)
        r = subprocess.run([sys.executable, os.path.join(self.RACINE, "py", "main.py"), "attente"],
                           cwd=os.path.join(p, "agents", "ios"), env=env,
                           input=b'{"session_id":"s1"}', stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))


class Verdicts(unittest.TestCase):
    """Les cas de l'ancien contrôle à témoin figé, retiré le 29/12/2026, sur un projet
    à `brain/` : des refus ET des passages, chacun jugé sur son motif."""

    git = Faits.git
    COMMIT = "git commit -m x"

    @classmethod
    def setUpClass(cls):
        cls.d = os.path.realpath(tempfile.mkdtemp(prefix="mind-guard-verdicts-"))
        cls.addClassCleanup(shutil.rmtree, cls.d, True)
        cls.sain, cls.autre = (cls.projet(cls(), n) for n in ("sain", "autre"))

    def setUp(self):
        import socle
        self.p = self.sain
        for patch in (mock.patch.object(socle, "profil_expert", lambda *a: False),
                      mock.patch.object(mind_guard, "_cwd", lambda depart: self.ou or depart)):
            patch.start()
            self.addCleanup(patch.stop)
        self.ou = None
        for d in (self.sain, self.autre):
            self.addCleanup(self.git, d, "reset", "-q", "--hard")

    def projet(self, nom):
        p = os.path.join(self.d, nom)
        os.makedirs(p)
        self.git(p, "init", "-q", "-b", "main")
        self.pose(p, etat=self.etat(maj="2026-01-01"), cap="---\ncap: x\n---\n")
        self.git(p, "commit", "-qm", "init")
        return p

    @staticmethod
    def etat(maj=None, champs="sante: vert\njalon: x\n"):
        return "---\nmaj: %s\n%s---\n\ntexte\n" % (maj or aujourd_hui(), champs)

    def pose(self, p, etat=None, cap=None, code=None):
        for f, t in (("brain/mind/state.md", etat), ("brain/fact/base.md", cap), ("src/a.ts", code)):
            if t is not None:
                f = os.path.join(p, f)
                os.makedirs(os.path.dirname(f), exist_ok=True)
                with open(f, "w", encoding="utf-8", newline="") as h:
                    h.write(t)
        self.git(p, "add", "-A")

    def juge(self, commande=COMMIT):
        return mind_guard.juge(json.dumps({"tool_name": "Bash", "tool_input": {"command": commande}}), self.p)

    def test_du_code_avec_un_etat_frais_passe_et_sans_etat_est_refuse(self):
        self.pose(self.p, code="const a = 1\n")
        self.assertIn("(src/a.ts) sans mise à jour de `brain/mind/state.md`", self.juge())
        self.assertIsNone(self.juge(self.COMMIT + " # mind-ok"))
        self.pose(self.p, etat=self.etat())
        self.assertIsNone(self.juge())

    def test_un_etat_illisible_est_refuse_meme_sans_code(self):
        for etat, dit in (("pas d'en-tête du tout\n", "il n'a plus d'en-tête `---`"),
                          (self.etat(champs=""), "il lui manque `sante:`, `jalon:`")):
            self.pose(self.p, etat=etat)
            m = self.juge()
            self.assertIn("`brain/mind/state.md` ne serait plus lisible par le tableau de bord", m)
            self.assertIn(dit, m)
            self.assertIn("(`git add brain/mind/state.md`)", m)
            self.assertIsNone(self.juge(self.COMMIT + " # mind-ok"))
            self.assertIsNone(self.juge("git status"), "TÉMOIN : ce n'est pas un commit")

    def test_un_etat_date_d_un_autre_jour_n_est_pas_a_jour(self):
        self.pose(self.p, etat=self.etat(maj="2020-01-01"), code="const a = 1\n")
        m = self.juge()
        self.assertIn("n'est pas à jour", m)
        self.assertIn("`maj:` porte 2020-01-01", m)

    def test_un_etat_frais_sans_code_passe(self):
        self.pose(self.p, etat=self.etat())
        self.assertIsNone(self.juge())

    def test_les_faits_ne_s_ouvrent_que_par_leur_mot_en_fin_de_commande(self):
        self.pose(self.p, etat=self.etat(), cap="---\ncap: ailleurs\n---\n", code="const a = 1\n")
        for commande in (self.COMMIT, "git commit -m 'fact-ok un jour'", self.COMMIT + " # mind-ok"):
            self.assertIn("(brain/fact/base.md)", self.juge(commande) or "", commande)
        self.assertIsNone(self.juge(self.COMMIT + " # fact-ok"))

    def test_un_fichier_de_memoire_non_prevu_se_demande(self):
        for f, mot, dit in (("brain/fact/journal.md", "fact-neuf", "un fichier de faits que le socle ne prévoit pas"),
                            ("brain/mind/notes.md", "mind-neuf", "un fichier d'état que le socle ne prévoit pas")):
            with open(os.path.join(self.p, f), "w", encoding="utf-8") as h:
                h.write("x\n")
            self.pose(self.p, etat=self.etat())
            self.assertIn(dit, self.juge(self.COMMIT + " # fact-ok") or "", f)
            self.assertIsNone(self.juge(self.COMMIT + " # fact-ok # " + mot), f)
            self.git(self.p, "reset", "-q", "--hard")

    def test_les_lignes_se_coupent_sans_en_perdre(self):
        for texte, attendu in (("a\r\nb", ["a", "b"]), ("a\nb\n", ["a", "b"]), ("a\r", ["a\r"]), ("", [])):
            self.assertEqual(mind_guard._lignes(texte), attendu, repr(texte))

    def test_un_projet_sans_cap_ne_commite_pas_de_code(self):
        self.pose(self.p, etat=self.etat(), cap="---\nautre: x\n---\n")
        self.assertIsNone(self.juge(self.COMMIT + " # fact-ok"), "TÉMOIN : sans code, rien à dire")
        self.pose(self.p, code="const a = 1\n")
        self.assertIn("`brain/fact/base.md` ne porte pas de `cap:`", self.juge(self.COMMIT + " # fact-ok"))

    def test_le_cap_se_lit_dans_l_index_puis_dans_le_dernier_commit(self):
        self.git(self.p, "rm", "-q", "--cached", "brain/fact/base.md")
        self.pose(self.p, etat=self.etat(), code="const a = 1\n")
        self.git(self.p, "rm", "-q", "--cached", "brain/fact/base.md")
        self.assertIsNone(self.juge(self.COMMIT + " # fact-ok"), "l'index ne l'a plus, HEAD le porte")

    def test_l_index_juge_est_celui_du_dossier_courant(self):
        """Deux dépôts : l'agent est déclaré dans l'un, git tourne dans l'autre."""
        self.pose(self.autre, etat="pas d'en-tête du tout\n")
        self.p = self.autre
        self.assertIsNotNone(self.juge(), "TÉMOIN : jugé chez lui, il est refusé")
        self.pose(self.sain, etat=self.etat(), code="const a = 1\n")
        self.ou = self.sain
        self.assertIsNone(self.juge())


class SansMemoireServie(unittest.TestCase):
    """Un dépôt sans mémoire, ou resté sur l'ancienne organisation : seul le contenu
    du commit se juge. À cheval sur les deux, le garde ne choisit pas."""

    git = Faits.git

    def juge(self, fichiers, suffixe=""):
        p = os.path.realpath(tempfile.mkdtemp(prefix="mind-guard-sans-"))
        self.addCleanup(shutil.rmtree, p, True)
        self.git(p, "init", "-q", "-b", "main")
        for f, texte in fichiers.items():
            f = os.path.join(p, f)
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "w", encoding="utf-8") as h:
                h.write(texte)
        self.git(p, "add", "-A")
        with mock.patch.object(mind_guard, "_cwd", lambda depart: depart):
            return mind_guard.juge(json.dumps({"tool_name": "Bash", "tool_input": {
                "command": "git commit -m x" + suffixe}}), p)

    CODE = {"src/a.ts": "const a = 1\n"}
    CONFLIT = {"src/a.ts": "<<<<<<< a\n1\n=======\n2\n>>>>>>> b\n"}
    ANCIEN = {".fact/base.md": "x\n", ".mind/state.md": "x\n"}

    def test_du_code_passe_mais_un_conflit_reste_refuse(self):
        for memoire_ in ({}, self.ANCIEN):
            self.assertIsNone(self.juge(dict(memoire_, **self.CODE)))
            self.assertIn("conflit", self.juge(dict(memoire_, **self.CONFLIT)) or "")

    def test_a_cheval_se_refuse_et_s_ouvre_sur_accord(self):
        deux = dict(self.ANCIEN, **{"brain/fact/base.md": "---\ncap: x\n---\n"})
        m = self.juge(deux) or ""
        self.assertIn("`brain/` ET `.fact/`", m)
        self.assertIsNone(self.juge(deux, " # fact-ok"))


class Equipe(unittest.TestCase):
    """v3 · « un dossier par agent » : l'agent se tient dans `agents/<nom>/`, qui est
    le dépôt de la MÉMOIRE, et enregistre son code dans `code/`."""

    RACINE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

    def setUp(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import banc_equipe
        d = os.path.realpath(tempfile.mkdtemp(prefix="mind-guard-equipe-"))
        self.addCleanup(shutil.rmtree, d, True)
        self.x = banc_equipe.construis(d)
        self.po = os.path.join(self.x, "agents", "PO")
        self.code = os.path.join(self.po, "code")

    def juge(self, commande):
        maison = tempfile.mkdtemp(prefix="mind-guard-maison-")
        self.addCleanup(shutil.rmtree, maison, True)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": maison,
               "CLAUDE_PLUGIN_DATA": os.path.join(maison, "donnees"), "LANG": "C.UTF-8",
               "CLAUDE_PROJECT_DIR": self.po}
        env = dict(env_windows.essentiel(), **env)
        entree = json.dumps({"tool_name": "Bash", "tool_input": {"command": commande}})
        r = subprocess.run([sys.executable, os.path.join(self.RACINE, "py", "main.py"), "mind-guard"],
                           cwd=self.po, env=env, input=entree.encode("utf-8"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        sortie = r.stdout.decode("utf-8", "replace").strip()
        return json.loads(sortie)["hookSpecificOutput"]["permissionDecisionReason"] if sortie else None

    def indexe_du_code(self, mtime_etat):
        with open(os.path.join(self.code, "apps", "app.ts"), "a", encoding="utf-8") as h:
            h.write("// x\n")
        subprocess.run(["git", "add", "apps/app.ts"], cwd=self.code, check=True)
        etat = os.path.join(self.po, "state.md")
        os.utime(etat, (mtime_etat, mtime_etat))

    def test_un_commit_tape_dans_le_dossier_de_l_agent_vise_la_memoire(self):
        with open(os.path.join(self.po, "todo.md"), "a", encoding="utf-8") as h:
            h.write("- [ ] x\n")
        subprocess.run(["git", "add", "todo.md"], cwd=self.po, check=True)
        m = self.juge("git commit -m x")
        self.assertIsNotNone(m)
        self.assertIn("MÉMOIRE", m)
        self.assertIn("git -C code commit", m)
        # TÉMOIN : l'échappatoire ouvre la serrure.
        self.assertIsNone(self.juge("git commit -m x # memoire-ok"))

    def test_git_dash_C_code_juge_le_code_contre_l_etat_de_l_agent(self):
        self.indexe_du_code(1000000000)          # état très ancien
        for cmd in ("git -C code commit -m x", "cd code && git commit -m x"):
            m = self.juge(cmd)
            self.assertIsNotNone(m, cmd)
            self.assertIn("du code projet est indexé", m)
            self.assertIn("Mets `state.md` à jour", m)
            self.assertNotIn("memoire/", m)
        # TÉMOIN : un état plus récent que le code laisse passer.
        os.utime(os.path.join(self.po, "state.md"), None)
        self.assertIsNone(self.juge("git -C code commit -m x"))

    def test_les_faits_s_ecrivent_dans_la_memoire_avec_fact_ok(self):
        with open(os.path.join(self.x, "fact", "base.md"), "a", encoding="utf-8") as h:
            h.write("ajout\n")
        subprocess.run(["git", "add", "fact/base.md"], cwd=self.x, check=True)
        self.assertIsNone(self.juge("git commit -m x # fact-ok"))
        # TÉMOIN : `memoire-ok` ouvre la mémoire, PAS les faits.
        m = self.juge("git commit -m x # memoire-ok")
        self.assertIsNotNone(m)
        self.assertIn("fact", m)

    def test_le_role_de_l_agent_n_est_pas_un_intrus(self):
        with open(os.path.join(self.po, "CLAUDE.md"), "a", encoding="utf-8") as h:
            h.write("ajout\n")
        subprocess.run(["git", "add", "CLAUDE.md"], cwd=self.po, check=True)
        self.assertIsNone(self.juge("git commit -m x # memoire-ok"))
        # TÉMOIN : un troisième nom dans l'esprit reste refusé.
        with open(os.path.join(self.po, "notes.md"), "w", encoding="utf-8") as h:
            h.write("x\n")
        subprocess.run(["git", "add", "notes.md"], cwd=self.po, check=True)
        m = self.juge("git commit -m x # memoire-ok")
        self.assertIsNotNone(m)
        self.assertIn("notes.md", m)

    def test_une_copie_du_code_ne_nait_que_dans_le_dossier_de_l_agent(self):
        dehors = ("git -C code worktree add ../../../ailleurs",
                  "git -C code worktree add -b essai /tmp/copie-sauvage",
                  "cd code && git worktree add ../../OPS/code-x")
        for cmd in dehors:
            m = self.juge(cmd)
            self.assertIsNotNone(m, cmd)
            self.assertIn("code-<sujet>", m)
        # TÉMOINS : dans son dossier, ou sur la demande du commanditaire.
        for cmd in ("git -C code worktree add ../code-essai",
                    "git -C code worktree add -b essai ../code-essai",
                    "git -C code worktree add /tmp/x # copie-ok",
                    "git -C code worktree list"):
            self.assertIsNone(self.juge(cmd), cmd)

    def test_le_dossier_du_commit(self):
        d = mind_guard.dossier_du_commit
        self.assertEqual(d("git -C code commit -m x", self.po), self.code)
        self.assertEqual(d("cd code && git commit", self.po), self.code)
        self.assertEqual(d('git -C "code" commit', self.po), self.code)
        self.assertEqual(d("git commit -m x", self.po), self.po)
        self.assertEqual(d("git -C inexistant commit", self.po), self.po)


class EquipeCodeDepotNu(Equipe):
    """LES MÊMES ESSAIS, quand `code/` est un arbre de travail d'un dépôt NU rangé
    hors du projet — la forme de quatre équipes réelles sur cinq (20/12/2026).
    Le résolveur y rendait « hors dépôt » dès que git tournait dans `code/`, et
    la garde de commit laissait tout passer, sans un mot."""

    def setUp(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import banc_equipe
        d = os.path.realpath(tempfile.mkdtemp(prefix="mind-guard-nu-"))
        self.addCleanup(shutil.rmtree, d, True)
        self.x = os.path.join(d, "equipe")
        os.makedirs(self.x)
        banc_equipe.construis(self.x, code=False)
        banc_equipe.code_d_un_depot_nu(d, self.x)
        self.po = os.path.join(self.x, "agents", "PO")
        self.code = os.path.join(self.po, "code")


class CodeImbrique(unittest.TestCase):
    """Le code d'un agent vit dans un dépôt imbriqué de son projet à cerveau :
    `git -C code commit` juge ce code contre l'état du projet, pas contre un
    état que `code/` n'a pas."""

    RACINE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    git, ecris = Faits.git, Faits.ecris

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="mind-guard-imbrique-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.projet = os.path.join(self.d, "Projet")
        self.code = os.path.join(self.projet, "code")
        os.makedirs(os.path.join(self.projet, "brain", "fact"))
        os.makedirs(os.path.join(self.projet, "brain", "mind"))
        self.git(self.projet, "init", "-q", "-b", "main")
        self.ecris(self.projet, ".gitignore", "code/\n")
        self.ecris(self.projet, "brain/fact/base.md", "---\ncap: x\n---\n")
        self.ecris(self.projet, "brain/mind/state.md",
                   "---\nmaj: %s\nsante: vert\njalon: x\n---\n" % aujourd_hui())
        self.git(self.projet, "add", "-A")
        self.git(self.projet, "commit", "-qm", "init")
        os.makedirs(self.code)
        self.git(self.code, "init", "-q", "-b", "main")
        self.ecris(self.code, "app.py", "print(0)\n")
        self.git(self.code, "add", "app.py")
        os.utime(os.path.join(self.code, "app.py"), (1500000000, 1500000000))

    def juge(self, commande):
        maison = tempfile.mkdtemp(prefix="mind-guard-maison-")
        self.addCleanup(shutil.rmtree, maison, True)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": maison,
               "CLAUDE_PLUGIN_DATA": os.path.join(maison, "donnees"), "LANG": "C.UTF-8",
               "CLAUDE_PROJECT_DIR": self.projet}
        env = dict(env_windows.essentiel(), **env)
        entree = json.dumps({"tool_name": "Bash", "tool_input": {"command": commande}})
        r = subprocess.run([sys.executable, os.path.join(self.RACINE, "py", "main.py"), "mind-guard"],
                           cwd=self.projet, env=env, input=entree.encode("utf-8"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        sortie = r.stdout.decode("utf-8", "replace").strip()
        return json.loads(sortie)["hookSpecificOutput"]["permissionDecisionReason"] if sortie else None

    def etat(self, maj, date):
        with open(os.path.join(self.projet, "brain", "mind", "state.md"), "w",
                  encoding="utf-8") as h:
            h.write("---\nmaj: %s\nsante: vert\njalon: x\n---\n" % maj)
        os.utime(os.path.join(self.projet, "brain", "mind", "state.md"), (date, date))

    def test_etat_ancien_refuse_et_nomme_l_etat_du_projet(self):
        self.etat(aujourd_hui(), 1000000000)
        for cmd in ("git -C code commit -m x", "cd code && git commit -m x"):
            m = self.juge(cmd)
            self.assertIsNotNone(m, cmd)
            self.assertIn("du code projet est indexé", m)
            self.assertIn("Mets `brain/mind/state.md` à jour", m)
            self.assertNotIn(".mind/state.md", m)
            self.assertNotIn("git add brain", m)
            self.assertIn("rien à `git add` ici", m)

    def test_etat_recent_laisse_passer(self):
        self.etat(aujourd_hui(), 2000000000)
        for cmd in ("git -C code commit -m x", "cd code && git commit -m x"):
            self.assertIsNone(self.juge(cmd), cmd)

    def test_etat_recent_mais_maj_perime_est_refuse(self):
        self.etat("2020-01-01", 2000000000)
        for cmd in ("git -C code commit -m x", "cd code && git commit -m x"):
            m = self.juge(cmd)
            self.assertIsNotNone(m, cmd)
            self.assertIn("brain/mind/state.md", m)
            self.assertIn("rien à `git add` ici", m)

    def test_temoin_etat_propre_dans_code(self):
        self.etat(aujourd_hui(), 2000000000)
        self.assertIsNone(self.juge("git -C code commit -m x"), "TÉMOIN : jugé sur l'état du projet, il passe")
        for f, t in (("fact/base.md", "cap: x"), ("mind/state.md", "maj: %s\nsante: vert\njalon: x" % aujourd_hui())):
            os.makedirs(os.path.dirname(os.path.join(self.code, "brain", f)))
            self.ecris(self.code, "brain/" + f, "---\n%s\n---\n" % t)
        self.git(self.code, "add", "brain/fact")
        self.git(self.code, "commit", "-qm", "faits", "--", "brain/fact")
        m = self.juge("git -C code commit -m x")
        self.assertIsNotNone(m)
        self.assertIn("sans mise à jour de `brain/mind/state.md`", m)
        self.assertNotIn("rien à `git add` ici", m)

    def test_temoin_depot_voisin_hors_du_projet(self):
        """L'état périmé du projet refuse son code, jamais celui d'un voisin."""
        self.etat("2020-01-01", 2000000000)
        self.assertIsNotNone(self.juge("git -C code commit -m x"))
        voisin = os.path.join(self.d, "voisin")
        os.makedirs(voisin)
        self.git(voisin, "init", "-q", "-b", "main")
        self.ecris(voisin, "app.py", "print(0)\n")
        self.git(voisin, "add", "app.py")
        self.assertIsNone(self.juge("git -C ../voisin commit -m x"))

    def test_temoin_commit_du_projet_lui_meme(self):
        self.etat(aujourd_hui(), 2000000000)
        self.ecris(self.projet, "main.py", "print(0)\n")
        self.git(self.projet, "add", "main.py")
        m = self.juge("git commit -m x")
        self.assertIsNotNone(m)
        self.assertIn("sans mise à jour de `brain/mind/state.md`", m)

    def test_temoin_commit_dans_brain(self):
        self.etat("2020-01-01", 2000000000)
        self.git(os.path.join(self.projet, "brain"), "init", "-q", "-b", "main")
        self.git(os.path.join(self.projet, "brain"), "add", "-A")
        self.assertIsNone(self.juge("git -C brain commit -m x"))


def _fausse(prefixe, n=40):
    # Fabriquée à l'exécution, comme dans `test_coffre.py` : ce fichier ne porte
    # aucune clé que le témoin du coffre verrait.
    return prefixe + "A1b2C3d4E5f6G7h8" * (n // 16 + 1)


class AvantCommit(unittest.TestCase):
    """Lot 6 : le crochet avant commit commun. Ce que le commit FERAIT ENTRER est
    jugé — une clé en clair, un fichier de secrets, des marques de conflit — et
    rien de ce qu'il retire. Chaque refus a sa jumelle qui passe."""

    # Le dépôt d'essai de `Faits`, sans rejouer ses essais.
    RACINE = Faits.RACINE
    depot, git, ecris = Faits.depot, Faits.git, Faits.ecris

    def refus_de(self, cwd, commande):
        maison = tempfile.mkdtemp(prefix="mind-guard-maison-")
        self.addCleanup(shutil.rmtree, maison, True)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": maison,
               "CLAUDE_PLUGIN_DATA": os.path.join(maison, "donnees"), "LANG": "C.UTF-8"}
        env = dict(env_windows.essentiel(), **env)
        entree = json.dumps({"tool_name": "Bash", "tool_input": {"command": commande}})
        r = subprocess.run([sys.executable, os.path.join(self.RACINE, "py", "main.py"), "mind-guard"],
                           cwd=cwd, env=env, input=entree.encode("utf-8"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        sortie = r.stdout.decode("utf-8", "replace").strip()
        return json.loads(sortie)["hookSpecificOutput"]["permissionDecisionReason"] if sortie else None

    def test_une_cle_ajoutee_est_refusee_sans_etre_recopiee(self):
        p = self.depot()
        cle = _fausse("sk-ant-")
        self.ecris(p, "notes.txt", "jeton = %s\n" % cle)
        self.git(p, "add", "-A")
        m = self.refus_de(p, "git commit -m x")
        self.assertIn("clé en clair", m or "")
        self.assertIn("Anthropic", m)
        self.assertIn("dans notes.txt (empreinte ", m, "le fichier tel que le dépôt le nomme")
        self.assertNotIn(cle, m, "la valeur ne se recopie jamais")
        self.assertNotIn(cle[:20], m)
        # `mind-ok` ne lève que les règles de la déclaration : pas celle-ci.
        self.assertIn("clé en clair", self.refus_de(p, "git commit -m x # mind-ok") or "")
        # JUMELLE : le même fichier sans clé passe.
        self.git(p, "reset", "-q")
        os.remove(os.path.join(p, "notes.txt"))
        self.ecris(p, "notes.txt", "jeton = lu dans le coffre\n")
        self.git(p, "add", "-A")
        self.assertIsNone(self.refus_de(p, "git commit -m x"))

    def test_une_ligne_ajoutee_qui_ressemble_a_un_en_tete(self):
        """Une ligne ajoutée qui commence par `++ ` s'écrit `+++ …` dans le diff :
        ce n'est pas un nom de fichier, et la clé qui suit reste dans le sien."""
        p = self.depot()
        self.ecris(p, "mon fichier.txt", "++ b/faux.txt\njeton = %s\n" % _fausse("ghp_"))
        self.git(p, "add", "-A")
        m = self.refus_de(p, "git commit -m x")
        self.assertIn("dans mon fichier.txt (empreinte ", m or "", "le vrai nom, sans tabulation")
        self.assertNotIn("faux.txt", m)

    def test_retirer_une_cle_passe(self):
        p = self.depot()
        self.ecris(p, "notes.txt", "jeton = %s\nautre\n" % _fausse("ghp_"))
        self.git(p, "add", "-A")
        self.git(p, "commit", "-qm", "fuite d'avant")
        with open(os.path.join(p, "notes.txt"), "w", encoding="utf-8") as h:
            h.write("autre\n")
        self.git(p, "add", "-A")
        self.assertIsNone(self.refus_de(p, "git commit -m x"), "la ligne retirée n'entre pas")

    def test_la_cle_publique_s_ouvre_par_son_mot(self):
        p = self.depot()
        self.ecris(p, "config.txt", "cle = %s\n" % _fausse("AIza", 35)[:39])
        self.git(p, "add", "-A")
        self.assertIn("Google", self.refus_de(p, "git commit -m x") or "")
        self.assertIsNone(self.refus_de(p, "git commit -m x # cle-publique"))
        # Le mot se lit en FIN de commande, comme les autres.
        self.assertIsNotNone(self.refus_de(p, "git commit -m 'cle-publique' && echo"))

    def test_git_commit_a_juge_aussi_ce_qui_n_est_pas_indexe(self):
        p = self.depot()
        self.ecris(p, "suivi.txt", "rien\n")
        self.git(p, "add", "-A")
        self.git(p, "commit", "-qm", "suivi")
        self.ecris(p, "suivi.txt", "jeton = %s\n" % _fausse("glpat-"))
        self.assertIn("GitLab", self.refus_de(p, "git commit -am x") or "")
        self.assertIn("GitLab", self.refus_de(p, "git commit --all -m x") or "")
        # JUMELLE : sans `-a`, le fichier non indexé n'entre pas.
        self.assertIsNone(self.refus_de(p, "git commit -m x"))
        self.assertIsNone(self.refus_de(p, "git commit --amend -m x"))

    def test_un_fichier_de_secrets_n_entre_pas(self):
        p = self.depot()
        os.makedirs(os.path.join(p, ".secrets"))
        self.ecris(p, ".secrets/notes.txt", "rien qui ressemble à une clé\n")
        self.git(p, "add", "-A")
        m = self.refus_de(p, "git commit -m x # cle-publique")
        self.assertIn("fichier de secrets", m or "", "son mot n'ouvre pas cette serrure")
        self.assertIn(".secrets/notes.txt", m)
        # Le retirer de l'index passe : c'est la réparation.
        self.git(p, "commit", "-qm", "fuite d'avant")
        self.git(p, "rm", "-q", "--cached", ".secrets/notes.txt")
        self.assertIsNone(self.refus_de(p, "git commit -m x"))

    def test_les_noms_de_fichiers_de_secrets(self):
        import mind_guard as mg
        for f in (".env", "app/.env.local", ".envrc", ".secrets/a.txt", "x/.app-secrets/b"):
            self.assertTrue(mg.fichier_de_secrets(f), f)
        # `.mcp.json` se versionne (réglages MCP d'un projet) : ses clés, elles, sont
        # vues par le contenu. Les gabarits sans valeurs passent.
        for f in (".mcp.json", ".env.example", "env.py", "secrets.md", "docs/secrets/a.md"):
            self.assertFalse(mg.fichier_de_secrets(f), f)

    def test_des_marques_de_conflit_sont_refusees(self):
        p = self.depot()
        self.ecris(p, "a.txt", "<<<<<<< HEAD\nun\n=======\ndeux\n>>>>>>> autre\n")
        self.git(p, "add", "-A")
        m = self.refus_de(p, "git commit -m x # mind-ok")
        self.assertIn("conflit", m or "")
        self.assertIn("a.txt", m)
        self.assertIsNone(self.refus_de(p, "git commit -m x # conflit-voulu"),
                          "une doc qui doit les porter s'ouvre par son mot")
        # JUMELLE : un titre souligné de `=======` n'est pas un conflit.
        self.git(p, "reset", "-q")
        os.remove(os.path.join(p, "a.txt"))
        self.ecris(p, "b.md", "Titre\n=======\n\n<<<<<<< seul, sans fin\n")
        self.git(p, "add", "-A")
        self.assertIsNone(self.refus_de(p, "git commit -m x"))


if __name__ == "__main__":
    unittest.main()
