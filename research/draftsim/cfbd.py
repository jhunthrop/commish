"""THE COLLEGE FOOTBALL DATA API (Lane 311): one draft's picks, each with its pre-draft ranking.

`GET https://api.collegefootballdata.com/draft/picks?year=<y>` with the founder's bearer key
(`CFBD_API_KEY`). The free tier allows tens of thousands of calls; an ingest makes one per draft year. The
coming class is not listed before its draft (SOURCES.md), so this is board history, not the current board.
"""

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from http import HTTPStatus
from typing import Final

from research.errors import ConfigurationError, ResearchError
from research.pipeline.http import Fetcher

CFBD_BASE_URL: Final = "https://api.collegefootballdata.com"
CFBD_KEY_VARIABLE: Final = "CFBD_API_KEY"

type CfbdPick = Mapping[str, object]


class CfbdError(ResearchError):
    pass


def cfbd_api_key(environ: Mapping[str, str] | None = None) -> str:
    """The key from the environment; missing or blank fails before any request."""
    key = (os.environ if environ is None else environ).get(CFBD_KEY_VARIABLE, "").strip()
    if not key:
        raise ConfigurationError(f"{CFBD_KEY_VARIABLE} is not set: the College Football Data ingest needs the key.")
    return key


@dataclass(frozen=True)
class CfbdClient:
    fetcher: Fetcher
    api_key: str
    base_url: str = CFBD_BASE_URL

    def __post_init__(self) -> None:
        if not self.api_key.strip():
            raise ConfigurationError(f"{CFBD_KEY_VARIABLE} is empty: the College Football Data ingest needs the key.")

    def draft_picks(self, year: int) -> list[CfbdPick]:
        url = f"{self.base_url}/draft/picks?year={year}"
        response = self.fetcher.get(
            url, headers={"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"}
        )
        if response.status == HTTPStatus.UNAUTHORIZED:
            raise CfbdError(f"College Football Data refused {CFBD_KEY_VARIABLE} (HTTP 401).")
        if not response.ok:
            raise CfbdError(f"College Football Data returned HTTP {response.status} for the {year} draft.")
        try:
            body = json.loads(response.text())
        except json.JSONDecodeError as error:
            raise CfbdError(f"College Football Data's {year} draft did not parse: {error}") from error
        if not isinstance(body, list) or not all(isinstance(pick, dict) for pick in body):
            raise CfbdError(f"College Football Data's {year} draft is not a list of picks.")
        return body
