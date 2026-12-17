"""Close a process and everything it started."""

from __future__ import annotations

import psutil

_GRACE_SECONDS = 3.0


def terminate_process_tree(pid: int, expected_create_time: float | None = None) -> str:
    """Terminate a process tree, then kill whatever is left.

    When expected_create_time is given and the process with that PID started at
    a different time, the PID was reused and nothing is touched. Returns an
    error description, or an empty string on success.
    """
    try:
        process = psutil.Process(pid)
        if (
            expected_create_time is not None
            and abs(process.create_time() - expected_create_time) > 0.01
        ):
            return ""
        tree = [process] + process.children(recursive=True)
    except psutil.NoSuchProcess:
        return ""
    except (psutil.Error, OSError) as exc:
        return f"{type(exc).__name__}: {exc}"

    for member in tree:
        try:
            member.terminate()
        except psutil.NoSuchProcess:
            pass
        except (psutil.Error, OSError) as exc:
            return f"{type(exc).__name__}: {exc}"

    _, alive = psutil.wait_procs(tree, timeout=_GRACE_SECONDS)
    for member in alive:
        try:
            member.kill()
        except psutil.NoSuchProcess:
            pass
        except (psutil.Error, OSError) as exc:
            return f"{type(exc).__name__}: {exc}"
    return ""
