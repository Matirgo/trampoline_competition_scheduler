"""Who could take a role on a panel, used by flight merging, the judges report and scheduling."""

from .settings import ANYONE, OPEN_ROLES, PROFILE_ROLES


def can_fill(person, role, discipline, level, settings):
    """Whether `person` could take panel `role` on a class of `discipline` needing judges of `level`."""
    if role in OPEN_ROLES and settings.judging.open_roles.get(role) == ANYONE:
        return True
    return person.judging.can_judge(PROFILE_ROLES[role], discipline, level)


def available_any_day(person, settings):
    """Whether `person` is available on at least one day of the competition."""
    return any(person.judging.available_on(day) for day in settings.day_names)


def judges_available(people, settings):
    """Everyone in the judge file who is available on at least one competition day."""
    return [p for p in people.values() if p.judging is not None and available_any_day(p, settings)]


def qualified_judges(judges, role, discipline, level, competitors, settings):
    """The judges who could take `role`, leaving out the group's own competitors."""
    return [p for p in judges if p.key not in competitors and can_fill(p, role, discipline, level, settings)]
