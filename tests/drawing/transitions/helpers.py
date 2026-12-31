"""Helpers shared by the tests of the transitions."""


def middle(frame):
    columns = [x for row in frame for x, v in enumerate(row) if v]
    return sum(columns) / len(columns)
