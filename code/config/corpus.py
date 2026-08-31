"""Canonical 5-URL corpus. Reject any other source at load time."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FundSource:
    fund_id: str
    fund_name: str
    source_url: str


CORPUS: tuple[FundSource, ...] = (
    FundSource(
        fund_id="large_cap",
        fund_name="HDFC Large Cap Fund Direct Growth",
        source_url="https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    ),
    FundSource(
        fund_id="flexi_cap",
        fund_name="HDFC Flexi Cap Fund Direct Growth",
        source_url="https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    ),
    FundSource(
        fund_id="elss",
        fund_name="HDFC ELSS Tax Saver Fund Direct Plan Growth",
        source_url="https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    ),
    FundSource(
        fund_id="small_cap",
        fund_name="HDFC Small Cap Fund Direct Growth",
        source_url="https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth",
    ),
    FundSource(
        fund_id="hybrid",
        fund_name="HDFC Balanced Advantage Fund Direct Growth",
        source_url="https://groww.in/mutual-funds/hdfc-balanced-advantage-fund-direct-growth",
    ),
)

ALLOWED_URLS = frozenset(item.source_url for item in CORPUS)
ALLOWED_FUND_IDS = frozenset(item.fund_id for item in CORPUS)


def assert_allowlisted(source_url: str) -> None:
    if source_url not in ALLOWED_URLS:
        raise ValueError(
            f"Rejected source (not in corpus allowlist): {source_url}"
        )
