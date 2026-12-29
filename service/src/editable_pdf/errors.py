"""What can go wrong, in words that may be shown to a person."""


class Refused(Exception):
    """The file or a setting cannot be used; the message says why."""
