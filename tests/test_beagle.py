"""Beagle controller tests (RAFA-Implementation-Plan §1)."""

from brain.beagle import BeagleController, BeagleState


def test_starts_sleeping():
    assert BeagleController().state == BeagleState.SLEEPING


def test_transitions_and_history():
    b = BeagleController()
    b.set(BeagleState.LISTENING)
    b.set(BeagleState.THINKING)
    assert b.state == BeagleState.THINKING
    assert b.history[-2:] == [BeagleState.LISTENING, BeagleState.THINKING]


def test_sink_receives_state_and_amplitude():
    seen = []
    b = BeagleController(sink=lambda s, amp: seen.append((s, amp)))
    b.set(BeagleState.SPEAKING, amplitude=0.7)
    assert seen == [(BeagleState.SPEAKING, 0.7)]
