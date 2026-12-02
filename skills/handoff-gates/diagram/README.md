# Process diagrams from a JSON spec

A hand-drawn process diagram is its own only source: changing a step means redrawing it, modelling
errors nobody looks for stay in (a task with two ways out and no rule for which applies, a decision
with no fallback path, a loose box), and a clean drawing hides doubt, because a step nobody confirmed
looks exactly like one that is certain.

Here the process is a JSON file, and the drawing is derived from it. `bpmn.py` validates the spec,
exits 1 on any modelling error, lays it out on its own and writes an SVG (and a 300 dpi PNG when asked).
It is the same idea as the rest of the kit: one source, one command, one exit code.

```bash
cd skills/handoff-gates
python diagram/bpmn.py diagram/example/equipment-request-v1.json --check   # exit 0, draws nothing
python diagram/bpmn.py diagram/example/equipment-request-v1.json           # writes the .svg
python diagram/bpmn.py diagram/example/equipment-request-v1.json --png     # and a 300 dpi .png
python diagram/selftest.py                                                 # no browser needed
```

Only Python's standard library. The PNG needs a Chromium-based browser already on the machine (Edge,
Chrome or Chromium, found on its own); without one the SVG is still written and the PNG step says why
it failed.

## The stage chain, drawn from the contract

```bash
python example/chain.py --diagram chain-v1.json
python diagram/bpmn.py chain-v1.json
```

`--diagram` derives the spec from the same `CONTRACT` the gate reads: one lane per stage, a gateway
after each stage (`exit 0` moves on, `exit 1` is the default and returns to the same stage through a
pair of links), and the artifacts crossing each boundary in the notes. The derived spec goes through
the same validator, so a chain that cannot be drawn cleanly fails like any other spec. Do not
hand-edit it: regenerate it, as with `--table`.

## The spec

| Key | Content |
|---|---|
| `title`, `subtitle`, `pool`, `version`, `date` | header; `title`, `version` and `date` are required |
| `lanes` | `{id, name}`, top to bottom. One lane per **role**, never per person |
| `elements` | `{id, type, label, lane, detail, config, state}`; links also carry `target` |
| `flows` | `{from, to, label, default, state}` |
| `associations` | `{from, to}` between a task and a `data_store` or `annotation` |
| `notes` | `{title, items}`; an item is text or `{text, state}` with `pending`, `confirm` or `config` |
| `changelog` | `{version, date, change}` |

Element types and their id prefixes, always followed by two digits (`T03`) so a step can be named in a
conversation. All task types share the `T` sequence, and a removed number is never reused.

| Type | Prefix |
|---|---|
| `start`, `message_start`, `timer_start` | `S` |
| `user_task`, `service_task`, `rule_task` | `T` |
| `exclusive_gateway`, `parallel_gateway` | `GX`, `GP` |
| `message`, `timer` | `M`, `TM` |
| `link_out`, `link_in` | `LO`, `LI` |
| `end` | `E` |
| `data_store`, `annotation` | `DS`, `AN` |

A key starting with `_` is a comment, and a list item made only of such keys is ignored.

## The modelling rules

- **one way out per task.** More than one path out goes through a gateway that decides. More than one
  way in is fine, as with a task reached by the normal path and by a returning link;
- **every exclusive gateway that decides has exactly one `default` way out**, on the safe side (the one
  that returns, reviews or holds, never the one that releases). A value matching no condition would
  otherwise leave the process stuck;
- **a numeric range uses `≤` on one side and `>` on the other**, so the boundary value has a path;
- **a return is never an arrow going back.** It is a `link_out` at the end of the detour and a
  `link_in` before the target, both with the same `target`. That keeps the graph acyclic, which is
  what lets the layout work;
- **each outcome has its own end**, named by the result ("Equipment delivered");
- **deadlines and parameters go in `config`**, never in the label;
- **doubt never disappears.** `pending` (does not exist or was not decided: red, dashed), `confirm`
  (said, not confirmed: orange, dashed, italic), `config` (blue italic). Flows carry a state too;
- **a new version is a new file.** `<slug>-v1.json` stays when `-v2` is born, and the `version` field
  matches the `N` in the name. A typo fix may rewrite the current version;
- **the drawing stands on its own**: header with title, version and date, and the notes and history
  in the footer. A process with more than about twenty steps in a row is split into parts.

## What the validator does

Errors (exit 1, nothing is drawn): duplicated id, unknown type, unknown lane, a flow to a missing
element or to itself, a flow touching a data store or annotation, a task or gateway with no label, a
task with two ways out, a task or intermediate event with no way in or out, an orphan, a deciding
exclusive gateway with zero or several defaults, or with an unlabelled condition, a parallel gateway
with a default, a start that receives, an end that emits, a link in that receives, a link with no
`target`, a link out with no matching link in, a data store or annotation with no association, an
invalid state, and a cycle. The cycle check runs only when nothing else failed, so its output is not
noise.

Warnings: an id outside the prefix pattern, a range split with `<` and `>`, a gateway with one way in
and one way out (it neither decides nor joins), no notes, an empty changelog, and a file name whose
version differs from the `version` field.

`selftest.py` breaks the clean example one rule at a time and requires each break to be rejected by
that rule and no other; the negative controls change something legitimate and must stay valid.

## Layout and rendering

- the column of an element is the longest path from a start (Kahn's topological order); sources with
  no predecessor (a start, a link in) sit one column before their first successor;
- within a lane an element keeps its predecessor's row, and a second element in the same lane and
  column moves down a row. The first listed way out of a gateway goes straight and the others go
  down, so **the order of the flows is the only layout control**: if an arrow crosses too much,
  reorder the lanes or the flows;
- arrows are orthogonal, leave on the right and enter on the left;
- the PNG is a headless Chromium screenshot at a scale of at least 2, enough for an A4 landscape at
  300 dpi, capped at 16000 px a side. The DPI is written into the PNG's `pHYs` chunk, with pixels per
  metre rounded up, or 300 dpi reads back as 299.99.

Simplifications, on purpose: data stores and annotations are validated but not drawn, timers,
messages and links share the same double circle, arrows do not route around boxes and labels do not
avoid each other. **Looking at the drawing is still required**: the validator sees the model, not the
picture.

## From a conversation to a diagram

When the process comes from an interview, a meeting or a transcript, the talk describes the happy
path and forgets the other exits. Convert it in this order:

1. list who does something: each role or system that performs a step becomes a lane. Someone who is
   only told about it gets a message, not a lane;
2. list the steps in order, each as a verb and an object ("Review the request"). Consecutive steps by
   the same role become one task;
3. every "if", "when", "in case" and "it depends" becomes a gateway, named by the question;
4. for each gateway, write every way out, including the one nobody mentioned. An exit nobody stated
   goes in as `pending` or `confirm`, never invented. A number used as an example in the talk is not a
   condition;
5. every return becomes a pair of links, every wait a `timer`, every notice a `message` named with its
   recipient ("Delivery notice to the requester", never just "Notification"), and every sheet or table
   a step reads or writes a `data_store`;
6. what a system does on its own outside the process stays out of the drawing; only the wait for its
   answer stays in;
7. whatever is still open goes in the notes, split into pending and to confirm. Notes and history say
   what the process decides, not who said it;
8. people appear by role, never by name, and no personal data goes in the diagram, not even in an
   example.

## When not to use it

- a real loop that must read as a loop (iterating over items, automatic retries): the pair of links
  hides it, and a state diagram says it better;
- a process of three or four steps with no decision: a numbered list is enough;
- when the reader needs BPMN 2.0 XML to import into a workflow engine: this JSON is not that format;
- a very wide process that is not split into parts: the layout grows to the right until it is
  unreadable.
