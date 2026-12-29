"""Veranta's instruments are generated, not hand-written: `scripts/veranta.py` rebuilds
`data/instruments/perpetual/veranta.json` from a recording of Veranta's data API
(`scripts/veranta_fixture.json`), and CI fails when the committed file drifts from it.

Refresh both with `PYTHONPATH=lib/src .venv/bin/python scripts/veranta.py --refresh`."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))

import veranta  # noqa: E402  # pyright: ignore[reportMissingImports]

TICKERS = {'BTC': 'bitcoin', 'USD': 'usd', 'JPY': 'japanese-yen', 'KRW': 'south-korean-won', 'TRY': 'turkish-lira',
           '005930': 'samsung-electronics'}


class VerantaTest(unittest.TestCase):

  def test_committed_file_matches_generator(self):
    """The committed file is exactly what the generator makes from the fixture."""
    pairs = json.loads(veranta.FIXTURE.read_text())
    text = veranta.OUTPUT.read_text()
    self.assertEqual(text, veranta.render(veranta.instruments(pairs, json.loads(text))),
                     'veranta.json differs from scripts/veranta.py output; run the script and commit the result')

  def test_fixture_is_in_its_canonical_form(self):
    """A hand-edited fixture is caught: it must read back as `dump_fixture` writes it."""
    text = veranta.FIXTURE.read_text()
    self.assertEqual(text, veranta.dump_fixture(json.loads(text)))

  def test_listing_upside_and_quanto(self):
    """One instrument per pair; the Upside twin shares its base; a close-only or unlisted
    pair is kept as `delisted` without a URL, or skipped when its ticker is not mapped or
    the pair is excluded (USD/KRW never had a feed); quanto wherever the quote is not USD."""
    pairs = [[0, 'BTC', 'USD', True, False], [1, 'BTC_UPSIDE', 'USD', True, False], [2, 'USD', 'JPY', True, False],
             [3, '005930', 'KRW', True, False], [4, 'USD', 'TRY', False, True], [5, 'SHIB', 'USD', False, True],
             [6, '', '', False, False], [7, 'USD', 'KRW', False, False]]
    out = veranta.instruments(pairs, {}, TICKERS)
    self.assertEqual(list(out), ['005930/KRW', 'BTC/USD', 'BTC_UPSIDE/USD', 'USD/JPY', 'USD/TRY'])
    self.assertEqual(out['BTC_UPSIDE/USD']['base'], 'bitcoin')
    self.assertEqual(out['BTC_UPSIDE/USD']['url'], 'https://www.veranta.xyz/trade?asset=BTC_UPSIDE-USD')
    self.assertNotIn('quanto', out['BTC/USD'])
    self.assertIs(out['USD/JPY']['quanto'], True)
    self.assertIs(out['005930/KRW']['quanto'], True)
    self.assertIs(out['USD/TRY']['delisted'], True)
    self.assertNotIn('url', out['USD/TRY'])
    self.assertEqual(out['BTC/USD']['settlement'], 'usd-coin')

  def test_upside_twin_is_labelled(self):
    """An Upside pair is labelled where the plain pair is there too, and only there."""
    out = veranta.instruments([[0, 'BTC', 'USD', True, False], [1, 'BTC_UPSIDE', 'USD', True, False]], {}, TICKERS)
    self.assertEqual(list(out['BTC_UPSIDE/USD']), ['exchange', 'base', 'quote', 'settlement', 'label', 'url'])
    self.assertEqual(out['BTC_UPSIDE/USD']['label'], 'Upside')
    self.assertNotIn('label', out['BTC/USD'])
    alone = veranta.instruments([[1, 'BTC_UPSIDE', 'USD', True, False]], {}, TICKERS)
    self.assertNotIn('label', alone['BTC_UPSIDE/USD'])

  def test_other_twins_fail(self):
    with self.assertRaisesRegex(ValueError, 'read the same'):
      veranta.instruments([[0, 'BTC', 'USD', True, False], [1, 'BTCDEGEN', 'USD', True, False]], {},
                          TICKERS | {'BTCDEGEN': 'bitcoin'})

  def test_unmapped_listed_ticker_fails(self):
    with self.assertRaisesRegex(ValueError, 'NEWCOIN'):
      veranta.instruments([[0, 'NEWCOIN', 'USD', True, False]], {}, TICKERS)

  def test_instruments_are_never_removed(self):
    """An id the API no longer lists stays, `delisted` and without its URL."""
    committed = {'OLD/USD': {'exchange': 'perp', 'base': 'bitcoin', 'quote': 'usd', 'settlement': 'usd-coin',
                             'url': 'https://www.veranta.xyz/trade?asset=OLD-USD'}}
    out = veranta.instruments([], committed, TICKERS)
    self.assertEqual(out['OLD/USD'], {'exchange': 'perp', 'base': 'bitcoin', 'quote': 'usd', 'settlement': 'usd-coin',
                                      'delisted': True})


if __name__ == '__main__':
  unittest.main()
