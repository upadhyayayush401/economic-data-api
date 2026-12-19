"""Pydantic models: what the API accepts and returns."""

from pydantic import BaseModel, ConfigDict, Field


class CountryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str


class IndicatorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    unit: str


class ObservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    country_code: str
    indicator_code: str
    year: int
    value: float


class ObservationCreate(BaseModel):
    country_code: str = Field(min_length=3, max_length=3, examples=["IND"])
    indicator_code: str = Field(min_length=1, max_length=40, examples=["FP.CPI.TOTL.ZG"])
    year: int = Field(ge=1900, le=2100, examples=[2023])
    value: float = Field(examples=[5.65])


class ObservationUpdate(BaseModel):
    value: float


class SeriesPoint(BaseModel):
    year: int
    value: float


class SeriesOut(BaseModel):
    country: CountryOut
    indicator: IndicatorOut
    points: list[SeriesPoint]


class CompareOut(BaseModel):
    indicator: IndicatorOut
    series: dict[str, list[SeriesPoint]]  # keyed by country code


class YearValue(BaseModel):
    year: int
    value: float


class DecadeAverage(BaseModel):
    decade: int
    average: float
    years: int  # how many yearly observations the average is based on


class SummaryOut(BaseModel):
    country: CountryOut
    indicator: IndicatorOut
    start_year: int
    end_year: int
    count: int
    mean: float
    std_dev: float | None  # None when there is only one observation
    highest: YearValue
    lowest: YearValue
    latest: YearValue
    decade_averages: list[DecadeAverage]
