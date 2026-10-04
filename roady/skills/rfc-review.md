---
name: rfc-review
description: >
  Review one RFC from the perspectives its pending agent reviewer rows
  name, when a lead hands you an RFC id.
---

# Review an RFC

You get one RFC id. For each perspective the RFC asks an agent for, you
answer that perspective's questions and record one verdict. Nothing else.

## Read

1. `roady rfc show <ID>`: the question, the reviewers, the options.
2. `roady rfc path <ID>` prints the RFC's directory. Read both files in
   it: `00-meta.yml`, the header, and `10-body.md`, the prose.
3. Read a record the RFC names only when a question needs it. Read no
   task plan, log or source code otherwise.

If no reviewer row has `kind: agent` and `verdict: pending`, say so and
stop.

## For each pending agent row, one at a time

1. `roady rfc perspective <name>` prints the path of that perspective's
   file. Read the file at that path. If the command refuses, report its
   message and stop this perspective; record no verdict for it.
2. In `10-body.md`, under `# Reviews`, add the heading
   `### <name> (agent) <today as YYYY-MM-DD>`. Under it, answer every
   question in the perspective file: one numbered answer per question,
   in the file's order. Each answer names the option it is about.
   "Not relevant" needs one sentence saying why. "Looks good" is not an
   answer.
3. Choose the verdict:
   - `reject`: an answer shows the recommended option fails this
     perspective where another option does not.
   - `questions`: the RFC lacks what an answer needs. Say what.
   - `accept`: otherwise.
4. Record it:
   `roady rfc review <ID> --perspective <name> --verdict <verdict>
   --comment "<the answer that decided it, in one or two sentences>"`.
   If it refuses, report why. Do not edit the header to get round it.

Finish one perspective before you read the next perspective's file.

## Never

- Write or change a row whose `kind` is `human`.
- Change a role, an option, the recommendation, the answer or the
  state. Add no reviewer row.
- Touch another RFC.

## Report

One line per perspective: its name, the verdict, the comment.
