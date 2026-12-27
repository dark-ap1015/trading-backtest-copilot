"""Turns a plain-English strategy into a tested result.

parse -> user confirms -> signal code -> sandbox -> look-ahead check -> engine -> review

Claude reads the strategy, writes entry signals and explains finished numbers. It never
calculates a result.
"""


class PipelineError(Exception):
    """Something went wrong. The message is written for the user and safe to show."""
