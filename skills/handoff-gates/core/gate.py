# -*- coding: utf-8 -*-
"""The SINGLE command at the boundary between stages. Exits 1 when the boundary does not pass.

**Why one command.** The gate used to be a list of boxes, ticked by whoever did the work. Measured in
the system this kit came from: out of the 11 times a validation stage handed work back to the
previous stage, **6 had a written, in-force gate item** and passed anyway. A box nobody counts does
not hold; a command that exits 1 holds.

Making the gate executable solved half of it. The other half showed up right after: there were **3 to
5 commands per boundary**, each with its own path convention, and nothing ran them as a set. **A
command the agent has to remember to type is a checkbox with different syntax** -- the same defect
moved one level up. Hence the single command:

    gate <card> --stage N --intake   # the stage's first action
    gate <card> --stage N            # closing the stage
    gate <card> --stage N --close    # close + declaration, only when everything is green

Five design decisions, each with the defect that produced it, are commented in the body. The one that
saves the most time for anyone replicating this: **at intake, each artifact is looked for in the
folder of whoever WRITES it**, discovered from the `Chain:` block, not "in the previous folder".
"""

import os
import re
import sys

# the Windows console is cp1252: without this, a job title carrying an emoji takes down an
# informational block of the gate, and intake fails because of the print, not because of the work
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import gate_folder, registry   # noqa: E402

# The stage declares its own close at the top of the context file. Without it, "my gate passed" and
# "I closed" become the same sentence -- and they are not: a green gate is a condition, the close is a
# declaration. `stage N` is optional because there are two shapes of chain, and both are legitimate:
# one folder PER STAGE (the BI one, where the folder already identifies the stage) and one folder per
# ITEM travelling through all the stages (the application one, where the folder is the job posting).
# Without the number in the mark, the second shape reads the close of stage 1 as proof that stage 5
# closed, and the intake of every later stage passes for free -- which is exactly the check that ends
# a stage.
CLOSE_MARK = re.compile(r'\*\*Closed(?:\s+stage\s+(\d+))?:\*\*\s*(\d{4}-\d{2}-\d{2})', re.I)
_TICKET = re.compile(r'[A-Z][A-Z0-9]{0,9}-\d+')


def chain_from_text(text):
    """{stage: ticket} read from the `Chain:` block. The position in the line IS the stage.

    The block may be broken across more than one quote line, and the parser MUST follow it. Measured
    blind spot: a parser that stopped at the first `\\n` returned the chain without its tail, and a
    fallback that treated a short map as "chain finished" exited 0. Together they silently switched
    off the check that ENDS a stage -- one line broken in two made the close skip releasing the next
    stage.
    """
    if not text:
        return {}
    lines = text.splitlines()
    body = None
    for i, line in enumerate(lines):
        m = re.search(r'Chain:\*{0,2}\s*(.*)', line)
        if not m:
            continue
        parts = [m.group(1)]
        for following in lines[i + 1:]:
            raw = following.strip()
            if not raw.startswith('>'):
                break
            rest = raw.lstrip('>').strip()
            if re.match(r'\*{0,2}(Stage|Received|Delivering|Closed)\s*:', rest):
                break
            parts.append(rest)
        body = ' '.join(parts)
        break
    if not body:
        return {}
    chain = {}
    for position, part in enumerate(re.split(r'->|→', body), start=1):
        m = _TICKET.search(part)
        if m:
            chain[position] = m.group()
    return chain


class Gate:
    """Orchestrates the checks of one boundary and returns ONE exit code.

    `extras` wires domain validators: {'intake': [(title, fn)], 'close': [...]}, where
    `fn(folder, stage, chain)` returns a code. The core does not know what they measure -- which is
    what lets the same machinery serve a flow that is not BI.
    """

    def __init__(self, contract, root, registry_file=None, extras=None, out=print,
                 mark_per_stage=False):
        self.contract = contract
        self.root = root
        self.registry_file = registry_file
        self.extras = extras or {}
        self.out = out
        # True when more than one stage writes in the SAME folder: the declaration then carries the number.
        self.mark_per_stage = mark_per_stage

    # ------------------------------------------------------------------ paths

    def folder(self, target):
        if os.path.isdir(target):
            return os.path.abspath(target)
        p = os.path.join(self.root, target)
        return p if os.path.isdir(p) else os.path.abspath(target)

    def chain(self, folder):
        return chain_from_text(gate_folder.read_file(os.path.join(folder, 'CONTEXT.md')))

    def declared_close(self, folder, stage=None):
        """The declared date, or None. With `stage`, only THAT stage's declaration counts.

        A line with no stage number answers any question: that is the shape of chain with one folder
        per stage, where the folder already says which stage is being discussed.
        """
        text = gate_folder.read_file(os.path.join(folder, 'CONTEXT.md')) or ''
        found = [(m.group(1), m.group(2)) for m in CLOSE_MARK.finditer(text)]
        if not found:
            return None
        if stage is None:
            return found[0][1]
        for number, date in found:
            if number is not None and int(number) == stage:
                return date
        return next((d for n, d in found if n is None), None)

    def declare_close(self, folder, stage, today=None):
        """Writes the `Closed:` line into the context. Only `--close` calls it, and only when green.

        **Why the gate writes it instead of telling you to write it.** While the line was a manual
        step, you could declare the stage finished without having run any gate, and nothing noticed.
        Written by the command, the declaration becomes a PRODUCT of the check: there is no longer a
        moment to remember, because declaring and checking became the same act.
        """
        from datetime import date
        path = os.path.join(folder, 'CONTEXT.md')
        text = gate_folder.read_file(path)
        if text is None:
            return None
        day = today or date.today().isoformat()
        name = os.path.basename(folder.rstrip('\\/'))
        mark = f'Closed stage {stage}' if self.mark_per_stage else 'Closed'
        line = f'> **{mark}:** {day} -- green gate (`gate {name} --stage {stage}`)'
        lines = text.splitlines()
        cut = 1
        for i, x in enumerate(lines):
            if i and not x.strip() and lines[i - 1].strip():
                cut = i
                break
        new = lines[:cut] + ['', line] + lines[cut:]
        try:
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write('\n'.join(new) + '\n')
        except OSError:
            return None
        return day

    # ------------------------------------------------------------------ blocks

    def _block(self, title, function):
        self.out(f'\n--- {title} ' + '-' * max(0, 62 - len(title)))
        try:
            return function() or 0
        except Exception as e:                      # a validator that crashes cannot pass as "ok"
            self.out(f'  FAILED to run: {e}')
            return 1

    def _findings(self, folder, stage, intake_only):
        findings = gate_folder.run(folder, self.contract, stage, intake_only, self.folder)
        for f in findings:
            self.out(f'  {f}')
        if not findings:
            self.out('  no findings')
        return 1 if any(f.severity == 'error' for f in findings) else 0

    def _registry(self, stage, intake):
        if not self.registry_file:
            self.out('  (no defect registry configured)')
            return 0
        return registry.report(self.registry_file, stage, intake)

    # ------------------------------------------------------------------ intake

    def intake(self, folder, stage):
        codes = []
        chain = self.chain(folder)
        self.out(f'INTAKE of stage {stage} ({self.contract.names.get(stage, "?")}) '
                 f'-- {os.path.basename(folder)}')
        if chain and len(set(chain.values())) == 1:
            # A single-folder chain: repeating the same name N times is noise at every boundary.
            self.out(f'  chain: one folder for all {len(chain)} stages ({next(iter(chain.values()))})')
        else:
            self.out('  chain: ' + (' -> '.join(f'{s}:{t}' for s, t in sorted(chain.items()))
                                    or '(not declared in the context)'))

        codes.append(self._block('card folder',
                                 lambda: self._findings(folder, stage, True)))
        codes.append(self._block('defect registry (what the previous stage has already let through)',
                                 lambda: self._registry(stage, True)))

        if not chain:
            self.out('\n  warning: with no `Chain:` in the context there is no way to check what the '
                     'earlier stages delivered')
            return max(codes)

        self.out('\n--- contract received ' + '-' * 44)
        missing = []
        for artifact, source in self.contract.consumes(stage):
            owner = chain.get(source)
            base = self.folder(owner) if owner else folder
            exists = os.path.exists(os.path.join(base, artifact.file))
            self.out(f'  [{"ok" if exists else "MISSING"}] {artifact.key:<12} '
                     f'{owner or "?"}/{artifact.file}')
            if not exists:
                missing.append((artifact, source, owner))
        if missing:
            self.out(f'\n  {len(missing)} contract artifact(s) absent:')
            for artifact, source, owner in missing:
                self.out(f'    {owner}/{artifact.file} (stage {source}) -- '
                         f'if missing: {artifact.if_missing}')
            codes.append(1)

        # Every earlier stage must have DECLARED its close. An artifact in place does not prove the
        # stage finished -- it proves a file exists. Measured case: the next stage thought itself
        # ready to start because the files were there, and the previous stage had not closed the
        # contract.
        for s in sorted(x for x in chain if x < stage):
            date = self.declared_close(self.folder(chain[s]), s)
            if date:
                self.out(f'  [ok] stage {s} ({chain[s]}) declared close on {date}')
            else:
                self.out(f'  [MISSING] stage {s} ({chain[s]}) did NOT declare close in the context')
                self.out('            a green gate is a condition; the close is a declaration')
                codes.append(1)

        for title, function in self.extras.get('intake', []):
            codes.append(self._block(title, lambda f=function: f(folder, stage, chain)))
        return max(codes)

    # ------------------------------------------------------------------ close

    def next_would_receive(self, folder, stage):
        """Could the next stage receive? It checks ITS contract in the owners' folders.

        "My gate passed" and "the next one can start" are different claims, and only the second one
        ends a stage.
        """
        chain = self.chain(folder)
        nxt = stage + 1
        if nxt not in chain:
            # "There IS no next" and "I do not KNOW who the next is" are not the same thing, and
            # treating them alike makes the check that ends a stage exit 0 exactly when the chain is
            # broken.
            if stage >= max(self.contract.stages):
                self.out(f'  stage {stage} is the last of the chain -- nothing to release')
                return 0
            self.out(f'  the context `Chain:` does not declare stage {nxt}: '
                     f'read {sorted(chain) or "none"}')
            self.out('  without knowing who receives, the check that ENDS the stage does not run')
            return 1
        missing = []
        for artifact, source in self.contract.consumes(nxt):
            owner = chain.get(source)
            base = self.folder(owner) if owner else folder
            if os.path.exists(os.path.join(base, artifact.file)):
                self.out(f'  [ok] {artifact.key:<12} {owner}/{artifact.file}')
            else:
                missing.append((artifact, source, owner))
        for artifact, source, owner in missing:
            self.out(f'  [MISSING] {artifact.key:<12} {owner}/{artifact.file} (stage {source}) '
                     f'-- if missing: {artifact.if_missing}')
        if missing:
            self.out(f'\n  stage {nxt} ({chain[nxt]}) could NOT receive: '
                     f'{len(missing)} artifact(s) of its contract absent')
            return 1
        self.out(f'\n  stage {nxt} ({chain[nxt]}) would receive with no contract missing')
        return 0

    def close(self, folder, stage):
        codes = []
        self.out(f'CLOSE of stage {stage} ({self.contract.names.get(stage, "?")}) '
                 f'-- {os.path.basename(folder)}')
        codes.append(self._block('card folder',
                                 lambda: self._findings(folder, stage, False)))
        codes.append(self._block('defect registry (what you have already let through)',
                                 lambda: self._registry(stage, False)))
        chain = self.chain(folder)
        for title, function in self.extras.get('close', []):
            codes.append(self._block(title, lambda f=function: f(folder, stage, chain)))
        codes.append(self._block(f'could stage {stage + 1} receive?',
                                 lambda: self.next_would_receive(folder, stage)))
        return max(codes)

    # ------------------------------------------------------------------ verdict

    def finish(self, folder, stage, code, intake, close=False):
        """The command's last word. Green is not "I am done", it is "now declare it and hand it over"."""
        self.out('\n' + '=' * 70)
        moment = 'INTAKE' if intake else 'CLOSE'
        if code:
            self.out(f'{moment} of stage {stage}: FAILED\n')
            self.out('  DO NOT STOP HERE, and do not report the stage as finished.')
            self.out('  Fix the items above and run this SAME command again, until it comes out green.')
            self.out('  An item with no fix inside this stage becomes a row in the defect registry,')
            self.out('  with the measured number and the source stage -- declared, never silenced.')
            return code
        if intake:
            self.out(f'INTAKE of stage {stage}: ok -- the previous stage delivered, you can work')
            return 0
        chain = self.chain(folder)
        already = self.declared_close(folder, stage)
        self.out(f'CLOSE of stage {stage}: green on every check')
        if not already:
            if not close:
                self.out('\n  THE DECLARATION IS MISSING. Run it again with `--close`.')
                self.out('  The `Closed:` line is NOT written by hand: this command writes it,')
                self.out('  and only when everything is green.')
                return 1
            day = self.declare_close(folder, stage)
            if not day:
                self.out('\n  could not write the declaration into the context')
                return 1
            mark = f'Closed stage {stage}' if self.mark_per_stage else 'Closed'
            self.out(f'\n  DECLARED: `{mark}: {day}` written into the context')
            already = day
        self.out(f'  close declared on {already}')
        nxt = stage + 1
        if nxt in chain:
            self.out(f'\n  RELEASED: stage {nxt} ({chain[nxt]}) can receive.')
        else:
            self.out('\n  that was the last stage of the declared chain.')
        return 0

    # ------------------------------------------------------------------ CLI

    def main(self, argv):
        argv = list(argv)
        if '--table' in argv:
            print(self.contract.markdown_table())
            return 0
        stage = None
        if '--stage' in argv:
            i = argv.index('--stage')
            stage = int(argv[i + 1])
            del argv[i:i + 2]
        intake = '--intake' in argv
        close = '--close' in argv
        target = [a for a in argv if not a.startswith('--')]
        if not target or stage is None:
            print('usage: gate <card> --stage N [--intake | --close]')
            print('       gate --table')
            return 2
        folder = self.folder(target[0])
        code = self.intake(folder, stage) if intake else self.close(folder, stage)
        return self.finish(folder, stage, code, intake, close)
