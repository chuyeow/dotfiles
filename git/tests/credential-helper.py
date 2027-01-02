"""Exercise Git and bootstrap with a temporary HOME and a fake GitHub CLI."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUTER = "git-credential-gh-router"
FAKE_GH = r"""#!/bin/sh
test "$*" = "auth token --hostname github.com --user $6" || exit 10
test "$GH_PROMPT_DISABLED" = 1 && test -z "$GH_TOKEN$GITHUB_TOKEN" || exit 11
echo "$6" >> "$HOME/calls"
case "$SCENARIO" in
    missing-login|locked|offline|revoked|refresh-failed)
        echo private-diagnostic >&2
        exit 1 ;;
    malformed) printf 'unexpected\nusername=bad\n' ;;
    empty) exit 0 ;;
    stall) /bin/sleep 5 ;;
    rotated) echo updated-test-token ;;
    *) echo fake-token-"$6" ;;
esac
"""


class GitHubCredentials(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve() / "test home"
        self.home.mkdir()
        (self.home / ".oh-my-zsh").mkdir()
        self.repo = Path(temp.name) / "dotfiles"
        for name in ("script/bootstrap", "git/gitconfig.symlink", "bin/" + ROUTER):
            target = self.repo / name
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(ROOT / name, target)
        self.helper = self.home / ".local/bin" / ROUTER
        ask = self.home / "askpass"
        ask.write_text('#!/bin/sh\necho attempted >> "$HOME/prompts"\nexit 1\n')
        ask.chmod(0o700)
        self.env = {
            "HOME": str(self.home),
            "PATH": os.environ["PATH"],
            "LC_ALL": "C",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ASKPASS": str(ask),
            "GIT_TERMINAL_PROMPT": "0",
            "GH_TOKEN": "wrong",
            "GITHUB_TOKEN": "wrong",
        }
        self.bootstrap()

    def bootstrap(self, *args):
        return subprocess.run(
            ["script/bootstrap", *args],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            check=True,
        )

    def test_install(self):
        self.assertTrue(
            self.helper.is_symlink(), "bootstrap did not install the router"
        )
        self.assertTrue(os.access(self.helper, os.X_OK))
        self.assertTrue(self.helper.samefile(self.repo / "bin" / ROUTER))
        self.bootstrap("--git-helper")
        self.helper.unlink()
        self.helper.write_text("local modification")
        with self.assertRaises(subprocess.CalledProcessError):
            self.bootstrap("--git-helper")
        self.assertEqual(self.helper.read_text(), "local modification")

    def test_rewrites(self):
        for prefix in (
            "git@github.com:",
            "git@github.com-wego:",
            "ssh://git@github.com/",
            "ssh://git@github.com-wego/",
            "ssh://git@ssh.github.com:443/",
        ):
            with self.subTest(prefix=prefix):
                actual = subprocess.check_output(
                    ["git", "ls-remote", "--get-url", prefix + "wego/example.git"],
                    cwd=self.home,
                    env=self.env,
                    text=True,
                )
                self.assertEqual(actual.strip(), "https://github.com/wego/example.git")

    def test_credentials(self):
        self.assertTrue(self.helper.is_symlink(), "router missing")
        # Replace the trusted search path only in this isolated copy.
        source = self.helper.resolve()
        self.assertEqual(source, (self.repo / "bin" / ROUTER).resolve())
        lines = source.read_text().splitlines()
        self.assertEqual(sum(line.startswith("PATH=") for line in lines), 1)
        source.write_text(
            "\n".join(
                'PATH="$HOME"'
                if line.startswith("PATH=")
                else line.replace("read -r -t 60", "read -r -t 1")
                for line in lines
            )
            + "\n"
        )
        # Only git and the fake gh are available to the helper.
        git = shutil.which("git")
        if git is None:
            self.fail("git is required")
        (self.home / "git").symlink_to(git)
        fake = self.home / "gh"
        fake.write_text(FAKE_GH)
        calls = self.home / "calls"
        good = "url=https://github.com/wego/example.git"

        def check(
            name,
            request=good,
            user=None,
            operation="fill",
            direct=False,
            cwd=None,
            git_dir=None,
        ):
            with self.subTest(scenario=name):
                calls.write_text("")
                cmd = (
                    [str(self.helper), "get"]
                    if direct
                    else ["git", "credential", operation]
                )
                env = dict(self.env, SCENARIO=name)
                if git_dir is not None:
                    env["GIT_DIR"] = str(git_dir)
                result = subprocess.run(
                    cmd,
                    check=False,
                    cwd=cwd or self.home,
                    env=env,
                    input=request + "\n\n",
                    text=True,
                    capture_output=True,
                    timeout=3,
                )
                self.assertFalse((self.home / "prompts").exists())
                self.assertNotIn("private-diagnostic", result.stderr)
                self.assertNotIn("fake-token", result.stderr)
                if operation != "fill":
                    self.assertEqual(
                        (result.returncode, result.stdout, calls.read_text()),
                        (0, "", ""),
                    )
                elif user:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(calls.read_text(), user + "\n")
                    self.assertIn("username=" + user + "\n", result.stdout)
                    token = (
                        "updated-test-token"
                        if name == "rotated"
                        else "fake-token-" + user
                    )
                    self.assertIn("password=" + token + "\n", result.stdout)
                elif direct:
                    self.assertEqual(result.stdout, "quit=true\n\n")
                    self.assertEqual(calls.read_text(), "")
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn("password=", result.stdout)
                    self.assertIn("quit", result.stderr)

        source.rename(source.with_suffix(".off"))
        check("missing router")
        source.with_suffix(".off").rename(source)
        source.chmod(0o600)
        check("router not executable")
        source.chmod(0o700)
        check("gh unavailable")
        fake.chmod(0o700)
        for error in (
            "missing-login",
            "locked",
            "offline",
            "revoked",
            "refresh-failed",
            "malformed",
            "empty",
            "stall",
        ):
            check(error)
        for owner, user in (
            ("wego", "chuyeowego"),
            ("WEGO", "chuyeowego"),
            ("ChuyeoWego", "chuyeowego"),
            ("chuyeow", "chuyeow"),
            ("wego-other", "chuyeow"),
            ("sirmalloc", "chuyeow"),
        ):
            check(owner, f"url=https://github.com/{owner}/other.git", user)
        third_party = "url=https://github.com/other/example.git"
        code = self.home / "code"
        work = code / "wego/project"
        personal = code / "personal"
        for repo, user in (
            (work, "chuyeowego"),
            (code / "wego-client", "chuyeowego"),
            (code / "wego-client/subproject", "chuyeowego"),
            (code / "wegoish/project", "chuyeow"),
            (code / "personal/wego/project", "chuyeow"),
            (personal, "chuyeow"),
        ):
            subprocess.run(["git", "init", "-q", str(repo)], env=self.env, check=True)
            check(str(repo), third_party, user, cwd=repo)
        check("work owner outside work", good, "chuyeowego", cwd=personal)
        check(
            "personal owner inside work",
            "url=https://github.com/chuyeow/test.git",
            "chuyeowego",
            cwd=work,
        )
        # Git sets GIT_DIR to the destination during clone, before changing cwd.
        check(
            "clone into work",
            third_party,
            "chuyeowego",
            cwd=personal,
            git_dir=work / ".git",
        )
        check(
            "clone out of work",
            third_party,
            "chuyeow",
            cwd=work,
            git_dir=personal / ".git",
        )
        check(
            "work username conflict",
            "url=https://chuyeow@github.com/other/example.git",
            cwd=work,
        )
        for main, linked, user in (
            (personal, code / "wego/linked", "chuyeowego"),
            (work, code / "linked", "chuyeow"),
        ):
            subprocess.run(
                [
                    "git",
                    "worktree",
                    "add",
                    "--quiet",
                    "--orphan",
                    "-b",
                    "linked",
                    str(linked),
                ],
                cwd=main,
                env=self.env,
                check=True,
            )
            check(str(linked), third_party, user, cwd=linked)
        check("rotated", user="chuyeowego")
        check("conflicting username", "url=https://chuyeow@github.com/wego/x")
        check("no path", "url=https://github.com")
        check("invalid path", "url=https://github.com/wego")
        check(
            "other host",
            "protocol=https\nhost=github.com.invalid\npath=wego/x",
            direct=True,
        )
        check(
            "insecure transport",
            "protocol=http\nhost=github.com\npath=wego/x",
            direct=True,
        )
        for path in ("wego/../x", "wego$/x"):
            check(path, "protocol=https\nhost=github.com\npath=" + path, direct=True)
        for op in ("approve", "reject"):
            check(op, good + "\nusername=chuyeowego\npassword=dummy", operation=op)


if __name__ == "__main__":
    unittest.main()
