"""Brandability scoring via Qwen.

Inputs:
  - the domain string
  - optional metadata (age, backlinks, DA, current bid)

Output:
  - brandability score 0-1
  - category (brandable, exact-match, geo, descriptive, hyphen, junk)
  - estimated retail value range
  - reasoning (1-2 sentences)
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

DEFAULT_BASE_URL = "http://localhost:11434/v1"
DEFAULT_MODEL = "qwen3-30b"


@dataclass
class BrandScore:
    domain: str
    brandability: float
    category: str
    est_retail_low_usd: float
    est_retail_high_usd: float
    rationale: str


PROMPT = """You evaluate domain names for brand investment potential.

Output STRICT JSON:
{
  "brandability": 0.0-1.0,
  "category": "brandable|exact-match|geo|descriptive|hyphen|junk|adult|trademark-risk",
  "est_retail_low_usd": number,
  "est_retail_high_usd": number,
  "rationale": "1-2 sentence reasoning"
}

Heuristics:
- Brandable: short (4-9 chars), pronounceable, no hyphens/numbers,
  evokes a meaning even if invented (e.g. "Pipely", "Kindle"). Score 0.7-1.0.
- Exact-match: a real searched phrase ("buyusedcars.com"). Score by
  search volume; 0.5-0.9.
- Geo: city + service. Useful for local businesses. 0.3-0.6.
- Descriptive: long generic ("bestcheaplaptopdeals.com"). Score 0.1-0.3.
- Hyphen / numbers: 0.0-0.2.
- Junk: random characters, gibberish. 0.0.
- Adult: legal but high-risk for typical investors. Score by category; flag.
- Trademark-risk: matches a known brand. ALWAYS flag in rationale.

Estimation:
- Brandable .com: $500-15,000 retail
- Exact-match .com: $1k-50k depending on volume
- Geo .com: $200-3,000
- Descriptive .com: $100-2,000
- Hyphen / numbers: $50-500
"""


@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=4))
def score_domain(domain: str, *, client: OpenAI | None = None) -> BrandScore:
    c = client or OpenAI(base_url=DEFAULT_BASE_URL, api_key="lm-studio")
    resp = c.chat.completions.create(
        model=DEFAULT_MODEL,
        messages=[
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": f"Score this domain: {domain}"},
        ],
        max_tokens=300, temperature=0.1,
        response_format={"type": "json_object"},
    )
    text = (resp.choices[0].message.content or "").strip()
    if text.startswith("```"):
        text = text.strip("`").lstrip("json").strip()
    data = json.loads(text)
    return BrandScore(
        domain=domain,
        brandability=float(data.get("brandability", 0.0)),
        category=str(data.get("category", "junk")),
        est_retail_low_usd=float(data.get("est_retail_low_usd", 0)),
        est_retail_high_usd=float(data.get("est_retail_high_usd", 0)),
        rationale=str(data.get("rationale", ""))[:300],
    )
