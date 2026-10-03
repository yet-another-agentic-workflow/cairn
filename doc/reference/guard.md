# cairn guard

What the harness refuses before it runs. Every other group answers a
person asking about a record; this one answers Claude Code asking, on
every Bash call, whether the call may run. Installation and the shape of
the tool are in [`../../README.md`](../../README.md).
The overview above this reference is [the toolbox](../toolbox.md).

| Command             | Answers                                        |
| ------------------- | ---------------------------------------------- |
| `cairn guard bash`  | "May this Bash call run?"                      |

Two rules, each a failure that recurred: [the pinned
toolchain](#the-rule-it-enforces), and [a `pkill -f` that matches its
own shell](#a-pkill--f-that-matches-its-own-shell). One refusal per
call — whichever rule fired first in the command.

## The rule it enforces

> The Flutter toolchain is pinned per package. `fvm` runs in a pinned
> directory and nowhere else, and `flutter` and `dart` do not run
> unpinned at all.

Which directories those are is the project's answer, declared as
[`toolchain.pins`](#where-the-pins-come-from); a project that says
nothing pins `frontend/` and `mobile/`.

`CLAUDE.md` said this in prose and was sharpened twice; agents kept
running `fvm` from the repository root, where it fails with
`Can't load Kernel binary` and costs a retry every time.
[P003](../../doc/principles/P003-repeated-violation-becomes-a-guard.md)
is what follows from a second failed sharpening: the rule stops being an
instruction and becomes something that fails the wrong call.

An instruction competes for attention on every turn. A guard costs no
context.

## What it refuses

```text
$ echo '{"tool_name":"Bash","cwd":"/repo",
         "tool_input":{"command":"fvm flutter test"}}' | bin/cairn guard bash
{"hookSpecificOutput": {"hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason":
  "fvm runs only from frontend/ or mobile/; this command would run it in the
   repository root.
   Run instead: cd frontend && fvm flutter test"}}
```

Three shapes, and no fourth:

| Shape | Verdict |
| --- | --- |
| `fvm …` with an effective directory inside a pinned one | passes |
| `fvm …` anywhere else | refused |
| `fvm …` where the directory cannot be established | refused |
| `flutter …` or `dart …` in command position, anywhere | refused |
| anything else | not this guard's business |

`fvm dart format .` is one word `fvm` with `dart` as an argument, so the
unpinned rule never sees the pinned form.

**Only the word that names the program decides.** `grep -rn "flutter
test" doc/`, `echo "run dart format"` and `cat CLAUDE.md | grep fvm` all
pass: the guard refuses what runs, never what is mentioned. A guard with
false positives on reading gets turned off, and then it guards nothing.

What stands in front of that word is skipped rather than mistaken for
it — an assignment, a subshell's `(`, and the wrappers `time`, `do`,
`then`, `else`, `elif`, `!`, `exec`, `command`, `env` and `nohup`. Reading
the very first word instead would let `time fvm flutter test` through as
a call to `time`.

## The effective directory

The condition is where the command would *run*, not whether the string
holds a `cd`. The analysis walks the command left to right, carrying a
directory:

```text
cd <literal>   the carried directory moves; relative to what it already
               was, or absolute
(  …  )        a subshell pushes the directory and pops it at the ), so
               a cd inside one does not escape it
fvm            allowed only when the carried directory is known and is
               a pinned directory or below one
flutter | dart refused wherever it is
```

The walk starts at the `cwd` the harness reports in the payload.

**Doubt is a refusal.** `cd $TARGET`, `cd $(…)`, `cd -`, a bare `cd`, a
payload with no `cwd` — each leaves the directory unknown, and an unknown
directory in front of `fvm` is refused. The Bash tool keeps its own
working directory between calls and the payload's `cwd` does not always
follow it, so a shell that already `cd frontend`-ed can be refused. That
costs one retry, and the refusal carries the command that works. The
alternative — passing on doubt — is a guard any drifted shell walks
straight past.

## Where the pins come from

The project declares them, in `.cairn/cairn.yml`:

```yaml
toolchain:
  pins:
    - frontend
    - mobile
```

Absent, that is exactly what it means: `frontend/` and `mobile/` are
the default, so a project laid out the way Flutter projects usually are
declares nothing and is guarded anyway. A path is relative to the
repository root unless it is absolute, like every other key. A pin that
no directory answers to costs nothing but a longer sentence in a
refusal — nobody can `cd` into it, so it never decides a verdict.

**The order is meaningful**, and it is the only thing that is: the first
pin is where a refusal sends a call that names no package. Alphabetical
order would make that choice for the project; declaration order lets the
project make it.

### A pin of any worktree counts

The hook runs from the session's own checkout, but an agent works in
others: a sibling worktree, one a harness nests under
`.claude/worktrees/<name>/`, one made in a scratchpad. Each carries the
same packages, so `fvm` runs in a pin of **any working tree `git worktree
list` names** — the hook's pins, placed at the same position in that
worktree. A directory belongs to the deepest worktree holding it, so a
nested one is judged as itself, not as part of the main checkout around
it. A refusal there names its directory and pins as that worktree names
them, and the correction reaches that worktree's pin:

```text
called from <sibling>/          fvm flutter test
                                → cd frontend && fvm flutter test
```

That worktree's own `.cairn/cairn.yml` is not read: every worktree of
one repository declares the same pins unless a branch is moving them. A
separate clone is not a worktree — git cannot tell it from an unrelated
repository — and is refused as before.

**git is asked only for an `fvm` call this checkout would refuse.** A
call that passes, and every other refusal, costs no process; the listing
is what lets a refused call through, never what refuses one. If git
cannot answer — not installed, not a repository, any failure — the
refusal stands, phrased as before: this checkout's pins, and a
correction into them. A guard that went silent on a git error would let
`fvm` run anywhere.

`flutter` and `dart` are refused everywhere, so no listing is asked for
them, and their correction still points at this checkout's pin.

It is declared rather than discovered. Reading `.fvmrc` off the disk
would be the same answer with no key to write, but this runs in front of
*every* Bash call, and a scope that grows when a stray marker file
appears is a scope no commit records. An empty list is refused rather
than read as "nothing is pinned": a project that wants no guard removes
the hook.

A configuration file that will not parse leaves the guard on the
defaults instead of turning it off: a guard is worth more with the wrong
directory list than with none, and this is the one command that may not
report an error — it answers a tool call. The error surfaces the moment
any other cairn command runs, which is one that can afford to fail.

## The correction is relative to the call

The second line of every refusal is a command the agent can send back
unchanged. Its prefix follows the **payload's `cwd`**, because that is
where the next call will start — not the effective directory of the
segment that was refused:

| Called from | `flutter analyze` becomes |
| --- | --- |
| the repository root | `cd frontend && fvm flutter analyze` |
| `frontend/` | `fvm flutter analyze` |
| `backend/` | `cd ../frontend && fvm flutter analyze` |
| an unknown directory | `cd /abs/path/to/frontend && fvm flutter analyze` |

That is why `cd frontend && flutter analyze` is answered with `cd
frontend && fvm flutter analyze` and not with `fvm flutter analyze`,
although the `flutter` in it would have run in `frontend/`: the agent
sends the answer from the root.

**Which** pin it names, when there are several, is decided in this
order:

```text
the pin the command was already headed for   cd mobile && flutter test
                                             → cd mobile && fvm flutter test
the pin the shell is already standing in     flutter test, from mobile/
                                             → fvm flutter test
the first the project declared               flutter test, from the root
                                             → cd frontend && fvm flutter test
```

Only the last is a guess, and the sentence above it names every pin, so
an agent that meant the other package can see it. One runnable command
is the point: a refusal that listed two directories and no command to
send would hand the choice back at the moment the agent is least able to
make it.

The rest of the line is the refused call as it was written, from the
program word to the end of its segment — so a redirection survives and a
`for` loop around it does not. It is the invocation being corrected, not
the shell the agent wrapped it in.

## A `pkill -f` that matches its own shell

> `pkill -f` and `pgrep -f` do not run with a pattern that matches the
> call's own text.

With `-f` the pattern is matched against every process's **full command
line**, and the shell running the call is one of them: the harness runs
a Bash call as `bash -c '…'` with the call's text in it, pattern and
all. A pattern that matches that text matches the shell, so
`pkill -f "cargo test"` kills the session's own shell with the test run
— B109 lost its edits that way, F106 hit it too. `pgrep -f` only lists
it, but a pid list holding the asker is a wrong answer to whatever reads
it next.

```text
$ … "tool_input":{"command":"pkill -f \"cargo test\""} … | bin/cairn guard bash
  "pkill -f matches every process's full command line, and the shell
   running this call holds 'cargo test' in its own: pkill would kill it.
   Run instead: pkill -f \"[c]argo test\""
```

| Shape | Verdict |
| --- | --- |
| `pkill`/`pgrep` with `-f`, `--full` or a group holding `f` (`-af`), whose pattern matches the call's text | refused |
| the same, with a pattern Python's `re` will not compile | refused — doubt |
| `pkill -f "[c]argo test"` | passes: `[c]argo` matches `cargo`, and its own text is not `cargo` |
| `pkill "cargo test"`, without `-f` | passes: it matches process names, and the shell's is `bash` |
| `grep pkill`, `echo "pkill -f x"` | passes: only the program word decides |
| `pkill -f "$NAME"`, a substitution | passes: the pattern is not known until the shell expands it |

The pattern is found the way getopt finds it: options anywhere, the
values of `-u`, `-t`, `-P`, `--signal` and the rest skipped, a signal
such as `-9` or `-TSTP` read as one, `--` ending the options. `-i` is
read; `-x` is not, because it only narrows the match and over-refusing
costs one retry.

The regular expression is Python's standing in for the POSIX extended
expressions procps compiles. They differ at the edges — `[[:alpha:]]`,
back-references — and a pattern Python will not compile is refused
rather than guessed at; that refusal carries no correction, because no
rewrite of it can be shown to pass.

**The correction brackets the first literal letter or digit**, skipping
escapes, bracket expressions and `(?…)` heads, and keeps the quotes the
pattern was written in; an unquoted one is quoted, since a bare
`[c]argo` is a glob the shell may expand. An alternation such as
`build|test` needs a bracket per branch, so the next literal is
bracketed until the corrected call passes this rule. It cannot help
where the text the pattern matches is elsewhere in the call — `cargo
run & pkill -f "[c]argo run"` still holds `cargo run` — and then the
refusal stands with a correction that is refused in turn.

## What it cannot see

Not fixed, and not fixable at this layer:

| Indirection | What happens |
| --- | --- |
| `bash -c "flutter test"` | passes; the program is `bash` |
| `xargs`, `find -exec`, a script that shells out | passes |
| `$(cd frontend && fvm …)` | a substitution is one word, and what is inside it is not read |
| `$(pgrep -f x)`, `xargs pkill -f x`, `sudo pkill -f x` | passes; the program is the substitution, `xargs` or `sudo` |
| a harness that rewrites the call's text before the shell sees it | a pattern can match the text and not the shell, or the reverse; quote characters are the case to watch |
| a shell alias or function | passes |
| a line in a heredoc body | ignored on purpose: a body is data, not commands |

The guard catches what an agent types, which is where the evidence is.
Every route above needs a deliberate detour to reach, and none of them
is what the recorded violations looked like.

Heredoc detection is line-based: a `<<` outside quotes opens a body that
runs to the delimiter. A `<<` *inside* a quoted string starts a body that
is not one, so the lines after it go uninspected. That errs towards
passing, which is the safe direction for this half.

## The harness contract

```json
{"tool_name": "Bash", "cwd": "/home/…/keepclone",
 "tool_input": {"command": "fvm flutter test"}}
```

in, and to refuse:

```json
{"hookSpecificOutput": {"hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": "…"}}
```

out. **The verdict is the payload, never the exit code.** `guard bash`
exits `0` on every path — a refusal, a pass, malformed input, a bug of
its own. Two reasons: cairn's exit codes already mean something (`2` is
`task check`'s "findings"), and a guard that turned its own crash into a
blocked call would be worse than no guard.

The other side of that: **silence is the pass.** A call with nothing
wrong prints nothing at all, so the common case costs one process start
and no output. A non-`Bash` tool, JSON that does not parse, a payload
with no command — all silence.

`permissionDecision: "deny"` is the shape Claude Code documents for
`PreToolUse`. If a future version stops honouring it, the fallback is
exit code `2` with the reason on stderr, which the harness has always fed
back — that would change `cli.py`'s handler, this section, and the
hook's `|| exit 1`, which today turns every non-zero exit into `1`
([below](#uvs-own-errors-exit-2-which-claude-code-reads-as-a-refusal)).

## Turning it on

The hook comes with the plugin, so a project that enables the plugin
has it. It is `hooks/hooks.json`:

```json
{"hooks": {"PreToolUse": [{"matcher": "Bash",
   "hooks": [{"type": "command",
              "command": "if command -v cairn >/dev/null 2>&1; then
                          UV_OFFLINE=1 cairn guard bash || exit 1; fi"}]}]}}
```

(one line in the file). It runs the `cairn` on the PATH, and a machine
without one is a machine that has not installed cairn, which is not
broken: the hook says nothing and every call runs. The guard finds the
root by walking up from the hook's working directory — the session's
checkout — and reads its pins there; a call into another worktree of the
same repository is judged against those pins placed in that worktree
([above](#a-pin-of-any-worktree-counts)). Outside a repository cairn can
read there is nothing to compare against, and the guard stays silent
rather than refusing.

A session that started before the plugin was enabled does not have the
hook. **Until then the guard is inert** — the mechanism is verified with
`/hooks`, which lists what the session actually loaded.

To inspect a verdict by hand:

```sh
echo '{"tool_name":"Bash","cwd":"'"$PWD"'","tool_input":{"command":"fvm flutter test"}}' \
  | bin/cairn guard bash
```

To turn it off, disable the plugin for the project, which takes the
skills with it — and record why, because the next repeated violation
will produce the same guard again.

It needs what the rest of cairn needs: uv, which runs it on Python 3.11
or later, and PyYAML for the groups the entry point registers beside
this one.

### uv's own errors exit 2, which Claude Code reads as a refusal

`guard bash` never exits non-zero, but the launcher runs through uv
before any of cairn does, and uv reports the failures below with `2`. A
`PreToolUse` hook that exits `2` blocks the call. A plain `cairn guard
bash` would refuse **every** Bash call whenever uv cannot start the
launcher — no Python 3.11 it may use, or a cache with no PyYAML and no
index to reach — with a uv error as the reason. Two clauses turn that
back into a guard that fails open:

| Clause | What it is for |
| --- | --- |
| `\|\| exit 1` | Any launcher failure becomes `1`, a hook error Claude Code shows and then runs the call past. A verdict is never touched: the deny object arrives with `0`, and `guard bash` has no other exit. |
| `UV_OFFLINE=1` | uv never goes to the network from the hook. Without it a cold cache retries an unreachable index for 8 to 12 s per Bash call before failing; with it the call fails at once. |

What each state costs, after both:

| State | What the user sees |
| --- | --- |
| uv missing | `/usr/bin/env: 'uv': No such file or directory` as a hook error; the call runs |
| no Python 3.11 uv may use | uv's "No interpreter found" as a hook error; the call runs |
| cache without PyYAML | uv's "not found in the cache" as a hook error, at once; the call runs |
| `UV_PYTHON` naming a Python below 3.11 | the launcher's refusal, naming the floor, as a hook error; the call runs |
| a new launcher path, cache warm | its environment is built from the cache, offline, on the first call |
| cairn not on the PATH | nothing |

The price of `UV_OFFLINE=1`: on a machine whose uv cache has never held
PyYAML, the guard stays off — with a notice on every call — until
cairn, roady or a suite has run once outside the hook and fetched it.
Silence is reserved for "cairn is not installed"; cairn installed
without uv is a broken installation, and it says so.

## Structure

```text
bin/cairn_lib/guard/
├── command.py          Word, Segment, Violation, Checkout, segments(),
│                       inspect() — the scanner, and the toolchain rule
├── process_pattern.py  SelfMatch, self_matching() — the pkill -f rule
├── payload.py          read_request(), deny() — the harness contract
└── cli.py              add_group(), the bash handler, the reason text
```

`command.py` is a pure function over a command string, a working
directory, a repository root, the pinned directories and — when the
caller has asked git — the checkouts of the repository: no disk, no git,
no environment, no JSON. `process_pattern.py` is one over the command
string alone, and reuses the scanner rather than carrying a second one.
`cli.py` reads `toolchain.pins`, asks `repository.py` for the worktrees
when an `fvm` call was refused, and hands both in, so everything on this
path that touches a file or a process stays at the edge. That is what
makes the tables in `bin/tests/test_guard.py` the specification rather
than a sample.

The pins are read without the anchor every other command applies to a
path leaving the checkout (see the
[README](../../README.md#the-configuration)):
they stay inside it, and the anchor would be a git call on every Bash
call of a project whose friction store sits beside the checkout.

It carries a hand-written scanner — quotes, backslash escapes, `$(…)`
and backticks kept inside their word, the operators as tokens. `shlex`
with `punctuation_chars` is the obvious alternative and does not fit: it
treats a newline as ordinary whitespace, so a two-line command merges
into one segment and a `cd` on the first line silently applies to the
second. Removing `\n` from `shlex.whitespace` makes it part of a word
instead, which is worse.

Quoting is dropped from a word's text — `cd "frontend"` is the same
directory as `cd frontend` — but what is kept is whether the shell would
have *changed* it. A word holding a substitution, a variable, a `~` or a
glob is not the path it will become, so a `cd` onto one is a `cd` to
nowhere this can follow.

`payload.py` holds both directions of the harness contract, so
`command.py` never sees a dict and a change to the hook's shape lands in
one module. `cli.py` owns the wording of a refusal, as the group that
prints things should.

## Tests

```sh
uv run --python 3.11 --with pyyaml -m unittest discover -s bin/tests
```

`test_guard.py` drives `inspect()` over a fixture root — the directory
table, the subshell, the unknown directories, the mentioned-not-run
cases, the other worktrees — and `self_matching()` over its own table,
then the command end to end with a payload on a redirected stdin,
because the contract with the harness is a shape in and a shape out and
neither is visible from either function. The worktree cases end to end
run in a repository built in a temporary directory, with worktrees
beside it, nested in it and elsewhere; one replaces git's answer to show
that a failed listing keeps the refusal and that a passing call asks git
nothing.

One test reads this repository rather than the fixture: the four
toolchain commands `CLAUDE.md` documents all pass, against the pins the
real configuration answers with. Every other test passes `/repo` and a
pin list of its own, so without it the root could resolve anywhere and
the suite would stay green.
