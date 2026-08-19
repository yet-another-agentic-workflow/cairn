"""The ``skills`` group's commands: list, path, install.

``list`` and ``path`` answer the question a project used to answer with
a relative path into a sibling checkout, which is the form that broke
every time a checkout moved. ``install`` links them where a harness
reads them, and links rather than copies so that the answer stays one
file.
"""

from __future__ import annotations

from pathlib import Path

from ..exits import EXIT_OK
from .catalog import SkillError, catalogue, directory, find, install

# How wide a name is before its description, so the descriptions line
# up in one column.
_NAME = 18

__all__ = ["EXIT_OK", "SkillError", "add_group"]


def add_group(groups) -> None:
    """Register this group and its commands on the top-level parser."""
    parser = groups.add_parser(
        "skills",
        help="the procedures this tool ships, and where they are",
        description="A skill is a procedure an agent follows, shipped "
                    "with the commands it calls. These say which ones "
                    "exist, where one is, and how to link them where a "
                    "harness will read them. Only 'install' writes, "
                    "and only outside the records.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _add_list_command(commands)
    _add_path_command(commands)
    _add_install_command(commands)


def _run_list(arguments) -> int:
    skills = catalogue()
    if arguments.paths:
        for skill in skills:
            print(skill.path)
        return EXIT_OK
    for skill in skills:
        print(f"{skill.name:<{_NAME}}{skill.description}")
    return EXIT_OK


def _run_path(arguments) -> int:
    print(find(arguments.name).path)
    return EXIT_OK


def _run_install(arguments) -> int:
    into = arguments.directory.expanduser()
    installed = install(into)
    for skill in installed:
        print(f"{skill.name:<{_NAME}}{into / skill.name}")
    print(f"{len(installed)} linked into {into.resolve()}")
    return EXIT_OK


def _add_list_command(commands) -> None:
    parser = commands.add_parser(
        "list",
        help="every skill this tool ships, and when to reach for it",
        description="Print one line per skill: its name, and the "
                    "description its frontmatter carries. The name is "
                    "how every other command and every document refers "
                    "to it.",
    )
    parser.add_argument(
        "--paths", action="store_true",
        help="print one path per line and nothing else",
    )
    parser.set_defaults(run=_run_list, reads_records=False)


def _add_path_command(commands) -> None:
    parser = commands.add_parser(
        "path",
        help="print a skill's file, given its name",
        description="Print the file a skill is written in, absolute. "
                    "The skills ship inside the installation, so this "
                    "is how a project that has the tool on its PATH "
                    "reads one without knowing where it was installed.",
    )
    parser.add_argument("name", help="the skill's name, as 'list' prints it")
    parser.set_defaults(run=_run_path, reads_records=False)


def _add_install_command(commands) -> None:
    parser = commands.add_parser(
        "install",
        help="link every shipped skill into a directory",
        description="Write one '<name>/SKILL.md' link per skill into "
                    "the given directory. A link, not a copy: editing "
                    "a skill here changes what every project that "
                    "linked it reads, and only adding or removing one "
                    "needs this command again. The directory is the "
                    "caller's; this knows nothing about who reads it.",
    )
    parser.add_argument(
        "directory", type=Path,
        help="where to write the links; created if it is not there",
    )
    parser.set_defaults(run=_run_install,
                        reads_records=False)
