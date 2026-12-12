"""Profile precedence: which profile wins, and where each binding is live."""

from dataclasses import dataclass

from .model import Binding, Document, Profile


@dataclass(frozen=True)
class Placement:
    binding: Binding
    home: Profile
    live_in: tuple[str, ...]  # ids of the profiles during which the trigger works


def _specificity(profile: Profile) -> int:
    t = profile.target
    return 0 if t is None else 8 * bool(t.path) + 4 * bool(t.title) + 2 * bool(t.window_class) + bool(t.exe)


def app_profiles(document: Document) -> list[Profile]:
    """Enabled per-app profiles, strongest first."""
    apps = [p for p in document.profiles if p.enabled and not p.is_global]
    return sorted(apps, key=lambda p: (-p.priority, -_specificity(p), p.id))


def global_profile(document: Document) -> Profile | None:
    return next((p for p in document.profiles if p.enabled and p.is_global), None)


def trigger_id(binding: Binding) -> tuple[str, tuple[str, ...]]:
    return binding.trigger.key, tuple(binding.trigger.modifiers)


def placements(document: Document) -> list[Placement]:
    apps = app_profiles(document)
    result = []
    for app in apps:
        result += [Placement(b, app, (app.id,)) for b in app.bindings if b.enabled]
    base = global_profile(document)
    if base:
        for binding in base.bindings:
            if not binding.enabled:
                continue
            live = [base.id]
            if binding.available_in_apps:
                # On the same trigger the app profile wins.
                live += [
                    app.id
                    for app in apps
                    if not any(b.enabled and trigger_id(b) == trigger_id(binding) for b in app.bindings)
                ]
            result.append(Placement(binding, base, tuple(live)))
    return result
