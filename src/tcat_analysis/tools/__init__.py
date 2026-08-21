"""The hub's own commands. Infrastructure, not science.

    tcat-provenance   print an artifact's chain back to raw, or what a revision
                      would make stale
    tcat-store        inspect the local store; garbage-collect ephemeral artifacts

These live in the hub for the same reason `tcat-validate` lives in the data hub:
they read the contract's own records, and every institution needs the same answer
from them.

The science tools -- tcat-ingest, tcat-calibrate, tcat-fit, tcat-design,
tcat-report -- are DECLARED here (see `tcat_analysis.declarations.tools`) and
implemented in analysis spokes. They are deliberately not entry points of this
package: installing the hub must not shadow a spoke's real implementation with a
stub that always fails.

Run `tcat-tools` to see what is declared and what implements it.
"""
