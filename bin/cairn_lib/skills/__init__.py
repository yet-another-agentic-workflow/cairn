"""The ``skills`` group: the procedures this tool ships, by name.

A command is what a tool knows; a skill is what an agent does with it.
The two ship together so that a skill can name a command without either
of them saying where the other lives, and this group is how a project
reaches the second the way it already reaches the first — by asking,
rather than by holding a path that drifts.

``install`` is the only thing here that writes, and it writes outside
the records: links in a directory the caller names. It knows nothing
about who reads that directory.
"""

from __future__ import annotations

from .catalog import Skill, SkillError, catalogue, directory, find, install

__all__ = ["Skill", "SkillError", "catalogue", "directory", "find",
           "install"]
