# -*- coding: utf-8 -*-
"""Essais de `py/memoire.py` : la forme d'un projet, et ses chemins.

Lancer : python3 -m unittest discover -s tests -p "test_memoire.py"
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import memoire  # noqa: E402
from memoire import Forme, resous, racine_depot, lot, BRAIN  # noqa: E402


def mkdirs(*morceaux):
    os.makedirs(os.path.join(*morceaux), exist_ok=True)


class Essais(unittest.TestCase):

    def bac(self, n):
        d = tempfile.mkdtemp(prefix="harnais-memoire-%s-" % n)
        self.addCleanup(shutil.rmtree, d, True)
        return os.path.realpath(d)

    def depot(self, n):
        d = self.bac(n)
        subprocess.run(["git", "init", "-q"], cwd=d, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return d

    # LE PRÉFIXE DE L'ESPRIT VIENT DU RÉSOLVEUR : composé à la main par le garde
    # de commit, il ne désignait plus rien, et un état sans en-tête passait.
    def test_le_prefixe_de_l_esprit_suit_la_forme(self):
        d = self.bac("pfx-mind")
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=d,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        mkdirs(d, "brain/fact")
        mkdirs(d, "brain/mind")
        r = resous(d)
        self.assertEqual(r.prefixe_mind, "brain/mind/")
        self.assertEqual(r.prefixe_fact, "brain/fact/")

        # à plusieurs — l'esprit porte le nom de l'agent
        a = os.path.join(d, "agents/ios")
        mkdirs(a, ".claude")
        mkdirs(d, "brain/mind/ios")
        r = resous(a)
        self.assertEqual(r.prefixe_mind, "brain/mind/ios/")
        # ET LE COMMUN RESTE COMMUN : les faits ne prennent pas le nom.
        self.assertEqual(r.prefixe_fact, "brain/fact/")

    def test_hors_depot_tout_rend_none(self):
        d = self.bac("hors")
        # TÉMOIN NÉGATIF : sans dépôt, aucune résolution ne doit inventer un chemin.
        self.assertIsNone(racine_depot(d))
        self.assertEqual(lot(d), "")

    # ── L'ANCIENNE ORGANISATION : reconnue, nommée, jamais servie ─────────

    ANCIENS = [(".fact", ".fact"), ("memoire/.fact", "memoire"), ("memoire/.mind", "memoire"),
               ("memoire/agents/QA/.mind", "memoire")]

    def ancien(self, *dossiers):
        d = self.depot("ancien")
        for s in dossiers:
            mkdirs(d, s)
        return d

    def test_chaque_ancienne_forme_est_reconnue_et_rien_n_en_est_servi(self):
        for pose, vu in self.ANCIENS:
            r = resous(self.ancien(pose))
            self.assertEqual(r.forme, Forme.Ancienne, pose)
            self.assertEqual(os.path.basename(r.projet), vu, pose)
            self.assertIsNone(r.fact, pose)
            self.assertIsNone(r.workspace_prevu(), pose)
            self.assertFalse(memoire.a_des_faits(r.forme))

    def test_un_etat_seul_est_une_ancienne_forme_un_dossier_vide_non(self):
        d = self.ancien(".mind")
        self.assertEqual(resous(d).forme, Forme.SansMemoire, "TÉMOIN : un `.mind/` vide ne dit rien")
        with open(os.path.join(d, ".mind", "state.md"), "w") as h:
            h.write("x")
        self.assertEqual(resous(d).forme, Forme.Ancienne)

    def test_un_dossier_memoire_quelconque_n_est_pas_l_ancienne_forme(self):
        self.assertEqual(resous(self.ancien("memoire/notes")).forme, Forme.SansMemoire)

    def test_l_ancienne_forme_se_reconnait_depuis_un_dossier_d_agent(self):
        d = self.ancien(".fact", "agents/QA")
        r = resous(os.path.join(d, "agents", "QA"))
        self.assertEqual((r.forme, r.projet, r.lot),
                         (Forme.Ancienne, os.path.join(d, ".fact"), "agents/QA"))

    def test_le_message_nomme_le_dossier_et_la_marche_a_suivre(self):
        m = "\n".join(memoire.message_ancienne(resous(self.ancien("memoire/.fact"))))
        self.assertIn("`memoire/`", m)
        self.assertIn("-b v%s " % memoire.VERSION_QUI_CONVERTIT, m)
        self.assertIn("mise-a-niveau", m)
        self.assertIn("--apply --agents-arretes", m, "la 1.3.2 refuse sans ce mot")
        d = self.ancien(".mind")
        with open(os.path.join(d, ".mind", "state.md"), "w") as h:
            h.write("x")
        m = "\n".join(memoire.message_ancienne(resous(d)))
        self.assertIn("git mv '.mind' 'brain/mind'", m)
        self.assertNotIn("git clone", m, "sans faits, un déplacement suffit")

    # ── `resous()` : la forme est une VALEUR ──────────────────────────────
    #
    # Chaque cas porte son contraire. Un contrôle qui ne rend jamais `Ambigue`
    # ne prouve pas qu'il sait la reconnaître.

    def test_resous_hors_depot_ne_devine_rien(self):
        r = resous(self.bac("r-hors"))
        self.assertEqual(r.forme, Forme.HorsDepot)
        self.assertIsNone(r.racine)
        self.assertIsNone(r.fact)
        # TÉMOIN : hors dépôt, `mind` aussi reste vide — sinon on inventerait
        # un chemin dans un dossier qui n'appartient à personne.
        self.assertIsNone(r.mind)
        self.assertFalse(memoire.a_des_faits(r.forme))

    def test_un_depot_sans_memoire_ne_se_dit_plus_hors_depot(self):
        # Audit § 6 ③ : ce cas se nommait « hors-depot » et la ligne suivante
        # du diagnostic donnait la racine du dépôt.
        d = self.depot("r-sansmem")
        r = resous(d)
        self.assertEqual(r.forme, Forme.SansMemoire)
        self.assertEqual(memoire.forme_mot(r.forme), "sans-memoire")
        self.assertIsNotNone(r.racine)
        self.assertIsNone(r.base_des_prefixes())
        # TÉMOIN : le même dossier avec des faits change de forme, et sa base
        # des préfixes est l'arbre — pas `None` pour tout le monde.
        mkdirs(d, "brain/fact")
        r = resous(d)
        self.assertEqual(r.forme, Forme.Brain)
        self.assertEqual(r.base_des_prefixes(), r.arbre)
        self.assertIsNotNone(r.base_des_prefixes())

    def test_resous_sans_faits_ne_pretend_pas_en_avoir(self):
        d = self.depot("r-avant")
        r = resous(d)
        self.assertIsNone(r.fact)
        self.assertFalse(memoire.a_des_faits(r.forme))
        # Mais le chemin de l'état est rendu quand même : l'appelant doit
        # pouvoir dire « cherché ici, absent », jamais rester muet.
        self.assertEqual(r.mind, os.path.join(d, "brain", "mind"))

    # ── v2 · le cerveau ──────────────────────────────────────────────────

    def test_resous_v2_mono_un_seul_esprit(self):
        d = self.depot("r-brain-mono")
        for s in ["fact", "mind"]:
            mkdirs(d, BRAIN, s)
        r = resous(d)
        self.assertEqual(r.forme, Forme.Brain)
        self.assertEqual(r.fact, os.path.join(d, BRAIN, "fact"))
        # MONO : pas de niveau `<nom>`. Il n'y a qu'un esprit, le nommer serait
        # inventer une équipe qui n'existe pas.
        self.assertEqual(r.mind, os.path.join(d, BRAIN, "mind"))
        # Pas de carnet non plus : personne à qui écrire, et un dossier vide
        # se lirait comme un carnet muet.
        self.assertIsNone(r.workspace)
        self.assertFalse(r.brain_autonome)
        self.assertTrue(memoire.a_des_faits(r.forme))

    # LE CARNET NAÎT LÀ OÙ ON LE CHERCHE, dans chaque forme.
    #
    # Défaut mesuré le 10/09/2026 : la règle existait en double, et la copie de
    # `carnet` ne connaissait pas le cerveau. Sur un projet en `brain/`, le
    # carnet était créé à la racine et cherché dans le cerveau — il naissait
    # invisible, sans un mot.
    #
    def test_le_carnet_nait_la_ou_on_le_cherche(self):
        # le carnet est DANS le cerveau, pas à côté
        b = self.depot("r-ws-brain")
        mkdirs(b, BRAIN, "fact")
        vu = resous(b).workspace_prevu()
        self.assertTrue(os.path.normpath(vu).endswith(os.path.normpath("brain/workspace")),
                        "cerveau : rendu %r" % (vu,))

        # AMBIGUË : deux arbres, aucun choix. Créer ici, c'est créer un carnet
        # que l'autre arbre ne verra jamais.
        a = self.depot("r-ws-ambigu")
        mkdirs(a, BRAIN, "fact")
        mkdirs(a, ".fact")
        self.assertEqual(resous(a).forme, Forme.Ambigue)
        self.assertIsNone(resous(a).workspace_prevu())

    # UNE SEULE ORTHOGRAPHE PAR DOSSIER, dans toute la résolution.
    #
    # Hors worktree, `racine` et `arbre` désignent le même dossier. S'ils ne
    # s'écrivent pas pareil, tout ce qui mélange les deux — `strip_prefix`,
    # `==`, la composition du carnet — cesse de mordre sans rien dire.
    #
    # TÉMOIN NÉGATIF : la course 34496105644 du 10/09/2026, sur le runner
    # Windows, avec la racine non canonicalisée. `racine` valait `C:/…` et
    # `arbre` `\\?\C:\…` ; le témoin du carnet est tombé là-dessus. Sur macOS
    # les deux orthographes coïncident : ce test y passe dans les deux sens, et
    # c'est exactement pourquoi le défaut a vécu jusqu'au premier franchissement
    # de la chaîne sous Windows.
    def test_la_racine_et_l_arbre_s_ecrivent_pareil(self):
        d = self.depot("r-orthographe")
        mkdirs(d, "brain/fact")
        r = resous(d)
        self.assertEqual(r.racine, r.arbre, "deux orthographes du même dossier")
        # Et le carnet se compose sur cette orthographe-là, pas sur une autre.
        self.assertEqual(r.workspace_prevu(), os.path.join(d, "brain", "workspace"))

    def test_resous_v2_multi_un_esprit_par_agent(self):
        d = self.depot("r-brain-multi")
        for s in ["fact", "mind/Projet QA", "workspace"]:
            mkdirs(d, BRAIN, s)
        mkdirs(d, "agents", "Projet QA")
        r = resous(os.path.join(d, "agents", "Projet QA"))
        self.assertEqual(r.forme, Forme.Brain)
        self.assertEqual(r.lot, "agents/Projet QA")
        # `agents/` n'existe PAS dans le cerveau : il ne désigne que le dossier
        # de lancement, dans le code. Le cerveau range par NOM.
        self.assertEqual(r.nom_agent, "Projet QA")
        self.assertEqual(r.mind, os.path.join(d, BRAIN, "mind", "Projet QA"))
        self.assertEqual(r.fact, os.path.join(d, BRAIN, "fact"))
        self.assertEqual(r.workspace, os.path.join(d, BRAIN, "workspace"))

    def test_resous_refuse_de_choisir_entre_l_ancien_et_le_neuf(self):
        # L'état qu'une conversion interrompue laisse : servir l'un des deux
        # servirait l'état d'hier, sans un mot.
        for a, vu in self.ANCIENS:
            d = self.ancien(a, BRAIN)
            r = resous(d)
            self.assertEqual(r.forme, Forme.Ambigue, "%s + brain devait être ambigu" % a)
            self.assertEqual(os.path.basename(r.projet), vu)
            # ET RIEN N'EST RENDU. Un chemin rendu serait lu.
            self.assertIsNone(r.fact)
            self.assertIsNone(r.mind)

    def test_resous_v2_sait_si_le_cerveau_a_son_depot(self):
        d = self.depot("r-brain-autonome")
        mkdirs(d, BRAIN, "fact")
        self.assertFalse(resous(d).brain_autonome)
        # Ce qui reste de « déportée » une fois que ce n'est plus une forme :
        # une propriété, qui ne décide que d'une chose — où l'on commite.
        subprocess.run(["git", "init", "-q"], cwd=os.path.join(d, BRAIN),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertTrue(resous(d).brain_autonome)


class Equipe(unittest.TestCase):
    """v3 · « UN DOSSIER PAR AGENT » (décision du 14/10/2026)."""

    def setUp(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import banc_equipe
        d = tempfile.mkdtemp(prefix="harnais-equipe-")
        self.addCleanup(shutil.rmtree, d, True)
        self.x = banc_equipe.construis(os.path.realpath(d))

    def j(self, *p):
        return os.path.join(self.x, *p)

    def test_depuis_le_dossier_de_l_agent(self):
        r = resous(self.j("agents", "PO"))
        self.assertEqual(r.forme, Forme.Equipe)
        self.assertEqual(r.projet, self.x)
        self.assertEqual(r.fact, self.j("fact"))
        self.assertEqual(r.mind, self.j("agents", "PO"))
        self.assertEqual(r.workspace, self.j("shared"))
        self.assertEqual((r.lot, r.prefixe_lot, r.nom_agent), ("agents/PO", "agents/PO/", "PO"))
        self.assertEqual((r.prefixe_fact, r.prefixe_mind), ("fact/", "agents/PO/"))
        self.assertTrue(r.brain_autonome)
        self.assertEqual(r.base_des_prefixes(), self.x)
        self.assertEqual(r.workspace_prevu(), self.j("shared"))
        # git tourne DANS la mémoire : c'est à l'appelant de le voir.
        self.assertEqual(r.racine, self.x)

    def test_depuis_le_fond_de_sa_copie_du_code(self):
        """Démarrer n'importe où sous `agents/<nom>/` rend l'équipe — aucun outil ne
        peut alors recréer un `brain/` dans le code. Et git y parle du CODE."""
        for a in ("OPS", "PO"):
            r = resous(self.j("agents", a, "code", "apps"))
            self.assertEqual((r.forme, r.mind, r.nom_agent), (Forme.Equipe, self.j("agents", a), a))
            self.assertNotEqual(r.racine, self.x, "git devait parler du dépôt du code")
        self.assertEqual(resous(self.j("agents", "PO", "code")).racine, self.j("agents", "OPS", "code"),
                         "la racine d'une copie est le checkout principal du code")

    def test_git_dans_le_code_position_dans_l_agent(self):
        r = memoire.resous_depuis(self.j("agents", "PO", "code"), self.j("agents", "PO"))
        self.assertEqual((r.forme, r.nom_agent), (Forme.Equipe, "PO"))
        self.assertEqual(r.arbre, self.j("agents", "PO", "code"))

    def test_depuis_la_racine_de_l_equipe(self):
        r = resous(self.x)
        self.assertEqual((r.forme, r.nom_agent, r.lot), (Forme.Equipe, "", ""))
        self.assertEqual(r.mind, self.j("agents"))

    def test_temoins_negatifs(self):
        """Sans `fact/`, ou avec un `brain/` à côté, ce n'est PAS une équipe : un
        projet `brain/` multi a aussi des `agents/<nom>/`."""
        shutil.rmtree(self.j("fact"))
        self.assertNotEqual(resous(self.j("agents", "PO")).forme, Forme.Equipe)
        mkdirs(self.x, "fact")
        mkdirs(self.x, BRAIN, "fact")
        self.assertNotEqual(resous(self.j("agents", "PO")).forme, Forme.Equipe)
        self.assertEqual(memoire.forme_mot(Forme.Equipe), "equipe")
        self.assertTrue(memoire.a_des_faits(Forme.Equipe))


class CodeDUnDepotNu(unittest.TestCase):
    """UN ARBRE DE TRAVAIL D'UN DÉPÔT NU EST UN DÉPÔT (20/12/2026).

    Mesuré sur un poste réel : quatre équipes sur cinq rangent le code dans un
    dépôt nu hors du projet. Il n'y a alors aucun checkout principal, et le
    résolveur rendait « hors dépôt » dès que git tournait dans `code/`."""

    def setUp(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import banc_equipe
        self.banc = banc_equipe
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="harnais-nu-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.x = os.path.join(self.d, "equipe")
        os.makedirs(self.x)
        banc_equipe.construis(self.x, code=False)
        self.nu = banc_equipe.code_d_un_depot_nu(self.d, self.x)
        self.po = os.path.join(self.x, "agents", "PO")
        self.code = os.path.join(self.po, "code")

    def test_git_dans_le_code_position_dans_l_agent(self):
        self.assertIsNone(racine_depot(self.code), "le bâti doit être sans checkout principal")
        r = memoire.resous_depuis(self.code, self.po)
        self.assertEqual((r.forme, r.nom_agent, r.mind), (Forme.Equipe, "PO", self.po))
        self.assertEqual(r.arbre, self.code)
        self.assertEqual(r.racine, self.code, "sans principal, l'arbre courant en tient lieu")
        self.assertNotEqual(r.racine, r.projet, "git ne tourne pas dans la mémoire")

    def test_depuis_le_fond_de_sa_copie_du_code(self):
        r = resous(os.path.join(self.code, "apps"))
        self.assertEqual((r.forme, r.nom_agent, r.projet), (Forme.Equipe, "PO", self.x))
        self.assertEqual(r.workspace, os.path.join(self.x, "shared"))

    def test_le_carnet_se_trouve_depuis_le_code_comme_depuis_l_agent(self):
        import carnet
        partage = os.path.join(self.x, "shared")
        self.assertEqual(carnet.espace(self.code, False), partage)
        self.assertEqual(carnet.espace(self.po, False), partage)

    def test_un_projet_seul_arbre_d_un_depot_nu_est_lu_comme_un_projet(self):
        seul = os.path.join(self.d, "seul")
        self.banc._git(self.nu, "worktree", "add", "-q", "-b", "seul", seul)
        mkdirs(seul, BRAIN, "fact")
        mkdirs(seul, BRAIN, "mind")
        r = resous(seul)
        self.assertEqual(r.forme, Forme.Brain)
        self.assertEqual(r.fact, os.path.join(seul, BRAIN, "fact"))

    def test_temoins_negatifs(self):
        """Hors de tout dépôt, et DANS le dépôt nu lui-même (aucun arbre de
        travail) : toujours rien à résoudre."""
        ailleurs = os.path.join(self.d, "ailleurs")
        os.makedirs(ailleurs)
        self.assertEqual(resous(ailleurs).forme, Forme.HorsDepot)
        self.assertEqual(resous(self.nu).forme, Forme.HorsDepot)


if __name__ == "__main__":
    unittest.main()
