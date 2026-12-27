"""Futures price data: download, check, store and load 1-minute bars."""


class DataError(Exception):
    """A data problem the person running the command can act on."""
