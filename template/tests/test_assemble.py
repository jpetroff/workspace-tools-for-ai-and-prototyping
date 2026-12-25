from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


TEMPLATE_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = TEMPLATE_ROOT.parent
ASSEMBLER_PATH = TEMPLATE_ROOT / "assemble.py"
SPEC = importlib.util.spec_from_file_location("workspace_assemble", ASSEMBLER_PATH)
assert SPEC is not None and SPEC.loader is not None
workspace_assemble = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(workspace_assemble)


class ProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.base = json.loads(
            (TEMPLATE_ROOT / "profiles/base.json").read_text(encoding="utf-8")
        )

    def write_profile(self, directory: Path, profile: dict) -> Path:
        path = directory / "profile.json"
        path.write_text(json.dumps(profile), encoding="utf-8")
        return path

    def assert_profile_error(self, profile: dict, message: str) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = self.write_profile(Path(temporary), profile)
            with self.assertRaisesRegex(workspace_assemble.ProfileError, message):
                workspace_assemble.load_profile(path)

    def test_all_profiles_and_selected_folders_validate(self) -> None:
        paths = sorted((TEMPLATE_ROOT / "profiles").glob("*.json"))
        self.assertTrue(paths)
        for path in paths:
            with self.subTest(profile=path.name):
                profile = workspace_assemble.load_profile(path)
                features = workspace_assemble.feature_paths(TEMPLATE_ROOT, profile)
                self.assertEqual(
                    [section for section, _, _ in features],
                    ["root"] * len(profile["features"]["root"])
                    + ["userspace"] * len(profile["features"]["userspace"]),
                )

    def test_feature_discovery_accepts_any_existing_folder(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            feature = root / "modules/root/company-tools"
            feature.mkdir(parents=True)
            (feature / "Dockerfile").write_text("RUN true\n", encoding="utf-8")
            profile = copy.deepcopy(self.base)
            profile["features"] = {"root": ["company-tools"], "userspace": []}
            selected = workspace_assemble.feature_paths(root, profile)
            self.assertEqual(selected[0][1], "company-tools")

            profile["features"]["root"].append("missing")
            with self.assertRaisesRegex(
                workspace_assemble.ProfileError, "feature folder does not exist"
            ):
                workspace_assemble.feature_paths(root, profile)

    def test_invalid_display_and_playwright_combinations_fail(self) -> None:
        profile = copy.deepcopy(self.base)
        profile["display"]["autostart"] = True
        self.assert_profile_error(profile, "autostart cannot be true")

        profile = copy.deepcopy(self.base)
        profile["features"]["root"].append("playwright")
        self.assert_profile_error(profile, "playwright must be dict")

    def test_preview_configuration_is_optional_and_validated(self) -> None:
        profile = copy.deepcopy(self.base)
        self.assertNotIn("preview", workspace_assemble.load_profile(
            TEMPLATE_ROOT / "profiles/base.json"
        ))

        profile["preview"] = {"enabled": True, "port": 0}
        self.assert_profile_error(profile, "preview.port must be between")

        profile["preview"] = {"enabled": "yes", "port": 3000}
        self.assert_profile_error(profile, "preview.enabled must be bool")

    def test_unknown_profile_keys_fail(self) -> None:
        profile = copy.deepcopy(self.base)
        profile["typo"] = True
        self.assert_profile_error(profile, "unknown keys: typo")


class GenerationTests(unittest.TestCase):
    def file_hashes(self, root: Path) -> dict[str, str]:
        return {
            path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(root.rglob("*"))
            if path.is_file()
        }

    def test_every_profile_generates_and_preserves_order(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            temporary_root = Path(temporary)
            for profile_path in sorted((TEMPLATE_ROOT / "profiles").glob("*.json")):
                with self.subTest(profile=profile_path.name):
                    profile = workspace_assemble.load_profile(profile_path)
                    output = temporary_root / profile["name"]
                    workspace_assemble.assemble(
                        TEMPLATE_ROOT, profile_path, profile, output
                    )
                    dockerfile = (output / "Dockerfile").read_text(encoding="utf-8")
                    self.assertNotIn("{{ROOT_FEATURES}}", dockerfile)
                    self.assertNotIn("{{USERSPACE_FEATURES}}", dockerfile)

                    positions = []
                    for section in ("root", "userspace"):
                        for name in profile["features"][section]:
                            label = f"# Source: modules/{section}/{name}/Dockerfile"
                            positions.append(dockerfile.index(label))
                            self.assertTrue(
                                (output / f"features/{section}/{name}/Dockerfile").is_file()
                            )
                    self.assertEqual(positions, sorted(positions))
                    self.assertTrue((output / "base/.bashrc").is_file())
                    self.assertTrue((output / "base/.profile").is_file())
                    self.assertEqual(list(output.glob("*.tf")), [])
                    self.assertEqual(
                        sorted(
                            path.name for path in (output / "terraform").glob("*.tf")
                        ),
                        ["modules.tf", "profile.tf", "template.tf"],
                    )
                    readme = (output / "README.md").read_text(encoding="utf-8")
                    self.assertIn("--directory ./terraform", readme)

    def test_generation_is_deterministic_and_lock_hashes_assembler(self) -> None:
        profile_path = TEMPLATE_ROOT / "profiles/web-prototype-amd-gpu.json"
        profile = workspace_assemble.load_profile(profile_path)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = root / "first"
            second = root / "second"
            workspace_assemble.assemble(TEMPLATE_ROOT, profile_path, profile, first)
            workspace_assemble.assemble(TEMPLATE_ROOT, profile_path, profile, second)
            self.assertEqual(self.file_hashes(first), self.file_hashes(second))
            lock = json.loads((first / "profile.lock.json").read_text(encoding="utf-8"))
            expected = hashlib.sha256(ASSEMBLER_PATH.read_bytes()).hexdigest()
            self.assertEqual(lock["source_hashes"]["assemble.py"], expected)
            self.assertEqual(lock["root_features"], profile["features"]["root"])

    def test_shell_and_init_fragments_are_concatenated_in_feature_order(self) -> None:
        profile_path = TEMPLATE_ROOT / "profiles/web-prototype-amd-gpu.json"
        profile = workspace_assemble.load_profile(profile_path)
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "output"
            workspace_assemble.assemble(TEMPLATE_ROOT, profile_path, profile, output)
            bash_config = (output / "base/bash_config").read_text(encoding="utf-8")
            positions = [
                bash_config.index(f"{section} feature: {name}")
                for section, name, path in workspace_assemble.feature_paths(
                    TEMPLATE_ROOT, profile
                )
                if (path / "bash_config").is_file()
            ]
            self.assertTrue(positions)
            self.assertEqual(positions, sorted(positions))
            init = (output / "base/init").read_text(encoding="utf-8")
            self.assertTrue(init.startswith("#!/usr/bin/env bash"))

    def test_workspace_font_configures_fontconfig_and_gtk(self) -> None:
        script = TEMPLATE_ROOT / "modules/root/fonts/.local/bin/workspace-font"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "home"
            fake_bin = root / "bin"
            fake_bin.mkdir()

            commands = {
                "fc-list": """#!/bin/sh
case " $* " in
  *spacing*) printf 'Fira Code\\n' ;;
  *) printf 'Fira Code\\nLiberation Sans\\n' ;;
esac
""",
                "fc-match": """#!/bin/sh
case " $* " in
  *monospace*) printf 'Fira Code\\n' ;;
  *) printf 'Liberation Sans\\n' ;;
esac
""",
                "fc-cache": "#!/bin/sh\nexit 0\n",
                "pgrep": "#!/bin/sh\nexit 1\n",
            }
            for name, content in commands.items():
                command = fake_bin / name
                command.write_text(content, encoding="utf-8")
                command.chmod(0o755)

            result = subprocess.run(
                [
                    "bash",
                    str(script),
                    "--system",
                    "Liberation Sans",
                    "--monospace",
                    "Fira Code",
                ],
                check=False,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "HOME": str(home),
                    "XDG_CONFIG_HOME": str(home / ".config"),
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                },
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            fontconfig = (
                home / ".config/fontconfig/conf.d/20-workspace-defaults.conf"
            ).read_text(encoding="utf-8")
            self.assertIn("<family>Liberation Sans</family>", fontconfig)
            self.assertIn("<family>Fira Code</family>", fontconfig)
            for version in ("3.0", "4.0"):
                gtk = (home / f".config/gtk-{version}/settings.ini").read_text(
                    encoding="utf-8"
                )
                self.assertIn("gtk-font-name=Liberation Sans 10", gtk)
            self.assertIn("System font:    Liberation Sans", result.stdout)

    def test_tauri_bash_config_extends_pkg_config_path_once(self) -> None:
        result = subprocess.run(
            [
                "bash",
                "-c",
                "dpkg-architecture() { printf '%s' arm64-linux-gnu; }; "
                "PKG_CONFIG_PATH=/custom/pkgconfig; "
                '. "$1"; . "$1"; printf "%s" "$PKG_CONFIG_PATH"',
                "_",
                str(TEMPLATE_ROOT / "modules/root/tauri/bash_config"),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout,
            "/usr/lib/arm64-linux-gnu/pkgconfig:"
            "/usr/lib/pkgconfig:/usr/share/pkgconfig:/custom/pkgconfig",
        )

    def test_uvsh_activates_in_the_current_shell(self) -> None:
        uvsh = TEMPLATE_ROOT / "modules/userspace/uv/.local/bin/uvsh"
        with tempfile.TemporaryDirectory() as temporary:
            venv = Path(temporary) / "my-venv"
            activator = venv / "bin/activate"
            activator.parent.mkdir(parents=True)
            activator.write_text("export UVSH_TEST_ACTIVE=yes\n", encoding="utf-8")

            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    '. "$1" "$2/" && printf "%s" "$UVSH_TEST_ACTIVE"',
                    "_",
                    str(uvsh),
                    str(venv),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(result.stdout.endswith("yes"))

            executed = subprocess.run(
                ["bash", str(uvsh)], check=False, capture_output=True, text=True
            )
            self.assertEqual(executed.returncode, 2)
            self.assertIn("must be sourced", executed.stderr)

    def test_shell_welcome_lists_scripts_and_declared_functions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            workspace_config = home / ".config/workspace"
            workspace_config.mkdir(parents=True)
            (home / ".config/bash_config").write_text(
                "workspace-example() { :; }\n_hidden-helper() { :; }\n",
                encoding="utf-8",
            )
            (workspace_config / "scripts").write_text(
                "workspace-script\n", encoding="utf-8"
            )

            result = subprocess.run(
                [
                    "bash",
                    "--noprofile",
                    "--rcfile",
                    str(TEMPLATE_ROOT / "base/.bashrc"),
                    "-i",
                    "-c",
                    "exit",
                ],
                check=False,
                capture_output=True,
                text=True,
                env={**os.environ, "HOME": str(home), "TERM": "dumb"},
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Available scripts:", result.stdout)
            self.assertIn("workspace-script", result.stdout)
            self.assertIn("Available functions:", result.stdout)
            self.assertIn("workspace-example", result.stdout)
            self.assertNotIn("_hidden-helper", result.stdout)

    def test_init_runs_once_then_is_renamed(self) -> None:
        script = TEMPLATE_ROOT / "base/workspace-init"
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "home"
            config = home / ".config/workspace"
            config.mkdir(parents=True)
            (config / "init").write_text(
                'printf x >> "$HOME/init-runs"\n', encoding="utf-8"
            )
            environment = {**os.environ, "HOME": str(home)}
            subprocess.run(["bash", str(script)], env=environment, check=True)
            subprocess.run(["bash", str(script)], env=environment, check=True)
            self.assertEqual((home / "init-runs").read_text(encoding="utf-8"), "x")
            self.assertFalse((config / "init").exists())
            self.assertTrue((config / "init.done").is_file())

    def test_terraform_does_not_widen_host_or_app_access(self) -> None:
        terraform = (
            TEMPLATE_ROOT / "base/terraform/template.tf"
        ).read_text(encoding="utf-8")
        self.assertNotIn("privileged", terraform)
        self.assertNotIn("/dev/dri/card", terraform)
        self.assertNotRegex(terraform, r'share\s+= "(public|authenticated)"')

    def test_project_folder_accepts_only_safe_home_paths(self) -> None:
        terraform = (
            TEMPLATE_ROOT / "base/terraform/template.tf"
        ).read_text(encoding="utf-8")
        block = terraform.split('data "coder_parameter" "project_dir"', 1)[1]
        pattern = workspace_assemble.re.search(r'regex = "([^"]+)"', block).group(1)
        for value in ("/home/coder", "/home/coder/", "/home/coder/my-app", "/home/coder/a/b.c"):
            with self.subTest(value=value):
                self.assertRegex(value, pattern)
        for value in (
            "",
            "~/my-app",
            "/home/coderx",
            "/opt/app",
            "/home/coder/../x",
            "/home/coder/.config",
            "/home/coder/a b",
            "/home/coder/$(id)",
        ):
            with self.subTest(value=value):
                self.assertNotRegex(value, pattern)

    def test_preview_values_are_generated_only_for_web_profiles(self) -> None:
        web_path = TEMPLATE_ROOT / "profiles/web-prototype.json"
        base_path = TEMPLATE_ROOT / "profiles/base.json"
        web = workspace_assemble.load_profile(web_path)
        base = workspace_assemble.load_profile(base_path)
        port = web["preview"]["port"]

        self.assertRegex(
            workspace_assemble.render_profile_tf(web), r"preview_enabled\s+= true"
        )
        self.assertRegex(
            workspace_assemble.render_profile_tf(web), rf"preview_port\s+= {port}"
        )
        self.assertIn(
            f"export WORKSPACE_PREVIEW_PORT={port}",
            workspace_assemble.render_profile_env(web),
        )
        self.assertRegex(
            workspace_assemble.render_profile_tf(base), r"preview_enabled\s+= false"
        )
        self.assertNotIn("WORKSPACE_PREVIEW_PORT", workspace_assemble.render_profile_env(base))

    def test_public_tree_has_no_personal_ca_or_font_artifacts(self) -> None:
        forbidden = ("192.168.", "STEP_CA_", "smallstep", "template-v2", "/Users/")
        for path in REPOSITORY_ROOT.rglob("*"):
            if (
                not path.is_file()
                or ".git" in path.parts
                or "__pycache__" in path.parts
                or path == Path(__file__)
            ):
                continue
            with self.subTest(path=path.relative_to(REPOSITORY_ROOT).as_posix()):
                if path.suffix.lower() == ".ttf":
                    self.assertTrue(
                        path.is_relative_to(
                            TEMPLATE_ROOT / "modules/root/fonts/linux_default"
                        )
                    )
                    continue
                text = path.read_text(encoding="utf-8", errors="ignore")
                for value in forbidden:
                    self.assertNotIn(value, text)

    def test_force_replaces_only_generated_directories(self) -> None:
        profile = TEMPLATE_ROOT / "profiles/base.json"
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "output"
            command = [
                sys.executable,
                str(ASSEMBLER_PATH),
                "--profile",
                str(profile),
                "--output",
                str(output),
            ]
            environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
            self.assertEqual(subprocess.run(command, env=environment, check=False).returncode, 0)
            self.assertEqual(subprocess.run(command, env=environment, check=False).returncode, 2)
            self.assertEqual(subprocess.run(command + ["--force"], env=environment, check=False).returncode, 0)

            unsafe = Path(temporary) / "unsafe"
            unsafe.mkdir()
            (unsafe / "keep.txt").write_text("user data", encoding="utf-8")
            unsafe_command = command[:-1] + [str(unsafe), "--force"]
            self.assertEqual(
                subprocess.run(unsafe_command, env=environment, check=False).returncode,
                2,
            )
            self.assertEqual((unsafe / "keep.txt").read_text(encoding="utf-8"), "user data")


if __name__ == "__main__":
    unittest.main()
