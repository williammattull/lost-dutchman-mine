"""One style for telling players what they can do.

- ``try_typing`` when there is a command that works right here, right now.
- ``hint`` for any other advice.
"""


def try_typing(*commands: str) -> str:
    """Suggest commands, such as "(try typing: ATTACK or FLEE)"."""
    names = [command.upper() for command in commands]
    if len(names) > 1:
        names = [", ".join(names[:-1]), names[-1]]
    return f"(try typing: {' or '.join(names)})"


def hint(text: str) -> str:
    """Give advice, such as "hint: buy a canteen before you leave town"."""
    return f"hint: {text}"
