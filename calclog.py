"""A traceable calculation log: every number the engine produces is a Step.

Each step carries the formula (LaTeX), the substituted value, the governing
clause, and a 'verify' flag where a coefficient was entered from memory or
follows the textbook rather than the code text. A checking engineer reads
the log, not the code.
"""
from dataclasses import dataclass, field


@dataclass
class Step:
    section: str
    name: str
    symbol: str
    value: float
    unit: str
    formula: str = ""        # LaTeX
    clause: str = ""
    note: str = ""
    verify: bool = False


@dataclass
class CalcLog:
    steps: list[Step] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add(self, section, name, symbol, value, unit, formula="", clause="",
            note="", verify=False):
        self.steps.append(Step(section, name, symbol, float(value), unit,
                               formula, clause, note, verify))
        return value

    def get(self, symbol: str, section: str | None = None) -> float:
        for s in reversed(self.steps):
            if s.symbol == symbol and (section is None or s.section == section):
                return s.value
        raise KeyError(symbol)

    def warn(self, msg: str):
        self.warnings.append(msg)
