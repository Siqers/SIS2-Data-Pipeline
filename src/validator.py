"""Validate Olympic medal rows and optional World Bank indicators."""
import numpy as np
import pandas as pd
import pandera.pandas as pa

from src.api_client import INDICATORS, MEDALS


def numeric_value(value):
    if value is None:
        return np.nan
    if type(value) in (int, float):
        try:
            return float(value)
        except OverflowError:
            return np.inf
    return np.inf


def prepare(records):
    # Validate the JSON types before pandas can coerce them.
    data = pd.DataFrame(index=range(len(records)))
    for column in ("team", "economy_code"):
        data[column] = pd.Series(
            [value if isinstance(value := row.get(column), str) else
             None if value is None else "" for row in records],
            dtype="string",
        )
    for column in (*MEDALS, *INDICATORS):
        data[column] = pd.Series([numeric_value(row.get(column)) for row in records], dtype=float)
    return data


def validate(data):
    schema = pa.DataFrameSchema(
        {
            "team": pa.Column("string", pa.Check.str_matches(r"^\S.*$")),
            "economy_code": pa.Column("string", pa.Check.str_matches(r"^[A-Z]{3}$"), nullable=True),
            **{name: pa.Column(float, [pa.Check.in_range(0, 1000), pa.Check(lambda s: s.eq(np.floor(s)))])
               for name in MEDALS},
            **{name: pa.Column(float, [pa.Check(np.isfinite), pa.Check.gt(0)], nullable=True)
               for name in INDICATORS},
        },
        checks=pa.Check(
            lambda frame: frame["total"].eq(frame["gold"] + frame["silver"] + frame["bronze"])
            & frame["total"].gt(0),
            error="total must equal the sum of the three medal counts and be positive",
        ),
        strict=True,
    )
    try:
        return schema.validate(data, lazy=True), pd.DataFrame(
            columns=["schema_context", "column", "check", "check_number", "failure_case", "index"]
        )
    except pa.errors.SchemaErrors as error:
        failures = error.failure_cases.copy()
        if failures["index"].isna().any():
            raise RuntimeError(f"Validation failed at schema level: {error}") from error
        return data.drop(index=failures["index"].unique()), failures


def make_test_records(example):
    return [
        {**example, "team": ""},
        {**example, "population": -1},
        {**example, "total": example["total"] + 1},
    ]
