# Tutorial and worked examples

## The tutorial, in four parts

Read in order. Parts 1–3 are notebooks that **run on your laptop with synthetic
data** — no credentials, no org access, no instrument files, about twenty minutes
each. Part 4 is a reading guide, because the artifacts it points at already exist
and need real data.

| | | |
|---|---|---|
| **1** | [`tutorial_01_the_pipeline.ipynb`](tutorial_01_the_pipeline.ipynb) | What the pipeline does. Builds one, then breaks a calibration on purpose and watches the system name every result that just went stale. |
| **2** | [`tutorial_02_the_shape.ipynb`](tutorial_02_the_shape.ipynb) | Why it is shaped that way. Two symmetric hubs, what a spoke is, what gets hashed, and the five state fields that look alike and are not. |
| **3** | [`tutorial_03_make_a_spoke.ipynb`](tutorial_03_make_a_spoke.ipynb) | Make one. Watch `tcat-spoke init` write the manifest, the CODEOWNERS and the citation file. |
| **4** | [`tutorial_04_the_real_thing.md`](tutorial_04_the_real_thing.md) | The same pipeline on 26 real PSU runs — and what changes when the data is not synthetic. A reading guide to the **five committed notebooks** in [`tcat-analysis-coox/examples/`](https://github.com/TransientCatalysis/tcat-analysis-coox/tree/main/examples), which divide by reactor model: four fast differential ones for learning the tools, and the axial reproduction for numbers anybody intends to quote. |

If you only have twenty minutes, part 1 is the one. Its section 6 is the argument
for all of this.

## The notebooks are generated

Each is built by a `build_tutorial*.py` script in this directory, which authors
the cells and then executes them.

**Edit the script, never the `.ipynb`.** A notebook committed with outputs is a
document whose prose and whose numbers can drift apart; regenerating both from
one source makes that impossible.

```bash
python examples/build_tutorial.py                # part 1
python examples/build_tutorial_02.py             # part 2
python examples/build_tutorial_03.py             # part 3
python examples/build_tutorial.py --no-execute   # author only, fast
```

Executing needs `nbclient` and `nbformat`. `tests/test_tutorial_notebook.py`
asserts the committed notebooks really were executed, that no cell errored, that
none printed nothing, and that none of them reaches for real data or a token — a
tutorial only insiders can run is not a tutorial.

## `worked_example.py`

The script parts 1 and 3 are built on. It runs the whole pipeline through the
real contract, store, provenance writer and chain printer with toy tool bodies,
and prints the seven acts to a terminal. Useful on its own when you want the
demonstration without the narration:

```bash
python examples/worked_example.py
python examples/worked_example.py --store /tmp/demo --keep
```
