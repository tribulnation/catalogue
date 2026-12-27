#!/usr/bin/env python3
"""Generate GMX's `arbitrum-usdc` markets in `data/instruments/perpetual/gmx.json`.

A GMX market is one pool, and one asset can have several, each with its own open interest,
liquidity and rates. So each pool is its own instrument: `arbitrum-usdc:<symbol>`, GMX's
own symbol, e.g. `arbitrum-usdc:SOL/USD [SOL-USDC]` and `arbitrum-usdc:SOL/USD [BTC-USDC]`.
Covered are the perpetuals on Arbitrum whose pool has native USDC as its short token.

The file also holds one instrument per index with exchange `perp` (`SOL/USD`), written by
hand; this script leaves those as they are.

The input is GMX's public API, `GET https://arbitrum.gmxapi.io/v1/markets` and
`/v1/markets/config`. The fields read are recorded in `scripts/gmx_fixture.json`, so the
instruments can be rebuilt, and checked in CI, offline:

    # rebuild the instruments from the recorded fixture
    PYTHONPATH=lib/src .venv/bin/python scripts/gmx.py

    # re-record the fixture from the live API, then rebuild
    PYTHONPATH=lib/src .venv/bin/python scripts/gmx.py --refresh

    # exit 1 when the committed file differs from what the fixture gives (CI runs
    # this through lib/tests/test_gmx.py)
    PYTHONPATH=lib/src .venv/bin/python scripts/gmx.py --check

A market GMX unlists or disables, or no longer returns, stays, marked `delisted` and
without a `url`: positions opened before can still be open.

Prices are in USD per 1 token, also for `kPEPE`, `kBONK`, `kFLOKI` and `kSHIB`: the `k` is
only how GMX's app shows them, so there is no `multiplier`.
"""

import argparse
import json
from pathlib import Path
import sys
from typing_extensions import Any, Mapping
import urllib.request

from instrument_urls import gmx_url
from maintenance import generators

ROOT = Path(__file__).resolve().parents[1]
FILE = 'data/instruments/perpetual/gmx.json'
OUTPUT = ROOT / FILE
FIXTURE = Path(__file__).with_name('gmx_fixture.json')

API = 'https://arbitrum.gmxapi.io/v1'
EXCHANGE = 'arbitrum-usdc'
USDC = '0xaf88d065e77c8cC2239327C5EDb3A432268e5831'

ASSETS = {
  '0x95c317066CF214b2E6588B2685D949384504F51e': 'zero-gravity',  # 0G
  '0xba5DdD1f9d7F570dc94a51479a000E3BCE967196': 'aave',  # AAVE
  '0x53186c8419BEB83fE4Da74F7875041a1287337ED': 'cardano',  # ADA
  '0xEcc5eb985Ddbb8335b175b0A2A1144E4c978F1f6': 'aerodrome',  # AERO
  '0xcA543Cb8bCC76e4E0A034F56EB40a1029bDFd70E': 'aixbt',  # AIXBT
  '0x72Cd3a21aA7A898028d9501868Fbe6dED0020434': 'algorand',  # ALGO
  '0x37a645648dF29205C6261289983FB04ECD70b4B3': 'animecoin',  # ANIME
  '0xF0eb92b98C992d184D3D01227E935235Fb46C29F': 'anthropic',  # ANT
  '0x7f9FBf9bDd3F4105C478b996B648FE6e828a1e98': 'apecoin',  # APE
  '0x3f8f0dCE4dCE4d0D1d0871941e79CDA82cA50d0B': 'aptos',  # APT
  '0x4b9a2b862E1a30e6E844c991D31Dc6387c9d65D5': 'arweave',  # AR
  '0x912CE59144191C1204E64559FE8253a0e49E6548': 'arbitrum',  # ARB
  '0x2aAB60E62f05d17e58dEc982870bfAdc7F4e7ADF': 'aster',  # ASTER
  '0x7D7F1765aCbaF847b9A1f7137FE8Ed4931FbfEbA': 'cosmos',  # ATOM
  '0x565609fAF65B92F7be02468acF86f8979423e514': 'avalanche',  # AVAX
  '0xdB58EB7f408EbA2176eCb44A4696292605cCEB39': 'avantis',  # AVNT
  '0xc33D9C096e74aa4f571E9417b69a19C4A1e72ef2': 'bitcoin-cash',  # BCH
  '0x67ADABbAd211eA9b3B4E2fd0FD165E593De1e983': 'berachain',  # BERA
  '0xa9004A5421372E1D83fB1f85b0fc986c912f91f3': 'bnb',  # BNB
  '0x9C5C4b9BA1fEBA72186f50d8Ae7C58b1D7f0B12F': 'brent',  # BRENTOIL
  '0x47904963fc8b2340414262125aF798B9655E58Cd': 'bitcoin',  # BTC
  '0x580b373Ac16803BB0133356F470f3c7EEF54151B': 'pancakeswap',  # CAKE
  '0x7F2A3967bd0999A860E13Ab8DC34aF98675CC208': 'canton',  # CC
  '0x5dB4692926C8ceebF6Da0995358Bbc438F3fd80C': 'chiliz',  # CHZ
  '0xdC7331555ec6d5c8Bc1513B8A0127b9e9a44924D': 'copper',  # COPPER
  '0xB7EfE7c7f059E84Ab87A83A169c583Fb4A54fAc3': 'cronos',  # CRO
  '0xe5f01aeAcc8288E9838A60016AB00d7b6675900b': 'curve-dao',  # CRV
  '0x3B6f801C0052Dfe0Ac80287D611F31B7c47B9A6b': 'convex-finance',  # CVX
  '0x426FE015a5F4E6Ad4E6497ad79265D07EA9F121e': 'dash',  # DASH
  '0xC4da4c24fd591125c3F47b340b6f4f76111883d8': 'dogecoin',  # DOGE
  '0x97Ce1F309B949f7FBC4f58c5cb6aa417A5ff8964': 'dolomite',  # DOLO
  '0xE958f107b467d5172573F761d26931D658C1b436': 'polkadot',  # DOT
  '0xde4A2957Bc56508B702685d41d98356235B62da6': 'roundhill-memory-etf',  # DRAM
  '0x0739Ad7AeA69aD36EdEb91b0e55cAC140427c632': 'dydx',  # DYDX
  '0x606C3e5075e5555e79Aa15F1E9FACB776F96C248': 'eigen-layer',  # EIGEN
  '0xfe1Aac2CD9C5cC77b58EeCfE75981866ed0c8b7a': 'ethena',  # ENA
  '0x82aF49447D8a07e3bd95BD0d56f35241523fBab1': 'ethereum',  # ETH
  '0x1a3eEd987FaB6Ac89A6E70eF17ffDa342412a2F1': 'ishares-msci-south-korea-etf',  # EWY
  '0xaca341E61aB6177B0b0Df46a612e4311F8a7605f': 'fartcoin',  # FARTCOIN
  '0x83D5944E7f5EF1d8432002d3cb062e1012f6F8e6': 'fetch-ai',  # FET
  '0x3AeBb98f57081DcBEb0B8EA823Cf84900A31e5D8': 'filecoin',  # FIL
  '0xfc5A1A6EB076a2C7aD06eD22C90d7E710E35ad0a': 'gmx',  # GMX
  '0xc48d782c5C54157d37d2Fa4E6BA27E8cf57Da956': 'gold',  # GOLD
  '0xEb2A83b973f4dbB9511D92dd40d2ba4C683f0971': 'hedera',  # HBAR
  '0xfDFA0A749dA3bCcee20aE0B4AD50E39B26F58f7C': 'hyperliquid',  # HYPE
  '0xdaf0A71608938F762e37eC5F72F670Cc44703454': 'internet-computer',  # ICP
  '0xfdE73EddbE6c5712A12B72c470F8FE5c77A7fF17': 'injective',  # INJ
  '0xF01D2AA2f3f903A93D57c4Bf672C8096DE485FA7': 'jito',  # JTO
  '0xfEd500Df379427Fbc48BDaf3b511b519c7eCCD26': 'jupiter',  # JUP
  '0x91c6a8F6aFAC036F4ABf1bA55f4E76892E865E4a': 'kaspa',  # KAS
  '0x9D678B4Dd38a6E01df8090aEB7974aD71142b05f': 'lido-dao',  # LDO
  '0xc4017CFe7D7eaBDE63d3252caBF26A286fE2B1E0': 'linea',  # LINEA
  '0xf97f4df75117a78c1A5a0DBb814Af92458539FB4': 'chainlink',  # LINK
  '0xE6172EecBB07F197F52bb73d74daa0e19C31c4Db': 'lighter',  # LIT
  '0xB46A094Bc4B0adBD801E14b9DB95e05E28962764': 'litecoin',  # LTC
  '0x13983f27Ce9365055a6a553233c49fE28e70103e': 'megaeth',  # MEGA
  '0x84D523493Aac127025AC770981a54C9601326A41': 'meteora',  # MET
  '0x955cd91eEaE618F5a7b49E1e3c7482833B10DAb4': 'mantle',  # MNT
  '0xB96e60CA3a7677b29f1e10dd109E952B275038Be': 'monad',  # MON
  '0xd3898c6570974AEca38a8ACf22fd60739e528A99': 'moo-deng',  # MOODENG
  '0xF67b2a901D674B443Fa9f6DB2A689B37c07fD4fE': 'morpho',  # MORPHO
  '0x620aC65BE29066Bb9D1E92C65b35B9fD321Fb963': 'natural-gas',  # NATGAS
  '0x1FF7F3EFBb9481Cbd7db4F932cBCD4467144237C': 'near',  # NEAR
  '0xd37F01A3379f052FEF70F63c0Be27931891aa2B9': 'okb',  # OKB
  '0xEcFB4718aD19b626A77491895a2f99ea0cedEd08': 'ondo',  # ONDO
  '0xaC800FD6159c2a2CB8fC31EF74621eB430287a5A': 'optimism',  # OP
  '0x1E15d08f3CA46853B692EE28AE9C7a0b88a9c994': 'ordi',  # ORDI
  '0x2DA32e7a977f3d24D6D492321f5E9536362c3D53': 'palladium',  # PALLADIUM
  '0x0c880f6761F1af8d9Aa9C466984b80DAb9a8c9e8': 'pendle',  # PENDLE
  '0x4C1dac9b6eAf122Fe3DE824c1C2220413F3aC197': 'pudgy-penguins',  # PENGU
  '0x928760f117B0b741568f4B59153561076374a35c': 'platinum',  # PLATINUM
  '0x9c74772b713a1B032aEB173E28683D937E51921c': 'polygon',  # POL
  '0x9c060B2fA953b5f69879a8B7B81f62BFfEF360be': 'pump',  # PUMP
  '0xfe71D55D0080b6995Ec2C3f48b7702c86e200766': 'invesco-qqq',  # QQQ
  '0x82BB89fcc64c5d4016C5Ed1AB016bB0D1C20D6C3': 'render',  # RENDER
  '0x8F6cCb99d4Fd0B4095915147b5ae3bbDb8075394': 'sonic',  # S
  '0x55e85A147a1029b985384822c0B2262dF8023452': 'sei',  # SEI
  '0xE41902f9aD379A8CC34A34efa00F5c3EE5112bC8': 'silver',  # SILVER
  '0xeeA41ceA2204D1156De1BDF2CF4ab6184d17f90B': 'sky',  # SKY
  '0x2bcC6D6CdBbDC0a4071e48bb3B969b06B3330c07': 'solana',  # SOL
  '0x8CBd0d5d81e7957123E6D8fFaE657a40bDC5691b': 'spacex',  # SPCX
  '0xb736be525A65326513351058427d1f47B0CfB045': 'spx6900',  # SPX6900
  '0x0315441076FF6d3eA09814a2F90a1f980cF03e9e': 'spdr-sp500-etf-trust',  # SPY
  '0xBaf07cF91D413C0aCB2b7444B9Bf13b4e03c9D71': 'stacks',  # STX
  '0x197aa2DE1313c7AD50184234490E12409B2a1f95': 'sui',  # SUI
  '0x9759C297fb6C91e252c7292cECa30a509558E5De': 'syrup',  # SYRUP
  '0x938aef36CAaFbcB37815251B602168087eC14648': 'bittensor',  # TAO
  '0x38676f62d166f5CE7De8433F51c6B3D6D9d66C19': 'celestia',  # TIA
  '0x30021aFA4767Ad66aA52A06dF8a5AB3acA9371fD': 'official-trump',  # TRUMP
  '0xb06aa7E4af937C130dDade66f6ed7642716fe07A': 'tron',  # TRX
  '0xFa7F8980b0f1E64A2062791cc3b0871572f1F7f0': 'uniswap',  # UNI
  '0x8826eDF9c608F35782A61b5C76B09f39433a7904': 'nasdaq-100-index',  # US100
  '0xB6672496214C90134A9223894e709F26A5eED362': 'virtuals-protocol',  # VIRTUAL
  '0xB79Eb5BA64A167676694bB41bc1640F95d309a2F': 'venice-token',  # VVV
  '0xA1b91fe9FD52141Ff8cac388Ce3F10BFDc1dE79d': 'dogwifcoin',  # WIF
  '0x75B9AdD873641b253718810E6c65dB6d72311FD0': 'worldcoin',  # WLD
  '0xC5799ab6E2818fD8d0788dB8D156B0c5db1Bf97b': 'world-liberty-financial',  # WLFI
  '0xa8Ffb545d5cBF1F44E3eBA123D60372cD267D73c': 'west-texas-intermediate',  # WTIOIL
  '0x7624cccCc59361D583F28BEC40D37e7771d2ef5D': 'tether-gold',  # XAUT
  '0xc5dbD52Ae5a927Cf585B884011d0C7631C9974c6': 'stellar',  # XLM
  '0x13674172E6E44D31d4bE489d5184f3457c40153A': 'monero',  # XMR
  '0x2e73bDBee83D91623736D514b0BB41f2afd9C7Fd': 'plasma',  # XPL
  '0xc14e065b0067dE91534e032868f5Ac6ecf2c6868': 'xrp',  # XRP
  '0x6eAbbaA3278556Dc5b19c034dc26c0eaB60d65B5': 'zcash',  # ZEC
  '0xc5ff0eB026dB972F95DF3dfF04e697d8b660092a': 'zora',  # ZORA
  '0xa8193C55C34Ed22e1Dbe73FD5Adc668E51578a67': 'layer-zero',  # ZRO
  '0x1FD10E767187A92f0AB2ABDEEF4505e319cA06B2': 'bonk',  # kBONK
  '0x6792c5B8962ffbDD020c6b6FD0Be7b182e0e33a3': 'floki',  # kFLOKI
  '0x25d887Ce7a35172C62FeBFD67a1856F20FaEbB00': 'pepe',  # kPEPE
  '0x3E57D02f9d196873e55727382974b02EdebE6bfd': 'shiba-inu',  # kSHIB
}
"""Index token address -> asset. By address because GMX reuses tickers (it has had two
tokens called APE and two called XAUT). Checked on 2026-12-27: GMX's name of each
token (`/v1/tokens`), and its price within 1% of CoinGecko's, or within 2% of the last
Yahoo close for stocks, funds, commodities and the index."""


def get(path: str) -> list[dict[str, Any]]:
  request = urllib.request.Request(f'{API}{path}', headers={'User-Agent': 'tribulnation-catalogue'})
  with urllib.request.urlopen(request, timeout=60) as response:
    return json.load(response)


def record(markets: list[dict[str, Any]], config: list[dict[str, Any]]) -> list[dict[str, Any]]:
  """The USDC perpetuals, with the fields that `instruments` reads."""
  disabled = {row['marketTokenAddress'] for row in config if row['isDisabled']}
  return sorted((
    {
      'symbol': row['symbol'],
      'index': row['indexTokenAddress'],
      'listed': row['isListed'] and row['marketTokenAddress'] not in disabled,
    }
    for row in markets if row['shortTokenAddress'] == USDC and not row['isSpotOnly']
  ), key=lambda row: row['symbol'])


def dump_fixture(fixture: list[dict[str, Any]]) -> str:
  """JSON with one market per line, so a refresh diffs readably."""
  return '[\n' + ',\n'.join(f'  {json.dumps(row)}' for row in fixture) + '\n]\n'


def instruments(fixture: list[dict[str, Any]], committed: Mapping[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
  """The whole file: the fixture's markets, and what else is in `committed`.

  Raises `ValueError` for a market whose index token is not in `ASSETS`, a symbol GMX
  gives to two pools, and a symbol that now stands for another asset: ids are permanent.
  """
  unknown = [f'  {row["symbol"]}: {row["index"]}' for row in fixture if row['index'] not in ASSETS]
  if unknown:
    raise ValueError(
      'GMX lists index tokens with no asset. Identify each by name and price, never by '
      'ticker alone, and add it to ASSETS in scripts/gmx.py:\n' + '\n'.join(unknown)
    )
  out: dict[str, dict[str, Any]] = {}
  for row in fixture:
    id = f'{EXCHANGE}:{row["symbol"]}'
    if id in out:
      raise ValueError(f'GMX lists two pools as {row["symbol"]}')
    instrument = {'exchange': EXCHANGE, 'base': ASSETS[row['index']], 'quote': 'usd', 'settlement': 'usd-coin'}
    if id in committed and committed[id]['base'] != instrument['base']:
      raise ValueError(f'{id} is {committed[id]["base"]} in {FILE}, but GMX\'s index token is now {instrument["base"]}')
    out[id] = instrument | ({'url': gmx_url(id, instrument, {})} if row['listed'] else {'delisted': True})
  for id, instrument in committed.items():
    if instrument['exchange'] != EXCHANGE:
      out[id] = instrument
    elif id not in out:
      out[id] = {k: v for k, v in instrument.items() if k != 'url'} | {'delisted': True}
  return dict(sorted(out.items()))


def render(items: Mapping[str, Any]) -> str:
  return json.dumps(items, indent=2, ensure_ascii=False) + '\n'


CHECKS = ('stale-listing', 'delisted-live', 'untranslated-market')
"""The maintenance checks `--report-json` covers for GMX."""


def findings(fixture: list[dict[str, Any]], old: Mapping[str, Any], new: Mapping[str, Any]) -> list[dict]:
  """The markets added, and those whose `delisted` flag changed, as maintenance findings."""
  returned = {f'{EXCHANGE}:{row["symbol"]}' for row in fixture}
  out = []
  for id, instrument in new.items():
    if instrument['exchange'] != EXCHANGE:
      continue
    if id not in old:
      out.append(generators.missing('gmx', FILE, id, EXCHANGE, instrument=instrument, volume_usd=None, evidence={}))
      continue
    flipped = generators.flag(
      'gmx', FILE, id, EXCHANGE, catalogue_delisted=bool(old[id].get('delisted')),
      venue_delisted=bool(instrument.get('delisted')) if id in returned else None, evidence={},
    )
    if flipped is not None:
      out.append(flipped)
  return out


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument('--refresh', action='store_true', help='re-record the fixture from the live API first')
  mode.add_argument('--check', action='store_true', help='exit 1 if the committed file differs from the fixture\'s')
  parser.add_argument('--report-json', type=Path, help='also write the change as maintenance findings (JSON) here')
  args = parser.parse_args()

  if args.refresh:
    FIXTURE.write_text(dump_fixture(record(get('/markets'), get('/markets/config'))))
    print(f'Recorded {FIXTURE.relative_to(ROOT)}')
  fixture = json.loads(FIXTURE.read_text())
  committed = json.loads(OUTPUT.read_text())
  try:
    new = instruments(fixture, committed)
  except ValueError as e:
    sys.exit(str(e))
  if args.report_json:
    generators.write(args.report_json, 'scripts/gmx.py', ['gmx'], CHECKS, findings(fixture, committed, new))
  if args.check:
    if OUTPUT.read_text() != render(new):
      sys.exit(f'{FILE} differs from scripts/gmx.py\'s output; run it and commit the result')
    print(f'{FILE} matches the fixture')
    return
  OUTPUT.write_text(render(new))
  print(f'Wrote {sum(i["exchange"] == EXCHANGE for i in new.values())} {EXCHANGE} instruments to {FILE}')


if __name__ == '__main__':
  main()
