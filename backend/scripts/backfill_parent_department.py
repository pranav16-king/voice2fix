"""Give existing grievances their Parent Department. Dry run by default.

    python -m scripts.backfill_parent_department            # report only
    python -m scripts.backfill_parent_department --apply    # write to the configured database
"""

from __future__ import annotations

import sys

from app.core.database import init_db, session_scope
from app.services import parent_case


def main() -> None:
    apply = "--apply" in sys.argv
    init_db()
    with session_scope() as db:
        counts = parent_case.backfill(db, apply=apply)
    print(("APPLIED " if apply else "DRY RUN ") + str(counts))


if __name__ == "__main__":
    main()
