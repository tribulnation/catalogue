export type AssetPeg = {
  asset: string
}

export type ExternalIds = {
  coingecko?: string
  coinmarketcap?: string
  twelvedata?: string
  alphavantage?: string
  fred?: string
  yahoo?: string
  /** ISO 4217 currency code (fiat currencies and precious metals) */
  iso4217?: string
}

export type AssetCategory = 'crypto' | 'stock' | 'fiat' | 'stablecoin' | 'commodity' | 'fund' | 'rwa'

export type AssetSummary = {
  id: string
  display_name: string
  symbol: string
  category?: AssetCategory
  icon?: string
  tags?: string[]
  pegged_to?: AssetPeg
  /** Asset ID this one was merged into, if it is an alias */
  replaced_by?: string
}

export type AssetDetail = AssetSummary & {
  about?: Record<string, string>
  urls?: Record<string, string>
  external?: ExternalIds
}

export type PlatformKind = 'blockchain' | 'cex' | 'dex'

export type PlatformSummary = {
  id: string
  display_name: string
  kind: PlatformKind
  icon?: string
}

export type PlatformDetail = PlatformSummary & {
  about?: Record<string, string>
  urls?: Record<string, string>
  native_asset?: string
  category?: string
  namespace?: string
  chain_id?: number | string
}

export type InstrumentPlatformEntry = {
  platform: string
  count: number
}

export type SpotInstrument = {
  id: string
  base: string
  quote: string
  exchange?: string
  delisted?: boolean
  url?: string
}

/** A spot pair traded on borrowed funds, in the venue's margin account. */
export type MarginInstrument = SpotInstrument

export type PerpetualInstrument = {
  id: string
  base: string
  quote: string
  settlement: string
  multiplier?: number
  /** P&L accrues 1 settlement unit per quote price point (times size and multiplier), with no quote/settlement conversion */
  quanto?: boolean
  /** Short tag shown beside the pair, only where twins (same exchange, base, quote, settlement, multiplier) would otherwise read the same, e.g. `BTC-backed` */
  label?: string
  exchange?: string
  delisted?: boolean
  url?: string
}

export type DebtInstrument = {
  id: string
  asset: string
  name: string
}

export type PoolInstrument = {
  id: string
  assets: string[]
  name: string
}

export type InstrumentKind = 'spot' | 'margin' | 'perpetual' | 'debt' | 'pool'
export type InstrumentRole = 'base' | 'quote' | 'settlement' | 'asset'

export type InstrumentReference = {
  kind: InstrumentKind
  platform: string
  id: string
  role: InstrumentRole
}

export type TranslateResult =
  | { kind: 'asset'; id: string }
  | { kind: 'debt'; instrument_id: string }

export type SpamAddress = {
  reason?: string
  source?: string
  reported_at?: string
}

export type Stats = {
  assets: number
  platforms: number
  blockchains: number
  cexs: number
  dexs: number
  asset_translations: number
  network_translations: number
  spot_instruments: number
  margin_instruments: number
  perpetual_instruments: number
  assets_with_icons: number
  assets_with_external_ids: number
  assets_with_pegs: number
  spam_addresses: number
}
