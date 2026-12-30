"""Replay the two logical-time examples shown in the FIFO v4 review cut."""

import json
from collections import deque


def replay(service_seconds: int) -> dict[str, int]:
    queue = deque()
    started = {}
    for tick in range(service_seconds + 1):
        if tick == 0:
            queue.append(1)
        if tick == 1:
            queue.append(2)
        if queue and (1 not in started or tick == service_seconds):
            started[queue.popleft()] = tick
    return {"arrival": 1, "start": started[2], "wait": started[2] - 1}


if __name__ == "__main__":
    print(json.dumps([replay(4), replay(6)]))
