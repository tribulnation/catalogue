"""GMX's per-pool instruments are generated: `scripts/gmx.py` builds them from a recording of
GMX's API on every chain (`scripts/gmx_fixture.json`), and CI fails when they drift from it."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))

import gmx  # noqa: E402  # pyright: ignore[reportMissingImports]
from tribulnation.catalogue.data.eip55 import checksum, keccak256  # noqa: E402

SOL = '0x2bcC6D6CdBbDC0a4071e48bb3B969b06B3330c07'
PEPE = '0x25d887Ce7a35172C62FeBFD67a1856F20FaEbB00'
USDC = '0xaf88d065e77c8cC2239327C5EDb3A432268e5831'
USDG = '0x004B506865409877C9fA29bfb1ebA929984B9bbC'
AVALANCHE_USDC = '0xB97EF9Ef8734C71904D8002F8b6Bc66Dd9c48a6E'
AVALANCHE_BTC = '0x152b9d0FdC40C096757F570A51E494bd4b943E50'
BTC = '0x47904963fc8b2340414262125aF798B9655E58Cd'
WBTC = '0x2f2a2543B76A4166549F7aaB2e75Bef0aefC5B0f'
WETH = '0x82aF49447D8a07e3bd95BD0d56f35241523fBab1'
TRANSLATIONS = {
  'arbitrum': {
    USDC.lower(): 'usd-coin', USDG.lower(): 'global-dollar', SOL.lower(): 'sol-wormhole',
    WBTC.lower(): 'wrapped-bitcoin', WETH.lower(): 'wrapped-ether',
  },
  'avalanche': {AVALANCHE_USDC.lower(): 'usd-coin'},
}
POOL = '0x09400D9DB990D5ed3f35D7be61DfAEB900Af03C9'
ID = f'arbitrum-usdc:{POOL}'
LIVE = {
  'exchange': 'arbitrum-usdc', 'base': 'solana', 'quote': 'usd', 'settlement': 'usd-coin',
  'url': 'https://app.gmx.io/trade/long?market=SOL&pool=SOL-USDC&chainId=42161',
}
GONE = {'exchange': 'arbitrum-usdc', 'base': 'solana', 'quote': 'usd', 'settlement': 'usd-coin', 'delisted': True}


def address(symbol: str, chain: str = 'arbitrum') -> str:
  """A checksummed market address per chain and symbol (`SOL/USD [SOL-USDC]` on Arbitrum is GMX's own)."""
  if (chain, symbol) == ('arbitrum', 'SOL/USD [SOL-USDC]'):
    return POOL
  return checksum('0x' + keccak256(f'{chain} {symbol}'.encode()).hex()[:40])


def row(symbol: str, index: str = SOL, listed: bool = True, chain: str = 'arbitrum', short: str = USDC,
        long: str | None = None, market: str | None = None) -> dict:
  return {'chain': chain, 'symbol': symbol, 'market': market or address(symbol, chain), 'index': index,
          'long': long or index, 'short': short, 'listed': listed}


def id(symbol: str, exchange: str = 'arbitrum-usdc', chain: str = 'arbitrum') -> str:
  return f'{exchange}:{address(symbol, chain)}'


def instruments(fixture: list[dict], committed: dict) -> dict:
  return gmx.instruments(fixture, committed, TRANSLATIONS)


class GmxTest(unittest.TestCase):

  def test_committed_file_matches_generator(self):
    fixture, text = json.loads(gmx.FIXTURE.read_text()), gmx.OUTPUT.read_text()
    self.assertEqual(text, gmx.render(gmx.instruments(fixture, json.loads(text))),
                     'gmx.json differs from scripts/gmx.py output; run the script and commit the result')

  def test_record_keeps_perpetuals(self):
    """Swap-only pools are left out, every short token is kept; a disabled market is not listed."""
    def market(symbol: str, short: str = USDC, spot: bool = False) -> dict:
      return {'symbol': symbol, 'marketTokenAddress': address(symbol), 'indexTokenAddress': SOL,
              'longTokenAddress': SOL, 'shortTokenAddress': short, 'isListed': True, 'isSpotOnly': spot}
    markets = [market('SOL/USD [SOL-USDC]'), market('SOL/USD [BTC-USDC]'),
               market('SOL/USD [SOL-SOL]', short=SOL), market('SWAP-ONLY [USDC-DAI]', spot=True)]
    config = [{'marketTokenAddress': m['marketTokenAddress'], 'isDisabled': m['symbol'] == 'SOL/USD [BTC-USDC]'} for m in markets]
    self.assertEqual(gmx.record('arbitrum', markets, config), [
      row('SOL/USD [BTC-USDC]', listed=False), row('SOL/USD [SOL-SOL]', short=SOL), row('SOL/USD [SOL-USDC]'),
    ])

  def test_id_is_the_market_address(self):
    """GMX's display name differs between its APIs; the id comes from the market token address only."""
    out = instruments([row('SOL/USD [SOL-USDC]')], {})
    self.assertEqual(out, {ID: LIVE})
    renamed = instruments([row('SOL/USD [WSOL-USDC]', market=POOL)], {})
    self.assertEqual(list(renamed), [ID])

  def test_unchecksummed_address_fails(self):
    with self.assertRaisesRegex(ValueError, 'not EIP-55 checksummed'):
      instruments([row('SOL/USD [SOL-USDC]', market=POOL.lower())], {})

  def test_one_instrument_per_pool(self):
    out = instruments([row('SOL/USD [SOL-USDC]'), row('SOL/USD [BTC-USDC]', long=WBTC, listed=False)], {})
    self.assertEqual(out, {ID: LIVE, id('SOL/USD [BTC-USDC]'): GONE | {'label': 'BTC-backed'}})

  def test_synthetic_pools_are_labelled(self):
    """A pool backed by BTC or ETH on another index is labelled; the plain pool is not."""
    out = instruments([
      row('SOL/USD [SOL-USDC]'), row('SOL/USD [BTC-USDC]', long=WBTC), row('BTC/USD [BTC-USDC]', BTC, long=WBTC),
      row('kPEPE/USD [PEPE-USDC]', PEPE), row('kPEPE/USD [WETH-USDC]', PEPE, long=WETH),
    ], {})
    self.assertEqual({i: v.get('label') for i, v in out.items()}, {
      ID: None, id('SOL/USD [BTC-USDC]'): 'BTC-backed', id('BTC/USD [BTC-USDC]'): None,
      id('kPEPE/USD [PEPE-USDC]'): None, id('kPEPE/USD [WETH-USDC]'): 'ETH-backed',
    })

  def test_twins_without_a_rule_fail(self):
    with self.assertRaisesRegex(ValueError, r'arbitrum-usdc solana: SOL/USD \[SOL-USDC\], SOL/USD \[USDG-USDC\]'):
      instruments([row('SOL/USD [SOL-USDC]'), row('SOL/USD [USDG-USDC]', long=USDG)], {})

  def test_committed_labels_are_the_seven_synthetic_pools(self):
    committed = json.loads(gmx.OUTPUT.read_text())
    fixture = {gmx.instrument_id(r): r['symbol'] for r in json.loads(gmx.FIXTURE.read_text())}
    self.assertEqual(sorted((fixture[i], v['label']) for i, v in committed.items() if 'label' in v), [
      ('AAVE/USD [WETH-USDC]', 'ETH-backed'), ('BNB/USD [BTC-USDC]', 'BTC-backed'),
      ('LINK/USD [WETH-USDC]', 'ETH-backed'), ('SOL/USD [BTC-USDC]', 'BTC-backed'),
      ('UNI/USD [WETH-USDC]', 'ETH-backed'), ('WIF/USD [BTC-USDC]', 'BTC-backed'),
      ('kPEPE/USD [WETH-USDC]', 'ETH-backed'),
    ])

  def test_symbol_ids_stay_delisted(self):
    """The ids up to 2026-12-28 named the pool by GMX's symbol; they stay, delisted, without a url."""
    committed = json.loads(gmx.OUTPUT.read_text())
    old = {i: v for i, v in committed.items() if gmx.OWNED.match(v['exchange']) and '[' in i}
    self.assertEqual(len(old), 117)
    self.assertTrue(all(v.get('delisted') and 'url' not in v for v in old.values()))
    self.assertTrue(all(gmx.is_checksummed(i.split(':', 1)[1]) for i, v in committed.items()
                        if gmx.OWNED.match(v['exchange']) and '[' not in i))

  def test_exchange_per_chain_and_short_token(self):
    """The pool's short token names the exchange and is its settlement, as gTrade's vault is."""
    out = instruments([
      row('SOL/USD [USDG-USDG]', short=USDG),
      row('BTC/USD [BTC-USDC]', AVALANCHE_BTC, chain='avalanche', short=AVALANCHE_USDC),
    ], {})
    self.assertEqual(out[id('SOL/USD [USDG-USDG]', 'arbitrum-usdg')], {
      'exchange': 'arbitrum-usdg', 'base': 'solana', 'quote': 'usd', 'settlement': 'global-dollar',
      'url': 'https://app.gmx.io/trade/long?market=SOL&pool=USDG-USDG&chainId=42161',
    })
    self.assertEqual(out[id('BTC/USD [BTC-USDC]', 'avalanche-usdc', 'avalanche')], {
      'exchange': 'avalanche-usdc', 'base': 'bitcoin', 'quote': 'usd', 'settlement': 'usd-coin',
      'url': 'https://app.gmx.io/trade/long?market=BTC&pool=BTC-USDC&chainId=43114',
    })

  def test_urls(self):
    """The app's trade page, by GMX's market and pool names and the chain id; `kPEPE` is `PEPE` there."""
    for chain, symbol, url in (
      ('arbitrum', 'SOL/USD [BTC-USDC]', 'https://app.gmx.io/trade/long?market=SOL&pool=BTC-USDC&chainId=42161'),
      ('arbitrum', 'kPEPE/USD [PEPE-USDC]', 'https://app.gmx.io/trade/long?market=PEPE&pool=PEPE-USDC&chainId=42161'),
      ('avalanche', 'XAUt0/USD [XAUt0-XAUt0]', 'https://app.gmx.io/trade/long?market=XAUt0&pool=XAUt0-XAUt0&chainId=43114'),
      ('megaeth', 'BTC/USD [USDM-USDM]', 'https://app.gmx.io/trade/long?market=BTC&pool=USDM-USDM&chainId=4326'),
    ):
      with self.subTest(symbol=symbol):
        self.assertEqual(gmx.url({'chain': chain, 'symbol': symbol}), url)

  def test_single_token_pool_is_not_quanto(self):
    """A pool settled in a non-dollar token converts its USD P&L at the oracle price."""
    out = instruments([row('SOL/USD [SOL-SOL]', short=SOL)], {})
    self.assertEqual(out[id('SOL/USD [SOL-SOL]', 'arbitrum-sol')], {
      'exchange': 'arbitrum-sol', 'base': 'solana', 'quote': 'usd', 'settlement': 'sol-wormhole', 'quanto': False,
      'url': 'https://app.gmx.io/trade/long?market=SOL&pool=SOL-SOL&chainId=42161',
    })

  def test_untranslated_short_token_fails(self):
    with self.assertRaisesRegex(ValueError, r'arbitrum: 0xnew \(DAI\)'):
      instruments([row('SOL/USD [SOL-DAI]', short='0xnew')], {})

  def test_short_symbol_on_two_tokens_fails(self):
    with self.assertRaisesRegex(ValueError, r'arbitrum-usdc: '):
      instruments([row('SOL/USD [SOL-USDC]'), row('SOL/USD [BTC-USDC]', short=USDG)], {})

  def test_same_symbol_on_two_chains(self):
    """The exchange carries the chain, so ids are unique across chains."""
    out = instruments([row('BTC/USD [BTC-USDC]', BTC),
                       row('BTC/USD [BTC-USDC]', AVALANCHE_BTC, chain='avalanche', short=AVALANCHE_USDC)], {})
    self.assertEqual(sorted(out), sorted([id('BTC/USD [BTC-USDC]'), id('BTC/USD [BTC-USDC]', 'avalanche-usdc', 'avalanche')]))

  def test_index_tokens_are_per_chain(self):
    """An Arbitrum address is not looked up for another chain."""
    with self.assertRaisesRegex(ValueError, r'avalanche SOL/USD \[SOL-USDC\]'):
      instruments([row('SOL/USD [SOL-USDC]', chain='avalanche', short=AVALANCHE_USDC)], {})

  def test_committed_file_covers_every_chain(self):
    committed = json.loads(gmx.OUTPUT.read_text())
    chains = {i['exchange'].partition('-')[0] for i in committed.values() if gmx.OWNED.match(i['exchange'])}
    self.assertEqual(chains, set(gmx.CHAINS))

  def test_k_names_are_per_token(self):
    """GMX prices kPEPE per 1 PEPE."""
    out = instruments([row('kPEPE/USD [PEPE-USDC]', PEPE)], {})
    instrument = out[id('kPEPE/USD [PEPE-USDC]')]
    self.assertEqual(instrument['base'], 'pepe')
    self.assertNotIn('multiplier', instrument)

  def test_committed_instruments_are_never_removed(self):
    """A pool GMX no longer returns stays, delisted; other exchanges' are left as they are."""
    index = {'exchange': 'perp', 'base': 'solana', 'quote': 'usd', 'settlement': 'usd-coin'}
    out = instruments([], {ID: LIVE, 'SOL/USD': index})
    self.assertEqual(out, {ID: GONE, 'SOL/USD': index})

  def test_unknown_index_token_fails(self):
    """A known ticker on another token is not guessed."""
    with self.assertRaisesRegex(ValueError, r'arbitrum SOL/USD \[SOL-USDC\]: 0xnew'):
      instruments([row('SOL/USD [SOL-USDC]', '0xnew')], {})

  def test_repeated_address_fails(self):
    with self.assertRaisesRegex(ValueError, f'two pools on arbitrum at {POOL}'):
      instruments([row('SOL/USD [SOL-USDC]'), row('SOL/USD [SOL-USDC]', listed=False)], {})

  def test_id_never_changes_asset(self):
    with self.assertRaisesRegex(ValueError, f'{ID} is solana .* now pepe'):
      instruments([row('SOL/USD [SOL-USDC]', PEPE)], {ID: LIVE})

  def test_findings(self):
    a, b, c = (id(f'SOL/USD [{pool}]') for pool in ('A-USDC', 'B-USDC', 'C-USDC'))
    fixture = [row('SOL/USD [A-USDC]', listed=False), row('SOL/USD [B-USDC]'), row('SOL/USD [C-USDC]')]
    found = gmx.findings(fixture, {a: LIVE, b: GONE}, {a: GONE, b: LIVE, c: LIVE})
    self.assertEqual([f['fingerprint'].split(':')[0] for f in found], ['stale-listing', 'delisted-live', 'untranslated-market'])

  def test_findings_of_a_pool_no_longer_returned(self):
    found, = gmx.findings([], {ID: LIVE}, {ID: GONE})
    self.assertFalse(found['evidence']['venue_lists_it'])


if __name__ == '__main__':
  unittest.main()
