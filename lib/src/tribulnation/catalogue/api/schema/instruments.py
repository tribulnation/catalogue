from typing_extensions import Literal
from decimal import Decimal
from pydantic import BaseModel

InstrumentKind = Literal['spot', 'margin', 'perpetual', 'debt', 'pool']
InstrumentRole = Literal['base', 'quote', 'settlement', 'asset']


class InstrumentPlatformEntry(BaseModel):
  platform: str
  """Platform ID"""
  count: int
  """Number of instruments on this platform"""


class SpotInstrument(BaseModel):
  id: str
  """Platform-specific instrument ID"""
  base: str
  """Base asset ID"""
  quote: str
  """Quote asset ID"""
  exchange: str | None = None
  """Exchange sub-account identifier"""
  delisted: bool | None = None
  """Whether the instrument has been delisted"""
  url: str | None = None
  """Trading page URL for the instrument on the platform"""


class MarginInstrument(BaseModel):
  """A spot pair traded on borrowed funds, in the venue's margin account."""
  id: str
  """Platform-specific instrument ID"""
  base: str
  """Base asset ID"""
  quote: str
  """Quote asset ID"""
  exchange: str | None = None
  """Exchange sub-account identifier"""
  delisted: bool | None = None
  """Whether the instrument has been delisted"""
  url: str | None = None
  """Trading page URL for the instrument on the platform"""


class PerpetualInstrument(BaseModel):
  id: str
  """Platform-specific instrument ID"""
  base: str
  """Base asset ID"""
  quote: str
  """Quote asset ID"""
  settlement: str
  """Settlement asset ID"""
  multiplier: Decimal | None = None
  """Contract multiplier for the base asset"""
  quanto: bool | None = None
  """P&L accrues 1 settlement unit per quote price point (times size and multiplier), with no quote/settlement conversion"""
  label: str | None = None
  """Short tag shown beside the pair, only where twins would otherwise read the same"""
  exchange: str | None = None
  """Exchange sub-account identifier"""
  delisted: bool | None = None
  """Whether the instrument has been delisted"""
  url: str | None = None
  """Trading page URL for the instrument on the platform"""


class DebtInstrument(BaseModel):
  id: str
  """Platform-specific token address"""
  asset: str
  """Underlying asset ID"""
  name: str
  """Token name"""


class PoolInstrument(BaseModel):
  id: str
  """Platform-specific pool address"""
  assets: list[str]
  """Asset IDs in the pool"""
  name: str
  """Pool name"""


class AssetTranslation(BaseModel):
  kind: Literal['asset']
  id: str
  """Canonical asset ID"""

class DebtTranslation(BaseModel):
  kind: Literal['debt']
  instrument_id: str
  """Platform-specific instrument ID (token address)"""

TranslateResult = AssetTranslation | DebtTranslation


class InstrumentReference(BaseModel):
  kind: InstrumentKind
  """Instrument type"""
  platform: str
  """Platform ID"""
  id: str
  """Platform-specific instrument ID"""
  role: InstrumentRole
  """Role of the asset in this instrument"""
