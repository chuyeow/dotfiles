# Chu Yeow's dotfiles

My dotfiles, inspired by [holman/dotfiles](https://github.com/holman/dotfiles).

## Installation

```
git clone https://github.com/chuyeow/dotfiles.git ~/.dotfiles
cd ~/.dotfiles
script/bootstrap
```

The [script/bootstrap](script/bootstrap) script sets things up by symlinking
files in `.dotfiles` to your home directory. Everything lives within
`~/.dotfiles`.

## GitHub over HTTPS

Install Git and GitHub CLI from the Brewfile. On a new Mac, sign in once
per account using the browser. Check existing logins first.

```sh
gh auth status --hostname github.com
gh auth login --hostname github.com --git-protocol https --web
gh config set git_protocol https --host github.com
```

Keep author details and signing keys in `~/.gitconfig-personal` and
`~/.gitconfig-wego`. Remove any old GitHub SSH rewrite from the Wego
file. Commit signing is independent of HTTPS authentication.

[Git config](git/gitconfig.symlink) rewrites GitHub SSH URLs to HTTPS.
The [credential helper](bin/git-credential-gh-router) asks `gh` for a
token on each lookup. Git uses `chuyeowego` for any checkout under
`~/code/wego/` or `~/code/wego-*/`, including third-party forks. Repositories
owned by `wego` or `chuyeowego` use the same account anywhere. All other
repositories use `chuyeow`. For new clones, the destination determines
the directory rule. The helper ignores inherited `GH_TOKEN` and
`GITHUB_TOKEN`. Standalone `gh` commands still use their own active login
or environment.

Bootstrap links the helper into `~/.local/bin`. For an existing checkout
with the Git config already linked, run `script/bootstrap --git-helper`
to install just the helper. If a different file exists there, inspect it
and move it aside before retrying.

### Verify and troubleshoot

```sh
python3 git/tests/credential-helper.py
git config --get-urlmatch credential.helper https://github.com/wego/example.git
```

The tests use a temporary home and fake credentials. The second command
should show `git-credential-gh-router`. Check it again if a GitHub CLI
setup command changes the helper.

For live access, run `git ls-remote origin HEAD` in a private checkout
under the agent's own login. The helper needs GitHub CLI and access to
that user's Keychain. If lookup fails or takes longer than 60 seconds,
Git stops without asking for a password. Check `gh auth status` and the
login Keychain in that session.

## Topical

Everything's built around topic areas. If you're adding a new area, say, "Go",
you can simply add a `go` directory and put files in there. Anything with an
extension of `.zsh` will get automatically included into your shell. Anything
with an extension of `.symlink` will get symlinked without extension into
`$HOME` when you run `script/bootstrap`.

## The breakdown

* `bin/`: Anything in `bin/` will get added to your `$PATH` and be made available everywhere.
* `topic/*.zsh`: Any files ending in `.zsh` get loaded into your environment.
* `topic/path.zsh`: Any file named `path.zsh` is loaded first and is expected to setup `$PATH` or similar.
* `topic/completion.zsh`: Any file named `completion.zsh` is loaded last and is expected to setup autocomplete.
* `topic/*.symlink`: Any files ending in `*.symlink` get symlinked into your `$HOME`.

## OS X defaults

Set up OS X the way I like it:
```
./osx/set-defaults.sh
```

## TODO

* Use different files depending on OS (e.g. `tmux.conf` for Mac OX S uses `reattach-to-user-name`).
