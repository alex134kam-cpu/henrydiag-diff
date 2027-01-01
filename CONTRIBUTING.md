# Contributing

Run all tests with `python3 -B -m unittest discover -s tests -v`.
Add synthetic fixtures for any new behavior; do not submit exports from real vehicles
or personal data. Keep comparisons deterministic, units explicit, unavailable data
distinct from an empty result, and source/condition checks intact. Hardware commands,
repair recommendations and identity verification are intentionally outside scope.

Any new third-party dependencies, changes to the accepted data format, or removal of
privacy safeguards should be justified and reviewed. No external contributor or
maintainer community is claimed at this stage.
