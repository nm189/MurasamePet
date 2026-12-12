"""角色状态机。

状态只影响表现层（表情/动作/气泡），不参与对话逻辑。
任何模块都可以订阅状态变化，渲染器与语音模块以后从这里接入。
"""

from __future__ import annotations

from enum import Enum
from typing import Callable


class PetState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    ERROR = "error"


_ALLOWED: dict[PetState, frozenset[PetState]] = {
    PetState.IDLE: frozenset({PetState.LISTENING, PetState.THINKING, PetState.SPEAKING, PetState.ERROR}),
    PetState.LISTENING: frozenset({PetState.IDLE, PetState.THINKING, PetState.ERROR}),
    PetState.THINKING: frozenset({PetState.SPEAKING, PetState.IDLE, PetState.ERROR}),
    PetState.SPEAKING: frozenset({PetState.IDLE, PetState.LISTENING, PetState.ERROR}),
    PetState.ERROR: frozenset({PetState.IDLE}),
}


class InvalidTransition(RuntimeError):
    pass


class StateMachine:
    def __init__(self, on_change: Callable[[PetState, PetState], None] | None = None) -> None:
        self._state = PetState.IDLE
        self._on_change = on_change

    @property
    def state(self) -> PetState:
        return self._state

    def set(self, target: PetState) -> None:
        if target is self._state:
            return
        if target not in _ALLOWED[self._state]:
            raise InvalidTransition(f"{self._state.value} -> {target.value} 不是合法转移")
        previous, self._state = self._state, target
        if self._on_change is not None:
            self._on_change(previous, target)
