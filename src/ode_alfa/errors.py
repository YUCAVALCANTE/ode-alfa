"""Errors of the batch layer.

They describe configuration, schema and I/O problems, never the data: messages carry file
positions and column names, not identifier values. Invalid identifiers are *results*
(``reason``), not exceptions.
"""

from __future__ import annotations


class BatchError(Exception):
    """Base class: the run could not be completed."""

    code = "BATCH_ERROR"


class ConfigurationError(BatchError):
    """Invalid options (unknown kind, missing column, bad delimiter...)."""

    code = "CONFIGURATION_ERROR"


class InputError(BatchError):
    """The input file is unreadable or malformed (missing/duplicated header, ragged row...)."""

    code = "INPUT_ERROR"


class SchemaError(BatchError):
    """The column type would lose information (e.g. a numeric Parquet column)."""

    code = "SCHEMA_ERROR"


class MissingDependencyError(BatchError):
    """An optional extra is required (e.g. ``pip install "ode-alfa[parquet]"``)."""

    code = "MISSING_DEPENDENCY"
