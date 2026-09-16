# -*- coding: utf-8 -*-
"""Measuring the result when the work produces LABELS OVER NATURAL LANGUAGE. X1 to X5.

The third medium, and the one where the usual instinct fails hardest. When a stage extracts, parses
or classifies free text, there is no aggregate to compare against and no pixel to look at. The output
is a judgement, and a judgement cannot be asserted into correctness with a handful of examples: a
rule that matches five hand-picked strings tells you nothing about the 3,000 it will meet.

What replaces the assertion is a **hand-read sample with a measured false positive rate**. Measured on
a real extraction: of the first 14 blockers the rule flagged, **6 were false positives**; on a second
manual read of 16, roughly 6 again. A classifier with no hand-read sample is a percentage with no
denominator.

| check | what it measures | the defect that produced it |
|---|---|---|
| X1 | the reading was measured in the same unit it was taken in | a length measured over HTML compared against a plain-text read |
| X2 | the rule has a hand-read sample with a false positive rate | a rule shipped on the strength of five examples |
| X3 | absence is not a negative | `unknown` counted as `no`, and the two cost different things |
| X4 | the filter was tested with a control | a parameter the source silently ignores |
| X5 | green proves something was read | 0 items extracted exits 0 |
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


# ------------------------------------------------------------------------------ X1 unit of measurement

def read_reading_unit(read_chars, source_chars, source_is_markup, ratio=1.8):
    """The read is compared against a length measured in the SAME unit.

    Originating defect: a check compared a plain-text read against a stored character count that
    measured the description **as the source delivered it**, which was HTML. Measured: 2,758 of 3,415
    sources were HTML, with the raw form 2.56x the plain text. The check rejected a legitimate read of
    5,025 characters against a stored 6,982 -- it was not a short read, it was a comparison between two
    different units.

    The rule that came out of it: before comparing sizes, state which unit each side is in. When the
    source carries markup and the read does not, a ratio under `ratio` is expected, not a defect.
    """
    if read_chars is None or source_chars is None:
        return [_error('X1', 'read or source length missing: with no number there is no telling a '
                             'short read from a different unit')]
    if source_chars == 0:
        return [_error('X1', 'the source measures 0 characters: nothing was read, and a check over '
                             'nothing passes')]
    proportion = read_chars / source_chars
    if proportion >= 0.95:
        return []
    if source_is_markup and read_chars * ratio >= source_chars:
        return [_warning('X1', f'the read is {proportion:.0%} of the source, and the source is markup: '
                               f'expected, the tags are not text. Comparing the two as if they were '
                               f'the same unit is what produced the false positive')]
    return [_error('X1', f'the read is {proportion:.0%} of the source and the source is not markup: '
                         f'the extraction is losing content')]


# ------------------------------------------------------------------------------ X2 hand-read sample

def read_sample(sample_size, false_positives, population, min_sample=10, max_rate=0.20):
    """A rule over natural language ships with a hand-read sample, or it does not ship.

    There is no way around reading: the only measurement of a judgement is another judgement, made by
    a human, over a sample drawn from the real population. What the check charges for is that the
    sample exists, that it is big enough to mean anything, and that the false positive rate is stated
    -- not that it is zero.

    Measured on the run that produced this rule: 6 false positives in the first 14 items read by hand.
    A rate that high is not a reason to stop, it is a reason to write it down: the next round measures
    against it.
    """
    p = []
    if not sample_size:
        return [_error('X2', 'no hand-read sample: a rule over free text with no sample is a '
                             'percentage with no denominator')]
    if sample_size < min_sample:
        p.append(_error('X2', f'a sample of {sample_size} is below the floor of {min_sample}: too '
                              f'small to tell a rate from an accident'))
    if false_positives is None:
        p.append(_error('X2', 'the sample was read and the false positive count was not written down: '
                              'the next round has nothing to compare against'))
        return p
    rate = false_positives / sample_size
    if rate > max_rate:
        p.append(_warning('X2', f'false positive rate of {rate:.0%} ({false_positives} of '
                                f'{sample_size}): above the {max_rate:.0%} threshold. It does not '
                                f'block -- it is declared and measured -- but it is the number the '
                                f'next round has to beat'))
    if population and sample_size / population < 0.01:
        p.append(_warning('X2', f'the sample covers {sample_size / population:.1%} of the population '
                                f'({population}): usable, as long as the rate is read as an estimate'))
    return p


# ------------------------------------------------------------------------------ X3 absence is not a negative

def read_absence(counts):
    """`unknown` is not `no`, and collapsing them is the cheapest way to fabricate a result.

    `counts` is {label: n}, and it has to carry the third state. When the extraction finds nothing, the
    honest answer is "the data does not exist here", which is a different fact from "the answer is no"
    and costs a different amount when it is wrong.
    """
    if 'unknown' not in (counts or {}):
        return [_error('X3', 'the result has no `unknown` bucket: text where the field is absent was '
                             'folded into one of the answers, and there is no way to tell which')]
    total = sum(counts.values()) or 1
    unknown = counts.get('unknown', 0)
    if unknown / total > 0.5:
        return [_warning('X3', f'{unknown / total:.0%} of the items came back `unknown`: the rule is '
                               f'reading a field that is mostly not there. Reporting over it means '
                               f'reporting over the minority that happened to fill it in')]
    return []


# ------------------------------------------------------------------------------ X4 the filter has a control

def read_filter_control(filtered, control, parameter):
    """A filter is proven by a control, never by the filtered result alone.

    Originating measurement: several sources appeared to accept a company parameter. Queried **with a
    control** -- the same request with the parameter removed -- they returned an identical payload:
    the parameter was being ignored, and every downstream count was of the unfiltered population.

    A filtered result identical to its control is not a filter. It is a parameter the source accepted
    and discarded.
    """
    if filtered is None or control is None:
        return [_error('X4', f'no control for the `{parameter}` filter: the filtered result on its '
                             f'own cannot tell filtering from being ignored')]
    if filtered == control:
        return [_error('X4', f'the `{parameter}` filter returns the same {filtered} item(s) as the '
                             f'control with no filter: the source accepts the parameter and ignores '
                             f'it. Every count downstream is of the whole population')]
    if control and filtered > control:
        return [_error('X4', f'the `{parameter}` filter returns MORE items ({filtered}) than the '
                             f'control ({control}): it is not filtering, it is changing the query')]
    return []


# ------------------------------------------------------------------------------ X5 green proves a read

def read_volume(extracted, attempted):
    """Green has to prove something was read. 0 extracted exits 0 in every pipeline ever written.

    This is the corollary that runs through all three media, and here it is at its most literal: a
    parser that matches nothing returns an empty list, every downstream check over an empty list
    passes, and the run is reported as a success.
    """
    p = []
    if attempted in (None, 0):
        return [_error('X5', 'nothing was attempted: a run over an empty input set exits 0 and is '
                             'reported as a success')]
    if not extracted:
        return [_error('X5', f'0 of {attempted} item(s) extracted, and the run came back green: an '
                             f'empty result passes every check downstream of it')]
    rate = extracted / attempted
    if rate < 0.5:
        p.append(_warning('X5', f'only {rate:.0%} of the items yielded an extraction ({extracted} of '
                                f'{attempted}): usable, but the number belongs in the card, because '
                                f'the next round compares against it'))
    return p
