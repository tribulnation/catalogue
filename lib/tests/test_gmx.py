"""GMX's per-pool instruments are generated: `scripts/gmx.py` builds them from a recording of
GMX's API on every chain (`scripts/gmx_fixture.json`), and CI fails when they drift from it."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))

import gmx  # noqa: E402  # pyright: ignore[reportMissingImports]

SOL = '0x2bcC6D6CdBbDC0a4071e48bb3B969b06B3330c07'
PEPE = '0x25d887Ce7a35172C62FeBFD67a1856F20FaEbB00'
USDC = '0xaf88d065e77c8cC2239327C5EDb3A432268e5831'
USDG = '0x004B506865409877C9fA29bfb1ebA929984B9bbC'
AVALANCHE_USDC = '0xB97EF9Ef8734C71904D8002F8b6Bc66Dd9c48a6E'
AVALANCHE_BTC = '0x152b9d0FdC40C096757F570A51E494bd4b943E50'
TRANSLATIONS = {
  'arbitrum': {USDC.lower(): 'usd-coin', USDG.lower(): 'global-dollar', SOL.lower(): 'sol-wormhole'},
  'avalanche': {AVALANCHE_USDC.lower(): 'usd-coin'},
}
LIVE = {
  'exchange': 'arbitrum-usdc', 'base': 'solana', 'quote': 'usd', 'settlement': 'usd-coin',
  'url': 'https://app.gmx.io/trade/long?market=SOL&pool=SOL-USDC&chainId=42161',
}
GONE = {'exchange': 'arbitrum-usdc', 'base': 'solana', 'quote': 'usd', 'settlement': 'usd-coin', 'delisted': True}


def row(symbol: str, index: str = SOL, listed: bool = True, chain: str = 'arbitrum', short: str = USDC) -> dict:
  return {'chain': chain, 'symbol': symbol, 'index': index, 'short': short, 'listed': listed}


def instruments(fixture: list[dict], committed: dict) -> dict:
  return gmx.instruments(fixture, committed, TRANSLATIONS)


class GmxTest(unittest.TestCase):

  def test_committed_file_matches_generator(self):
    fixture, text = json.loads(gmx.FIXTURE.read_text()), gmx.OUTPUT.read_text()
    self.assertEqual(text, gmx.render(gmx.instruments(fixture, json.loads(text))),
                     'gmx.json differs from scripts/gmx.py output; run the script and commit the result')

  def test_record_keeps_perpetuals(self):
    """Swap-only pools are left out, every short token is kept; a disabled market is not listed."""
    def market(symbol: str, address: str, short: str = USDC, spot: bool = False) -> dict:
      return {'symbol': symbol, 'marketTokenAddress': address, 'indexTokenAddress': SOL,
              'shortTokenAddress': short, 'isListed': True, 'isSpotOnly': spot}
    markets = [market('SOL/USD [SOL-USDC]', '0x1'), market('SOL/USD [BTC-USDC]', '0x2'),
               market('SOL/USD [SOL-SOL]', '0x3', short=SOL), market('SWAP-ONLY [USDC-DAI]', '0x4', spot=True)]
    config = [{'marketTokenAddress': m['marketTokenAddress'], 'isDisabled': m['marketTokenAddress'] == '0x2'} for m in markets]
    self.assertEqual(gmx.record('arbitrum', markets, config), [
      row('SOL/USD [BTC-USDC]', listed=False), row('SOL/USD [SOL-SOL]', short=SOL), row('SOL/USD [SOL-USDC]'),
    ])

  def test_one_instrument_per_pool(self):
    out = instruments([row('SOL/USD [SOL-USDC]'), row('SOL/USD [BTC-USDC]', listed=False)], {})
    self.assertEqual(out, {'arbitrum-usdc:SOL/USD [SOL-USDC]': LIVE, 'arbitrum-usdc:SOL/USD [BTC-USDC]': GONE})

  def test_exchange_per_chain_and_short_token(self):
    """The pool's short token names the exchange and is its settlement, as gTrade's vault is."""
    out = instruments([
      row('SOL/USD [USDG-USDG]', short=USDG),
      row('BTC/USD [BTC-USDC]', AVALANCHE_BTC, chain='avalanche', short=AVALANCHE_USDC),
    ], {})
    self.assertEqual(out['arbitrum-usdg:SOL/USD [USDG-USDG]'], {
      'exchange': 'arbitrum-usdg', 'base': 'solana', 'quote': 'usd', 'settlement': 'global-dollar',
      'url': 'https://app.gmx.io/trade/long?market=SOL&pool=USDG-USDG&chainId=42161',
    })
    self.assertEqual(out['avalanche-usdc:BTC/USD [BTC-USDC]'], {
      'exchange': 'avalanche-usdc', 'base': 'bitcoin', 'quote': 'usd', 'settlement': 'usd-coin',
      'url': 'https://app.gmx.io/trade/long?market=BTC&pool=BTC-USDC&chainId=43114',
    })

  def test_single_token_pool_is_not_quanto(self):
    """A pool settled in a non-dollar token converts its USD P&L at the oracle price."""
    out = instruments([row('SOL/USD [SOL-SOL]', short=SOL)], {})
    self.assertEqual(out['arbitrum-sol:SOL/USD [SOL-SOL]'], {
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
    """Symbols are unique per chain only; the exchange tells the chains apart."""
    out = instruments([row('BTC/USD [BTC-USDC]', '0x47904963fc8b2340414262125aF798B9655E58Cd'),
                       row('BTC/USD [BTC-USDC]', AVALANCHE_BTC, chain='avalanche', short=AVALANCHE_USDC)], {})
    self.assertEqual(sorted(out), ['arbitrum-usdc:BTC/USD [BTC-USDC]', 'avalanche-usdc:BTC/USD [BTC-USDC]'])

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
    instrument = out['arbitrum-usdc:kPEPE/USD [PEPE-USDC]']
    self.assertEqual(instrument['base'], 'pepe')
    self.assertNotIn('multiplier', instrument)

  def test_committed_instruments_are_never_removed(self):
    """A pool GMX no longer returns stays, delisted; other exchanges' are left as they are."""
    index = {'exchange': 'perp', 'base': 'solana', 'quote': 'usd', 'settlement': 'usd-coin'}
    out = instruments([], {'arbitrum-usdc:SOL/USD [SOL-USDC]': LIVE, 'SOL/USD': index})
    self.assertEqual(out, {'arbitrum-usdc:SOL/USD [SOL-USDC]': GONE, 'SOL/USD': index})

  def test_unknown_index_token_fails(self):
    """A known ticker on another token is not guessed."""
    with self.assertRaisesRegex(ValueError, r'arbitrum SOL/USD \[SOL-USDC\]: 0xnew'):
      instruments([row('SOL/USD [SOL-USDC]', '0xnew')], {})

  def test_repeated_symbol_fails(self):
    with self.assertRaisesRegex(ValueError, r'two pools on arbitrum as SOL/USD \[SOL-USDC\]'):
      instruments([row('SOL/USD [SOL-USDC]'), row('SOL/USD [SOL-USDC]', listed=False)], {})

  def test_id_never_changes_asset(self):
    with self.assertRaisesRegex(ValueError, r'SOL/USD \[SOL-USDC\] is solana .* now pepe'):
      instruments([row('SOL/USD [SOL-USDC]', PEPE)], {'arbitrum-usdc:SOL/USD [SOL-USDC]': LIVE})

  def test_findings(self):
    a, b, c = (f'arbitrum-usdc:SOL/USD [{pool}]' for pool in ('A-USDC', 'B-USDC', 'C-USDC'))
    fixture = [row('SOL/USD [A-USDC]', listed=False), row('SOL/USD [B-USDC]'), row('SOL/USD [C-USDC]')]
    found = gmx.findings(fixture, {a: LIVE, b: GONE}, {a: GONE, b: LIVE, c: LIVE})
    self.assertEqual([f['fingerprint'].split(':')[0] for f in found], ['stale-listing', 'delisted-live', 'untranslated-market'])

  def test_findings_of_a_pool_no_longer_returned(self):
    id = 'arbitrum-usdc:SOL/USD [SOL-USDC]'
    found, = gmx.findings([], {id: LIVE}, {id: GONE})
    self.assertFalse(found['evidence']['venue_lists_it'])


if __name__ == '__main__':
  unittest.main()
