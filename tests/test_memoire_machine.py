# -*- coding: utf-8 -*-
"""Le garde de mémoire machine : toute commande lourde passe par `mac-memoire lance`
quand l'outil est présent sur le poste ; les petites commandes et les postes sans
`mac-memoire` ne sont jamais freinés."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path.insert(0, os.path.join(RACINE, "py"))
import memoire_machine as M  # noqa: E402

LANCEUR = os.path.join(RACINE, "bin", "harnais")


class Classification(unittest.TestCase):
    def test_commandes_lourdes_detectees(self):
        cas = [
            ("xcodebuild -scheme App -destination 'platform=iOS Simulator' test", "lance", "build-mobile"),
            ("cd apps/ios && xcodebuild archive -scheme App", "lance", "build-mobile"),
            ("swift build -c release", "lance", "build-mobile"),
            ("swift test", "lance", "build-mobile"),
            ("./gradlew assembleDebug", "lance", "build-mobile"),
            ("npx expo run:ios", "lance", "build-mobile"),
            ("apps/mobile/scripts/build-local-ipa.sh", "lance", "build-mobile"),
            ("emulator -avd Pixel_8", "lance", "emulateur"),
            ("xcrun simctl boot 1234-ABCD", "prends", "simulateur"),
            ("supabase start", "prends", "base-jetable"),
            ("npx supabase start", "prends", "base-jetable"),
            ("colima start --cpu 2 --memory 4", "prends", "base-jetable"),
            ("colima start --profile metabase", "prends", "metabase"),
            ("colima start -p autre --cpu 2", "prends", "base-jetable"),
            ("docker compose up -d", "prends", "base-jetable"),
            ("docker compose up", "lance", "base-jetable"),
            ("next build", "lance", "build-web"),
            ("pnpm build", "lance", "build-web"),
            ("pnpm --filter web build", "lance", "build-web"),
            ("npm run build", "lance", "build-web"),
            ("turbo run build", "lance", "build-web"),
            ("cargo build --release", "lance", "build-web"),
            ("npx playwright test", "lance", "essais"),
            ("pnpm test", "lance", "essais"),
            ("pnpm --filter app test", "lance", "essais"),
            ("npm run e2e", "lance", "essais"),
            ("vitest run", "lance", "essais"),
            ("jest", "lance", "essais"),
            ("cargo test", "lance", "essais"),
        ]
        for cmd, mode_att, type_att in cas:
            res = M.lourde(cmd)
            self.assertIsNotNone(res, cmd)
            self.assertEqual((res[0], res[1]), (mode_att, type_att), cmd)

    def test_colima_profils_et_temoins(self):
        cas = [
            ("colima start", "prends", "base-jetable", "colima-default"),
            ("colima start --cpu 2 --memory 4", "prends", "base-jetable", "colima-default"),
            ("colima start --profile metabase", "prends", "metabase", "colima-metabase"),
            ("colima start --profile=metabase --cpu 2", "prends", "metabase", "colima-metabase"),
            ("colima start -p metabase", "prends", "metabase", "colima-metabase"),
            ("colima start -p dev --cpu 2", "prends", "base-jetable", "colima-dev"),
            ("colima start --profile=base", "prends", "base-jetable", "colima-base"),
        ]
        for cmd, mode_att, type_att, temoin_att in cas:
            res = M.lourde(cmd)
            self.assertIsNotNone(res, cmd)
            self.assertEqual(res[:3], (mode_att, type_att, temoin_att), cmd)

    def test_deja_protegee_passe(self):
        for cmd in (
            "mac-memoire lance --type build-mobile -- xcodebuild -scheme App test",
            "~/.local/bin/mac-memoire lance --type build-web -- pnpm build",
            "cd apps/web && mac-memoire lance --type essais -- npx playwright test",
            "mac-memoire prends --type simulateur --cle sim1 --temoin Simulator && xcrun simctl boot 1234",
            "mac-memoire prends --type base-jetable --cle sb1 --temoin supabase_db && supabase start",
            "mac-memoire prends --type metabase --cle colima --temoin colima && colima start",
            "mac-memoire prends --type base-jetable --cle dc1 --temoin docker && docker compose up -d",
        ):
            self.assertIsNone(M.lourde(cmd), cmd)

    def test_service_dans_lance_refuse_et_seconde_non_protegee_attrapee(self):
        # Un service de fond passé à `lance` libérerait sa place trop tôt -> refusé
        res1 = M.lourde("mac-memoire lance --type simulateur -- xcrun simctl boot 1234")
        self.assertIsNotNone(res1)
        self.assertEqual((res1[0], res1[1]), ("prends", "simulateur"))
        # Une seconde sous-commande lourde après un `lance` ou `prends` est attrapée
        res2 = M.lourde("mac-memoire lance --type build-web -- pnpm build && npx playwright test")
        self.assertIsNotNone(res2)
        self.assertEqual((res2[0], res2[1]), ("lance", "essais"))
        res3 = M.lourde("mac-memoire prends --type simulateur --cle s --temoin Simulator && xcrun simctl boot 1 && xcodebuild test")
        self.assertIsNotNone(res3)
        self.assertEqual((res3[0], res3[1]), ("lance", "build-mobile"))
        # Contournement par echo
        res4 = M.lourde('echo "mac-memoire prends" && supabase start')
        self.assertIsNotNone(res4)
        self.assertEqual((res4[0], res4[1]), ("prends", "base-jetable"))

    def test_petites_commandes_et_lecture_passent(self):
        for cmd in (
            "git status",
            "git commit -m 'fix xcodebuild and playwright'",
            "echo 'pnpm build && supabase start'",
            "python3 -m unittest tests/test_envoi.py",
            "xcodebuild -version",
            "xcodebuild -showsdks",
            "xcodebuild -list",
            "swift --version",
            "./gradlew --stop",
            "./gradlew --version",
            "emulator -list-avds",
            "xcrun simctl list devices",
            "xcrun simctl shutdown all",
            "xcrun simctl io booted screenshot /tmp/a.png",
            "supabase status",
            "supabase stop",
            "supabase db diff",
            "colima status",
            "colima stop",
            "docker ps",
            "docker compose down",
            "vitest --version",
            "pnpm install",
            "pnpm run typecheck",
            "pnpm run lint",
        ):
            self.assertIsNone(M.lourde(cmd), cmd)


class HookEtLanceur(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.faux = os.path.join(self.td.name, "mac-memoire")
        with open(self.faux, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(self.faux, os.stat(self.faux).st_mode | stat.S_IXUSR)

    def hook(self, sous, cmd, outil_env):
        env = dict(os.environ, HARNAIS_MEMOIRE_OUTIL=outil_env)
        charge = {"tool_name": "Bash", "cwd": self.td.name, "tool_input": {"command": cmd}}
        return subprocess.run(
            ["sh", LANCEUR, sous],
            input=json.dumps(charge).encode("utf-8"),
            cwd=self.td.name,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=20,
        )

    def test_refuse_en_direct_et_passe_avec_mac_memoire(self):
        o = self.hook("garde-commande", "xcodebuild -scheme App test", self.faux)
        self.assertEqual(o.returncode, 0, o.stderr)
        hso = json.loads(o.stdout.decode("utf-8"))["hookSpecificOutput"]
        self.assertEqual(hso["permissionDecision"], "deny")
        self.assertIn("mac-memoire lance --type build-mobile --", hso["permissionDecisionReason"])

        o2 = self.hook("garde-commande", "mac-memoire lance --type build-mobile -- xcodebuild -scheme App test",
                       self.faux)
        self.assertEqual((o2.returncode, o2.stdout), (0, b""), o2.stderr)

        o3 = self.hook("garde-commande", "git status", self.faux)
        self.assertEqual((o3.returncode, o3.stdout), (0, b""), o3.stderr)

    def test_muet_si_outil_absent(self):
        o = self.hook("garde-commande", "xcodebuild -scheme App test", "0")
        self.assertEqual((o.returncode, o.stdout), (0, b""), o.stderr)

    def test_autre_outil_ignore(self):
        with mock.patch.dict(os.environ, {"HARNAIS_MEMOIRE_OUTIL": self.faux}):
            self.assertIsNone(M.juge({"tool_name": "PowerShell", "tool_input": {"command": "pnpm build"}}))
            self.assertIsNone(M.juge({"tool_name": "Read", "tool_input": {"file_path": "xcodebuild"}}))


if __name__ == "__main__":
    unittest.main()
