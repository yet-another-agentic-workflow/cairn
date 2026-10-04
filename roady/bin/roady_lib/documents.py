"""YAML, as this project reads and writes it.

Every record here is a YAML document — the configuration, the store's
schema, every task's ``00-meta.yml`` — so the parser is the one
dependency every loader shares. It is answered once, here, for three
reasons.

**Speed.** PyYAML ships two implementations: a pure-Python one and a
binding to libyaml, and on this project's schemas the second parses
about eight times faster. Nothing chooses it by default. ``task check`` runs on every commit and reads every task in the
store, so the parser is on the path of the command that is supposed to
be cheap enough not to think about.

**One import guard.** PyYAML absent used to be two copies of the same
``try``/``except ImportError`` with the same install hint, one per
loader. A missing dependency should say one thing.

**One place it could change.** A loader asks for "a document", not for a
library; swapping the parser is this module.

The fallback is silent on purpose. libyaml being absent makes the tool
slower and changes no answer, and a warning on every invocation about
something the reader cannot fix from here would be noise.

There is no writer of whole documents here. roady edits a record in
place, one line at a time (``task/fields.py``), so that a file keeps
its comments and its layout; re-emitting the document would rewrite
what a person wrote. ``emit`` writes one value — the list of an RFC's
reviewers, which no line edit can fill (``rfc/review.py``) — and the
caller replaces only that value's lines, then reads the file back to
prove every value survived. A text of several lines is written as a
block (``|``), so a reviewer's words keep their quotation marks.
cairn keeps a module of the same shape, because its suite builds schema
fixtures. The two tools ship separately and share no code, so this is
a deliberate copy rather than a package one would have to depend on to
use either.
"""

from __future__ import annotations

try:
    import yaml
except ImportError as error:  # pragma: no cover - environment problem
    raise SystemExit(
        "PyYAML is required, and bin/roady declares it: run the launcher\n"
        "itself, which uv starts with it, rather than as python3 bin/roady."
    ) from error

# The C implementations where the binding was built, the Python ones
# where it was not. ``yaml.__with_libyaml__`` is PyYAML's own answer to
# "was it?", so this asks rather than probing for the attribute.
if yaml.__with_libyaml__:  # pragma: no cover - depends on the install
    _PARSER = yaml.CSafeLoader
else:  # pragma: no cover - depends on the install
    _PARSER = yaml.SafeLoader

# What a caller catches when a document will not parse. Re-exported so
# that a loader needs no import of its own: the exception belongs to
# the same question as the function that raises it.
MalformedDocument = yaml.YAMLError

__all__ = ["Block", "MalformedDocument", "emit", "parse"]


def parse(text: str):
    """One YAML document, as plain Python data.

    Args:
        text: the document. An empty one is ``None``, which is the
            caller's to interpret — "the file said nothing" and "the
            file said ``{}``" are different answers in some records.

    Raises:
        MalformedDocument: the text is not one well-formed document.
    """
    return yaml.load(text, Loader=_PARSER)


class Block(str):
    """A text ``emit`` writes as a block (``|``) even on one line."""


def emit(value) -> str:
    """One value as YAML block style, ending in a newline.

    Mappings keep their key order. A text of several lines, and every
    :class:`Block`, is written with ``|`` where YAML allows it — PyYAML
    quotes a text a block cannot hold, such as one ending in spaces,
    which changes how it looks and not what it reads back as. No line
    is folded.
    """
    return yaml.dump(value, Dumper=_Emitter, sort_keys=False,
                     default_flow_style=False, allow_unicode=True,
                     width=_UNFOLDED)


# Wider than any line a record holds, so a long text stays one line.
_UNFOLDED = 1_000_000

_TEXT_TAG = "tag:yaml.org,2002:str"


class _Emitter(yaml.SafeDumper):
    """The safe dumper, with block style for texts that are written."""


def _text(dumper: yaml.SafeDumper, value: str):
    style = "|" if "\n" in value else None
    return dumper.represent_scalar(_TEXT_TAG, value, style=style)


def _block(dumper: yaml.SafeDumper, value: Block):
    return dumper.represent_scalar(_TEXT_TAG, str(value), style="|")


_Emitter.add_representer(str, _text)
_Emitter.add_representer(Block, _block)
