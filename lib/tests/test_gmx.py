"""GMX's `arbitrum-usdc` instruments are generated: `scripts/gmx.py` builds them from a
recording of GMX's API (`scripts/gmx_fixture.json`), and CI fails when they drift from it."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))

import gmx  # noqa: E402  # pyright: ignore[reportMissingImports]

SOL = '0x2bcC6D6CdBbDC0a4071e48bb3B969b06B3330c07'
PEPE = '0x25d887Ce7a35172C62FeBFD67a1856F20FaEbB00'
LIVE = {
  'exchange': 'arbitrum-usdc', 'base': 'solana', 'quote': 'usd', 'settlement': 'usd-coin',
  'url': 'https://app.gmx.io/trade/long?market=SOL&pool=SOL-USDC&chainId=42161',
}
GONE = {'exchange': 'arbitrum-usdc', 'base': 'solana', 'quote': 'usd', 'settlement': 'usd-coin', 'delisted': True}


def row(symbol: str, index: str = SOL, listed: bool = True) -> dict:
  return {'symbol': symbol, 'index': index, 'listed': listed}


class GmxTest(unittest.TestCase):

  def test_committed_file_matches_generator(self):
    fixture, text = json.loads(gmx.FIXTURE.read_text()), gmx.OUTPUT.read_text()
    self.assertEqual(text, gmx.render(gmx.instruments(fixture, json.loads(text))),
                     'gmx.json differs from scripts/gmx.py output; run the script and commit the result')

  def test_record_keeps_usdc_perpetuals(self):
    """Swap-only pools and other short tokens are left out; a disabled market is not listed."""
    def market(symbol: str, address: str, short: str = gmx.USDC, spot: bool = False) -> dict:
      return {'symbol': symbol, 'marketTokenAddress': address, 'indexTokenAddress': SOL,
              'shortTokenAddress': short, 'isListed': True, 'isSpotOnly': spot}
    markets = [market('SOL/USD [SOL-USDC]', '0x1'), market('SOL/USD [BTC-USDC]', '0x2'),
               market('SOL/USD [SOL-SOL]', '0x3', short=SOL), market('SWAP-ONLY [USDC-DAI]', '0x4', spot=True)]
    config = [{'marketTokenAddress': m['marketTokenAddress'], 'isDisabled': m['marketTokenAddress'] == '0x2'} for m in markets]
    self.assertEqual(gmx.record(markets, config), [row('SOL/USD [BTC-USDC]', listed=False), row('SOL/USD [SOL-USDC]')])

  def test_one_instrument_per_pool(self):
    out = gmx.instruments([row('SOL/USD [SOL-USDC]'), row('SOL/USD [BTC-USDC]', listed=False)], {})
    self.assertEqual(out, {'arbitrum-usdc:SOL/USD [SOL-USDC]': LIVE, 'arbitrum-usdc:SOL/USD [BTC-USDC]': GONE})

  def test_k_names_are_per_token(self):
    """GMX prices kPEPE per 1 PEPE."""
    out = gmx.instruments([row('kPEPE/USD [PEPE-USDC]', PEPE)], {})
    instrument = out['arbitrum-usdc:kPEPE/USD [PEPE-USDC]']
    self.assertEqual(instrument['base'], 'pepe')
    self.assertNotIn('multiplier', instrument)

  def test_committed_instruments_are_never_removed(self):
    """A pool GMX no longer returns stays, delisted; other exchanges' are left as they are."""
    index = {'exchange': 'perp', 'base': 'solana', 'quote': 'usd', 'settlement': 'usd-coin'}
    out = gmx.instruments([], {'arbitrum-usdc:SOL/USD [SOL-USDC]': LIVE, 'SOL/USD': index})
    self.assertEqual(out, {'arbitrum-usdc:SOL/USD [SOL-USDC]': GONE, 'SOL/USD': index})

  def test_unknown_index_token_fails(self):
    """A known ticker on another token is not guessed."""
    with self.assertRaisesRegex(ValueError, r'SOL/USD \[SOL-USDC\]: 0xnew'):
      gmx.instruments([row('SOL/USD [SOL-USDC]', '0xnew')], {})

  def test_repeated_symbol_fails(self):
    with self.assertRaisesRegex(ValueError, r'two pools as SOL/USD \[SOL-USDC\]'):
      gmx.instruments([row('SOL/USD [SOL-USDC]'), row('SOL/USD [SOL-USDC]', listed=False)], {})

  def test_id_never_changes_asset(self):
    with self.assertRaisesRegex(ValueError, r'SOL/USD \[SOL-USDC\] is solana .* now pepe'):
      gmx.instruments([row('SOL/USD [SOL-USDC]', PEPE)], {'arbitrum-usdc:SOL/USD [SOL-USDC]': LIVE})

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
