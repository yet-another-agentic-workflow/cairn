"""The ``rfc`` group: a question for the maintainer, as a record.

An RFC is what a lead asks the maintainer: one question, its options,
the reviewers' verdicts and, once there is one, the answer. It lives in
the store beside the tasks, one directory each, and its header is read
against the ``rfc:`` section of the store's own ``schema.yml``.

The group writes an RFC (``new``), moves it along the flow the schema
declares (``state``), and answers three questions about the records:
which break the format (``check``), which wait for a human
(``waiting``), and what one says, in the layout a maintainer reads
(``show``).

It refuses to touch the board. ``load_roadmap``, the ranking and every
``roadmap`` command read ``tasks/`` and ``milestones/`` only; an RFC's
``blocks`` names tasks, and nothing on the task names the RFC.
"""
