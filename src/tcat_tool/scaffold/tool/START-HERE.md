# Start here

**You have code that works. This gives it an interface other people's code can
call, without you rewriting how it works.**

You do not have to do that today. Read the next section before deciding.

---

## The honest first question: should you connect anything yet?

There are three ways in, and **the cheapest one is often correct**:

| You have | Start with | Effort |
|---|---|---|
| An idea, or code that half works | `sandbox/` | none |
| A working script, CLI, or MATLAB function | `src/.../wrap.py` | hours |
| Nothing yet, and you are writing new code | `src/.../tool.py` | hours |

If you cannot answer these three without hedging, **stay in the sandbox**:

1. **What does it consume?** A document kind and a layer — not "a CSV like the
   one Rob sent".
2. **What does it emit?** Something that validates against a schema.
3. **Which parameters change the answer?** Those become the hashed ones, and
   getting that list wrong is the one mistake that corrupts the cache silently.

Starting in the sandbox is not a lesser option, and this is not politeness.
Connecting before the interface is obvious means **guessing** it, and a guessed
interface is expensive precisely because it looks finished. A notebook that
reveals a method works is worth more than a conforming tool that does the wrong
thing.

`sandbox/explore.py` says the same thing at more length, in the place you will be
when the question matters.

---

## 1. Make the repository

One command, from the tool standard's package (install both standards first):

```bash
pip install "git+https://github.com/TransientCatalysis/tcat-data-standard.git"
pip install "git+https://github.com/TransientCatalysis/tcat-tool-standard.git"
tcat-spoke init --kind tool <your-repo>
```

It writes the whole skeleton into a new directory, renames the example package after your spoke, and asks who is answerable for it.

Name it whatever you like — per method, per back-end, per student, per lab.
Nothing joins on a spoke's name.

## 2. What init wrote

The manifest, `.github/CODEOWNERS` generated from the stewards you named,
`CITATION.cff`, the files the organisation's security check looks for
(`AGENTS.md`, `CLAUDE.md`, `SECURITY.md`, the dependabot configuration), and the
skeleton's placeholders filled in. `tcat-spoke check .` names anything left.

Say **`sandbox`** for maturity. It is almost certainly true, and it is the answer
that costs you nothing later.

## Work disconnected while you are still finding out

Use `sandbox/`, or a scratch store (`--store /tmp/mine`), until you believe the
numbers. **The store is a shared resource too** — a registry full of results
nobody stands behind is as bad as no registry.

You get one guarantee for free: a **dirty working tree can only mint `ephemeral`
artifacts**, which are never registered and never synced. So uncommitted code
cannot pollute anything, whatever you run. `PROMOTION.md` has the four levels.

## 3. Put the science somewhere it can be called

Recommended, not required: put the actual work in a module that **imports nothing
from the SDK**, and keep the contract in a thin shell around it.

Science that only runs through a CLI cannot be called from a notebook, cannot be
unit-tested without a store, and cannot be reused by the next tool. `science.py`
and `tool.py` in this skeleton are that split, made concrete.

## 4. See what you are building against

```bash
pip install "git+https://github.com/TransientCatalysis/tcat-tool-standard.git"
tcat-tools list                # what interfaces exist
tcat-tools show tcat-fit       # inputs, outputs, and which parameters are hashed
```

Read the `when_not_to_use` line. It is the half that gets skipped and it is the
half that matters.

## 5. Check yourself against the contract

Two cases, and `tcat-spoke init` set this spoke up for one of them (it asked):

```bash
# a tool of your OWN -- the usual case outside the collaboration, or for a new method:
tcat-conform <your-command> --declaration declarations/<your-command>.tool.json
# a second implementation of a tool the hub declares:
tcat-conform <your-command> --as <hub-tool>        # e.g. the hub's tcat-fit
```

Black-box: it runs your command and inspects the behaviour, never imports it. So
a Rust or MATLAB tool is checked exactly the same way, and "conforms" is a fact
rather than a claim.

**Your own tool** is declared in `declarations/<your-command>.tool.json`, in the
hub's format, in YOUR repository: edit it as the tool grows (the tests hold the
two in step). Its name starts with `tcat-` and must not be a hub tool's name.
Outside the collaboration that file never goes to the hub
(`tcat-campaign-standard/OUTSIDE-USE.md`).

**A second implementation of a hub tool** is named `tcat-fit-<yourspoke>`, not
`tcat-fit`: two installed spokes would fight over the bare name and which one won
would depend on install order.

---

## The one thing that is not optional

If a parameter changes your tool's output, it must be **hashed**, and the
declaration must say so.

Otherwise the cache returns a stale artifact under an id that looks correct —
silently, forever, at every institution. Nothing else here fails as badly,
because nothing else fails without an error.

`tcat-conform` catches the common cases. The declaration is where the judgement
is reviewable.

---

## Then what

Outside the collaboration, the next step is your campaign
(`tcat-campaign-standard/OUTSIDE-USE.md`, section 5); the items below are for spokes that
connect to the hub.

- `SPOKE-SETUP.md` is the full checklist, including declaring yourself in the hub
  so `tcat-tools` shows your spoke and nobody duplicates it.
- Declare yourself even while you are in the sandbox — that is the whole
  obligation at this stage, and it is what stops two people writing the same
  thing.
- The tool spokes in the organisation (`tcat-fit`, `tcat-calibrate-ms`,
  `tcat-spec` and the rest) are worked examples: conforming commands used on
  a real campaign.

## If you get stuck

Open an issue. A conformance failure you cannot read is a bug in the checker —
"a checker nobody can read gets worked around, and then the gate stops meaning
anything."
