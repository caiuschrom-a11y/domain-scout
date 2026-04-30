"""Sources of expiring/auction domain feeds.

Production sources (require accounts/keys):
  - GoDaddy auctions (auctions.godaddy.com — public listing pages)
  - NameJet (premium, requires login)
  - DropCatch (snapnames family, requires account)
  - Sedo expiring (sedo.com/expired-domains)

v0 ships parsers for the public listings; account-gated sources are
documented stubs the operator wires for their preferred broker.
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx
from selectolax.parser import HTMLParser
from tenacity import retry, stop_after_attempt, wait_exponential

USER_AGENT = "domain-scout/0.1 (research)"


@dataclass
class DomainListing:
    domain: str
    auction_source: str           # e.g. "godaddy", "namejet"
    end_time: str | None
    current_bid_usd: float | None
    age_years: int | None = None
    backlinks: int | None = None
    domain_authority: int | None = None
    detail_url: str | None = None


@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=4))
def godaddy_expiring(*, page: int = 1) -> list[DomainListing]:
    """Pull a page of GoDaddy expiring domains. Public listing.

    The actual GoDaddy auction page has CSRF + rate-limiting that breaks
    plain httpx; production should use Playwright or their official
    API (when on the seller program). v0 provides the schema; operator
    wires the real fetch.
    """
    url = f"https://auctions.godaddy.com/trpItemListing.aspx?paginate={page}&ci=68228"
    listings: list[DomainListing] = []
    try:
        with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=20.0) as c:
            r = c.get(url)
            if r.status_code != 200:
                return listings
            tree = HTMLParser(r.text)
            for row in tree.css("tr.trpListingItem"):
                domain_el = row.css_first(".domainName")
                if not domain_el:
                    continue
                bid_el = row.css_first(".price")
                listings.append(DomainListing(
                    domain=domain_el.text(strip=True),
                    auction_source="godaddy",
                    end_time=row.css_first(".timeleft").text(strip=True) if row.css_first(".timeleft") else None,
                    current_bid_usd=_parse_bid(bid_el.text(strip=True)) if bid_el else None,
                    detail_url=domain_el.attributes.get("href"),
                ))
    except httpx.HTTPError:
        pass
    return listings


def _parse_bid(text: str) -> float | None:
    digits = "".join(c for c in text if c.isdigit() or c == ".")
    try:
        return float(digits) if digits else None
    except ValueError:
        return None
