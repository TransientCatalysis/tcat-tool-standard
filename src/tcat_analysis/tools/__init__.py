"""The CLI tools. Every one obeys the contract in ``tcat_analysis.contract``.

Working in 0.1.0:
    tcat-provenance   print an artifact's chain back to raw
    tcat-store        inspect the local store

Stubs with a working CLI, id computation, and ``--dry-run``:
    tcat-ingest       raw file + manifest -> canonical artifact
    tcat-calibrate    canonical signal + calibration -> derived concentrations
    tcat-fit          concentrations + model -> uncertainty ensemble

The stubs are not empty. Their argument shape, id computation, cache check, and
dry-run behaviour are real and tested. What is missing is the body, and each says
in one line what it is blocked on -- because a tool implemented against guessed
data looks finished, which is worse than one that says it is not.
"""
