"""gTrade's instruments are generated, not hand-written: `scripts/gtrade.py` rebuilds
`data/instruments/perpetual/gtrade.json` from a recording of gTrade's backend
(`scripts/gtrade_fixture.json`), and CI fails when the committed file drifts from it.

Refresh both with `PYTHONPATH=lib/src .venv/bin/python scripts/gtrade.py --refresh`."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))

import gtrade  # noqa: E402  # pyright: ignore[reportMissingImports]


def chain(pairs: list[list], vaults: dict[str, list[str]], inactive: tuple[str, ...] = (),
          trading_state: int = 0, groups: tuple[str, ...] = ('crypto',)) -> dict:
  """A minimal recorded chain: `pairs` as `[from, to, group, maxLeverage]`, each vault's
  open-interest caps; `inactive` names the collateral symbols the backend reports
  `isActive` false; `trading_state` 1 is a close-only chain."""
  return {
    'refreshed': None, 'trading_state': trading_state, 'groups': list(groups), 'pairs': pairs,
    'collaterals': [{'symbol': s, 'address': a, 'active': s not in inactive, 'pairs': rows} for (s, a), rows in
                    ((tuple(k.split('@')), v) for k, v in vaults.items())],
  }


USDC = 'USDC@0xaf88d065e77c8cC2239327C5EDb3A432268e5831'
WETH = 'WETH@0x82aF49447D8a07e3bd95BD0d56f35241523fBab1'
DAI = 'DAI@0xDA10009cBd5D07dd0CeCc66161FC93D7c9000da1'
TICKERS = {'BTC': 'bitcoin', 'BTCDEGEN': 'bitcoin', 'BTC1000': 'bitcoin', 'TSLA': 'tesla', 'USD': 'usd', 'JPY': 'japanese-yen'}
GROUPS = ('crypto', 'crypto-degen-ladder', 'crypto-top-ladder', 'stocks')


class GtradeTest(unittest.TestCase):

  def test_committed_file_matches_generator(self):
    """The committed file is exactly what the generator makes from the fixture."""
    fixture = json.loads(gtrade.FIXTURE.read_text())
    text = gtrade.OUTPUT.read_text()
    self.assertEqual(text, gtrade.render(gtrade.instruments(fixture, json.loads(text))),
                     'gtrade.json differs from scripts/gtrade.py output; run the script and commit the result')

  def test_fixture_is_in_its_canonical_form(self):
    """A hand-edited fixture is caught: it must read back as `dump_fixture` writes it."""
    text = gtrade.FIXTURE.read_text()
    self.assertEqual(text, gtrade.dump_fixture(json.loads(text)))

  def test_listing_vaults_and_quanto(self):
    """One instrument per vault; vaults without an OI cap are left out; a delisted pair
    (maxLeverage 1) is kept as `delisted` without a URL, or skipped when its ticker is not
    mapped; quanto wherever the quote is not the collateral's peg (FX on USDC,
    dollar pairs and FX on WETH alike)."""
    fx = {'arbitrum': chain(
      [['BTC', 'USD', 0, 0], ['ETH', 'USD', 0, 1], ['USD', 'JPY', 0, 0], ['TSLA_1', 'USD', 0, 0], ['TSLA', 'USD', 0, 1]],
      {USDC: ['1', '1', '1', '0', '1'],
       WETH: ['1', '1', '1', '1', '1']},
    )}
    out = gtrade.instruments(fx, {}, TICKERS)
    self.assertEqual(list(out), ['arbitrum-usdc:BTC/USD', 'arbitrum-usdc:TSLA/USD', 'arbitrum-usdc:USD/JPY',
                                 'arbitrum-weth:BTC/USD', 'arbitrum-weth:TSLA/USD', 'arbitrum-weth:TSLA_1/USD',
                                 'arbitrum-weth:USD/JPY'])
    self.assertIs(out['arbitrum-usdc:TSLA/USD']['delisted'], True)
    self.assertNotIn('url', out['arbitrum-usdc:TSLA/USD'])
    self.assertNotIn('delisted', out['arbitrum-weth:TSLA_1/USD'])
    self.assertNotIn('quanto', out['arbitrum-usdc:BTC/USD'])
    self.assertIs(out['arbitrum-usdc:USD/JPY']['quanto'], True)
    self.assertIs(out['arbitrum-weth:BTC/USD']['quanto'], True)
    self.assertIs(out['arbitrum-weth:USD/JPY']['quanto'], True)
    self.assertEqual(out['arbitrum-weth:TSLA_1/USD']['base'], 'tesla')
    self.assertEqual(out['arbitrum-weth:TSLA_1/USD']['url'], 'https://gains.trade/trading#TSLA-USD')
    self.assertEqual(out['arbitrum-usdc:BTC/USD']['settlement'], 'usd-coin')

  def test_app_pair_follows_the_trading_page(self):
    """`#TSLA-USD` opens the highest `TSLA_<n>` listing when the plain pair exists; a
    fragment with `_`, or a second listing without its plain pair, falls back."""
    pairs = [['BTC', 'USD', 0, 0], ['TSLA', 'USD', 0, 1], ['TSLA_1', 'USD', 0, 1], ['TSLA_2', 'USD', 0, 0],
             ['NFLX_1', 'USD', 0, 0], ['USD', 'JPY', 0, 0]]
    self.assertEqual(gtrade.app_pair(pairs, 'TSLA-USD'), 3)
    self.assertEqual(gtrade.app_pair(pairs, 'tsla-usd'), 3)
    self.assertEqual(gtrade.app_pair(pairs, 'USD-JPY'), 5)
    self.assertIsNone(gtrade.app_pair(pairs, 'TSLA_2-USD'))
    self.assertIsNone(gtrade.app_pair(pairs, 'NFLX-USD'))
    self.assertIsNone(gtrade.app_pair(pairs, 'BTCUSD'))

  def test_url_the_app_opens_elsewhere_fails(self):
    """A listed pair whose URL the app routes to another pair index fails the run: here
    the plain TSLA, which `#TSLA-USD` no longer opens once TSLA_1 exists."""
    fx = {'arbitrum': chain([['TSLA', 'USD', 0, 0], ['TSLA_1', 'USD', 0, 0]], {USDC: ['1'] * 2})}
    with self.assertRaises(ValueError) as e:
      gtrade.instruments(fx, {}, TICKERS)
    self.assertIn('arbitrum-usdc:TSLA/USD: https://gains.trade/trading#TSLA-USD', str(e.exception))
    self.assertNotIn('TSLA_1/USD:', str(e.exception))

  def test_committed_second_listings_have_urls(self):
    """The listed `_1` stock re-listings (now the only live ones) link to their page."""
    out = json.loads(gtrade.OUTPUT.read_text())
    seconds = {k: v for k, v in out.items() if '_' in k.split(':', 1)[1] and not v.get('delisted')}
    self.assertTrue(seconds)
    for id, inst in seconds.items():
      self.assertEqual(inst.get('url'), 'https://gains.trade/trading#' + id.split(':')[1].split('_')[0] + '-USD', id)

  def test_close_only_chain_is_kept_delisted(self):
    """On a chain that only takes closes (MegaETH) every instrument is delisted, also a
    pair whose maxLeverage is not 1."""
    fx = {'arbitrum': chain([['BTC', 'USD', 0, 1], ['USD', 'JPY', 0, 0]], {USDC: ['1'] * 2},
                            trading_state=1)}
    out = gtrade.instruments(fx, {}, TICKERS)
    self.assertEqual(list(out), ['arbitrum-usdc:BTC/USD', 'arbitrum-usdc:USD/JPY'])
    for id, inst in out.items():
      self.assertIs(inst['delisted'], True, id)
      self.assertNotIn('url', inst)

  def test_committed_instrument_is_never_removed(self):
    """One the fixture no longer lists (its cap dropped to 0) stays, `delisted` and without a
    URL, on every later run too; it is live again once the venue lists it again."""
    def btc(cap: str) -> dict:
      return {'arbitrum': chain([['BTC', 'USD', 0, 0]], {USDC: [cap]})}
    live = gtrade.instruments(btc('1'), {}, TICKERS)
    closed = gtrade.instruments(btc('0'), live, TICKERS)
    self.assertEqual(closed, {'arbitrum-usdc:BTC/USD': {
      'exchange': 'arbitrum-usdc', 'base': 'bitcoin', 'quote': 'usd', 'settlement': 'usd-coin', 'delisted': True,
    }})
    self.assertEqual(gtrade.instruments(btc('0'), closed, TICKERS), closed)
    self.assertEqual(gtrade.instruments(btc('1'), closed, TICKERS), live)

  def test_unknown_ticker_fails_with_list(self):
    """A new listing is not guessed: the run fails naming every unmapped ticker."""
    fx = {'arbitrum': chain(
      [['NEWCOIN', 'USD', 0, 0], ['BRUN', 'USD', 0, 0], ['BTC', 'CHF', 0, 0]],
      {USDC: ['1'] * 3},
    )}
    with self.assertRaises(ValueError) as e:
      gtrade.instruments(fx, {}, TICKERS)
    message = str(e.exception)
    self.assertIn('NEWCOIN: arbitrum-usdc:NEWCOIN/USD', message)
    self.assertIn('CHF: arbitrum-usdc:BTC/CHF', message)
    self.assertNotIn('BRUN', message)

  def test_close_only_vaults_are_kept_delisted(self):
    """A vault that takes no new trades (DAI, in CLOSE_ONLY; or one the backend reports
    inactive) keeps its instruments, so open positions still map, marked `delisted` and
    without a trading-page URL; the other vaults are untouched."""
    rows = ['1', '1']
    fx = {'arbitrum': chain([['BTC', 'USD', 0, 0], ['ETH', 'USD', 0, 1]], {USDC: rows, DAI: rows, WETH: rows},
                            inactive=('WETH',))}
    out = gtrade.instruments(fx, {}, TICKERS)
    self.assertEqual(list(out), ['arbitrum-dai:BTC/USD', 'arbitrum-usdc:BTC/USD', 'arbitrum-weth:BTC/USD'])
    for id in ('arbitrum-dai:BTC/USD', 'arbitrum-weth:BTC/USD'):
      self.assertIs(out[id]['delisted'], True, id)
      self.assertNotIn('url', out[id])
    self.assertNotIn('delisted', out['arbitrum-usdc:BTC/USD'])
    self.assertIn('url', out['arbitrum-usdc:BTC/USD'])

  def test_committed_dai_instruments_are_delisted(self):
    """Every DAI instrument in the committed file is delisted."""
    out = json.loads(gtrade.OUTPUT.read_text())
    dai = {k for k, v in out.items() if v['exchange'].endswith('-dai')}
    self.assertTrue(dai)
    self.assertTrue(all(out[k].get('delisted') for k in dai))

  def test_committed_quanto_is_uniform(self):
    """gTrade pays every pair the same way, so every committed instrument whose quote
    differs from its settlement's peg is `quanto: true`, and no other one sets it."""
    out = json.loads(gtrade.OUTPUT.read_text())
    cross = {k for k, v in out.items() if v['quote'] != gtrade._pegged_to(v['settlement'])}
    self.assertTrue(cross)
    self.assertEqual({k for k, v in out.items() if 'quanto' in v}, cross)
    self.assertEqual({out[k]['quanto'] for k in cross}, {True})

  def test_changes_summary(self):
    """The weekly refresh's pull request lists the ids added and changed."""
    old = {'a': {'base': 'x'}, 'b': {'base': 'y', 'url': 'u'}}
    new = {'a': {'base': 'x'}, 'b': {'base': 'y', 'delisted': True}, 'd': {'base': 'w'}}
    text = gtrade.changes(old, new)
    self.assertIn('1 added, 1 changed', text)
    self.assertIn('### Added (1)\n\n- `d`', text)
    self.assertIn('- `b`: `delisted`, `url`', text)
    self.assertEqual(gtrade.changes(old, old), 'No change to `gtrade.json`.\n')
    self.assertIn('- ... and 1 more', gtrade.changes({}, {'a': {}, 'b': {}}, limit=1))

  def test_degen_pairs_are_separate_instruments(self):
    """DEGEN pairs share the base asset, keep their own id and carry a label."""
    out = json.loads(gtrade.OUTPUT.read_text())
    degen = out['arbitrum-usdc:BTCDEGEN/USD']
    self.assertEqual(degen['base'], out['arbitrum-usdc:BTC/USD']['base'])
    self.assertEqual((degen['label'], out['arbitrum-usdc:BTC1000/USD']['label']), ('Degen', '1000x'))
    self.assertNotIn('label', out['arbitrum-usdc:BTC/USD'])

  def test_twins_are_labelled_by_group(self):
    """A Degen or 1000x pair is labelled where its vault also lists the plain pair, and only there."""
    fx = {'arbitrum': chain(
      [['BTC', 'USD', 0, 0], ['BTCDEGEN', 'USD', 1, 0], ['BTC1000', 'USD', 2, 0]],
      {USDC: ['1', '1', '1'], WETH: ['0', '1', '0']}, groups=GROUPS,
    )}
    out = gtrade.instruments(fx, {}, TICKERS)
    self.assertEqual({id: inst.get('label') for id, inst in out.items()}, {
      'arbitrum-usdc:BTC/USD': None, 'arbitrum-usdc:BTC1000/USD': '1000x', 'arbitrum-usdc:BTCDEGEN/USD': 'Degen',
      'arbitrum-weth:BTCDEGEN/USD': None,
    })
    self.assertEqual(list(out['arbitrum-usdc:BTCDEGEN/USD']), ['exchange', 'base', 'quote', 'settlement', 'label', 'url'])

  def test_twin_in_an_unlabelled_group_fails(self):
    fx = {'arbitrum': chain([['BTC', 'USD', 0, 0], ['BTCDEGEN', 'USD', 3, 0]], {USDC: ['1', '1']}, groups=GROUPS)}
    with self.assertRaisesRegex(ValueError, r'arbitrum-usdc:BTCDEGEN/USD \(stocks\)'):
      gtrade.instruments(fx, {}, TICKERS)

  def test_committed_labels(self):
    out = json.loads(gtrade.OUTPUT.read_text())
    labels = [inst['label'] for inst in out.values() if 'label' in inst]
    self.assertEqual((labels.count('Degen'), labels.count('1000x')), (39, 6))


if __name__ == '__main__':
  unittest.main()
