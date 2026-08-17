# Principles

The frames decisions fall out of.

A principle is not a decision. A decision settles one question; a principle
is the model that makes many later decisions obvious — and makes it visible
when one of them breaks the pattern. There are few of these, they change
rarely, and an ADR may name the principle it derives from.

Read the [ADR index](../adr/README.md) for what is settled, and
[`doc/design-notes/`](../design-notes/) for the thinking that has not
settled yet.

## The principles

| # | Principle | Area | Status |
|---|---|---|---|
| [P001](P001-tool-narrows-agent-argues.md) | Tool narrows, agent argues | Process | Accepted |
| [P002](P002-four-kinds-of-content.md) | Four kinds of content, four homes | Process | Accepted |
| [P003](P003-repeated-violation-becomes-a-guard.md) | An instruction violated twice becomes a guard | Process | Accepted |
| [P004](P004-structure-not-storage.md) | Structure is the problem, not storage | Process | Accepted |

## The record format

The same frontmatter as an ADR, so one tool queries both and
`derives_from:` spans them. `kind: principle` is what separates them, and
the separate directory is what keeps the ADR index answering its own
question — *what binds you right now* — rather than two.

`rationale` is a list of claims, each `logical`, `empirical` or
`preference`. That classification is what tells an agent whether a record
is its to change:

```yaml
any preference claim:  escalate to the maintainer
else any empirical:    re-measure before proposing a change
else:                  re-derive and propose, with the reasoning
```

The full schema, the `area` vocabulary and the query commands arrive with
task `F065`. These four records were written in the target format first,
deliberately: the format is easier to judge against a real record than
against a schema.
