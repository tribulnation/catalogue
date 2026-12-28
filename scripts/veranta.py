#!/usr/bin/env python3
"""Generate `data/instruments/perpetual/veranta.json` from Veranta's public data API.

Veranta (formerly Avantis) is an oracle-priced perpetuals exchange on Base with USDC as
its only collateral, so it has one exchange, `perp`, and each pair is one instrument
keyed by the venue's own `FROM/TO` name: `BTC/USD`, `USD/JPY`, `005930/KRW`,
`SK HYNIX/USD` (with its space).

The input is `GET https://prod-api.veranta.xyz/data/v2/trading` (read-only, no key).
A recording of the fields this script reads is committed as
`scripts/veranta_fixture.json`, so the file can be rebuilt, and checked in CI, offline:

    # rebuild the instruments from the recorded fixture
    PYTHONPATH=lib/src .venv/bin/python scripts/veranta.py

    # re-record the fixture from the live API, then rebuild
    PYTHONPATH=lib/src .venv/bin/python scripts/veranta.py --refresh

    # exit 1 when the committed file differs from what the fixture gives (CI runs
    # this through lib/tests/test_veranta.py)
    PYTHONPATH=lib/src .venv/bin/python scripts/veranta.py --check

`--markdown PATH` also writes the ids added and changed against the committed file.

Base and quote assets come from `data/asset_translations/veranta.json` (Veranta ticker,
without the `_UPSIDE` suffix, -> catalogue asset id). That mapping is reviewed by hand:
crypto tickers were matched by price against Hyperliquid, equities by the oracle feed's
own ticker (`Equity.US.SPY` for `US500`, `Equity.US.QQQ` for `US100`, `Equity.US.SKHY`
for `SK HYNIX`, `Equity.KR.005930` for `005930`), and WTI and Brent are the roll-adjusted
futures feeds the other oracle venues map to the same commodities. A listed pair whose
ticker is neither mapped nor in `EXCLUDED` fails the run with the list of tickers,
instead of being guessed.

A pair is listed when the API says `isPairListed` and not `closeOnlyMode`. A pair that is
not keeps its instrument, marked `delisted` (and without a `url`), because positions
opened before can still be open; one whose ticker is not mapped is skipped. For the same
reason an instrument in the committed file is never removed: one the API no longer lists
is marked `delisted`.

Settlement is Base USDC (`usd-coin`). `quote` is the price currency (`usd`, the FX pair's
quote, `south-korean-won` for the Korea Exchange stocks). `quanto` is `true` where the
quote is not USD: Veranta sizes a position in USDC and pays P&L as size x price move in
USDC (docs, "Execution & Pricing"), never converted at the live exchange rate. See
AGENTS.md, "Quanto perpetuals".

The "Upside" pairs (`ETH_UPSIDE/USD`, ...) track the same oracle as the plain pair but
charge no opening or closing fee and take a share of the profit instead. They stay separate
instruments; where the plain pair is in the file too they carry `label: "Upside"`, so that
the two read apart. Any other two pairs that would read the same fail the run.
"""

import argparse
import json
from pathlib import Path
import sys
import urllib.request

from typing_extensions import Any, Mapping

from instrument_urls import veranta_url

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
OUTPUT = DATA / 'instruments' / 'perpetual' / 'veranta.json'
FIXTURE = Path(__file__).with_name('veranta_fixture.json')

API = 'https://prod-api.veranta.xyz/data/v2/trading'
SETTLEMENT = 'usd-coin'
"""Base USDC, the only collateral."""
UPSIDE = '_UPSIDE'

EXCLUDED = {
  '': 'empty pair slot (no ticker)',
  'DELISTED': 'placeholder name of a retired pair slot',
}
"""Tickers deliberately left out, with the reason."""

EXCLUDED_PAIRS = {
  'USD/KRW': 'never tradable: no oracle feed, never listed, no open interest or fees',
}
"""Pairs deliberately left out, with the reason: an instrument is never removed once
added, so a slot the venue never opened is not added as `delisted`."""


# --- recording ---------------------------------------------------------------

def record(raw: Mapping[str, Any]) -> list[list[Any]]:
  """The fields of the `/v2/trading` answer that the generator reads, one
  `[index, from, to, listed, close_only]` row per pair, in index order."""
  rows = []
  for key, p in sorted(raw['pairInfos'].items(), key=lambda kv: int(kv[0])):
    close_only = bool((p.get('additionalPairParams2') or {}).get('closeOnlyMode'))
    rows.append([int(key), p['from'], p['to'], bool(p.get('isPairListed')), close_only])
  return rows


def fetch() -> dict[str, Any]:
  request = urllib.request.Request(API, headers={'User-Agent': 'tribulnation-catalogue'})
  with urllib.request.urlopen(request, timeout=60) as response:
    return json.load(response)


def dump_fixture(pairs: list[list[Any]]) -> str:
  """JSON with one pair per line, so a refresh diffs readably."""
  return '[\n' + ',\n'.join(f'  {json.dumps(r)}' for r in pairs) + '\n]\n'


# --- generation --------------------------------------------------------------

def _translations() -> dict[str, str]:
  return json.loads((DATA / 'asset_translations' / 'veranta.json').read_text())


def instruments(
  pairs: list[list[Any]], committed: Mapping[str, Mapping[str, Any]], tickers: Mapping[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
  """The perpetuals the fixture lists, and as `delisted` those in the `committed` file it no
  longer does, ordered by id.

  Raises `ValueError` naming every listed ticker with no mapping, or every set of listed pairs
  that read the same (same base and quote) without an Upside label to tell them apart.
  """
  tickers = _translations() if tickers is None else tickers
  out: dict[str, dict[str, Any]] = {}
  unknown: dict[str, list[str]] = {}
  for _, base_ticker, quote_ticker, listed, close_only in pairs:
    ticker = base_ticker.removesuffix(UPSIDE)
    if ticker in EXCLUDED:
      continue
    delisted = not listed or close_only
    id = f'{base_ticker}/{quote_ticker}'
    if id in EXCLUDED_PAIRS:
      continue
    missing = [t for t in (ticker, quote_ticker) if t not in tickers]
    if missing:
      if not delisted:
        for t in missing:
          unknown.setdefault(t, []).append(id)
      continue
    inst: dict[str, Any] = {'exchange': 'perp', 'base': tickers[ticker], 'quote': tickers[quote_ticker], 'settlement': SETTLEMENT}
    if inst['quote'] != 'usd':
      # Sized and paid in USDC: P&L is size x price move, no live exchange rate applied.
      inst['quanto'] = True
    if delisted:
      inst['delisted'] = True
    else:
      inst['url'] = veranta_url(id, inst, {})
    out[id] = inst
  if unknown:
    lines = [f'  {t}: {", ".join(where)}' for t, where in sorted(unknown.items())]
    raise ValueError(
      'Veranta lists tickers with no mapping. Add them to data/asset_translations/veranta.json '
      '(or EXCLUDED in scripts/veranta.py, with a reason):\n' + '\n'.join(lines)
    )
  for id, inst in committed.items():
    if id not in out:
      out[id] = {k: v for k, v in inst.items() if k != 'url'} | {'delisted': True}
  _label(out)
  return dict(sorted(out.items()))


def _label(out: dict[str, dict[str, Any]]) -> None:
  """Label each Upside pair whose plain pair is in `out` too, in place; fail on other twins."""
  for id, inst in list(out.items()):
    base, _, quote = id.partition('/')
    if base.endswith(UPSIDE) and f'{base.removesuffix(UPSIDE)}/{quote}' in out:
      tail = {k: inst[k] for k in ('delisted', 'url') if k in inst}
      out[id] = {k: v for k, v in inst.items() if k not in tail and k != 'label'} | {'label': 'Upside'} | tail
  twins: dict[tuple, list[str]] = {}
  for id, inst in out.items():
    if not inst.get('delisted'):
      twins.setdefault((inst['base'], inst['quote']), []).append(id)
  same = [ids for ids in twins.values() if len(ids) - len({out[id].get('label') for id in ids}) > 0]
  if same:
    raise ValueError('Veranta lists pairs that read the same (same base and quote):\n' + '\n'.join(f'  {", ".join(ids)}' for ids in same))


def render(items: Mapping[str, Any]) -> str:
  return json.dumps(items, indent=2, ensure_ascii=False) + '\n'


def changes(old: Mapping[str, Any], new: Mapping[str, Any], limit: int = 50) -> str:
  """Markdown summary of how a regenerated file differs from the committed one: the ids
  added and changed (with the fields that changed), `limit` per list."""
  added = [id for id in new if id not in old]
  changed = {
    id: sorted(k for k in old[id].keys() | new[id].keys() if old[id].get(k) != new[id].get(k))
    for id in new if id in old and old[id] != new[id]
  }
  if not (added or changed):
    return 'No change to `veranta.json`.\n'
  def section(title: str, lines: list[str]) -> list[str]:
    more = [f'- ... and {len(lines) - limit} more'] if len(lines) > limit else []
    return [f'### {title} ({len(lines)})', '', *lines[:limit], *more, ''] if lines else []
  out = [f'`veranta.json`: {len(added)} added, {len(changed)} changed.', '']
  out += section('Added', [f'- `{id}`' for id in added])
  out += section('Changed', [f'- `{id}`: {", ".join(f"`{k}`" for k in keys)}' for id, keys in changed.items()])
  return '\n'.join(out)


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument('--refresh', action='store_true', help='re-record the fixture from the live API first')
  mode.add_argument('--check', action='store_true', help='exit 1 if the committed file differs from the fixture\'s')
  parser.add_argument('--markdown', type=Path, help='also write a summary of the change to the committed file here')
  args = parser.parse_args()

  if args.refresh:
    FIXTURE.write_text(dump_fixture(record(fetch())))
    print(f'Recorded {FIXTURE.relative_to(ROOT)}')
  pairs = json.loads(FIXTURE.read_text())
  committed = json.loads(OUTPUT.read_text()) if OUTPUT.exists() else {}
  try:
    text = render(instruments(pairs, committed))
  except ValueError as e:
    sys.exit(str(e))
  if args.markdown:
    args.markdown.write_text(changes(committed, json.loads(text)))
  if args.check:
    if not OUTPUT.exists() or OUTPUT.read_text() != text:
      sys.exit(f'{OUTPUT.relative_to(ROOT)} differs from scripts/veranta.py\'s output; run it and commit the result')
    print(f'{OUTPUT.relative_to(ROOT)} matches the fixture')
    return
  OUTPUT.write_text(text)
  print(f'Wrote {len(json.loads(text))} instruments to {OUTPUT.relative_to(ROOT)}')


if __name__ == '__main__':
  main()
