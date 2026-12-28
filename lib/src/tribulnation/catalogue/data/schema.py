from typing_extensions import TypedDict, NotRequired, Literal, Mapping
from decimal import Decimal
from datetime import datetime

Locale = Literal['ca', 'es', 'en']
Translations = dict[Locale, str]

class Spot(TypedDict):
  exchange: NotRequired[str]
  """Exchange ID (for TradingSDK)"""
  base: str
  """Base asset ID"""
  quote: str
  """Quote asset ID"""
  delisted: NotRequired[bool]
  """Whether the instrument has been delisted"""
  url: NotRequired[str]
  """Trading page URL for the instrument on the platform"""

class Margin(Spot):
  """A spot pair traded on borrowed funds (the venue's margin account), e.g. Bitget UTA `MARGIN`.

  Same shape as `Spot`; `exchange` names the venue's margin market (e.g. `margin`), so the SDK
  market id is `<account>:<exchange>:<instrument id>`.
  """

class Perpetual(TypedDict):
  exchange: NotRequired[str]
  """Exchange ID (for TradingSDK)"""
  base: str
  """Base asset ID"""
  quote: str
  """Quote asset ID"""
  settlement: str
  """Settlement asset ID"""
  multiplier: NotRequired[Decimal]
  """Contract multiplier for the base asset. E.g. a `10` multiplier means that the index price tracks 10x the base asset price."""
  quanto: NotRequired[bool]
  """Whether P&L accrues in `settlement` at a fixed 1 settlement unit per 1 `quote` price point, per unit of `base` times `multiplier`, with no `quote`/`settlement` exchange rate applied.

  The price is in `quote` (e.g. HK$393.5 for Tencent) but margin, P&L and notional are in `settlement`:
  notional = size x multiplier x price, read as `settlement` units (393.5 USDT per share, not 393.5 HKD).
  `false` means the venue converts `quote` P&L at the exchange rate. Only meaningful when `quote` and
  `settlement` are different currencies; required on stock perpetuals priced in a currency other than
  the settlement's."""
  label: NotRequired[str]
  """Short tag shown beside the pair, e.g. `BTC-backed`, `Degen`, `Upside`.

  Set only where two instruments of one platform have the same exchange, base, quote, settlement and
  multiplier and would otherwise read the same (GMX's SOL pool backed by BTC beside the SOL-backed one).
  Not a name: the pair comes from base and quote."""
  delisted: NotRequired[bool]
  """Whether the instrument has been delisted"""
  url: NotRequired[str]
  """Trading page URL for the instrument on the platform"""

class Debt(TypedDict):
  asset: str
  """Underlying asset ID"""
  name: str

class Pool(TypedDict):
  assets: list[str]
  """List of asset IDs"""
  name: str
  """Pool name"""

class SpamAddress(TypedDict, total=False):
  reason: str
  source: str
  reported_at: datetime

ExternalSource = Literal['coingecko', 'coinmarketcap', 'twelvedata', 'alphavantage', 'fred', 'yahoo', 'iso4217']
ExternalIds = Mapping[ExternalSource, str]

class AssetPeg(TypedDict):
  asset: str

AssetCategory = Literal['crypto', 'stock', 'fiat', 'stablecoin', 'commodity', 'fund', 'rwa']

class Asset(TypedDict):
  id: str
  display_name: str
  symbol: str
  category: NotRequired[AssetCategory]
  about: NotRequired[Translations]
  tags: NotRequired[list[str]]
  urls: NotRequired[dict[str, str]]
  icon: NotRequired[str]
  external: NotRequired[ExternalIds]
  pegged_to: NotRequired[AssetPeg]
  replaced_by: NotRequired[str]
  """Asset ID this one was merged into. Ids are never deleted; a merged asset keeps its file as an alias."""

class BasePlatform(TypedDict):
  display_name: str
  about: NotRequired[Translations]
  urls: NotRequired[dict[str, str]]
  icon: NotRequired[str]

class CexPlatform(BasePlatform):
  kind: Literal['cex']

class DexPlatform(BasePlatform):
  kind: Literal['dex']

BlockchainCategory = Literal['antelope', 'cosmos-sdk', 'evm', 'move', 'substrate', 'svm', 'utxo']
BlockchainNamespace = Literal[
  'aleo', 'algorand', 'antelope', 'aptos', 'arweave', 'avax', 'bip122',
  'casper', 'ccd', 'conflux', 'cosmos', 'eip155', 'ergo', 'fil', 'flow',
  'hedera', 'iota', 'klv', 'mina', 'monero', 'mvx', 'neo', 'partisia',
  'polkadot', 'quai', 'solana', 'stacks', 'starknet', 'stellar', 'sui',
  'tezos', 'tron', 'tvm', 'vechain', 'waves', 'xrpl'
]

class Blockchain(BasePlatform):
  kind: Literal['blockchain']
  native_asset: NotRequired[str]
  category: NotRequired[BlockchainCategory]
  chain_id: NotRequired[int | str]
  namespace: NotRequired[BlockchainNamespace]

Platform = CexPlatform | DexPlatform | Blockchain
