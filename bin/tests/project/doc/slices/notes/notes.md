# notes

What a note is, and what may be done to one.

## The trap

### A note is replaced, never merged

```yaml
trap:
  binds:
    - lib/notes/**
```

Every write replaces the note it holds. Code that reads a note, edits
the copy and writes it back is correct; code that expects two writes to
combine is not — [ADR-0001](../../adr/0001-a-note-is-one-snapshot.md)
says why.
