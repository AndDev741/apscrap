"""The shape of every /api answer, and the OpenAPI file made from it.

The handlers build their JSON from SQL rows and do not return these models, so
nothing here runs while the app answers: a wrong model gives a wrong document
and never a broken page. A new column in a query needs a line here too.

    python -m apscrap.apidoc > openapi.json

CI runs that inside the image and fails when the committed file differs.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel

Mode = Literal["rent", "sale"]
Kind = Literal["listing", "car"]
Slot = Literal["a", "b"]
Vote = Literal["gosto", "talvez", "nao"]
Day = dt.date
When = dt.datetime

PriceStep = Annotated[list[str | float], Field(min_length=2, max_length=2, description="[day, price]")]
Votes = Annotated[dict[str, Vote] | None, Field(description="Vote of each person, by slot (a, b)")]
Commute = Annotated[dict[str, int] | None, Field(
    description="Minutes to each workplace, by slot and mode: a_transit, a_car, b_transit, b_car. "
                "Null when the advert has no exact or parish position")]


class Doc(BaseModel):
    model_config = ConfigDict(extra="ignore")


# -- answers every route can give --------------------------------------------------

class Ok(Doc):
    ok: Literal[True]


class Created(Doc):
    id: int


class Refused(Doc):
    """The request was refused by a handler."""
    detail: str


class NotAllowed(Doc):
    """Cloudflare Access did not identify a person, or the body is not JSON."""
    error: str


class InvalidParameter(Doc):
    """A path or query parameter has the wrong type."""
    detail: list[dict[str, Any]]


# -- who and settings --------------------------------------------------------------

class User(Doc):
    id: int
    slot: Slot
    email: str | None
    name: str


class Me(User):
    created_at: When


class PropertyCriteria(Doc):
    mode: Mode
    max_price: float | None
    typologies: list[str]
    councils: list[str]
    max_commute: int | None
    commute_mode: Literal["transit", "car"]


class CarCriteria(Doc):
    max_price: float | None
    min_year: int | None
    max_km: int | None
    body_types: list[str]
    fuels: list[str]
    automatic: bool
    min_seats: int | None
    isofix: bool
    km_per_year: float
    insurance_eur: float | None
    electricity_eur_kwh: float


class AgentLimits(Doc):
    budget_eur: float
    price_in_eur_mtok: float
    price_out_eur_mtok: float


class TelegramChats(Doc):
    chat_a: str | int | None
    chat_b: str | int | None


class ZoneAlert(Doc):
    drop_pct: float
    weeks: int


class CatalogModel(Doc):
    model: str
    model_slug: str
    n: int | None = Field(description="Adverts on Standvirtual when the catalogue was read")


class CatalogMake(Doc):
    make: str
    make_slug: str
    n: int | None
    models: list[CatalogModel]


class CarCatalog(Doc):
    makes: list[CatalogMake] = []
    fetched_at: str | None = None
    attempted_at: str | None = None


class FuelPrices(Doc):
    gasolina: float
    gasoleo: float
    gpl: float
    date: str | None = None


class Settings(Doc):
    property_criteria: PropertyCriteria
    car_criteria: CarCriteria
    agent: AgentLimits
    telegram: TelegramChats
    zone_alert: ZoneAlert
    car_segments: dict[str, dict[str, int]] | None = Field(
        None, description="Body types seen per followed model id")
    car_catalog: CarCatalog | None = None
    fuel_prices: FuelPrices | None = None
    market_agg_version: int | None = None


class SettingBody(RootModel[PropertyCriteria | CarCriteria | AgentLimits | TelegramChats | ZoneAlert]):
    """The object of the key in the path. Fields left out keep their default."""


class CommuteTarget(Doc):
    id: int
    slot: Slot
    mode: Literal["transit", "car"]
    label: str
    lat: float | None
    lon: float | None
    loaded_at: When | None
    stale: bool = Field(description="The workplace moved after this grid was computed")


class CommuteDestination(CommuteTarget):
    cells: int


class MeAnswer(Doc):
    user: Me
    users: dict[str, User] = Field(description="By slot")
    settings: Settings
    updated_at: When | None = Field(description="End of the last crawl that finished well")
    commute: list[CommuteDestination]


class UserBody(Doc):
    name: str = Field(max_length=40)
    email: str | None = Field(None, description="Left as it is when empty")


class WorkplaceBody(Doc):
    label: str | None = Field(None, max_length=40)
    lat: float = Field(gt=38.4, lt=39.2)
    lon: float = Field(gt=-9.6, lt=-8.7)


# -- property dashboard -------------------------------------------------------------

class MarketEvent(Doc):
    kind: Literal["up", "down", "new"]
    texto: str
    when: When
    listing_id: int | None = None


class Overview(Doc):
    mode: Mode
    councils: list[str]
    median_ppm: float | None = Field(description="Median €/m² of the flats")
    active: int
    new_7d: int
    drops_7d: int
    drops_saved: int = Field(description="Of those drops, how many are on the shortlist")
    saved: int
    agree: int = Field(description="Saved adverts both people like")
    events: list[MarketEvent]


GoneReason = Annotated[Literal["missing", "relisted", "removed", "rented"] | None, Field(
    description="missing: not in the crawl any more. relisted: a newer advert reposts it. "
                "removed: its page answers 404 or 410. rented: the portal says so")]


class Departure(Doc):
    id: int
    source: str
    url: str
    council: str
    parish: str | None
    typology: str | None
    property_type: str | None
    area_sqm: float | None
    thumbnail_url: str | None
    gone_at: When
    gone_reason: GoneReason
    price_eur: float
    title: str | None
    days: int | None = Field(description="Days on the market, null when the start is unknown")
    discount_pct: float | None
    agency_name: str | None
    is_private_owner: bool | None


class DepartureBand(Doc):
    band: str
    from_pct: int | None
    to_pct: int | None
    n: int
    median_days: int | None = Field(description="Null under min_n adverts")


class Departures(Doc):
    mode: Mode
    window_days: int
    recent_days: int
    n: int
    n_recent: int
    reasons: dict[str, int]
    bands: list[DepartureBand]
    min_n: int
    recent: list[Departure]


class Spark(Doc):
    source: Literal["apscrap", "ine"]
    points: list[PriceStep]


class IneLatest(Doc):
    value: float
    period_end: Day


class Zone(Doc):
    council: str
    parish: str
    short: str
    col: int | None
    row: int | None
    median_ppm: float | None
    n: int
    other_median_ppm: float | None = Field(description="The same median for the other mode")
    other_n: int
    change_3m: float | None
    change_6m: float | None
    change_12m: float | None
    change_12m_source: Literal["apscrap", "ine"] | None
    gross_yield: float | None = Field(description="A year of rent as % of the sale price")
    median_days: int | None
    new_7d: int
    ine_latest: IneLatest | None
    spark: Spark
    reading: str


class Zones(Doc):
    mode: Mode
    zones: list[Zone]
    history_days: int
    min_n: int


# -- listings -------------------------------------------------------------------------

class AlsoOn(Doc):
    id: int
    source: str
    url: str
    price: float | None


class ListingCard(Doc):
    id: int
    url: str
    title: str | None
    typology: str | None
    property_type: str | None
    area_sqm: float | None
    price_eur: float
    price_per_sqm: float | None
    council: str | None
    parish: str | None
    thumbnail_url: str | None
    image_urls: list[str] | None
    extras: list[str] | None
    peer_level: Literal["parish", "council", "council_any"] | None = Field(
        description="Which neighbours the medians come from")
    peer_n: int | None
    peer_med_ppm: float | None
    peer_med_price: float | None
    discount_pct: float | None = Field(description="Under the neighbours' median €/m², positive is cheaper")
    price_discount_pct: float | None
    deal_score: float | None
    n_drops: int | None
    max_price: float | None
    first_price: float | None
    last_drop_on: Day | None
    price_path: list[PriceStep] | None
    days_on_market: int | None
    chain_days_on_market: int | None = Field(description="Counts from the first of its reposts")
    n_relists: int | None
    root_id: int
    first_seen_at: When
    listed_at: When | None
    is_temporary: bool | None
    is_private_owner: bool | None
    agency_name: str | None
    geo_lat: float | None
    geo_lon: float | None
    geo_precision: Literal["exact", "parish", "council"] | None
    floor: str | None
    energy_cert: str | None
    build_year: int | None
    deposit_eur: float | None
    source: str
    is_midstay: bool | None
    is_reserved: bool | None
    also_on: list[AlsoOn]
    commute: Commute
    votes: Votes
    saved: bool
    n_notes: int


class ZoneCount(Doc):
    council: str
    parish: str | None
    n: int


class Facets(Doc):
    zones: list[ZoneCount]
    totals: dict[str, int] = Field(description="By mode")
    midstay: int
    sources: dict[str, int]


class ListingPage(Doc):
    total: int
    items: list[ListingCard]
    facets: Facets


class Listing(Doc):
    """One row of v_listing_current: an advert with its latest price."""
    id: int
    source: str
    external_id: str
    url: str
    transaction_type: Mode | None
    property_type: str | None
    typology: str | None
    typology_inferred: bool | None
    rooms_total: int | None
    area_sqm: float | None
    floor: str | None
    district: str | None
    council: str | None
    parish: str | None
    neighborhood: str | None
    latitude: float | None
    longitude: float | None
    build_year: int | None
    energy_cert: str | None
    condition: str | None
    deposit_eur: float | None
    is_private_owner: bool | None
    agency_name: str | None
    thumbnail_url: str | None
    extras: list[str] | None
    image_urls: list[str] | None
    relist_of: int | None
    price_eur: float | None
    price_per_sqm: float | None
    title: str | None
    listed_at: When | None
    first_seen_at: When
    last_seen_at: When
    price_observed_at: When | None
    is_active: bool | None
    days_on_market: int | None
    is_plausible: bool | None
    is_junk: bool | None
    is_temporary: bool | None
    geo_lat: float | None
    geo_lon: float | None
    geo_precision: Literal["exact", "parish", "council"] | None
    commute_min: int | None
    first_price: float | None
    max_price: float | None
    n_drops: int | None
    n_rises: int | None
    last_drop_on: Day | None
    price_path: list[PriceStep] | None
    root_id: int
    n_relists: int | None
    chain_days_on_market: int | None
    is_backlog: bool | None = Field(description="Already online on the first night its portal was read")
    is_midstay: bool | None
    gone_at: When | None
    gone_reason: GoneReason
    is_reserved: bool | None
    dup_of: int | None
    description: str | None
    days_to_gone: int | None
    commute: Commute
    votes: Votes
    peer_level: Literal["parish", "council", "council_any"] | None
    peer_n: int | None
    peer_med_ppm: float | None
    discount_pct: float | None
    deal_score: float | None


class Note(Doc):
    id: int
    item_id: int
    body: str
    checklist: dict[str, Any]
    visited_on: Day | None
    created_at: When
    updated_at: When
    slot: Slot | None
    name: str | None
    photos: list[int] = Field(description="Ids for /api/photos/{photo_id}")


class ChainStep(Doc):
    id: int
    url: str
    first_seen_at: When
    last_seen_at: When
    listed_at: When | None
    agency_name: str | None
    last_price: float | None


class InePoint(Doc):
    indicator: str
    period_end: Day
    value: float


class ListingDetail(Listing):
    saved: bool
    peer_med_price: float | None
    price_discount_pct: float | None
    also_on: list[AlsoOn]
    chain: list[ChainStep] = Field(description="Every time this home was posted, oldest first")
    ine: list[InePoint]
    notes: list[Note]


class SavedListing(Listing):
    saved_id: int = Field(description="The advert that was saved, older than id when it was reposted")
    added_at: When
    added_by: int | None
    n_notes: int


class CommuteGridTarget(CommuteTarget):
    step_lat: float | None
    step_lon: float | None
    departure: When | None


class CommuteGrid(Doc):
    dest: CommuteGridTarget
    cells: list[Annotated[list[int], Field(min_length=3, max_length=3)]] = Field(
        description="[lat_idx, lon_idx, minutes], up to 60 minutes")


GeoPoint = Annotated[list[Any], Field(
    min_length=7, max_length=7, description="[id, lat, lon, price, deal score, typology, geo precision]")]


# -- votes, shortlist, notes, searches ---------------------------------------------------

class VoteBody(Doc):
    kind: Kind
    item_id: int
    vote: Vote | None = Field(description="Null takes the vote back. A vote also saves the item")


class ShortlistBody(Doc):
    kind: Kind
    item_id: int
    saved: bool


class NoteText(Doc):
    body: str | None = Field(None, max_length=5000)
    checklist: dict[str, Any] | None = None
    visited_on: Day | None = None


class NoteBody(NoteText):
    kind: Kind
    item_id: int


class PhotoBody(Doc):
    file: str = Field(json_schema_extra={"contentMediaType": "application/octet-stream"},
                      description="Any image Pillow can read, up to 15 MB")


class SavedSearch(Doc):
    id: int
    kind: Kind
    name: str
    filters: dict[str, Any]
    created_at: When
    slot: Slot | None
    owner: str | None


class SearchBody(Doc):
    kind: Kind
    name: str | None = Field(None, max_length=80)
    filters: dict[str, Any] | None = None


class DiaryWeek(Doc):
    week_start: Day
    facts: dict[str, Any] = Field(description="The numbers of the week, with Portuguese keys")
    prose: str | None
    created_at: When


# -- cars ----------------------------------------------------------------------------------

Rating = Annotated[Literal["bom", "justo", "acima"] | None, Field(
    description="bom: 5% or more under its peers. acima: 5% or more over")]


class CostPart(Doc):
    key: Literal["desvalorizacao", "energia", "seguro", "manutencao", "iuc"]
    nome: str
    eur: int


class CostOfOwning(Doc):
    """Five years of owning a car."""
    parts: list[CostPart]
    total: int
    per_month: int
    per_km: float
    value_end: int
    retention_5y: float
    iuc_year: float
    km_per_year: float
    estimates: list[str] = Field(description="What was assumed because the advert does not say")


class CarCard(Doc):
    id: int
    url: str
    title: str | None
    make: str | None
    model: str | None
    version: str | None
    year: int | None
    km: int | None
    fuel: str | None
    gearbox: str | None
    body_type: str | None
    engine_cc: int | None
    power_hp: int | None
    co2_gkm: int | None
    seats: int | None
    location: str | None
    thumbnail_url: str | None
    image_urls: list[str] | None
    is_private_seller: bool | None
    model_id: int | None
    model_label: str | None
    price_eur: float | None
    age_years: float | None
    days_listed: int | None
    first_seen_at: When
    first_registration: Day | None
    peer_n: int | None
    peer_med_price: float | None
    peer_level: str | None
    discount_pct: float | None
    rating: Rating
    votes: Votes
    saved: bool
    n_notes: int


class ModelLabel(Doc):
    id: int
    label: str


class CarPage(Doc):
    total: int
    items: list[CarCard]
    models: list[ModelLabel]


class SavedCar(CarCard):
    tco: CostOfOwning


class Shortlist(Doc):
    listings: list[SavedListing]
    cars: list[SavedCar]


class CarPrice(Doc):
    observed_date: Day
    price_eur: float | None


class CarDetail(SavedCar):
    history: list[CarPrice]
    notes: list[Note]


class NotFound(Doc):
    """Cars answer 200 with this when the id is unknown."""
    error: str


class AgePrice(Doc):
    age: int
    median_price: int
    n: int


class CurvePoint(Doc):
    age: int
    price: int
    yearly_drop: float | None


class Quadratic(Doc):
    a: float
    b: float
    c: float


class Depreciation(Doc):
    """With fewer than min_n priced cars, enough is false and the curve is left out."""
    enough: bool
    model_id: int
    n: int
    max_age: int
    min_n: int | None = None
    reason: str | None = None
    label: str | None = None
    points: list[AgePrice] | None = None
    thin: list[AgePrice] | None = Field(None, description="Ages with too few cars to count")
    p0: int | None = None
    k: float | None = Field(None, description="Share of the value lost each year")
    retention_3y: float | None = None
    retention_5y: float | None = None
    quad: Quadratic | None = None
    curve_shape: Literal["quadratica", "exponencial"] | None = None
    curve: list[CurvePoint] | None = None
    sweet_spot_age: int | None = None
    sweet_spot_drop: float | None = None
    body_type: str | None = None
    segment_k: float | None = None
    segment_models: int | None = None


class CarModel(Doc):
    id: int
    label: str
    make: str
    model: str
    last_fetched_at: When | None
    followed_at: When
    n: int
    med_price: float | None
    med_age: float | None
    med_km: float | None
    fuel: str | None
    body: str | None
    depreciation: Depreciation
    tco: CostOfOwning | None


class CarModelDetail(CarModel):
    deals: list[CarCard]


class CarKpi(Doc):
    avg_price: int | None
    listings: int
    avg_age: float | None
    avg_km: int | None
    sweet_spot_age: float | None
    best_model: str | None


class CarsOverview(Doc):
    models: list[CarModel]
    kpi: CarKpi
    criteria: CarCriteria


class FollowBody(Doc):
    make_slug: str
    model_slug: str


class FollowedModel(Doc):
    id: int
    make: str
    model: str
    label: str
    make_slug: str | None
    model_slug: str | None
    followed_by: int | None
    followed_at: When
    last_fetched_at: When | None
    active: bool


class Started(Doc):
    started: bool = Field(description="False when a refresh of this model is already running")


class AddCarBody(Doc):
    url: str = Field(description="An advert on www.standvirtual.com")


# -- the agent -------------------------------------------------------------------------------

class AskBody(Doc):
    message: str
    conversation: str | None = Field(None, description="Null starts a new one")


class ChartLine(Doc):
    rotulo: str
    valor: float


class Chart(Doc):
    titulo: str
    linhas: list[ChartLine]
    unidade: str
    fonte: str
    link: str | None = None


class AgentUsage(Doc):
    prompt_tokens: int
    completion_tokens: int
    cost_eur: float


class AgentAnswer(Doc):
    conversation: str | None
    answer: str
    chart: Chart | None = Field(description="As the model wrote it")
    sources: list[str]
    usage: AgentUsage | None = None


class DataDates(Doc):
    listings: When | None
    ine: When | None
    aggregates: Day | None
    cars: When | None


class AgentStatus(Doc):
    configured: bool
    budget_eur: float
    spent_eur: float
    sources: DataDates
    diary: DiaryWeek | None


class AgentMessage(Doc):
    role: Literal["user", "answer"]
    content: dict[str, Any] = Field(description="text, and on an answer also chart and sources")
    created_at: When
    slot: Slot | None


# -- query parameters read by hand -------------------------------------------------------------

def _q(name: str, schema: dict, description: str | None = None) -> dict:
    return {"name": name, "in": "query", "required": False, "schema": schema,
            **({"description": description} if description else {})}


_FLAG = {"type": "string", "enum": ["1", "true"]}
_LIST = {"type": "string"}

LISTING_FILTERS = [
    _q("mode", {"type": "string", "enum": ["rent", "sale"], "default": "rent"}),
    _q("council", {"type": "string"}),
    _q("parish", {"type": "string"}),
    _q("property_type", {"type": "string"}),
    _q("typologies", _LIST, "Comma separated. T4+ covers T4 to T6"),
    _q("price_min", {"type": "number"}),
    _q("price_max", {"type": "number"}),
    _q("area_min", {"type": "number"}),
    _q("extras", _LIST, "Comma separated, the advert needs all of them"),
    _q("below", _FLAG, "Only adverts under their neighbours' median"),
    _q("drops", _FLAG, "Only adverts that dropped their price"),
    _q("new_days", {"type": "integer"}, "First seen in the last n days"),
    _q("max_commute", {"type": "integer"}, "Minutes"),
    _q("commute_who", {"type": "string", "enum": ["a", "b", "both"], "default": "both"}),
    _q("commute_mode", {"type": "string", "enum": ["transit", "car"], "default": "transit"}),
    _q("ids", _LIST, "Comma separated ids"),
    _q("midstay", _FLAG, "Include the platforms that let by the month"),
    _q("sources", _LIST, "Comma separated portals"),
]
LISTING_SORT = _q("sort", {"type": "string", "default": "recent", "enum": [
    "recent", "discount", "price_asc", "price_desc", "ppm_asc", "commute", "drops"]})
CAR_FILTERS = [
    _q("body", {"type": "string", "enum": ["citadino", "suv", "carrinha", "eletrico"]}),
    _q("fuel", {"type": "string"}),
    _q("year_min", {"type": "integer"}),
    _q("km_max", {"type": "integer"}),
    _q("price_max", {"type": "number"}),
    _q("automatic", _FLAG),
    _q("good", _FLAG, "Only cars rated bom"),
    _q("model_id", {"type": "integer"}),
    _q("ids", _LIST, "Comma separated ids"),
    _q("sort", {"type": "string", "default": "discount", "enum": [
        "discount", "price_asc", "price_desc", "km_asc", "recent", "new"]}),
]


# -- the document --------------------------------------------------------------------------------

BODIES: dict[str, type[BaseModel]] = {}


def answers(model: Any, *, body: type[BaseModel] | None = None, query: list[dict] | None = None,
            refuses: tuple[int, ...] = ()) -> dict:
    """Keyword arguments for @app.get and friends. They only describe the
    route: FastAPI neither checks a body nor filters an answer with them."""
    responses: dict[int | str, dict] = {200: {"model": model}}
    for status in refuses:
        responses[status] = {"model": Refused, "description": "Refused"}
    extra: dict[str, Any] = {}
    if body is not None:
        BODIES[body.__name__] = body
        responses[400] = {"model": Refused | NotAllowed, "description": "The body is not JSON, or a value is refused"}
        extra["requestBody"] = {"required": True, "content": {
            "application/json": {"schema": {"$ref": f"#/components/schemas/{body.__name__}"}}}}
    if query:
        extra["parameters"] = query
    return {"responses": responses, **({"openapi_extra": extra} if extra else {})}


class _Asked(dict):
    """A query string that notes which parameters the code looks for."""

    def __init__(self):
        super().__init__()
        self.names: set[str] = set()

    def get(self, key, default=None):
        self.names.add(key)
        return super().get(key, default)


def _check_filters() -> None:
    """The filters are read by hand, so the lists above are checked against
    what the code asks the query string for."""
    from types import SimpleNamespace

    from . import carsapi, web

    homes, cars = _Asked(), _Asked()
    web._filters_from(SimpleNamespace(query_params=homes))
    carsapi._where(cars, {})
    for label, asked, listed in (("LISTING_FILTERS", homes.names, [*LISTING_FILTERS, LISTING_SORT]),
                                 ("CAR_FILTERS", cars.names | {"sort"}, CAR_FILTERS)):
        apart = asked ^ {q["name"] for q in listed}
        if apart:
            raise SystemExit(f"{label} and the code disagree about: {', '.join(sorted(apart))}")


def spec() -> dict:
    """The OpenAPI document of the running code."""
    from fastapi.openapi.utils import get_openapi
    from fastapi.routing import APIRoute
    from pydantic.json_schema import models_json_schema

    from . import web

    _check_filters()
    routes = [r for r in web.app.routes if isinstance(r, APIRoute) and r.path.startswith("/api/")]
    missing = [r.path for r in routes if 200 not in r.responses]
    if missing:
        raise SystemExit(f"no documented answer: {', '.join(missing)}. Add **answers(...) to the route")
    doc = get_openapi(title="apScrap", version="1", routes=routes, description=(
        "Homes and cars for two people: adverts with their price history, zone medians, votes and notes, "
        "the cost of owning a car, and an assistant that answers from the same data."))

    _, bodies = models_json_schema([(m, "validation") for m in BODIES.values()],
                                   ref_template="#/components/schemas/{model}")
    schemas = doc["components"]["schemas"] | bodies.get("$defs", {})
    for name in [n for n in schemas if n in ("HTTPValidationError", "ValidationError")]:
        del schemas[name]
    schemas["InvalidParameter"] = InvalidParameter.model_json_schema()
    schemas["PhotoUpload"] = PhotoBody.model_json_schema()
    for name in [n for n in schemas if n.startswith("Body_")]:
        del schemas[name]
    doc["components"] = {"schemas": dict(sorted(schemas.items())), "securitySchemes": {
        "access": {"type": "apiKey", "in": "header", "name": "Cf-Access-Jwt-Assertion",
                   "description": "The signed token Cloudflare Access adds to every request it lets through"},
        "accessCookie": {"type": "apiKey", "in": "cookie", "name": "CF_Authorization",
                         "description": "The same token as the browser holds it"}}}

    protected = {(r.path, m.lower()) for r in routes for m in r.methods
                 if any(d.call is web.current_user for d in r.dependant.dependencies)}
    for path, item in doc["paths"].items():
        for method, op in item.items():
            op["tags"] = [_tag(path)]
            op["operationId"] = op["operationId"].split("_api_")[0]
            if "422" in op["responses"]:
                op["responses"]["422"] = _response("InvalidParameter", "A parameter has the wrong type")
            if (path, method) not in protected:
                continue
            op["security"] = [{"access": []}, {"accessCookie": []}]
            op["responses"]["401"] = _response("NotAllowed", "No valid Access token")
            op["responses"]["403"] = _response("NotAllowed", "A third person signed in")
            op["responses"]["503"] = _response("NotAllowed", "Access is not configured")
            op["responses"] = dict(sorted(op["responses"].items()))
    upload = doc["paths"]["/api/notes/{note_id}/photos"]["post"]["requestBody"]["content"]
    upload["multipart/form-data"]["schema"] = {"$ref": "#/components/schemas/PhotoUpload"}
    photo = doc["paths"]["/api/photos/{photo_id}"]["get"]["responses"]["200"]
    photo["content"] = {"image/jpeg": {}}
    return doc


def _response(model: str, description: str) -> dict:
    return {"description": description, "content": {
        "application/json": {"schema": {"$ref": f"#/components/schemas/{model}"}}}}


def _tag(path: str) -> str:
    head = path.split("/")[2]
    if head in ("health", "me", "settings", "users", "workplace"):
        return "settings"
    if head in ("car", "cars", "carcost"):
        return "cars"
    if head in ("vote", "shortlist", "notes", "photos", "searches"):
        return "decisions"
    return "agent" if head == "agent" else "homes"


if __name__ == "__main__":
    json.dump(spec(), sys.stdout, indent=2, ensure_ascii=False)
    print()
