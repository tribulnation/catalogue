#!/usr/bin/env python3
"""Fill in the `url` field of spot and perpetual instruments.

Each supported platform has a rule that builds the trading page URL from the
instrument ID (and, where the platform's URLs are split by asset, from the
base/quote symbols parsed out of the ID). Run it after adding instruments:

    PYTHONPATH=lib/src .venv/bin/python scripts/instrument_urls.py

Existing URLs are kept as-is unless `--overwrite` is passed, so hand-written
URLs survive a regeneration. Delisted instruments are left without a URL: their
trading pages are gone.
"""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote

from typing_extensions import Callable, Mapping

Instrument = Mapping[str, object]

# Kraken lists bitcoin as XBT and dogecoin as XDG, but its trading pages use BTC/DOGE.
_KRAKEN_SYMBOLS = {'XBT': 'BTC', 'XDG': 'DOGE'}

_HYPERLIQUID_SPOT_INDEX = re.compile(r':\d+$')

# A Lighter market quoted in any of these is named by its base leg alone; only a
# foreign-currency quote (USDJPY, USDKRW) puts both legs in the page's symbol.
_LIGHTER_USD_QUOTES = frozenset({'usd-coin', 'tether', 'usd'})

# Lighter names a few markets differently from the asset's own symbol; FX perps carry
# the full pair.
_LIGHTER_SYMBOLS = {
  'brent': 'BRENTOIL',
  'natural-gas': 'NATGAS',
  'toncoin': 'GRAM',
  'euro': 'EURUSD',
  'british-pound': 'GBPUSD',
  'australian-dollar': 'AUDUSD',
  'new-zealand-dollar': 'NZDUSD',
  'alibaba-group-adr': 'BABA',
  'cxmt': 'CXMT',
  'kioxia': 'KIOXIA',
  'minimax': 'MINIMAX',
  'pop-mart': 'POPMART',
  'shein': 'SHEIN',
  'tencent-holdings': 'TENCENT',
  'unitree-robotics': 'UNITREE',
  'xiaomi': 'XIAOMI',
  'zhipu-ai': 'ZHIPU',
  'anthropic': 'ANTHROPIC',
  'openai': 'OPENAI',
  'hyundai-motor': 'HYUNDAIUSD',
  'samsung-electronics': 'SAMSUNGUSD',
  'sk-hynix': 'SKHYNIXUSD',
  'semiconductor-manufacturing-international': 'SMIC',
  'stablecoinx': 'STABLECOINX',
  'story': 'DATA',
}

# A Lighter market whose page symbol differs from the one its base asset gives, by
# market ID: two markets on one asset (pre-IPO ANTHROPIC and the listed ANT share).
_LIGHTER_MARKET_SYMBOLS = {
  '10902': 'ANT',
}


class Symbols:
  """Platform-native asset symbols, used to split concatenated instrument IDs."""

  def __init__(self, data: Path):
    self.assets = {
      file.stem: json.loads(file.read_text())
      for file in (data / 'assets').glob('*.json')
    }
    self.translations: dict[str, dict[str, set[str]]] = {}
    for file in (data / 'asset_translations').glob('*.json'):
      platform: dict[str, set[str]] = {}
      for symbol, asset in json.loads(file.read_text()).items():
        platform.setdefault(asset, set()).add(symbol)
      self.translations[file.stem] = platform

  def candidates(self, platform: str, asset: str) -> set[str]:
    symbols = set(self.translations.get(platform, {}).get(asset, ()))
    if (catalogue_symbol := self.assets.get(asset, {}).get('symbol')) is not None:
      symbols.add(catalogue_symbol)
    if asset == 'bitcoin':
      symbols.add('XBT')
    return symbols

  def split(self, platform: str, id: str, instrument: Instrument) -> tuple[str, str]:
    """Split a concatenated ID (e.g. `1INCHUSDT`) into its base and quote symbols.

    Several quote symbols can match as a suffix (Kraken knows bitcoin as both
    `XBT` and `XXBT`, so `SNXXBT` splits as either `SNX`/`XBT` or `SN`/`XXBT`),
    so a split whose remainder is a known base symbol wins over a longer one.
    """
    bases = {b.upper() for b in self.candidates(platform, str(instrument['base']))}
    quotes = self.candidates(platform, str(instrument['quote']))
    matches = [q for q in quotes if len(id) > len(q) and id.upper().endswith(q.upper())]
    if not matches:
      raise ValueError(f'Cannot split "{id}" on "{platform}": no quote symbol in {sorted(quotes)}')
    quote = max(matches, key=lambda q: (id[: len(id) - len(q)].upper() in bases, len(q)))
    return id[: len(id) - len(quote)], id[len(id) - len(quote) :]


def _kraken_symbol(symbol: str) -> str:
  return _KRAKEN_SYMBOLS.get(symbol.upper(), symbol.upper()).lower()


def _bitget_margin(instrument: Instrument) -> str:
  if str(instrument['settlement']) == 'usd-coin':
    return 'usdc'
  if str(instrument['settlement']) == 'tether':
    return 'usdt'
  return 'coin'


def bitget_perpetual_url(id: str, instrument: Instrument, symbols: Symbols) -> str | None:
  """Use UTA coin pages without misdirecting a distinct Classic instrument."""
  if instrument.get('exchange') == 'coin-classic':
    # A Classic-specific route has not been verified; the `_CM` page is UTA.
    return None
  margin = _bitget_margin(instrument)
  web_id = f'{id.removesuffix("_CM")}_CM' if margin == 'coin' else id
  return f'https://www.bitget.com/futures/{margin}/{web_id}'


def _lighter_symbol(asset: str, symbols: Symbols) -> str:
  """Lighter's pages use the market symbol, not its numeric market ID; the catalogue
  asset's own symbol spells it."""
  return _LIGHTER_SYMBOLS.get(asset, str(symbols.assets[asset]['symbol']))


def lighter_perpetual_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """`/trade/<SYMBOL>`, with a contract multiplier's prefix (`1000PEPE`). A market
  quoted in a foreign currency names both legs (`USDJPY`); a dollar quote, whichever
  dollar asset it is, names the base leg alone (`ETH`, `NVDA`). A market listed in
  `_LIGHTER_MARKET_SYMBOLS` takes the symbol given there for its base leg."""
  symbol = _LIGHTER_MARKET_SYMBOLS.get(id) or _lighter_symbol(str(instrument['base']), symbols)
  if instrument.get('quote') not in _LIGHTER_USD_QUOTES:
    symbol += _lighter_symbol(str(instrument['quote']), symbols)
  multiplier = instrument.get('multiplier')
  prefix = str(multiplier) if multiplier is not None else ''
  return f'https://app.lighter.xyz/trade/{prefix}{symbol}'


# RISEx names a few markets differently from the asset's own symbol.
_RISEX_SYMBOLS = {
  'west-texas-intermediate': 'CL',
  'brent': 'BZ',
  'sk-hynix': 'SKHYNIX',
  'anthropic': 'ANT',
  'pearl': 'PEARL',
  'samsung-electronics': 'SAMSUNG',
}


def risex_perpetual_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """`/trade/<SYMBOL>`: the app's product id is the market name without its `/USDC`
  quote (`BTC/USDC` is `BTC`, `1000PEPE/USDC` is `1000PEPE`), never the numeric
  market ID the instrument is keyed by."""
  asset = str(instrument['base'])
  symbol = _RISEX_SYMBOLS.get(asset, str(symbols.assets[asset]['symbol']))
  multiplier = instrument.get('multiplier')
  prefix = str(multiplier) if multiplier is not None else ''
  return f'https://www.rise.trade/trade/{prefix}{symbol}'


def margin_trade_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """`/trade/<market>`, the pair's `/` spelled `-` (`PEARL/USDC` -> `PEARL-USDC`)."""
  return f'https://margin.trade/trade/{id.replace("/", "-")}'


def bitfinex_pair(id: str) -> str:
  """Bitfinex writes a pair of two 3-letter codes without a separator (`ADABTC`) and
  longer ones with `:` (`AAVE:USD`); its trading pages always use the `:` form."""
  return id if ':' in id else f'{id[:3]}:{id[3:]}'


def woox_spot_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """`SPOT_BTC_USDT` trades at `/trade/BTC_USDT`."""
  return f'https://woox.io/en/trade/{id.removeprefix("SPOT_")}'


def woox_perpetual_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """`PERP_BTC_USDT` trades at `/trade/BTC_PERP`."""
  return f'https://woox.io/en/trade/{id.split("_")[1]}_PERP'


def bitstamp_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """`BTC/EUR` trades at `/trade/btceur/`, `BTC/USD-PERP` at `/trade/btcusd-perp/`."""
  return f'https://www.bitstamp.net/trade/{id.replace("/", "").lower()}/'


def bitso_spot_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """`btc_mxn` trades at Bitso Alpha's `/alpha/btc/mxn` (a pair not offered in the
  reader's region redirects to BTC/MXN with `?pair_unavailable=`)."""
  base, quote = id.split('_')
  return f'https://bitso.com/alpha/{base}/{quote}'


def blofin_perpetual_url(id: str, instrument: Instrument, symbols: Symbols) -> str | None:
  """USDT-margined `ETH-USDT` trades at `/futures/ETH-USDT`; the USDC and coin-margined
  routes have not been verified."""
  if instrument.get('settlement') != 'tether':
    return None
  return f'https://blofin.com/futures/{id}'


def okx_perpetual_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """`BTC-USDT-SWAP` trades at `/trade-swap/btc-usdt-swap`. An X-Perp's page names its
  tenor, not its expiry: `BTC-USD_UM_XPERP-310404` trades at
  `/trade-futures/btc-usd_um_xperp-5yearly`; the dated path opens another market."""
  if '_XPERP-' in id:
    return f'https://www.okx.com/trade-futures/{id.rsplit("-", 1)[0].lower()}-5yearly'
  return f'https://www.okx.com/trade-swap/{id.lower()}'


def ostium_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """`BTC-USD` trades at `/trade?from=BTC&to=USD`."""
  base, quote = id.split('-')
  return f'https://app.ostium.com/trade?from={base}&to={quote}'


def gtrade_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """`arbitrum-usdc:BTC/USD` trades at `/trading#BTC-USD` (the pair only: the chain and
  collateral are picked in the app). A second listing of a stock (`TSLA_1/USD`) trades at
  its plain ticker's fragment, `#TSLA-USD`: the app sends a fragment holding `_` to
  BTC/USD, and opens the highest `<ticker>_<n>` listing for `<ticker>` when the chain also
  has the plain pair (its `stockPairToActiveStockSplit`). `scripts/gtrade.py` checks
  that every URL it writes opens the instrument's own pair index."""
  pair = id.split(':', 1)[1]
  base, quote = pair.split('/')
  return f'https://gains.trade/trading#{base.split("_")[0]}-{quote}'


def gmx_url(id: str, instrument: Instrument, symbols: Symbols) -> str | None:
  """`arbitrum-usdc:SOL/USD [BTC-USDC]` trades at `?market=SOL&pool=BTC-USDC`. The app knows
  `kPEPE` as `PEPE`, and opens BTC/USD for a name it doesn't know. None for the ids that
  name no pool (`SOL/USD`)."""
  if '[' not in id:
    return None
  base, pool = id.split(':', 1)[1].removesuffix(']').split('/USD [')
  return f'https://app.gmx.io/trade/long?market={base.removeprefix("k")}&pool={pool}&chainId=42161'


def veranta_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """`BTC/USD` trades at `/trade?asset=BTC-USD`; the Upside twin `ETH_UPSIDE/USD` at
  `?asset=ETH_UPSIDE-USD`, and `SK HYNIX/USD` with its space encoded (`SK%20HYNIX-USD`)."""
  return 'https://www.veranta.xyz/trade?asset=' + quote(id.replace('/', '-'))


def pionex_perpetual_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """`BTC_USDT_PERP` trades at `/futures/BTC.PERP_USDT/Manual`."""
  base, quote, _ = id.split('_')
  return f'https://www.pionex.com/en/futures/{base}.PERP_{quote}/Manual'


def nado_spot_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """The app selects a spot market by its `<token>/USDT0` name, case-insensitively.

  Wrapped xStocks (`wAAPLx`) are listed under the xStock's own symbol (`AAPLx`).
  """
  token = id[1:] if id.startswith('w') and id.endswith('x') else id
  return f'https://app.nado.xyz/spot?market={token}%2FUSDT0'


Rule = Callable[[str, Instrument, Symbols], str | None]

SPOT_RULES: dict[str, Rule] = {
  'aster': lambda id, inst, sym: f'https://www.asterdex.com/en/trade/pro/spot/{id}',
  'backpack': lambda id, inst, sym: 'https://backpack.exchange/trade/' + id.replace('_USDC', '_USD'),
  'deribit': lambda id, inst, sym: f'https://www.deribit.com/spot/{id}',
  'derive': lambda id, inst, sym: f'https://app.derive.xyz/trade/spot?symbol={id}',
  'binance': lambda id, inst, sym: 'https://www.binance.com/en/trade/{}_{}'.format(*sym.split('binance', id, inst)),
  'bit2me': lambda id, inst, sym: 'https://pro.bit2me.com/exchange/' + id.replace('/', '-'),
  'bitso': bitso_spot_url,
  'bitstamp': bitstamp_url,
  'bingx': lambda id, inst, sym: 'https://bingx.com/en/spot/{}/'.format(id.replace('-', '')),
  'bitfinex': lambda id, inst, sym: f'https://trading.bitfinex.com/t/{bitfinex_pair(id)}?type=exchange',
  'bitget': lambda id, inst, sym: f'https://www.bitget.com/spot/{id}',
  'btse': lambda id, inst, sym: f'https://www.btse.com/en/trading/{id}',
  'bullish': lambda id, inst, sym: f'https://exchange.bullish.com/trade/{id}',
  'bybit': lambda id, inst, sym: 'https://www.bybit.com/en/trade/spot/{}/{}'.format(*sym.split('bybit', id, inst)),
  'coinbase': lambda id, inst, sym: f'https://www.coinbase.com/advanced-trade/spot/{id}',
  'coinw': lambda id, inst, sym: 'https://www.coinw.com/spot/{}'.format(id.replace('_', '').lower()),
  'crypto-com': lambda id, inst, sym: f'https://crypto.com/exchange/trade/{id}',
  'binanceus': lambda id, inst, sym: 'https://www.binance.us/spot-trade/{}_{}'.format(
    *(s.lower() for s in sym.split('binanceus', id, inst))
  ),
  'bitvavo': lambda id, inst, sym: f'https://account.bitvavo.com/markets/{id}',
  'gemini': lambda id, inst, sym: f'https://exchange.gemini.com/trade/{id.upper()}',
  'gate': lambda id, inst, sym: f'https://www.gate.com/trade/{id}',
  'hyperliquid': lambda id, inst, sym: f'https://app.hyperliquid.xyz/trade/{_HYPERLIQUID_SPOT_INDEX.sub("", id)}',
  'kraken': lambda id, inst, sym: 'https://pro.kraken.com/app/trade/{}-{}'.format(
    *(_kraken_symbol(s) for s in sym.split('kraken', id, inst))
  ),
  'kucoin': lambda id, inst, sym: f'https://www.kucoin.com/trade/{id}',
  'lighter': lambda id, inst, sym: 'https://app.lighter.xyz/trade/{}_{}'.format(
    _lighter_symbol(str(inst['base']), sym), _lighter_symbol(str(inst['quote']), sym)
  ),
  'margin-trade': margin_trade_url,
  'mexc': lambda id, inst, sym: 'https://www.mexc.com/exchange/{}_{}'.format(*sym.split('mexc', id, inst)),
  'nado': nado_spot_url,
  'okx': lambda id, inst, sym: f'https://www.okx.com/trade-spot/{id.lower()}',
  'ondo-perps': lambda id, inst, sym: f'https://app.ondoperps.xyz/trade/spot/{id}',
  'pionex': lambda id, inst, sym: f'https://www.pionex.com/en/trade/{id}/Bot',
  'phemex': lambda id, inst, sym: f'https://phemex.com/spot/trade/{id.removeprefix("s")}',
  'whitebit': lambda id, inst, sym: f'https://whitebit.com/trade/{id}',
  'woox': woox_spot_url,
  'upbit': lambda id, inst, sym: f'https://upbit.com/exchange?code=CRIX.UPBIT.{id}',
  'bitunix': lambda id, inst, sym: f'https://www.bitunix.com/spot-trade/{id.upper()}',
  'toobit': lambda id, inst, sym: 'https://www.toobit.com/spot/{}_{}'.format(*sym.split('toobit', id, inst)),
  'weex': lambda id, inst, sym: 'https://www.weex.com/spot/{}-{}'.format(*sym.split('weex', id, inst)),
  'xt': lambda id, inst, sym: f'https://www.xt.com/en/trade/{id}',
}

def variational_url(id: str, instrument: Instrument, symbols: Symbols) -> str:
  """Variational's page for a perpetual (`BTC-PERP`) or a swap (`XAU-SWAP`)."""
  symbol, kind = id.rsplit('-', 1)
  return f'https://omni.variational.io/{"swap" if kind == "SWAP" else "perpetual"}/{symbol}'


PERPETUAL_RULES: dict[str, Rule] = {
  'aevo': lambda id, inst, sym: 'https://app.aevo.xyz/perpetual/' + id.removesuffix('-PERP').lower(),
  'apex': lambda id, inst, sym: f'https://omni.apex.exchange/trade/{id}',
  'aster': lambda id, inst, sym: f'https://www.asterdex.com/en/trade/pro/futures/{id}',
  'backpack': lambda id, inst, sym: 'https://backpack.exchange/trade/' + id.replace('_USDC', '_USD'),
  'bluefin': lambda id, inst, sym: f'https://trade.bluefin.io/pro/{id}',
  'deribit': lambda id, inst, sym: f'https://www.deribit.com/futures/{id}',
  'binance': lambda id, inst, sym: f'https://www.binance.com/en/futures/{id}',
  'bingx': lambda id, inst, sym: f'https://bingx.com/en/perpetual/{id}/',
  'bitfinex': lambda id, inst, sym: f'https://trading.bitfinex.com/t/{id}',
  'bitget': bitget_perpetual_url,
  'bitstamp': bitstamp_url,
  'blofin': blofin_perpetual_url,
  'derive': lambda id, inst, sym: f'https://app.derive.xyz/trade/perps?symbol={id}',
  'evedex': lambda id, inst, sym: f'https://exchange.evedex.com/en/trade/{id}',
  'helix': lambda id, inst, sym: 'https://helixapp.com/futures/' + id.lower().replace('/', '-').replace(' ', '-'),
  'ondo-perps': lambda id, inst, sym: f'https://app.ondoperps.xyz/trade/perps/{id}',
  'ostium': ostium_url,
  'pacifica': lambda id, inst, sym: f'https://app.pacifica.fi/trade/{id}',
  'phoenix': lambda id, inst, sym: f'https://www.phoenix.trade/{id}',
  'pionex': pionex_perpetual_url,
  'qfex': lambda id, inst, sym: f'https://www.qfex.com/trade/{id}',
  'btse': lambda id, inst, sym: f'https://www.btse.com/en/futures/{id.removesuffix("PFC")}-PERP-USDT',
  'bullish': lambda id, inst, sym: f'https://exchange.bullish.com/trade/{id}',
  'bybit': lambda id, inst, sym: f'https://www.bybit.com/trade/usdt/{id}',
  'coinbase': lambda id, inst, sym: f'https://www.coinbase.com/advanced-trade/perpetuals/{id}',
  'crypto-com': lambda id, inst, sym: f'https://crypto.com/exchange/perpetual/{id}',
  'dydx': lambda id, inst, sym: f'https://dydx.trade/trade/{id}',
  'edgex': lambda id, inst, sym: f'https://pro.edgex.exchange/en-US/perpetuals/{id}',
  'extended': lambda id, inst, sym: f'https://app.extended.exchange/trade/{id}',
  'gate': lambda id, inst, sym: f'https://www.gate.com/futures/USDT/{id}',
  'gmx': gmx_url,
  'gtrade': gtrade_url,
  'veranta': veranta_url,
  'grvt': lambda id, inst, sym: 'https://grvt.io/exchange/perpetual/' + id.removesuffix('_Perp').replace('_', '-'),
  'htx': lambda id, inst, sym: f'https://www.htx.com/en-us/futures/linear_swap/exchange#contract_code={id}&contract_type=swap',
  'hyperliquid': lambda id, inst, sym: f'https://app.hyperliquid.xyz/trade/{id}',
  'kraken': lambda id, inst, sym: f'https://futures.kraken.com/trade/futures/{id}',
  'kucoin': lambda id, inst, sym: f'https://www.kucoin.com/trade/futures/{id}',
  'lighter': lighter_perpetual_url,
  'margin-trade': margin_trade_url,
  'mexc': lambda id, inst, sym: f'https://www.mexc.com/futures/{id}',
  'nado': lambda id, inst, sym: 'https://app.nado.xyz/perpetuals?market=' + id.removesuffix('-PERP'),
  'okx': okx_perpetual_url,
  'paradex': lambda id, inst, sym: f'https://app.paradex.trade/trade/{id}',
  'variational': variational_url,
  'phemex': lambda id, inst, sym: f'https://phemex.com/futures/trade/{id}',
  'risex': risex_perpetual_url,
  'whitebit': lambda id, inst, sym: f'https://whitebit.com/trade/{id}',
  'woox': woox_perpetual_url,
  'bitunix': lambda id, inst, sym: f'https://www.bitunix.com/contract-trade/{id}',
  'toobit': lambda id, inst, sym: f'https://www.toobit.com/futures/{id}',
  'alphax': lambda id, inst, sym: f'https://www.alphax.com/futures/{id}',
  'weex': lambda id, inst, sym: 'https://www.weex.com/futures/{}-{}'.format(*sym.split('weex', id, inst)),
  'xt': lambda id, inst, sym: f'https://www.xt.com/en/futures/trade/{id}',
}

RULES = {'spot': SPOT_RULES, 'perpetual': PERPETUAL_RULES}


def fill(folder: Path, rules: dict[str, Rule], symbols: Symbols, *, overwrite: bool) -> tuple[int, int]:
  """Write URLs into every listed instrument in `folder`. Returns (filled, skipped)."""
  filled = skipped = 0
  for file in sorted(folder.glob('*.json')):
    rule = rules.get(file.stem)
    instruments: dict[str, dict] = json.loads(file.read_text())
    if rule is None:
      skipped += len(instruments)
      continue
    for id, instrument in instruments.items():
      if instrument.get('delisted'):
        instrument.pop('url', None)
        continue
      if 'url' in instrument and not overwrite:
        continue
      url = rule(id, instrument, symbols)
      if url is None:
        instrument.pop('url', None)
        skipped += 1
        continue
      instrument['url'] = url
      filled += 1
    file.write_text(json.dumps(instruments, ensure_ascii=False, indent=2) + '\n')
  return filled, skipped


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--data', default='data', help='Catalogue data directory.')
  parser.add_argument('--overwrite', action='store_true', help='Replace existing URLs.')
  args = parser.parse_args()

  data = Path(args.data)
  symbols = Symbols(data)
  for kind, rules in RULES.items():
    filled, skipped = fill(data / 'instruments' / kind, rules, symbols, overwrite=args.overwrite)
    print(f'{kind}: {filled} URLs written' + (f', {skipped} without a verified URL rule' if skipped else ''))


if __name__ == '__main__':
  main()
