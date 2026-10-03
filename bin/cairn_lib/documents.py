"""YAML, as this project reads and writes it.

Every record here is a YAML document — the configuration, the decisions'
frontmatter, the slice registries, the trap blocks, the friction
reports — so the parser is the one dependency every loader shares. It is
answered once, here, for three reasons.

**Speed.** PyYAML ships two implementations: a pure-Python one and a
binding to libyaml, and on this project's schemas the second parses
about eight times faster and emits about fourteen. Nothing chooses it by
default. ``cairn context`` runs before every file an agent changes and
``arch check`` runs on every commit, so the parser is on the path of the
two commands that are supposed to be cheap enough not to think about.

**One import guard.** PyYAML absent used to be five copies of the same
``try``/``except ImportError`` with the same install hint, one per
loader. A missing dependency should say one thing.

**One place it could change.** A loader asks for "a document", not for a
library; swapping the parser is this module.

The fallback is silent on purpose. libyaml being absent makes the tool
slower and changes no answer, and a warning on every invocation about
something the reader cannot fix from here would be noise.
"""

from __future__ import annotations

try:
    import yaml
except ImportError as error:  # pragma: no cover - environment problem
    raise SystemExit(
        "PyYAML is required, and bin/cairn declares it: run the launcher\n"
        "itself, which uv starts with it, rather than as python3 bin/cairn."
    ) from error

# The C implementations where the binding was built, the Python ones
# where it was not. ``yaml.__with_libyaml__`` is PyYAML's own answer to
# "was it?", so this asks rather than probing for the attribute.
if yaml.__with_libyaml__:  # pragma: no cover - depends on the install
    _PARSER = yaml.CSafeLoader
    _EMITTER = yaml.CSafeDumper
else:  # pragma: no cover - depends on the install
    _PARSER = yaml.SafeLoader
    _EMITTER = yaml.SafeDumper

# What a caller catches when a document will not parse. Re-exported so
# that a loader needs no import of its own: the exception belongs to
# the same question as the function that raises it.
MalformedDocument = yaml.YAMLError

__all__ = ["MalformedDocument", "parse", "render"]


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


def render(document) -> str:
    """Plain Python data as one YAML document.

    The inverse of :func:`parse`, for the places that write a record
    rather than read one. Keys keep the order they were built in
    rather than being sorted, because a document a person will read
    next is not an alphabetical one.
    """
    return yaml.dump(document, Dumper=_EMITTER, sort_keys=False,
                     allow_unicode=True, default_flow_style=False)
