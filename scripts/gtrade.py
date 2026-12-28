#!/usr/bin/env python3
"""Generate `data/instruments/perpetual/gtrade.json` from gTrade's public backend.

gTrade (Gains Network) lists the same pairs on several chains, and on each chain once
per collateral vault. Every vault has its own open interest, funding and borrowing, so
each (chain, collateral, pair) is its own instrument: `<chain>-<collateral>:<FROM>/<TO>`,
e.g. `arbitrum-usdc:BTC/USD`, with `exchange` the `<chain>-<collateral>` part.

The input is each chain's `GET https://backend-<chain>.gains.trade/trading-variables`
(read-only, no key). A recording of the fields this script reads is committed as
`scripts/gtrade_fixture.json`, so the file can be rebuilt, and checked in CI, offline:

    # rebuild the instruments from the recorded fixture
    PYTHONPATH=lib/src .venv/bin/python scripts/gtrade.py

    # re-record the fixture from the live backend, then rebuild
    PYTHONPATH=lib/src .venv/bin/python scripts/gtrade.py --refresh

    # exit 1 when the committed file differs from what the fixture gives (CI runs
    # this through lib/tests/test_gtrade.py)
    PYTHONPATH=lib/src .venv/bin/python scripts/gtrade.py --check

`--markdown PATH` also writes the ids added and changed against the committed
file. `.github/workflows/gtrade-sync.yml` runs `--refresh` weekly and opens a pull
request when the instruments change; `scripts/check_gtrade_close_only.py` checks
`CLOSE_ONLY` against the venue in the same workflow.

Base and quote assets come from `data/asset_translations/gtrade.json` (gTrade ticker,
without the `_1` suffix of a second listing, -> catalogue asset id). That mapping is
reviewed by hand: base assets were matched by price against other venues, and the
DEGEN pairs, 1000x tokens, RNDR, TON, DIA, HG and the FX legs were set by hand. A listed
pair whose ticker is neither mapped nor in `EXCLUDED` fails the run with the list of
tickers, instead of being guessed.

Settlement is the vault's collateral, resolved by its contract address through the
chain's own asset translations (`data/asset_translations/<chain>.json`).

A pair is listed in a vault when:
- the chain lists it: `pairInfos.maxLeverages[i]` is not 1 (1 marks a delisted pair);
- and the vault gives it an open-interest cap (`pairOis[i].beforeV10.max` > 0).

A delisted pair keeps its instruments too, marked `delisted` (and without a `url`), because
trades opened before can still be open. One whose ticker is not mapped is skipped. For the
same reason, an instrument in the committed file is never removed: one that no longer meets
the two conditions, such as a pair whose cap drops to 0, is marked `delisted`. Those are
carried over from the committed file, so `--check` does not cover them.

A vault that takes no new trades keeps its instruments the same way: every vault of a chain
whose `tradingState` is not 0 (MegaETH is close-only, 1, since 2026-09-28), one whose
collateral the backend reports inactive (`isActive` false: the contracts refuse new trades
on it), and one in `CLOSE_ONLY`. DAI is close-only since 2025-11-12 although the backend
and the contracts still report it active (no machine-readable signal exists, see
`CLOSE_ONLY`).

`quote` is the index currency (`usd`, or the FX pair's quote). `quanto` is left out when
the collateral is pegged to the quote, and is `true` on every other instrument: dollar
pairs on a non-dollar collateral (WETH, GNS) and pairs quoted in another currency
(USD/JPY, EUR/AUD, ...) alike. gTrade sizes a position in the collateral and pays
collateral x leverage x (price / open price - 1) in it, with no quote/collateral
exchange rate applied (docs: "Spotlight: WETH", a position has a fixed size in ETH
terms and its liquidation price does not move with ETH). See AGENTS.md, "Quanto
perpetuals".

DEGEN pairs (`BTCDEGEN/USD`, ...) and the 1000x pairs (`BTC1000/USD`, `ETH1000/USD`) track
the same index as the plain pair in the same vault but trade in their own leverage group
(`crypto-degen` and `crypto-degen-ladder` up to 700x, `crypto-top-ladder` 700x to 1000x, with
their own fees). They are separate instruments, and where a vault also has the plain pair they
carry a `label` from `LABELS` by that group (`Degen`, `1000x`), so that the two read apart. A
twin in a group `LABELS` lacks fails the run.
"""

import argparse
import json
from pathlib import Path
import re
import sys
from typing_extensions import Any, Mapping
import urllib.request

from instrument_urls import gtrade_url
from maintenance import generators
from maintenance.finding import make, market_subject

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
OUTPUT = DATA / 'instruments' / 'perpetual' / 'gtrade.json'
FIXTURE = Path(__file__).with_name('gtrade_fixture.json')

CHAINS = ('arbitrum', 'base', 'polygon', 'megaeth')
"""Chains gTrade runs on, by catalogue platform id (also the backend's subdomain)."""
BACKEND = 'https://backend-{chain}.gains.trade/trading-variables'

EXCLUDED = {
  'BRUN': 'listed pair whose underlying could not be identified',
  'BVIV': 'Volmex implied-volatility index; no catalogue asset',
  'EVIV': 'Volmex implied-volatility index; no catalogue asset',
}
"""Listed tickers deliberately left out, with the reason."""

CLOSE_ONLY = {
  'DAI': (
    'gDAI vault sunset: DAI markets are close-only on Arbitrum and Polygon since '
    '2025-11-12 (docs.gains.trade/gtrade-leveraged-trading/trade-collaterals: "DAI '
    'markets are close-only, so you can no longer open a trade with it"; the trading '
    'app refuses any DAI open with "DAI trading disabled" by collateral symbol). The '
    'backend\'s `isActive` and the diamond\'s `isCollateralActive` both still say true, '
    'and its OI caps are unchanged, so no field marks it; reviewed 2026-11-07'
  ),
}
"""Collateral symbols whose vaults take no new trades although the backend reports them
active, with the source. Their instruments are kept, marked `delisted`."""

LABELS = {'crypto-degen': 'Degen', 'crypto-degen-ladder': 'Degen', 'crypto-top-ladder': '1000x'}
"""Pair group -> the label of its pairs where the vault also lists the plain pair on that index."""

_SECOND_LISTING = re.compile(r'_\d+$')
"""`TSLA_1` is a second listing of TSLA: same asset, its own pair index."""


# --- recording ---------------------------------------------------------------

def _int(x: Any) -> int:
  return int(str(x or 0))


def record(raw: Mapping[str, Any]) -> dict[str, Any]:
  """The fields of one chain's `trading-variables` response that the generator reads.

  `pairs[i]` is `[from, to, groupIndex, maxLeverage]`; a vault's `pairs[i]` is its
  open-interest cap, aligned on gTrade's pair index.
  """
  max_leverages = raw['pairInfos']['maxLeverages']
  pairs = [
    [p['from'], p['to'], _int(p['groupIndex']), _int(max_leverages[i]) if i < len(max_leverages) else 1]
    for i, p in enumerate(raw['pairs'])
  ]
  vaults = []
  for c in raw['collaterals']:
    ois = c['pairOis']
    caps = [str(_int(ois[i].get('beforeV10', {}).get('max'))) if i < len(ois) else '0' for i in range(len(pairs))]
    vaults.append({'symbol': c['symbol'], 'address': c['collateral'], 'active': bool(c.get('isActive')), 'pairs': caps})
  return {
    'refreshed': raw.get('lastRefreshed'),
    'trading_state': raw['tradingState'],
    'groups': [g['name'] for g in raw['groups']],
    'pairs': pairs,
    'collaterals': vaults,
  }


def fetch(chain: str) -> dict[str, Any]:
  request = urllib.request.Request(BACKEND.format(chain=chain), headers={'User-Agent': 'tribulnation-catalogue'})
  with urllib.request.urlopen(request, timeout=60) as response:
    return json.load(response)


def dump_fixture(fixture: Mapping[str, Any]) -> str:
  """JSON with one pair per line, so a refresh diffs readably."""
  def rows(items: list, indent: str) -> str:
    return '[\n' + ',\n'.join(f'{indent}  {json.dumps(r)}' for r in items) + f'\n{indent}]'
  chains = []
  for chain, f in fixture.items():
    vaults = ',\n'.join(
      '      {' + ''.join(f'{json.dumps(k)}: {json.dumps(v)}, ' for k, v in c.items() if k != 'pairs')
      + f'"pairs": {rows(c["pairs"], "      ")}}}'
      for c in f['collaterals']
    )
    chains.append(
      f'  {json.dumps(chain)}: {{\n'
      f'    "refreshed": {json.dumps(f["refreshed"])},\n'
      f'    "trading_state": {json.dumps(f["trading_state"])},\n'
      f'    "groups": {json.dumps(f["groups"])},\n'
      f'    "pairs": {rows(f["pairs"], "    ")},\n'
      f'    "collaterals": [\n{vaults}\n    ]\n'
      f'  }}'
    )
  return '{\n' + ',\n'.join(chains) + '\n}\n'


# --- generation --------------------------------------------------------------

def app_pair(pairs: list[list], fragment: str) -> int | None:
  """The pair index gains.trade opens for `/trading#<fragment>` on a chain with `pairs`,
  or None when the app falls back to its default pair (BTC/USD).

  Mirrors the app's trading page: a fragment holding `_` or no `-` falls back; the plain
  ticker of a stock with second listings opens the highest-numbered `<ticker>_<n>` (the
  app's `stockPairToActiveStockSplit`, which needs the plain pair on the chain too)."""
  if '_' in fragment or '-' not in fragment:
    return None
  base, quote = (re.sub('[^A-Z0-9]', '', part.upper()) for part in fragment.split('-')[:2])
  plain = {p[0] for p in pairs if '_' not in p[0]}
  active: dict[str, str] = {}
  for p in pairs:
    ticker, _, n = p[0].partition('_')
    if n and ticker in plain and (ticker not in active or int(n) > int(active[ticker].partition('_')[2])):
      active[ticker] = p[0]
  name = f'{active.get(base, base)}/{quote}'
  return next((i for i, p in enumerate(pairs) if f'{p[0]}/{p[1]}' == name), None)


def _translations(platform: str) -> dict[str, str]:
  path = DATA / 'asset_translations' / f'{platform}.json'
  return json.loads(path.read_text()) if path.exists() else {}


def _pegged_to(asset: str) -> str | None:
  record = json.loads((DATA / 'assets' / f'{asset}.json').read_text())
  return (record.get('pegged_to') or {}).get('asset')


def instruments(
  fixture: Mapping[str, Any], committed: Mapping[str, Mapping[str, Any]], tickers: Mapping[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
  """The perpetuals the fixture lists, and as `delisted` those in the `committed` file it no
  longer does, keyed and ordered as in that file.

  Raises `ValueError` naming every listed ticker or collateral with no mapping, every
  trading-page URL the app would open on another pair, or every set of pairs in one vault on one
  index that `LABELS` cannot tell apart.
  """
  tickers = _translations('gtrade') if tickers is None else tickers
  out: dict[str, dict[str, Any]] = {}
  unknown: dict[str, set[str]] = {}
  misrouted: list[str] = []
  groups: dict[str, str] = {}
  for chain_id in sorted(fixture):
    chain = fixture[chain_id]
    addresses = {k.lower(): v for k, v in _translations(chain_id).items()}
    for vault in chain['collaterals']:
      exchange = f'{chain_id}-{vault["symbol"].lower()}'
      close_only = chain['trading_state'] != 0 or not vault['active'] or vault['symbol'] in CLOSE_ONLY
      settlement = addresses.get(vault['address'].lower())
      if settlement is None:
        unknown.setdefault(f'collateral {vault["address"]} ({vault["symbol"]})', set()).add(chain_id)
        continue
      peg = _pegged_to(settlement)
      for i, (base_ticker, quote_ticker, group, max_leverage) in enumerate(chain['pairs']):
        if int(vault['pairs'][i]) == 0:
          continue
        delisted = max_leverage == 1
        ticker = _SECOND_LISTING.sub('', base_ticker)
        if ticker in EXCLUDED:
          continue
        missing = [t for t in (ticker, quote_ticker) if t not in tickers]
        if missing and delisted:
          continue
        for t in missing:
          unknown.setdefault(t, set()).add(f'{exchange}:{base_ticker}/{quote_ticker}')
        if missing:
          continue
        id = f'{exchange}:{base_ticker}/{quote_ticker}'
        inst: dict[str, Any] = {'exchange': exchange, 'base': tickers[ticker], 'quote': tickers[quote_ticker], 'settlement': settlement}
        if inst['quote'] != peg:
          # P&L is a fixed share of the collateral per index point: no exchange rate applied.
          inst['quanto'] = True
        if close_only or delisted:
          inst['delisted'] = True
        else:
          inst['url'] = gtrade_url(id, inst, {})
          if app_pair(chain['pairs'], inst['url'].split('#', 1)[1]) != i:
            misrouted.append(f'  {id}: {inst["url"]}')
        out[id] = inst
        groups[id] = chain['groups'][group]
  if unknown:
    lines = [f'  {t}: {", ".join(sorted(where)[:4])}{" ..." if len(where) > 4 else ""}' for t, where in sorted(unknown.items())]
    raise ValueError(
      'gTrade lists tickers with no mapping. Add them to data/asset_translations/gtrade.json '
      '(or EXCLUDED in scripts/gtrade.py, with a reason); collaterals go in the chain\'s '
      'asset translations:\n' + '\n'.join(lines)
    )
  if misrouted:
    raise ValueError(
      'gains.trade would open another pair for these URLs (see `app_pair`); fix `gtrade_url` '
      'in scripts/instrument_urls.py:\n' + '\n'.join(misrouted)
    )
  for id, inst in committed.items():
    if id not in out:
      out[id] = {k: v for k, v in inst.items() if k != 'url'} | {'delisted': True}
  _label(out, groups)
  return dict(sorted(out.items(), key=lambda kv: kv[0].split(':', 1)))


def _label(out: dict[str, dict[str, Any]], groups: Mapping[str, str]) -> None:
  """Label the pairs of one vault on one index (twins) by their group, in place; see `LABELS`.

  As validation does, only listed twins must read apart: a stock's delisted first listing
  (`TSLA/USD`) may sit beside its second (`TSLA_1/USD`)."""
  twins: dict[tuple, list[str]] = {}
  for id, inst in out.items():
    twins.setdefault((inst['exchange'], inst['base'], inst['quote'], inst['settlement']), []).append(id)
  unlabelled = []
  for ids in twins.values():
    if len(ids) == 1:
      continue
    for id in ids:
      if (label := LABELS.get(groups.get(id, ''))) is not None:
        inst = dict(out[id])
        tail = {k: inst.pop(k) for k in ('delisted', 'url') if k in inst}
        out[id] = inst | {'label': label} | tail
    labels = [out[id].get('label') for id in ids if not out[id].get('delisted')]
    if labels.count(None) > 1 or len(set(labels)) < len(labels):
      unlabelled.append('  ' + ', '.join(f'{id} ({groups.get(id, "carried over")})' for id in ids))
  if unlabelled:
    raise ValueError(
      'gTrade lists pairs on one index in one vault that read the same; add their group to LABELS '
      'in scripts/gtrade.py:\n' + '\n'.join(sorted(unlabelled))
    )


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
    return 'No change to `gtrade.json`.\n'
  def section(title: str, lines: list[str]) -> list[str]:
    more = [f'- ... and {len(lines) - limit} more'] if len(lines) > limit else []
    return [f'### {title} ({len(lines)})', '', *lines[:limit], *more, ''] if lines else []
  out = [f'`gtrade.json`: {len(added)} added, {len(changed)} changed.', '']
  out += section('Added', [f'- `{id}`' for id in added])
  out += section('Changed', [f'- `{id}`: {", ".join(f"`{k}`" for k in keys)}' for id, keys in changed.items()])
  return '\n'.join(out)


CHECKS = ('stale-listing', 'delisted-live', 'untranslated-market', 'base-quote')
"""The maintenance checks `--report-json` covers for gTrade."""


def findings(old: Mapping[str, Any], new: Mapping[str, Any]) -> list[dict]:
  """How the regenerated file differs from the committed one, as maintenance findings
  (`--report-json`), each with the draft that regenerating would apply.

  An added id is `untranslated-market`, a flipped `delisted` flag `stale-listing` or
  `delisted-live`, and any other changed field (base, quote, settlement, quanto)
  `base-quote`.
  """
  file = 'data/instruments/perpetual/gtrade.json'
  out = []
  for id, instrument in new.items():
    if id not in old:
      out.append(generators.missing('gtrade', file, id, instrument['exchange'], instrument=instrument, volume_usd=None, evidence={}))
  for id, instrument in old.items():
    subject = market_subject(instrument.get('exchange', ''), id)
    target = new[id]
    flipped = generators.flag(
      'gtrade', file, id, instrument.get('exchange', ''),
      catalogue_delisted=bool(instrument.get('delisted')), venue_delisted=bool(target.get('delisted')), evidence={},
    )
    if flipped is not None:
      out.append(flipped)
    fields = sorted(k for k in (instrument.keys() | target.keys()) - {'delisted', 'url'} if instrument.get(k) != target.get(k))
    if fields:
      out.append(make(
        'base-quote', platform='gtrade', subject=subject, severity='high',
        summary=f'gtrade {subject}: {", ".join(fields)} differ from what the backend generates',
        evidence={
          'fields': fields,
          'catalogue': {k: instrument.get(k) for k in fields},
          'generated': {k: target.get(k) for k in fields},
          'draft': {
            'file': file, 'id': id,
            'set': {k: target[k] for k in fields if k in target},
            'unset': [k for k in fields if k not in target],
          },
        },
      ))
  return out


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument('--refresh', action='store_true', help='re-record the fixture from the live backend first')
  mode.add_argument('--check', action='store_true', help='exit 1 if the committed file differs from the fixture\'s')
  parser.add_argument('--markdown', type=Path, help='also write a summary of the change to the committed file here')
  parser.add_argument('--report-json', type=Path, help='also write the change as maintenance findings (JSON) here')
  args = parser.parse_args()

  if args.refresh:
    fixture = {chain: record(fetch(chain)) for chain in CHAINS}
    FIXTURE.write_text(dump_fixture(fixture))
    print(f'Recorded {FIXTURE.relative_to(ROOT)}')
  fixture = json.loads(FIXTURE.read_text())
  committed = json.loads(OUTPUT.read_text())
  try:
    text = render(instruments(fixture, committed))
  except ValueError as e:
    sys.exit(str(e))
  if args.markdown:
    args.markdown.write_text(changes(committed, json.loads(text)))
  if args.report_json:
    generators.write(args.report_json, 'scripts/gtrade.py', ['gtrade'], CHECKS, findings(committed, json.loads(text)))
  if args.check:
    if OUTPUT.read_text() != text:
      sys.exit(f'{OUTPUT.relative_to(ROOT)} differs from scripts/gtrade.py\'s output; run it and commit the result')
    print(f'{OUTPUT.relative_to(ROOT)} matches the fixture')
    return
  OUTPUT.write_text(text)
  print(f'Wrote {len(json.loads(text))} instruments to {OUTPUT.relative_to(ROOT)}')


if __name__ == '__main__':
  main()
