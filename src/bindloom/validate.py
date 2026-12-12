"""Checks that span more than one field. Errors block activation; warnings do not."""

from dataclasses import dataclass
from typing import Literal

from .keys import KEYS, describe
from .model import Document
from .resolve import trigger_id


@dataclass(frozen=True)
class Finding:
    level: Literal["error", "warning"]
    message: str
    profile_id: str = ""
    binding_id: str = ""


def check(document: Document) -> list[Finding]:
    findings: list[Finding] = []

    def error(message: str, profile: str = "", binding: str = "") -> None:
        findings.append(Finding("error", message, profile, binding))

    def warn(message: str, profile: str = "", binding: str = "") -> None:
        findings.append(Finding("warning", message, profile, binding))

    profile_ids = [p.id for p in document.profiles]
    if len(profile_ids) != len(set(profile_ids)):
        error("Two profiles share the same internal ID.")
    binding_ids = [b.id for p in document.profiles for b in p.bindings]
    if len(binding_ids) != len(set(binding_ids)):
        error("Two bindings share the same internal ID.")

    enabled = [p for p in document.profiles if p.enabled]
    if sum(p.is_global for p in enabled) > 1:
        error("Only one global profile can be enabled.")

    seen_targets: dict[tuple, str] = {}
    for profile in enabled:
        if profile.target is None:
            continue
        t = profile.target
        key = (t.exe.lower(), t.path.lower(), t.title.lower(), t.window_class.lower(), profile.priority)
        if key in seen_targets:
            error(
                f"'{profile.name}' and '{seen_targets[key]}' match the same window at the same priority.",
                profile.id,
            )
        seen_targets[key] = profile.name

    emergency = (document.emergency.key, tuple(document.emergency.modifiers))
    if KEYS[document.emergency.key].wheel:
        error("The emergency shortcut cannot be a wheel movement.")

    for profile in enabled:
        triggers: set = set()
        for binding in (b for b in profile.bindings if b.enabled):
            trigger = KEYS[binding.trigger.key]
            output = KEYS[binding.action.output]
            label = describe(binding.trigger.key, binding.trigger.modifiers)
            where = (profile.id, binding.id)

            if trigger_id(binding) in triggers:
                error(f"{label} is bound twice in '{profile.name}'.", *where)
            triggers.add(trigger_id(binding))
            if trigger_id(binding) == emergency:
                error(f"{label} is the emergency shortcut.", *where)
            if trigger.wheel and binding.action.type in ("hold", "remap"):
                error(f"{label} has no release, so it cannot drive '{binding.action.type}'.", *where)
            if output.wheel and binding.action.type != "pulse":
                error(f"{output.label} cannot be held down; use 'pulse'.", *where)
            if binding.trigger.key == binding.action.output and binding.action.type != "pulse":
                warn(f"{label} sends itself.", *where)
            if binding.trigger.key == "MouseLeft" and not binding.trigger.modifiers:
                warn("Binding the plain left button can make the mouse hard to use.", *where)

        outputs = {b.action.output for b in profile.bindings if b.enabled}
        for binding in (b for b in profile.bindings if b.enabled):
            if binding.trigger.key in outputs and binding.trigger.key != binding.action.output:
                warn(
                    f"{KEYS[binding.trigger.key].label} is both a trigger and an output in '{profile.name}'. "
                    "Output sent by Bindloom will not fire the trigger.",
                    profile.id,
                    binding.id,
                )
    return findings


def errors(document: Document) -> list[Finding]:
    return [f for f in check(document) if f.level == "error"]
