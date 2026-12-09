"""What every board adapter does with a response (Lane 317): a non-OK status, a body that does not parse or a
field that is not what the board promised is schema drift, raised with the board's name."""

import json
from collections.abc import Mapping, Sequence

from research.draftsim.positions import position_group
from research.errors import SchemaDriftError
from research.pipeline.http import Fetcher, HttpResponse


def fetch_ok(fetcher: Fetcher, url: str, board: str) -> HttpResponse:
    response = fetcher.get(url)
    if not response.ok:
        raise SchemaDriftError(f"{board}: HTTP {response.status} for {url}.")
    return response


def parse_json(body: str, board: str, what: str) -> object:
    try:
        return json.loads(body)
    except json.JSONDecodeError as error:
        raise SchemaDriftError(f"{board}: {what} did not parse: {error}") from error


def fetch_object(fetcher: Fetcher, url: str, board: str) -> Mapping[str, object]:
    body = parse_json(fetch_ok(fetcher, url, board).text(), board, url)
    if not isinstance(body, dict):
        raise SchemaDriftError(f"{board}: {url} is not a JSON object.")
    return body


def objects(value: object, board: str, what: str) -> list[Mapping[str, object]]:
    if not isinstance(value, list) or not value or not all(isinstance(item, dict) for item in value):
        raise SchemaDriftError(f"{board}: {what} is missing or is not a list of objects.")
    return value


def text(value: object, board: str, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SchemaDriftError(f"{board}: {what} is missing.")
    return value.strip()


def optional_text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def optional_whole(value: object) -> int | None:
    """A rank of 1 or more, or None; a whole float (ESPN sends 12.0) counts."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        return None
    return value


def whole(value: object, board: str, what: str) -> int:
    rank = optional_whole(value)
    if rank is None:
        raise SchemaDriftError(f"{board}: {what} is {value!r}, not a rank.")
    return rank


def position_ranks(ranks_and_positions: Sequence[tuple[int, str]]) -> list[int]:
    """Each entry's place within its position group, in rank order, for a board that gives none."""
    order = sorted(range(len(ranks_and_positions)), key=lambda i: ranks_and_positions[i][0])
    seen: dict[str, int] = {}
    places = [0] * len(ranks_and_positions)
    for index in order:
        group = position_group(ranks_and_positions[index][1])
        seen[group] = seen.get(group, 0) + 1
        places[index] = seen[group]
    return places
