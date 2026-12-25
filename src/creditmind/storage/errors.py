class StorageError(Exception):
    """The database could not be reached or refused the operation."""


class Refused(Exception):
    """A rule, not a fault, stopped the operation."""
