from run_agent import WINDOW, summarize


def seen_lines(log):
    seen = {}
    for f, ranges in summarize(log)["lines_seen"].items():
        nums = set()
        for r in ranges:
            a, _, b = r.partition("-")
            nums.update(range(int(a), int(b or a) + 1))
        seen[f] = nums
    return seen


def split_seen(points, log):
    seen = seen_lines(log)
    unexplored, explored = [], []
    for point in points:


        hit = any(k["start"] - WINDOW <= n <= k["end"] + WINDOW for k in point["key_lines"]
                  for n in seen.get(k["file"], ()))
        (explored if hit else unexplored).append(point)
    return unexplored, explored, len(seen)
