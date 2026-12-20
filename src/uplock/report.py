"""Turn planned bumps into text a person can read."""


def format_bumps(bumps: dict[str, str]) -> str:
    """One line per bump: the old specifier, an arrow, the new one."""
    if not bumps:
        return "Nothing to bump."

    lines: list[str] = []
    for old, new in bumps.items():
        lines.append(f"{old} -> {new}")

    return "\n".join(lines)
