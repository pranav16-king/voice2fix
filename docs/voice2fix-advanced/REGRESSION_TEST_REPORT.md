# Regression Test Report

The frontend suite passed 71 tests across 17 files on the previous local base. The named fork then advanced by 16 commits; its current main was merged before this change set was reapplied. The frontend suite and production build have not been rerun on the final combined tree.

Backend runtime tests were not run on the combined tree because the available Python environment lacks `mongomock`. Flutter checks were not run because the local offline cache lacks `mocktail`. `git diff --check` passes after the merge resolutions. See `TEST_EXECUTION_REPORT.md` for scope and details.
