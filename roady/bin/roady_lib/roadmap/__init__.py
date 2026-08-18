"""Read-only analysis of the Git-native roadmap in ``doc/roadmap/``.

The group reads ``00-meta.yml`` and ``meta.yml`` files and answers
questions about them. It never writes to the roadmap.
"""

from .loading import RoadmapError, load_roadmap
from .model import Milestone, Roadmap, Task
from .overview import write_overview
from .ranking import Candidate, Recommendation, rank_tasks, recommend_next

__all__ = [
    "Candidate",
    "Milestone",
    "Recommendation",
    "Roadmap",
    "RoadmapError",
    "Task",
    "load_roadmap",
    "rank_tasks",
    "recommend_next",
    "write_overview",
]
