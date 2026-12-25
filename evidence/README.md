# What's in here

- `runs/*.json`: four plays of the film in a real browser, one for each thing that can go wrong. Each holds every request, everything the player reported, the checks and the verdict, plus fingerprints of the code and film that made it.
- `browser-checks.json`: the browser and tool versions, and what was checked in each play.
- `package-validation.json`: all 412 checks on the film.
- `mutation-results.json`: the eleven copies broken on purpose, and which check caught each.

The browser check also takes pictures and records the late piece. Those go in `runtime/`, which isn't kept in the project.

`python scripts/check_provenance.py` works out each verdict again from the saved notes, and fails if the code has changed since they were made.
