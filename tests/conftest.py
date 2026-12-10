"""Script-style test files run themselves at import and call sys.exit, so pytest must not import them.
tests/run_all.py runs those as scripts and the rest through pytest."""
SCRIPTS = ["test_ambiguity.py", "test_anim.py", "test_dasha.py", "test_engine.py", "test_robust.py",
           "test_snapshot.py", "test_transits.py"]
collect_ignore = SCRIPTS
