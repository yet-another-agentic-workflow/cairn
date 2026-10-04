# One lead session, reported: v0, 2026-10-03/04

Date: 2026-10-04 · Area: `process`

Evidence for the agent-workflow notes, not a frame of its own: one lead
session that drove six cairn and roady tasks through subagents, reported
by that lead as facts, then how it reads them. n = 1, and the lead is
grading itself. Counts marked `~` are estimates.

```yaml
setup:
  lead: Opus, one long session
  workers: Opus subagents; preparers read-only in the main checkout,
           executors and reviewers in isolated worktrees
  tasks: [F078, T026, F079, T025, F080, F077]   # T026 filed mid-session
  agent_runs: ~45, mostly 100–300k tokens each
  maintainer_present: kickoff, two stretches mid-run, the end

observed:
  decisions_to_maintainer:
    asked: 16
    answered_with_a_choice: 13  # F079 mapping (A) and TOML (3.11 via uv);
                                # keepclone permission; schema copy (fix);
                                # uv launcher as a task; keepclone hook
                                # (delete); F081 (not now); F079 broken
                                # manifests (dismiss); F077 place (B); rules
                                # mirror (yes); F082 filing; schema drift (a);
                                # T025 flutter/dart (fix, widened);
                                # context rule (C)
    answered_with_fine: 1       # "calls you made: ok", covering 5 lead calls
    unanswered_at_handover: 2   # T025's cosmetic leftovers; the context
                                # "nothing exists" note
    hold_time:
      most: answered in the maintainer's next message
      keepclone_hook: held ~4 lead turns, until the maintainer came back
      unanswered_two: held through the handover
    delegated_explicitly: veto tables ("you read them yourself and proceed")
  defaults_without_maintainer_review:
    veto_rows_accepted_by_lead: 69   # F078 9, T025 15, F079 14, T026 9,
                                     # F080 10, F077 12
    lead_calls_outside_veto_tables: ~25  # fold or file per finding, rule
                                         # refinements, F080 tier refusal,
                                         # --sha hashes, lower() over casefold
    records_claiming_maintainer_review: none known; not audited
    records_marking_maintainer_decisions: F079 mapping, F077 place B,
                                          T025 item 6, context C
  reviews:
    fresh_first_reviews: 9   # F078, T026, F079, T025 p1/p2/p3/combined,
                             # F080, F077
    re_checks: ~12
    verdict_rework_on_first_review: 9 of 9
    defects_by_kind:
      wrong_model_of_environment: ~10  # Claude Code wrapper, glibc vs re,
                                       # cargo exclude, GIT_DIR in hooks,
                                       # uv exit 2, UV_PYTHON, casefold,
                                       # wrapped phrases, symlinks
      logic_or_scope: ~10   # --roadmap skipped the scan, guessed repository,
                            # subdirectory regression, start bypass, symbolic
                            # --sha, place "left nothing", ReDoS hang, one
                            # rule silencing another
      false_docs: ~10
      surviving_mutations: ~40
    unsure_cases:
      - task: T025 phase 2 re-check
        what: new files under rule C get a confident wrong answer
        why_unsure: the rule was the maintainer's
        did: labelled it "for the maintainer"; the lead refined it alone
             (count existing components)
      - task: T026 review
        what: the UV_PYTHON fix needed code outside a plan boundary
        why_unsure: the boundary
        did: options with a recommendation; the lead relaxed the boundary
      - task: F079 re-check
        what: three exotic exclude layouts
        why_unsure: severity against cost
        did: "follow-up, not a reason for a round"; the lead folded it in
      - task: guard rework round 1
        what: an alternation inside a group
        why_unsure: the brief's scope
        did: "decision for you"; the lead took the default
      - task: F080 review
        what: the start bypass by hand edit
        why_unsure: none raised; the lead asked the reviewer to weigh it
        did: recommended a fix; the lead took it
    confidence_reported_by_reviewers: never; verdicts only
  context_share_of_lead:        # all estimates
    agent_reports_read: ~55%
    own_checks_git_and_store_edits: ~20%
    maintainer_dialogue: ~15%
    briefs_written: ~10%
    board_reads: ~5%            # overlaps own_checks
  slips:
    - executor launched before "go"; stopped, resumed on "go"
    - a brief's word ("its directory") read narrowly; cost one round

reading:
  - Fresh reviews found defects every time. The strongest evidence was a run
    against an independent oracle (real cargo, procps, glibc, bash), not a
    gate line written in advance; one plan gate line could not fail.
  - Every "unsure" ended up as a lead decision. Only the context rule went
    back to the maintainer, and its later refinement did not.
  - The maintainer's answers that changed outcomes restated intent in their
    own words.

maintainer_write_up_vs_this_session:
  - claim: "the lead records accepted veto tables as human-reviewed"
    here: veto tables delegated explicitly; no record found claiming
          maintainer review (not audited)
  - claim: "35 tasks filed overnight"
    here: 2 filed from ~60 findings, folding in by default; the maintainer
          was present more than in an overnight run
  - claim: "the lead was almost never blocked"
    here: consistent; held items never stopped other work
  - claim: "the human runs checks agents can't"
    here: none needed; tooling work had machine oracles

caveats:
  - n = 1, self-reported by the lead
  - tooling tasks with deterministic oracles; product work may have none
  - the maintainer was more present than in a typical overnight run
```

## Outcome

```yaml
Outcome:
  principles: []
  decisions:  []
  tasks:      []
  still_open: "evidence for the agent-workflow notes; it settles nothing on its own"
```
