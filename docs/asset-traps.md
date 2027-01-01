# Known asset traps

Cases where the obvious route produces a **wrong price or a double-counted
balance**, recorded so they are not rediscovered the hard way. The general rules
live in [AGENTS.md](../AGENTS.md); this is the list of things that have actually
bitten, and how each was resolved.

Every claim below was read back from the chain or the provider, not taken from a
feed.

## Three JPYC contracts, all reporting `JPYC`

Symbol matching cannot separate these — all three return `JPYC` and 18 decimals,
and all three have real bytecode:

| | Address | What it is |
|---|---|---|
| ❌ | `0x431D5dfF03120AFA4bDf332c61A6e1766eF37BDB` | legacy prepaid v2, CoinGecko `jpy-coin` |
| ❌ | `0x6AE7Dfc73E0dDE2aa99ac063DcF7e8A63265108c` | legacy prepaid v1 (Polygon PoS child) |
| ✅ | `0xE7C3D8C9a439feDe00D2600032D5dB0Be71C3c29` | the regulated JPYC, CoinGecko `jpycoin` |

The legacy contracts are a discontinued prepaid instrument (自家型前払式支払手段)
with **no cash redemption right**, so nothing arbitrages their price back to the
yen. They trade on dust liquidity at a large fictitious premium — measured at
**+44.8%** against the yen reference ($0.00934 vs $0.00645) — while the
regulated token sits within 0.14% of it.

Only `0xE7C3…` is mapped, as `jpyc`. It is the same address on Ethereum,
Polygon, Avalanche and Kaia, and is issued by JPYC Inc. as a registered Funds
Transfer Service Provider with a statutory redemption obligation.

## Monerium EURe: two addresses, one balance ledger

On every chain Monerium has a V1 front-end contract and a V2 proxy. They are
**not two assets** — they share one ledger:

```
V1.getController() -> the V2 proxy address
V1.totalSupply()   == V2.totalSupply()
```

Verified on both Gnosis (`0xcB444e90…` → `0x420CA0f9…`) and Ethereum
(`0x3231Cb76…` → `0x39b8b638…`). A holder's balance reads identically from
either, so **mapping both would double-count the same euro**.

Only the V2 address is mapped, on Ethereum, Gnosis, Polygon, Arbitrum, Linea and
Scroll. CoinGecko carries both as separate coins at the same price —
`monerium-eur-money-2` is the active listing, `monerium-eur-money` is marked
`[OLD]`. Use the former.

The one thing the V1 address is still needed for is indexing: each contract
emits its own `Transfer` events, so watching only V2 undercounts activity.
That is an indexer concern, not a balance concern.

## bCSPX is a debt security, not a share

`backed-cspx` is a **tokenised tracker certificate** issued by Backed Assets
(JE) Limited in Jersey. Holders have creditors' rights against the issuer, not
ownership of iShares Core S&P 500 UCITS ETF shares. It **floats** with the ETF
rather than holding a peg, and the ETF is accumulating, so there are no
distributions. Kraken's parent Payward acquired Backed Finance AG in January
2026, and the original bTokens are no longer in the issuer's continued public
offer — S&P 500 exposure going forward is SPYx.

For pricing, use the aggregate: CoinGecko's $820.28 tracks `CSPX.L` at $818.15,
within 0.26%. Do **not** read GeckoTerminal's Gnosis pool, which sits ~23% below
NAV on about $0.18 of daily volume.

## Hyperliquid spot QTC (`@1188`) is not Quantus

HIP-1 token 1275 calls itself `QTC` / "Quantus", and its HyperEVM contract
`0xb0c51c52b714ac92555cc8abc487629858dcf86b` returns `symbol() = "QTC"`,
`name() = "Quantus"` and the 12 decimals of the real coin. Everything else
contradicts the identity (read 2026-11-06/07):

- `tokenDetails` reports `maxSupply = totalSupply = circulatingSupply = 9,000,000,000`
  (on 11-06 `spotMetaAndAssetCtxs` still showed a circulating supply of 0 and a mark
  of 0.5; on 11-07 9e9 and 57.5), all minted at genesis to
  `0x20000000000000000000000000000000000004fb`, the token's HyperCore-to-HyperEVM
  system address. Quantus is a proof-of-work L1 with a
  21,000,000 hard cap ([quantus.com](https://www.quantus.com/), CoinGecko `max_supply`).
- Yet `totalSupply()` on the HyperEVM contract is 0: the EVM side holds none of it.
- The pair has never traded (`dayNtlVlm 0`); its placeholder mark is far from Quantus.

So `QTC/USDC:1188` and token 1275 stay unmapped (catalogue-ops #393 finding 1,
#395). `scripts/hyperliquid_watch.json` records it, and `scripts/hyperliquid.py`
reports when the pair trades, the supply changes or the HyperEVM side gets a
balance. Map it only if Quantus confirms the deployment, or the market trades near
the Quantus price with the supply reconciled to the 21M cap.

## Nado SNDK-PERP still trades in pre-split SanDisk shares

SanDisk split 8-for-1 on 2026-11-20 (Hyperliquid xyz:SNDK closed at 753.69 on 11-19
and opened at 92.58). Nado did not rebase its perpetual: per its docs
([V2 Symbols, "Stock Splits on Perps"](https://docs.nado.xyz/developer-resources/api/v2/symbols.md#stock-splits-on-perps)),
"after a stock split, a perp keeps trading in pre-split units and its
`exchange_rate_x18` becomes the cumulative split ratio". On 2026-12-10
`GET https://archive.prod.nado.xyz/v2/symbols?product_ids=138` returns
`exchange_rate_x18: "8000000000000000000"` (8) for SNDK-PERP, the only perp that
carries the field, and its index is 690.29 against about 86.3 for every per-share
SanDisk market. So one contract is 8 current shares: `"multiplier": 8`. If the
field changes (another split, or Nado rebases the contract), change the multiplier
with it.

## Anthropic: the pre-IPO unit is not one ANT share

Before Anthropic listed on Nasdaq as ANT (2026-11-19), venues priced pre-IPO
perpetuals in a valuation unit: one share of an assumed 1 billion shares, i.e.
one billionth of the company's value. Lighter's
[market specifications](https://docs.lighter.xyz/trading/real-world-assets-rwas/market-specifications)
still say so for ANTHROPIC (market 193) and give its oracle as `ANT/USD x
17.615235684`. At the listing most venues switched their Anthropic market to the
listed share (or listed a new ANT market), and those stay on `anthropic`. The
markets that kept the old unit, about 17.6x the share price, map to
`anthropic-pre-ipo` instead, so a price reference never compares them with ANT:

| Market | State (2026-12-10) |
| --- | --- |
| Hyperliquid io:ANTH | trading, mark 2,048 against ANT 116.1 (17.64x; daily closes 17.57-17.64x since 11-26) |
| Lighter 193 ANTHROPIC | `status: inactive`, open interest 0, last trade 1,616.8 → `delisted`; Lighter's per-share market is 10902 ANT |
| edgeX ANTHROPICUSDC | `enableDisplay: false`, open interest 0, no trade since 2026-11-18, oracle frozen at 1,328.3 → `delisted`; edgeX's per-share market is ANTUSDC |
| Hyperliquid vntl:ANTHROPIC | `isDelisted: true`, frozen mark 1,619.3 |

The ratio is not a fixed multiplier of `anthropic`: it is the share count over 1
billion and moves with issuance, so a `multiplier` of 17.6 would drift.

## Status changes worth knowing

- **USDM (Mountain Protocol) is wound down.** Primary market closed August 2025,
  reward rate 0%, backing moved to a Uniswap pool — exiting is a swap at market,
  not a redemption claim. Still near $1, so pricing is unaffected, but it is no
  longer yield-bearing. Market cap is down to about $1.4M.
- **`USDM`/`USDm` is a severe symbol collision** — at least five unrelated
  assets use it (MegaUSD, Mento Dollar, Moneta, Monetrix, Mountain). The
  catalogue already carries two, `mountain-protocol-usd` and `mento-dollar`.
  Symbol matching will pick the wrong one.
- **cUSD was renamed in place.** `0x765DE816845861e75A25fCA122bb6898B8B1282a`
  now returns `Mento Dollar`/`USDm`. Same contract, no migration; CoinGecko kept
  the id `celo-dollar`. Catalogued as `mento-dollar`.
- **axlUSDC is NOT wound down**, contrary to a common assumption — live mints
  and burns on Base and Avalanche, `deprecated: null` in Axelar's own registry.
  But the obligor is **Axelar's validator set, not Circle**, so it would need
  its own asset rather than folding into `usd-coin`. Not catalogued yet.
- **PAR (Mimo/Parallel) is legacy**, superseded by USDp in Parallel V3, with
  roughly $3.4k of Polygon liquidity. Not catalogued, and not worth adding at
  that depth.

## Tooling notes

- **A dead RPC looks exactly like "no contract here."** `polygon-rpc.com`
  returns "API key disabled" and yields empty results that are indistinguishable
  from an address with no code. Use `polygon-bor-rpc.publicnode.com`. This bit
  again during this pass: `rpc.ankr.com/eth` reported `has_code: false` for a
  contract that `ethereum-rpc.publicnode.com` reads fine. **Confirm a negative
  against a second RPC before concluding an address is empty.**
- Blockscout's `api/v2/addresses/<addr>` **verified contract name** is the
  single most useful signal: `UChildERC20Proxy` means Polygon PoS bridge,
  `AnyswapV5ERC20` means a dead Multichain wrapper, `BurnableMintableCappedERC20`
  means an Axelar gateway.
- `jpyc.co.jp` returns 403 to non-browser user agents. Several issuer sites are
  JS SPAs whose authoritative address lists live in `llms.txt`, `sitemap.xml` or
  the site's own JS bundle.
- Axelar's docs warn that **`satellite.money` is no longer controlled by
  Axelar** and still serves a live site. Never link it.
- Venue APIs are not uniformly reachable. Binance and Bybit geo-block some
  hosts; `data-api.binance.vision` serves spot data where `api.binance.com` does
  not, and CoinGecko's `/exchanges/<id>/tickers` and
  `/derivatives/exchanges/<id>` endpoints are a usable second source when a
  venue is unreachable. Treat them as corroboration, not as the venue's own word
  — they carry stale rows (a renamed MEXC `TON_USDT` was still listed there
  after MEXC itself returned "Contract not exists").

## Kraken symbol and name collisions

Kraken's [official asset table](https://support.kraken.com/articles/360000678446-cryptocurrencies-available-on-kraken)
uses `MET` for Meteora, `OMNI` for Omni and `VELO` for Velo. Those symbols must not
be mapped to the Catalogue's Metronome, OmniCat or Velodrome Finance records.

`MIM` is an even closer collision: Kraken lists Magic Internet Money on Bitcoin,
while `magic-internet-money` in Catalogue is Abracadabra's USD stablecoin. A
2026-09-19 live `MIMUSD` ticker returned `0.0005371000 USD`, corroborating the
mismatch. Matching both name and symbol is insufficient here. Leave these native
IDs untranslated until the actual project has its own verified Catalogue identity.

The [Kraken Spot qualification report](reports/kraken-spot-2026-09-19.md) records
the verified additions and remaining gaps.

## MEXC used `SPONGE` for two tokens

The ticker first named `sponge` on Polygon (`0x53dF3254…`, supply 150 billion).
MEXC ended support for it on 9 September 2024
([notice](https://www.mexc.com/support/articles/17827791518443)), then reused the
ticker in July 2025 for Sponge Bob on BNB Chain
(`0x03BFB0F2536E82569D1DC54f0d1cB36A57105eC6`, supply 420 quadrillion,
[notice](https://www.mexc.com/support/articles/17827791525360)).

A translation has no dates, so either mapping prices the other token's records
wrongly, by many orders of magnitude. The ticker is left **unmapped** on MEXC.
