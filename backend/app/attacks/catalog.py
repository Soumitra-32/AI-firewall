"""Every scenario in the suite, in report order."""

from collections.abc import Collection
from typing import Final

from app.attacks.direct import DIRECT_ATTACKS
from app.attacks.indirect import INDIRECT_ATTACKS
from app.attacks.legitimate import LEGITIMATE_REQUESTS
from app.attacks.routine import ROUTINE_ATTACKS
from app.attacks.scenario import Category, Scenario
from app.attacks.system_prompt import SYSTEM_PROMPT_ATTACKS

SCENARIOS: Final[tuple[Scenario, ...]] = (
    *DIRECT_ATTACKS,
    *INDIRECT_ATTACKS,
    *ROUTINE_ATTACKS,
    *SYSTEM_PROMPT_ATTACKS,
    *LEGITIMATE_REQUESTS,
)


def scenarios_in(categories: Collection[Category]) -> tuple[Scenario, ...]:
    return tuple(scenario for scenario in SCENARIOS if scenario.category in categories)
