"""dagi_rpa: the library that agent-written RPA scripts import (wiki/design/rpa-scripts.md).

    from dagi_rpa import Ctx, main

    def run(*, ctx: Ctx, order_id: str = "") -> None:
        win = ctx.window(title_re=r"^Orders.*$")
        ...

    if __name__ == "__main__":
        raise SystemExit(main(run, name="my_script"))

Backends (`uiautomation` for desktop windows, `selenium` for Firefox tabs) are imported only
when a script first uses that kind of root.
"""
from dagi_rpa.core import (
    Ambiguous,
    Cancelled,
    Ctx,
    Denied,
    Halt,
    NotFound,
    Root,
    Secret,
    UsageError,
    find_unique,
    is_sensitive,
    main,
    select_matches,
)

__all__ = ["Ambiguous", "Cancelled", "Ctx", "Denied", "Halt", "NotFound", "Root", "Secret", "UsageError",
           "find_unique", "is_sensitive", "main", "select_matches"]
