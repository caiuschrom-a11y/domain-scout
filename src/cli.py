"""domain-scout CLI."""

from __future__ import annotations

from pathlib import Path

import click

from . import scoring, sources


@click.group()
def cli() -> None:
    """Daily expiring-domain auction crawler + Qwen brandability scoring."""


@cli.command()
@click.option("--pages", type=int, default=3, show_default=True)
@click.option("--min-brandability", type=float, default=0.6, show_default=True)
@click.option("--max-bid-usd", type=float, default=200.0, show_default=True,
              help="Skip listings whose current bid is above this — outside our value range")
def scan(pages: int, min_brandability: float, max_bid_usd: float) -> None:
    """Crawl GoDaddy expiring auctions; score each; print undervalued picks."""
    listings: list[sources.DomainListing] = []
    for p in range(1, pages + 1):
        listings.extend(sources.godaddy_expiring(page=p))
    click.echo(f"crawled {len(listings)} listings")

    candidates = [
        l for l in listings
        if l.current_bid_usd is None or l.current_bid_usd <= max_bid_usd
    ]
    click.echo(f"{len(candidates)} pass bid filter")

    picks = []
    for l in candidates:
        try:
            s = scoring.score_domain(l.domain)
        except Exception as e:
            click.echo(f"  ERROR scoring {l.domain}: {e}", err=True)
            continue
        if s.brandability < min_brandability:
            continue
        if s.category in {"trademark-risk", "junk"}:
            continue
        margin_low = s.est_retail_low_usd - (l.current_bid_usd or 0)
        if margin_low < 200:
            continue
        picks.append((l, s, margin_low))

    picks.sort(key=lambda x: x[2], reverse=True)
    if not picks:
        click.echo("no undervalued picks today")
        return

    click.echo(f"\n{len(picks)} pick(s):\n")
    for l, s, margin in picks[:20]:
        click.echo(
            f"  {l.domain:30s}  bid=${l.current_bid_usd or 0:6.0f}  "
            f"brand={s.brandability:.2f}  est=${s.est_retail_low_usd:.0f}-${s.est_retail_high_usd:.0f}  "
            f"margin=${margin:+.0f}"
        )
        click.echo(f"    {s.rationale}")


@cli.command(name="score-one")
@click.argument("domain")
def score_one(domain: str) -> None:
    """Score a single domain."""
    s = scoring.score_domain(domain)
    click.echo(f"{s.domain}")
    click.echo(f"  brandability: {s.brandability:.2f}")
    click.echo(f"  category:     {s.category}")
    click.echo(f"  est retail:   ${s.est_retail_low_usd:.0f} - ${s.est_retail_high_usd:.0f}")
    click.echo(f"  rationale:    {s.rationale}")


if __name__ == "__main__":
    cli()
