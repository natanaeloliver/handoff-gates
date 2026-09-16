# -*- coding: utf-8 -*-
"""Measuring the result when the work produces PIXELS IN A BROWSER. U1 to U6.

The problem this pattern solves is not "the code is wrong". Typecheck passes, lint sits at the
baseline, the unit tests are green, and the screen is still broken. The bottleneck is that **the
analyst sees the dashboard and the agent does not**: every visual adjustment costs a full round trip
(the human looks, describes, the agent interprets, edits, reloads). Measured on a real round, that
cycle was the dominant cost of the session.

So the rule is: **push the subjective decisions to before the code, when swapping them is cheap, and
let the agent MEASURE instead of asking once it is in the code.**

**The same shape as `tabular.py`, for the same reason.** Every check is a pair: `probe_*` returns the
script to run in the page, `read_*` interprets the result. The split is what lets the self-test
exercise the thresholds **with no browser at all**, feeding `read_*` synthetic measurements. A probe
that has never been fed a known-bad result is a probe nobody has tested.

**The boundary of this pattern, and it is the most important line in this file.** These probes
measure **space, count and error**. They do not look at **appearance**. Measured: six visual defects
passed a clean typecheck, lint at the baseline, an overflow probe with **0 culprits** and a correct
element count -- and all six were found by a human looking at the screen. That is why U6 exists and
why it does not pretend to measure anything.

| check | what it measures | the defect that produced it |
|---|---|---|
| U1 | real page overflow | a probe that flagged an element the viewer cannot see |
| U2 | the layout matches the design | the grid drifted from the approved geometry with nothing failing |
| U3 | dead space and collision inside a chart | 32px of axis band reserved for an axis that did not exist |
| U4 | runtime errors in the console | an exception swallowed by the component that renders empty |
| U5 | every planned component was rendered | a card that was designed and never implemented, green everywhere |
| U6 | what the probes cannot see | six visual defects with everything measuring green |

**How the probes are actually run.** The `PROBE_*` constants are page scripts, not Python. The agent
needs a browser it can drive: a Chrome DevTools MCP server, or any equivalent automation. The cycle is
always the same three calls -- reload the page, evaluate the script, take the screenshot -- against
the tab that is **already logged in**, because a fresh headless browser lands on the login screen and
measures it instead of the view.

Four operational notes that cost a round each to learn, and none of them is about the thresholds:

- **one browser profile per session.** The default profile is a single instance: a second agent trying
  to attach simply fails. Only the screenshot is genuinely contended -- measuring through script
  evaluation, reading the console and emulating a viewport all work in a background window;
- **scroll the container, not the window.** In a shell layout `window.scrollTo` moves nothing, so a
  card outside the viewport photographs as empty space. Set `scrollTop` on the nearest ancestor that
  actually scrolls;
- **zoom before photographing a small tile.** `documentElement.style.zoom = '3'` makes a defect in a
  KPI tile visible in the screenshot, and it has to be cleared afterwards or every later measurement
  is taken at 3x;
- **measure the reference view the same way, in the same viewport.** Every threshold in this module is
  relative. Without the baseline there is no telling a defect from how the application has always
  behaved.
"""


class Problem:
    def __init__(self, code, severity, text):
        self.code, self.severity, self.text = code, severity, text

    def __str__(self):
        return f'[{self.code}] {self.text}'


def _error(c, t):
    return Problem(c, 'error', t)


def _warning(c, t):
    return Problem(c, 'warning', t)


# ------------------------------------------------------------------------------ U1 overflow

PROBE_OVERFLOW = """
// Returns one entry per element that scrolls horizontally, already carrying what the two known
// false positives need in order to be separated from a real defect.
(() => {
  const visible = (el) => { const cs = getComputedStyle(el);
    return cs.visibility !== 'hidden' && cs.display !== 'none' && Number(cs.opacity) > 0.01; };
  return [...document.querySelectorAll('*')]
    .filter((el) => el.scrollWidth - el.clientWidth > 4)
    .map((el) => {
      const box = el.getBoundingClientRect();
      const culprits = [...el.children]
        .filter((c) => visible(c) && c.getBoundingClientRect().right > box.right + 2)
        .map((c) => ({ tag: c.tagName, width: Math.round(c.getBoundingClientRect().width) }));
      return {
        selector: el.tagName + (el.className ? '.' + String(el.className).split(' ')[0] : ''),
        scrollWidth: el.scrollWidth,
        clientWidth: el.clientWidth,
        overflowX: getComputedStyle(el).overflowX,
        inMain: !!el.closest('main'),
        culprits,
      };
    });
})()
"""


def read_overflow(elements, baseline=None):
    """Real overflow, with the two false positives that the naive probe produces.

    **1. An invisible child is a false positive.** A charting library leaves a tooltip `<div>` inside
    the container, `position: absolute`, `visibility: hidden`, `opacity: 0`, **parked** at the last
    coordinate it used. It inflates the card's `scrollWidth` without anything spilling on screen
    (measured: a 442px card with `scrollWidth` 587, the culprit a 116px tooltip parked at
    translate(471,103)). So the probe has to require the culprit child to be **visible** and its right
    edge to pass the parent's.

    **2. The shell's overflow is not the view's.** At 500px the application shell (the user block, the
    title, the sign-out button -- shared, protected code) forces `scrollWidth` 713 in **any** view.
    Marking `inMain` separates what is yours from what belongs to the shell, and the definitive proof
    is **measuring the same thing on a view already in production**: if it scrolls the same way, it is
    baseline. That is how it was established that the new view had **0** culprits inside `main`
    against **131** in the reference view, at the same viewport -- that is, better than the baseline,
    not worse.

    General rule: **before "fixing" an overflow, prove whose it is.** Without that the agent changes
    the view's grid to compensate for a defect that lives in the shell, and makes the desktop worse to
    fix someone else's mobile.
    """
    p = []
    real = [e for e in (elements or [])
            if e.get('culprits') and e.get('inMain') and e.get('overflowX') != 'auto']
    ignored = len(elements or []) - len(real)
    if ignored:
        p.append(_warning('U1', f'{ignored} element(s) scroll but were ignored: an invisible child, '
                                f'`overflow:auto`, or outside `main`. The probe measures what the '
                                f'viewer sees spilling, not what the DOM reports'))
    if baseline is not None and not real:
        p.append(_warning('U1', f'0 culprits inside `main` against {baseline} in the reference view '
                                f'at the same viewport'))
    for e in real:
        spill = e['scrollWidth'] - e['clientWidth']
        p.append(_error('U1', f'{e["selector"]}: overflows {spill}px inside `main`, with '
                              f'{len(e["culprits"])} visible culprit(s): '
                              f'{[c["tag"] for c in e["culprits"]]}'))
    return p


# ------------------------------------------------------------------------------ U2 layout vs design

PROBE_GRID = """
(() => { const g = document.querySelector('[data-grid]') || document.querySelector('main > *');
  const cs = getComputedStyle(g);
  return { columns: cs.gridTemplateColumns, rows: cs.gridTemplateRows,
           children: g.children.length }; })()
"""


def read_grid(computed, declared):
    """The rendered grid against the geometry approved in the design step.

    The design step exists so the layout is decided before there is code. If the rendered grid is not
    compared against it, the approval is a memory: the view drifts one column at a time and nobody can
    say when it stopped matching what was signed off.
    """
    p = []
    got = (computed or {}).get('columns', '')
    want = (declared or {}).get('columns', '')
    if want and got.strip() != want.strip():
        p.append(_error('U2', f'the rendered grid is `{got}` and the design declares `{want}`: the '
                              f'approved layout is not the one on screen'))
    n_got, n_want = (computed or {}).get('children'), (declared or {}).get('children')
    if n_want is not None and n_got is not None and n_got != n_want:
        p.append(_error('U2', f'the grid renders {n_got} children and the design declares {n_want}'))
    return p


# ------------------------------------------------------------------------------ U3 ink inside the chart

PROBE_INK = """
// Ink on the canvas: an alpha sweep. It answers "is there dead space or collision inside the chart",
// which no DOM measurement reaches, because everything inside a canvas is one element.
(() => { const c = document.querySelector('canvas'); const b = c.getBoundingClientRect();
  const ctx = c.getContext('2d'); const d = ctx.getImageData(0, 0, c.width, c.height).data;
  let top = -1, bottom = -1; const cols = new Array(c.width).fill(false);
  for (let y = 0; y < c.height; y++) for (let x = 0; x < c.width; x++) {
    if (d[(y * c.width + x) * 4 + 3] > 12) { if (top < 0) top = y; bottom = y; cols[x] = true; } }
  let gap = 0, run = 0;
  for (const painted of cols) { run = painted ? 0 : run + 1; gap = Math.max(gap, run); }
  return { height: c.height, topSlack: top, bottomSlack: c.height - 1 - bottom, widestGap: gap,
           box: { w: Math.round(b.width), h: Math.round(b.height) } }; })()
"""


def read_ink(ink, max_slack_px=24, max_gap_px=80):
    """Dead space at the top/bottom and the widest unpainted column run.

    Originating defect: 32px repeated at the base of every bar chart were the shared bar primitive
    reserving a band for an axis that did not exist. **If the measurement points at the primitive, fix
    the primitive** -- one fix returned 24px across every card, instead of N per-card height
    adjustments. Calibration is knowledge of the component, not of the consumer.
    """
    p = []
    if not ink:
        return [_error('U3', 'no ink measurement: the canvas was not found, or the chart had not '
                             'painted yet when the probe ran')]
    for side in ('topSlack', 'bottomSlack'):
        slack = ink.get(side)
        if slack is not None and slack > max_slack_px:
            p.append(_error('U3', f'{slack}px of dead space at {side.replace("Slack", "")} of the '
                                  f'chart (limit {max_slack_px}px): usually a band reserved for '
                                  f'something that is not drawn. Fix it in the primitive, not in the card'))
    gap = ink.get('widestGap')
    if gap is not None and gap > max_gap_px:
        p.append(_warning('U3', f'{gap}px of unpainted columns inside the chart (limit {max_gap_px}px): '
                                f'a hole in the series, or a label that did not render'))
    return p


# ------------------------------------------------------------------------------ U4 console

def read_console(messages):
    """A runtime error in the console. It is an error, not a warning: a component that swallows an
    exception renders empty, and empty is indistinguishable from "there is no data"."""
    p = []
    for m in (messages or []):
        kind = (m.get('type') or '').lower()
        text = (m.get('text') or '')[:120]
        if kind == 'error':
            p.append(_error('U4', f'console error: {text}'))
        elif kind == 'warn':
            p.append(_warning('U4', f'console warning: {text}'))
    return p


# ------------------------------------------------------------------------------ U5 planned vs rendered

def read_component_count(rendered, declared):
    """Every component the design planned was rendered, in both directions.

    Originating defect: a card that was designed, approved and never implemented. Typecheck, lint and
    the overflow probe were all green, because none of them knows what was supposed to exist. Counting
    the design's components against the ones on screen is the only check that catches an absence.

    The inverse direction matters too: a component on screen that the design does not declare is a
    decision made by whoever was writing the code, at the stage where changing it is most expensive.
    """
    p = []
    missing = sorted(set(declared or []) - set(rendered or []))
    extra = sorted(set(rendered or []) - set(declared or []))
    if missing:
        p.append(_error('U5', f'{len(missing)} component(s) declared in the design and not rendered: '
                              f'{missing}. Nothing else catches an absence'))
    if extra:
        p.append(_error('U5', f'{len(extra)} component(s) rendered and not declared in the design: '
                              f'{extra}. A layout decision taken where changing it costs the most'))
    return p


# ------------------------------------------------------------------------------ U6 what the probes do not see

VISUAL_DEFECTS_THAT_MEASURED_GREEN = (
    'a legend with no colour swatch: an icon name that does not exist in the charting library draws '
    'nothing and raises nothing',
    'a "values" toggle that turned on and showed nothing: the label of a line series lives on the '
    'symbol, and with the symbol hidden there is nowhere to draw it',
    'the lower bound of the confidence interval invisible: a custom series at the default z is drawn '
    'behind the bar, so the card showed half the uncertainty',
    'an unreadable label on a horizontal bar: `top` centres on the bar LENGTH, not on its tip',
    'a black line disappearing inside the bar: the bar colour was chosen without considering what is '
    'drawn on top of it',
    'a card that was planned and never implemented',
)


def read_visual_evidence(declared):
    """The probes measure space, count and error. They do not measure appearance.

    So this check does not measure anything: it **requires the answer to be declared**, exactly like
    the session close gate. What it charges for is a screenshot taken after the last batch of visual
    changes, and a statement of what was inspected in it. Both answers pass -- "inspected, it is
    right" and "inspected, and here is what is still off" -- silence does not.

    Three rules that came out of the six defects above:

    1. **A visual adjustment is not declared done without a screenshot**, and of the right element:
       when the card sits outside the viewport, scroll the CONTAINER, because scrolling the window
       moves nothing in a shell layout.
    2. **A library option that does not exist fails silently.** Before inventing an enum value, check
       it against the valid list; the symptom is always "it did not draw", never an error.
    3. **The display window is not the computation window.** A rolling indicator is computed over the
       WHOLE history (otherwise the first points have an incomplete window) and displayed over the
       window requested.
    """
    p = []
    shot = (declared or {}).get('screenshot')
    inspected = (declared or {}).get('inspected')
    if not shot:
        p.append(_error('U6', 'no screenshot declared after the last batch of visual changes. The '
                              'probes measure space, count and error, and every one of the six known '
                              'visual defects passed them green'))
    if not inspected:
        p.append(_error('U6', 'the screenshot is declared and what was inspected in it is not. A '
                              'screenshot nobody states a verdict on is an attachment, not a check'))
    return p


def read_enum_option(option, valid):
    """An enum value that does not exist draws nothing and raises nothing.

    This is the smallest and cheapest check in the pattern, and it exists because the symptom is
    always the same: "it did not draw". There is no exception, no console error, no failing test.
    """
    if option is None or option in valid:
        return []
    return [_error('U6', f'`{option}` is not one of the valid values ({sorted(valid)}): an invalid '
                         f'option draws nothing and raises nothing, so the symptom is an empty area, '
                         f'never an error')]
