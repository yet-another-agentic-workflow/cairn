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
call — whichever rule fired first in the command. Each rule runs on its
own: one that fails on a call has no verdict on it, and the other's
refusal still stands.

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

Only a bare `(` or `)` is the shell's. A quoted or escaped one — `')'`,
`"("`, `\)` — is a word like any other: an argument to `echo`, the
pattern of a `pkill -f ')'`, or, in front, the name of a command, so
`')' cd frontend` runs no `cd`.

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

### The pins of the worktree the call runs in

The hook runs from the session's own checkout, but an agent works in
others: a sibling worktree, one a harness nests under
`.claude/worktrees/<name>/`, one made in a scratchpad. Each carries the
same packages, so **every answer about the toolchain uses the pins of
the worktree the command runs in** — the hook's pins, placed at the
same position in that worktree, for any working tree `git worktree
list` names. `fvm` runs in a pin of it, and a refusal there names its
directory and pins as that worktree names them, with a correction into
that worktree's pin — for a bare `flutter` or `dart` as much as for a
misplaced `fvm`. A directory belongs to the deepest worktree holding
it, so a nested one is judged as itself, not as part of the main
checkout around it:

```text
called from <sibling>/                  fvm flutter test
                                        → cd frontend && fvm flutter test
called from <repo>/.claude/worktrees/   flutter test
  <name>/frontend/                      → fvm flutter test
```

That worktree's own `.cairn/cairn.yml` is not read: every worktree of
one repository declares the same pins unless a branch is moving them. A
separate clone is not a worktree — git cannot tell it from an unrelated
repository — and is refused as before.

**git is asked only for a toolchain call this checkout would refuse.**
A call that passes costs no process; the listing is what lets a refused
`fvm` through or moves a correction into the right worktree, never what
refuses a call. If git cannot answer — not installed, not a repository,
any failure — the refusal stands, phrased as before: this checkout's
pins, and a correction into them. A guard that went silent on a git
error would let `fvm` run anywhere.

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

The second line of every toolchain refusal is a command the agent can
send back unchanged. Its prefix follows the **payload's `cwd`**, because
that is where the next call will start — not the effective directory of
the segment that was refused:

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
> command line of the shell running the call.

With `-f` the pattern is matched against every process's **full command
line**, and the shell running the call is one of them. Its command line
holds the call, pattern and all, so `pkill -f "cargo test"` kills the
session's own shell with the test run — B109 lost its edits that way,
F106 hit it too. `pgrep -f` only lists it, but a pid list holding the
asker is a wrong answer to whatever reads it next.

```text
$ … "tool_input":{"command":"pkill -f \"cargo test\""} … | bin/cairn guard bash
  "pkill -f matches every process's full command line, and 'cargo test'
   matches the one of the shell running this call — Claude Code's
   wrapper, with the call inside it: pkill would kill it.
   Run instead: pkill -f \"[c]argo test\""
```

| Shape | Verdict |
| --- | --- |
| `pkill`/`pgrep` with `-f`, `--full`, a prefix of it (`--fu`) or a group holding `f` (`-af`), whose pattern matches the shell's command line | refused |
| the same, where that cannot be told: a pattern that will not compile — here, or in procps, which rejects a `{` opening no bound and a repeat count above 32767 — one procps reads otherwise, one whose search runs past 0.2 s | refused — doubt, no correction |
| `pkill -f bash`, `pkill -f '^bash'`, `pkill -f '[c]laude'` | refused, no correction: the wrapper holds the text whatever is bracketed |
| `pkill -f "[c]argo test"` | passes: `[c]argo` matches `cargo`, and its own text is not `cargo` |
| `cargo test && pkill -f "^cargo"` | passes: the shell's line starts with the shell, not the call |
| `pkill "cargo test"`, without `-f` | passes: it matches process names, and the shell's is `bash` |
| `grep pkill`, `echo "pkill -f x"` | passes: only the program word decides |
| `pkill -f "$NAME"`, a substitution | passes: the pattern is not known until the shell expands it |

### The shell's command line is Claude Code's wrapper

The pattern is not judged against the call's text: the shell's command
line is not that. Claude Code wraps the call before it hands it to
`bash -c`; read from `/proc/<pid>/cmdline` of a Bash call's own shell
on 2026-10-03, it is (one line):

```text
/bin/bash -c source <home>/.claude/shell-snapshots/snapshot-bash-<ms>-<id>.sh
  2>/dev/null || true && shopt -u extglob 2>/dev/null || true &&
  { \builtin unalias -- 'unsetenv'; \builtin unset -f -- 'unsetenv'; }
  >/dev/null 2>&1 || true && eval '<call>' < /dev/null &&
  pwd -P >| <tmp>/claude-<hex>-cwd
```

The call sits in single quotes, each `'` of its own written `'"'"'`, as
`eval` is handed it; the `< /dev/null` is there for some calls and not
others. `guard/shell.py` builds that line for the call, and the rule
judges the pattern against it — so `bash`, `claude` and `eval` match
the shell although the call may not hold them, and `^cargo` matches the
call but not the shell. The correction is checked against the same
line, which is why `pkill -f bash` gets none: `[b]ash` still matches
`/bin/bash`.

It is a model, and these are its edges:

| Part of the line | How the model fills it |
| --- | --- |
| the shell's own name | tried as `/bin/bash`, `/usr/bin/bash` and `bash`; a pattern matching any is a match |
| `<home>/.claude` | `CLAUDE_CONFIG_DIR`, else `$HOME/.claude`, from the hook's environment |
| `<tmp>` | `TMPDIR`, else `/tmp` |
| the snapshot's `<ms>-<id>`, the cwd file's `<hex>` | stand-ins of the same shape: thirteen digits; six lowercase letters and digits (`sunf4b`); four hex digits, new on every call (`c65a`, `9615`). Each stand-in holds letters and digits both. A pattern aimed at the ids' exact values — `claude-c6`, `a-cwd` — cannot be judged: it is read against the stand-ins, and may pass where the session's ids match it |
| `< /dev/null` | the line is built with and without it |
| the wrapper itself | as read on 2026-10-03. A Claude Code release that changes it changes what matches, and this module is where that is fixed |

### How the pattern is read

The pattern is found the way pkill and getopt find it. pkill first takes
out the first word anywhere that names a signal — `-9`, `-TSTP`,
`-sigterm`, `-int`, in any case — so it never swallows `-f`. Then
getopt: options anywhere, the values of `-u`, `-t`, `-P`, `--signal`
and the rest skipped, a long option by any prefix only one option has
(`--fu`, `--sig KILL`), a value attached with `=` taking nothing more,
`--` ending the options, the first remaining word the pattern. `-i` is
read; `-x` is not, because it only narrows the match and over-refusing
costs one retry.

The regular expression is Python's standing in for the POSIX extended
expressions procps compiles with glibc. Where the two read the same text
differently, the pattern is **foreign** and is not compiled at all — a
refusal for doubt, with no correction:

| Foreign | Python | glibc ERE |
| --- | --- | --- |
| a backslash before a letter or digit: `\d`, `\w`, `\s`, `\b`, `\x41`, `\1` | a class, an anchor, a character, a back-reference | `\d` a `d`; `\w`, `\b` GNU's own meanings |
| a backslash before `<`, `>`, `` ` ``, `'` | the character itself | GNU's anchors, the start and end of a word and of the text: `\<[c]laude` matches the shell's `/claude-…-cwd`, where Python looks for a `<` |
| a bracket expression holding `[:…:]`, `[.….]`, `[=…=]`, a leading `[`, a backslash, or `--`, `&&`, `~~`, `||` | a nested set, an escape, a set operation reserved (and a warning on stderr) | a POSIX class, a literal backslash, two members |
| `(?…)` | a flag, a non-capturing group, a look-around | no such syntax |
| `*?`, `+?`, `??`, `{m,n}?`, and `+` after any of them | lazy or possessive | a second quantifier |
| a `^` not first in its branch, a `$` not last: `claude\n^`, `$\n`, `a.^b` | the start or end of the text only, so never there | also held at a newline the match has crossed: `a.^b` matches `a`, a newline, `b` |

In the last row `\n` is a newline in the pattern. A branch is a top-level
one or one inside a group, which starts where its group did: `^cargo|^npm$`
and `(^a|^b)` are judged as before. After a group closes the guard counts
a character as crossed, whatever the group held — `(.|)^b` may have
crossed a newline — so `()^a` is doubt too.

Because a foreign pattern is never compiled, `re` never warns about one,
and the guard writes nothing to stderr on its account — a bracket
expression that never closes, `[[` or `x[=--`, is read to the end of the
pattern and is foreign for what it holds.

A pattern both read alike can still be one glibc will not compile,
though Python takes it: a `{m,n}` counting past 32767 (`RE_DUP_MAX`),
or a `{` outside a bracket expression that opens no bound — `x{`,
`x{a}`, `x{1`, `x{ 1}`. Python reads that `{` as the character; glibc
as an interval, and an ill-formed one ("Unmatched \{", "Invalid content
of \{\}"). pkill and pgrep stop with an error on either, and the guard
refuses it as not compiling rather than judging a match pkill never
makes.

**Every search is bounded.** A pattern such as `(x+x+)+y` backtracks
exponentially over a line holding a run of `x`: 28 of them took 16.7 s,
and the hook runs before every Bash call. Each search runs under a
0.2 s `SIGALRM` (`guard/deadline.py`), which CPython's matcher answers
mid-search; one that runs past it is doubt. The previous handler and
timer are put back. A call is searched at most twice, for the verdict
and for its correction, so the rule stays well under a second.

### The correction

**The correction brackets the first literal letter or digit of each
top-level branch**, skipping escapes, bracket expressions and `{m,n}`
bounds — `"[c]argo test"`, `'[b]uild|[t]est'` — and keeps the quotes the
pattern was written in; an unquoted one is quoted, since a bare
`[c]argo` is a glob the shell may expand. An alternation inside a group
is part of its branch: `cargo (run|test)` becomes `[c]argo (run|test)`,
and `(vite|esbuild)` alone, whose one branch still holds `esbuild`, gets
no correction.

It is offered only when the corrected call passes this rule against the
same model of the shell — a check that runs past its bound is not a
pass; otherwise the refusal stands alone and says no bracketing frees
the pattern. Like the toolchain's, it is the `pkill`
call alone: where the text the pattern matches is elsewhere in the
command — `cargo run & pkill -f "[c]argo run"` holds `cargo run` — the
refusal stands, and the correction is the `pkill` to send on its own.

## What it cannot see

Not fixed, and not fixable at this layer:

| Indirection | What happens |
| --- | --- |
| `bash -c "flutter test"` | passes; the program is `bash` |
| `xargs`, `find -exec`, a script that shells out | passes |
| `$(cd frontend && fvm …)` | a substitution is one word, and what is inside it is not read |
| `$(pgrep -f x)`, `xargs pkill -f x`, `sudo pkill -f x` | passes; the program is the substitution, `xargs` or `sudo` |
| `timeout 5 pkill -f x`, `nice pkill -f x`, `watch pkill -f x` and other command wrappers | passes; the program is the wrapper. Only the shell's own words and `time`, `exec`, `command`, `env`, `nohup` are looked through |
| a harness whose wrapper differs from [the model](#the-shells-command-line-is-claude-codes-wrapper) | a pattern can match the model and not the shell, or the reverse; the model is fixed in `guard/shell.py` |
| other processes whose command line holds the call: a `bash -c` the call starts, a script it runs | not judged; only the shell running the call is modelled |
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
same repository is judged, and corrected, against those pins placed in
that worktree ([above](#the-pins-of-the-worktree-the-call-runs-in)).
Outside a repository cairn can read there are no pins to compare
against, and the toolchain rule stays silent rather than refusing. The
self-matching pattern's rule needs no repository, and answers there as
anywhere: a `pkill -f cargo` kills its shell wherever the hook stands.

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
├── process_pattern.py  SelfMatch, Verdict, self_matching() — the
│                       pkill -f rule
├── shell.py            Shell — the model of the shell's command line
├── deadline.py         bounded() — the SIGALRM bound on one search
├── payload.py          read_request(), deny() — the harness contract
└── cli.py              add_group(), the bash handler, the reason text
```

`command.py` is a pure function over a command string, a working
directory, a repository root, the pinned directories and — when the
caller has asked git — the checkouts of the repository: no disk, no git,
no environment, no JSON. `process_pattern.py` is one over the command
string and the shell's model, reuses the scanner rather than carrying a
second one, and runs each search under `deadline.py`'s bound — the one
piece of process state the rule touches. `cli.py` reads
`toolchain.pins`, asks `repository.py` for the worktrees when a
toolchain call was refused, reads the two directories the wrapper names
from the environment, and hands them in, so everything on this path
that touches a file, a process or the environment stays at the edge.
That is what makes the tables in `bin/tests/test_guard.py` the
specification rather than a sample.

The pins are read without the anchor every other command applies to a
path leaving the checkout (see the
[README](../../README.md#the-configuration)):
they stay inside it, and the anchor would be a git call on every Bash
call of a project whose friction store sits beside the checkout.

It carries a hand-written scanner — quotes, backslash escapes (inside
double quotes only before `"`, `\`, `$`, a backtick and a newline, as
POSIX has it), `$(…)` and backticks kept inside their word, the
operators as tokens. `shlex`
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
cases, the other worktrees — and `self_matching()` over its own tables:
the spellings, the shell's model, the foreign patterns, the bounded
search with a pattern that would otherwise run for minutes. Then the
command end to end with a payload on a redirected stdin, because the
contract with the harness is a shape in and a shape out and neither is
visible from either function. The worktree cases end to end run in a
repository built in a temporary directory, with worktrees beside it,
nested in it and elsewhere; one replaces git's answer to show that a
failed listing keeps the refusal and that a passing call asks git
nothing. The wrapper's directories are read from a patched environment.

One test reads this repository rather than the fixture: the four
toolchain commands `CLAUDE.md` documents all pass, against the pins the
real configuration answers with. Every other test passes `/repo` and a
pin list of its own, so without it the root could resolve anywhere and
the suite would stay green.
