"""Routing rules shared by the nodes that choose a line or a queue for each
arriving customer (Router now, MultiQueue later).

The functions work on plain lists (lengths, idle flags, candidate indices) and
a numpy random generator, so they know nothing about the nodes themselves.
Ties are always broken at random with that generator.
"""


def pick(candidates, rng):
    """One of the candidate indices, uniformly at random. A single candidate
    draws no random number, so adding a policy never shifts the stream of
    the cases where there is no choice to make."""
    if len(candidates) == 1:
        return candidates[0]
    return candidates[int(rng.integers(len(candidates)))]


def join_shortest(lengths, rng, candidates=None):
    """JSQ: the candidate with the fewest customers; ties at random.
    candidates: the indices allowed (default: all)."""
    if candidates is None:
        candidates = range(len(lengths))
    candidates = list(candidates)
    shortest = min(lengths[i] for i in candidates)
    return pick([i for i in candidates if lengths[i] == shortest], rng)


def join_idle(idle, lengths, rng, fallback="jsq", candidates=None):
    """JIQ: a candidate with an idle server and nobody waiting, at random.
    None: fallback "jsq" (the shortest candidate) or "random" (any candidate,
    the textbook rule)."""
    if candidates is None:
        candidates = range(len(idle))
    candidates = list(candidates)
    idle_ones = [i for i in candidates if idle[i]]
    if idle_ones:
        return pick(idle_ones, rng)
    if fallback == "jsq":
        return join_shortest(lengths, rng, candidates)
    return pick(candidates, rng)


def sample_lines(n, d, rng):
    """JSQ(d): d different indices among 0 .. n-1, drawn uniformly. With d = n
    every index is kept and no random number is drawn, so JSQ(n) gives
    exactly the same run as JSQ with the same seed."""
    if d >= n:
        return list(range(n))
    return sorted(int(i) for i in rng.choice(n, size=d, replace=False))
