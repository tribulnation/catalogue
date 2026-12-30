# AGENTS.md

<!-- BEGIN vendored from workspace/.agents — do not edit; run `python scripts/sync.py agents` -->
## Simplicity bar (how Marcel writes code)

1. Public API is only what was agreed, with one way to do each thing.
2. No options or knobs nobody asked for.
3. Delete leftovers; don't move them.
4. Fix problems at the root: no `hasattr`, `Any`, cast or type-ignore workarounds.
5. Precise types.
6. Short and direct: no wrapper, factory or lambda where a plain call does it.
7. Test through the public API; fake only the external boundary.
8. Short docstrings.
9. Smallest diff that does the job.

## Shared rules

- Writing, reviewing or refactoring Python code: read `.agents/rules/python.md`.
- Writing, reviewing or refactoring TypeScript code: read `.agents/rules/typescript.md`.
- Building or changing any UI (internal tools, product apps, landing pages): read `.agents/rules/ui.md`.
<!-- END vendored -->

NEVER INCLUDE YOURSELF AS AUTHOR IN GIT COMMITS, OR ELSEWHERE.

## Schema

The schema is defined in `lib/src/tribulnation/catalogue/data/schema.py`.

## Local guidance
- When running validation (or other local scripts), use the repo virtualenv: `PYTHONPATH=lib/src .venv/bin/python scripts/validate.py`.

## Asset and platform metadata

Every new asset and platform record must include a meaningful English description
in `about.en` and at least one official project or issuer link in `urls`. Verify
the project identity and the page content; a successful HTTP response alone is
not enough. Use accurately labeled documentation, source-code or official
community links when no usable homepage exists. Do not use guessed domains,
aggregator listing pages, or generic exchange-listing descriptions as substitutes.
Keep metadata identical when the same record appears in multiple venue PRs.

Every new asset must account for its external provider IDs in `external`,
matched by project identity, issuer or contract rather than ticker alone. For
crypto, stablecoin and tokenized-asset records, search both CoinGecko and
CoinMarketCap and include every independently verified exact identity; other
records need at least one supported provider ID. Never substitute the underlying
asset for a wrapper, bridge claim or receipt.

A provider with no exact listing is fine, but the search must be shown: add an
`"<asset>:<provider>"` entry to `scripts/external_id_exceptions.json` saying what
was searched (contract, issuer, chain, symbol) and why the near matches are a
different asset. A placeholder such as `TODO` or "not searched" is not a search
and fails the check. Run `scripts/check_new_assets.py --base <base-commit>`; it fails
on any required provider (or, for other records, on having no provider at all)
with neither an ID nor a justification, and on justifications
left behind once an ID is added.

## Instrument URLs

Spot and perpetual instruments carry a `url` field pointing at the platform's trading page for that instrument, e.g. `https://app.hyperliquid.xyz/trade/BTC` for Hyperliquid's BTC perpetual. It is optional in the schema, but every listed instrument on a supported platform should have one. Delisted instruments must not have one — their trading pages are gone — and validation enforces that.

Do not write them by hand. `scripts/instrument_urls.py` derives them from the instrument ID (splitting concatenated IDs such as `1INCHUSDT` into base/quote symbols where the platform's URLs need them). Run it after adding instruments:

```sh
PYTHONPATH=lib/src .venv/bin/python scripts/instrument_urls.py
```

It only fills in missing URLs, so hand-written ones survive; pass `--overwrite` to regenerate everything. When adding a platform, add its URL rule to `SPOT_RULES` / `PERPETUAL_RULES` in that script; instruments on platforms without a rule are left without a `url`.

## Instrument labels

A perpetual's pair comes from `base` and `quote`; consumers show the instrument as that
pair, its exchange and settlement, and the instrument id only as a detail. Where two
instruments of one platform have the same `exchange`, `base`, `quote`, `settlement` and
`multiplier` (twins), they would read the same. The optional `label` tells them apart: a
short tag (1 to 16 characters) shown beside the pair, e.g. GMX's `SOL/USD` pool backed by
BTC (`BTC-backed`) beside the SOL-backed one, gTrade's `Degen` pairs, Veranta's `Upside`
pairs. It is not a name and never replaces the pair.

Validation allows a label on a listed instrument only beside a listed twin (a delisted twin
does not count: a venue that re-keys its markets leaves every old id delisted beside its new
one, which would let a label sit on any re-keyed market; a delisted instrument keeps its label
beside any twin), and requires the labels of a twin group's listed members to be
distinct, with at most one of them left without (the plain one). Delisted members are not
held to that, since a venue whose ids changed leaves the old ones delisted beside the new.
It does not yet require every twin group to be labelled. Generated files set labels in
their generator, never by hand.

## Margin instruments

`data/instruments/margin/<platform>.json` lists the spot pairs a venue also trades on
borrowed funds (its margin account). Same shape as spot (`exchange`, `base`, `quote`,
optional `delisted`/`url`); `exchange` is the SDK's margin exchange id, so the SDK
market id is `<account>:<exchange>:<instrument id>` (e.g. `bitget:margin:LITUSDT`).
A margin pair trades the spot book of the same symbol, so its base and quote are those
of that spot pair.

Bitget's file is generated, not hand-written: run
`PYTHONPATH=lib/src .venv/bin/python scripts/bitget_margin.py --write` (without
`--write` it only reports). See the script's docstring for the gates.

## Quanto perpetuals

A perpetual's `quote` is the currency its price is in, even when the venue labels
the contract `USDT`. Binance `HK0700USDT` prints Tencent's HK$ share price, so its
`quote` is `hong-kong-dollar` and its `settlement` is `tether`. Compare the venue's
price with the underlying's local price before choosing `quote`; the same share
can also trade USD-priced on the same venue (Binance `TENCENTUSDT`).

When `quote` and `settlement` are different currencies, set `quanto`:

- `true`: P&L accrues 1 `settlement` unit per 1 `quote` price point, per unit of
  `base` times `multiplier`, with no exchange rate applied. Notional in
  `settlement` is size x multiplier x price.
- `false`: the venue converts `quote` P&L to `settlement` at the exchange rate.

Evidence is the venue's own notional: turnover or open interest in the settlement
asset equal to size x contract size x price (MEXC `amount24`, QFEX
`open_interest_usd`, Lighter `open_interest_usd`) means `true`. Validation requires
the field on every stock perpetual priced in a fiat currency other than the
settlement's, and rejects it when both are the same currency.

Venues that size a position in its collateral rather than in the base (gTrade)
pay collateral x leverage x (price / open price - 1) in the collateral, whatever
the pair. No exchange rate between `quote` and `settlement` is ever applied, so
every such instrument whose `quote` is not the settlement's peg is `quanto: true`:
FX pairs (USD/JPY on USDC) and dollar pairs on a non-dollar collateral (BTC/USD
on WETH or GNS) alike. Read size as collateral x leverage / open price; notional
in `settlement` is then size x price. `quanto: false` would mean the venue
converts quote P&L at the live rate, as a CEX does on a coin-margined position
of fixed base size; gTrade's docs ("Spotlight: WETH") say its positions do not.

## Perpetual quote is never the settlement by default

A perpetual's `quote` is the currency its **index** tracks; `settlement` is the
coin it pays out in. Never copy the settlement (or the venue's collateral label)
into `quote`. On Lighter and Hyperliquid every perpetual settles in USDC (or a
HIP-3 dex's own collateral) while the index is not USDC:

- Lighter: crypto (including prelaunch tokens such as XTEN, and delisted crypto
  markets) -> `quote: tether`; stocks, ETFs, commodities, FX and pre-IPO markets
  -> `quote: usd`. Lighter converts HK$/CN¥/KRW/JPY share prices to USD (TENCENT
  reads 53 when 0700.HK is HK$420), so Asian stock markets are `usd` too, unless
  the price really is local (the delisted `SAMSUNG` `140` printed 219,500 KRW:
  `south-korean-won` with `quanto`). Check `priceOracleInfo` (docs/sdk-native-market-ids.md, "Lighter index sources") and the
  [market specifications](https://docs.lighter.xyz/trading/real-world-assets-rwas/market-specifications).
- Hyperliquid: `quote: tether` (HYPE and PURR are the documented USDC
  exceptions). The HIP-3 dex `xyz` (trade[XYZ]) prices in USD: `quote: usd`
  (`xyz:JPY`, USD/JPY, is `japanese-yen` with `quanto`). See
  docs/sdk-native-market-ids.md, "Hyperliquid quote exceptions".

`scripts/check_perp_quotes.py` (run in CI through `lib/tests/test_perp_quotes.py`) fails on any Lighter or Hyperliquid
perpetual with `quote: usd-coin` that `scripts/perp_quote_exceptions.json` does
not list with evidence. A market whose sources are `internal_price` (Lighter's
order-book EMA: pre-IPO, prelaunch, or a stock outside its trading hours) still
gets the quote of its kind, not USDC.

## Blockchain category and chain id

`namespace` and `chain_id` together form the chain's
[CAIP-2](https://github.com/ChainAgnostic/namespaces) id: `eip155:1`,
`cosmos:cosmoshub-4`, `polkadot:91b171bb158e2d3848fa23a9f1c25182`. Derive the
reference by that namespace's `caip2.md` and read it back from the live chain
(`eth_chainId`, Cosmos `node_info.network`, block-0 hash); a registry entry alone
is not enough. `chain_id` is an integer only under `eip155`. Cosmos chain ids
outside `[-a-zA-Z0-9]{1,32}` use the `hashed-` form.

`category` says how the chain addresses tokens and accounts (`evm`,
`cosmos-sdk`, `substrate`, `utxo`, `move`, `svm`, `antelope`); leave it unset
when none fits. A chain running two environments gets one record per
environment, as with `kava` / `kava-evm` and `sei` / `sei-evm`.
docs/reports/blockchain-network-ids-2026-09-23.md records the evidence.

## EVM addresses

`data/asset_translations/<chain>.json` maps an on-chain identifier to a catalogue
asset id. For an EVM chain the key is the token's **EIP-55 checksummed contract
address**, or the literal `native` for the chain's gas coin. Two rules decide
which asset an address maps to. They exist because a portfolio has to be able to
tell apart things that can lose their peg to each other.

### 1. An issuerless coin is only ever reachable as `native`

BTC and ETH have no issuer. Nobody can deploy an official ERC-20 for them, so
**every** EVM token claiming to represent one is somebody else's IOU, backed by a
custodian who can fail. Those never map to `bitcoin` or `ethereum` — each gets its
own asset, with `pegged_to` naming what it tracks:

| Address | Asset | Not |
| --- | --- | --- |
| `0x2260FAC5…` WBTC on ethereum | `wrapped-bitcoin` | ~~`bitcoin`~~ |
| `0xcbB7C000…` cbBTC on ethereum | `coinbase-wrapped-bitcoin` | ~~`bitcoin`~~ |
| `0x7130d2A1…` BTCB on bnb-chain | `binance-bitcoin` | ~~`bitcoin`~~ |
| `0xC02aaA39…` WETH on ethereum | `wrapped-ether` | ~~`ethereum`~~ |
| `0x2170Ed08…` ETH on bnb-chain | `binance-peg-ethereum` | ~~`ethereum`~~ |

`native` is the only key that may name them, and only where the coin really is the
gas token: `"native": "ethereum"` is right on ethereum, arbitrum, base and optimism.

For a coin that *does* have an issuer — VANA, POL, CRO, MNT, ATOM, XRP, ADA — ask
who deployed the token. The issuer's own canonical deployment is the same credit as
the coin, so it collapses into the coin's asset: the VANA OFT at
`0x7ff7fa94…`, live at that one address on six chains, is `vana` everywhere. A
third party's wrapper is a different credit and splits off:

| Address | Asset | Not |
| --- | --- | --- |
| `0x0eb3a705…` Cosmos Token on bnb-chain | `binance-peg-cosmos` | ~~`cosmos`~~ |
| `0x76a797a5…` Wrapped TON Coin on bnb-chain | `binance-peg-toncoin` | ~~`toncoin`~~ |
| `0x1D2F0da1…` XRP on bnb-chain | `binance-peg-xrp` | ~~`xrp`~~ |

The test is *who is on the hook if the backing goes missing*, not which bridge the
token crossed.

### 2. A token spans its deployments, unless two of them coexist

An asset that is *already* an ERC-20 keeps **one** asset id across every chain and
every bridge. Circle's USDC on ethereum, the OP-stack bridged USDC on base and the
Binance-Peg USDC on bnb-chain are all `usd-coin`. Likewise bridged WETH, DAI, WBTC
and wstETH on every L2 stay `wrapped-ether`, `dai`, `wrapped-bitcoin`,
`wrapped-staked-ether` — the chain's own bridge is the only custodian, so there is
nothing for a holder to choose between.

The exception is **coexistence**: when a chain carries two deployments of the same
asset at once, a holder can hold either, they trade separately, and they can
depeg from each other. Then the non-canonical one splits off:

| Chain | Address | Asset |
| --- | --- | --- |
| arbitrum | `0xaf88d065…` USDC | `usd-coin` |
| arbitrum | `0xFF970A61…` USDC.e | `bridged-usd-coin` |

Note what this rule is **not**. CoinGecko issues a separate coin id per
*deployment* (`l2-standard-bridged-weth-base`, `polygon-pos-bridged-dai`), which is
finer than this catalogue wants: a portfolio should show one WETH balance, not one
per chain. Use CoinGecko to discover addresses, not to decide asset identity.

### Verifying an address

Never take an address from a data feed alone — feeds carry stale, renamed and
plain wrong entries. Read it back from the chain before it lands:

- `eth_getCode` must return bytecode. A feed pointing at an address with nothing
  deployed on that chain is a copied-from-another-chain error.
- `symbol()` and `decimals()` must return sane values.
- The symbol must relate to the asset. `W`/`w` prefixes, `.e`/`0`/`b` suffixes and
  chain-prefixed Aave names are expected; anything else needs a human.

Decimals are per-address, not per-asset — the same asset can have different
decimals on different chains.

Cases where the obvious mapping produces a wrong price or a double-counted
balance are recorded in [docs/asset-traps.md](docs/asset-traps.md). Check it
before adding a stablecoin or a tokenised RWA.

## Searching Instruments

Use the guides below to find instrument IDs for supported platforms:

### Asset Translations

Asset translations map platform-native asset IDs or symbols to catalogue asset IDs. Add or update `data/asset_translations/<platform>.json` when a platform uses an asset identifier that is not already mapped, or when a symbol is ambiguous and needs a canonical asset.

For symbol-based platforms such as MEXC and dYdX, translation keys are usually exchange symbols like `VVV`, `DYDX`, or `USDT`. For Hyperliquid spot, translation keys are numeric token indexes from `spotMeta.tokens[].index`; do not use spot pair names as translation keys there. Hyperliquid perpetual instruments usually do not need asset translations because the instrument ID uses the `meta.universe[].name` value directly.

Translation values must be existing catalogue asset IDs from `data/assets/<id>.json`. Run validation after adding translations.

### dYdX

Perpetual assets have shape `<DYDX_ID>-USD`. You can enumerate markets via the API https://indexer.dydx.trade/v4/perpetualMarkets

### gTrade

`data/instruments/perpetual/gtrade.json` is generated; do not edit it by hand.
`scripts/gtrade.py` builds it from gTrade's backend
(`https://backend-<chain>.gains.trade/trading-variables`, one per chain), recorded
in `scripts/gtrade_fixture.json`. There is one instrument per chain, collateral
vault and pair (`arbitrum-usdc:BTC/USD`), since each vault has its own open
interest, funding and borrowing.

```sh
# re-record the backend and rebuild the file
PYTHONPATH=lib/src .venv/bin/python scripts/gtrade.py --refresh
```

Base and quote assets come from `data/asset_translations/gtrade.json` (gTrade ticker
-> asset id), and settlement from the collateral's contract address in the chain's
asset translations. A newly listed ticker that is not mapped fails the run with the
list of missing tickers; map it (matched by price and identity, never by ticker
alone) or add it to `EXCLUDED` in the script with a reason. `lib/tests/test_gtrade.py`
fails CI when the committed file differs from what the fixture gives.

DEGEN and 1000x pairs (`BTCDEGEN/USD`, `BTC1000/USD`) track the same index as the plain pair;
where the vault also lists the plain pair they carry a `label` by their leverage group
(`LABELS` in the script: `Degen`, `1000x`; see "Instrument labels"). A twin in another group
fails the run.

`quanto` is `true` on every gTrade instrument whose quote differs from the
collateral's peg (WETH and GNS vaults, and FX pairs on any vault), and absent
otherwise; see "Quanto perpetuals" above.

An instrument is never removed: a pair gTrade delists, or whose open-interest cap drops
to 0, stays marked `delisted` (no `url`), since trades opened before can still be open.
So does a vault that takes no new trades: any on a chain whose `tradingState` is not 0
(MegaETH), a collateral the backend reports inactive, or one in `CLOSE_ONLY` in the
script, with its source. DAI (Arbitrum, Polygon) is there: close-only since 2025-11-12
while the backend and contracts still call it active.
Remove a `CLOSE_ONLY` entry only when gTrade's docs or app show the collateral open again.
`scripts/check_gtrade_close_only.py` compares `CLOSE_ONLY` with the docs'
collateral table, the app's `<x>TradingDisabled` messages and the vault's open
trades; a new entry also needs its close-only block per chain in that script's
`CLOSE_ONLY_SINCE`.

`.github/workflows/gtrade-sync.yml` runs weekly: `gtrade.py --refresh`, and a pull
request (branch `gtrade-refresh`) when the instruments change, and the close-only
check, which fails the run when it disagrees.

### GMX

`data/instruments/perpetual/gmx.json` holds two sets:

- `<chain>-<short>:<market token address>`, e.g.
  `arbitrum-usdc:0x09400D9DB990D5ed3f35D7be61DfAEB900Af03C9` (GMX's `SOL/USD [SOL-USDC]`): one
  instrument per perpetual pool, on every chain where GMX v2 serves its API publicly
  (Arbitrum, Avalanche, MegaETH). The address is GMX's own id for the pool, EIP-55
  checksummed; GMX's display name is not used, since it differs between GMX's APIs
  (`[BTC-USDC]` on gmxapi.io, `[WBTC.b-USDC]` on gmxinfra). The exchange is the chain and the
  pool's short token (the last symbol in the brackets, lower-cased: `arbitrum-usdg`,
  `avalanche-xaut0`, `megaeth-usdm`), as gTrade's is the chain and the collateral vault.
  The id repeats the exchange in front of the address, as every chain-vault venue's id does
  (gTrade's `arbitrum-usdc:BTC/USD`): consumers key a market by `<platform>:<exchange>` and the
  id together, and the prefix keeps ids unique across chains and readable in logs. The cost:
  if GMX renamed a pool's short token, that pool's exchange and id would change with its
  address unchanged, and the old id would have to stay delisted beside the new one, as the
  symbol ids below do.
  Swap-only pools are left out. `scripts/gmx.py` generates them from GMX's API
  (`https://<chain>.gmxapi.io/v1/markets`), recorded in `scripts/gmx_fixture.json`; do not
  edit them by hand, `url` included (the script writes it from GMX's names, which the id no
  longer holds). `lib/tests/test_gmx.py` fails when the file differs from what the fixture
  gives. The earlier ids by symbol (`arbitrum-usdc:SOL/USD [SOL-USDC]`) stay, delisted.
- `SOL/USD`, with exchange `perp`: one per index, whatever the pool. Retired, all `delisted`:
  the pool ids above replace them (the index had no single funding rate or open interest). They
  stay so that old references resolve. The script leaves them alone.

GMX's synthetic pools put a second pool on an index, backed by another asset's token
(`SOL/USD [BTC-USDC]` beside `SOL/USD [SOL-USDC]`). The script labels the backed one by its
long token's asset (`BACKED`: `BTC-backed`, `ETH-backed`; see "Instrument labels") and fails
on any twin it cannot label.

```sh
# re-record the API and rebuild the file
PYTHONPATH=lib/src .venv/bin/python scripts/gmx.py --refresh
```

A new index token fails the run until its address is in `ASSETS` (per chain) in the script;
identify it by GMX's name for it (`/v1/tokens`) and its price, never by ticker alone.
`settlement` is the short token's asset through the chain's asset translations
(`data/asset_translations/<chain>.json`, by contract address, under "EVM addresses"); an
unmapped short token fails the run, and so does a short symbol that names two tokens on one
chain. `quanto` is `false` on a pool settled in a non-dollar token (WETH, BTC, SOL, XAUt0,
...): GMX keeps a position's P&L in USD and pays it in the collateral at the oracle price.
`data/asset_translations/gmx.json` only has the assets the SDK names (`USDC`, `WETH`): GMX's
token list also has a `BTC`, which is wrapped Bitcoin. The `k` names are priced per 1 token,
so they take no `multiplier`. A market is never removed, only marked `delisted`.
GMX on Botanix is not covered: its API hosts did not answer on 2026-12-27.

### Veranta

Veranta (formerly Avantis) has one exchange, `perp` (Base, USDC only), and one
instrument per pair keyed by the venue's `FROM/TO` name (`BTC/USD`, `USD/JPY`,
`005930/KRW`, `SK HYNIX/USD`). `data/instruments/perpetual/veranta.json` is generated;
do not edit it by hand. `scripts/veranta.py` builds it from
`https://prod-api.veranta.xyz/data/v2/trading`, recorded in
`scripts/veranta_fixture.json`.

```sh
# re-record the API and rebuild the file
PYTHONPATH=lib/src .venv/bin/python scripts/veranta.py --refresh
```

Base and quote assets come from `data/asset_translations/veranta.json` (ticker without
`_UPSIDE` -> asset id). Map a new ticker by its oracle feed (`feed.attributes.symbol`:
`Equity.US.SPY` is `US500`, `Equity.US.SKHY` is `SK HYNIX`) and its price, never by
ticker alone: `DASH` and `STX` are DoorDash and Seagate there, not the coins. The
`_UPSIDE` pairs are zero-fee twins of the plain pair on the same oracle and stay their
own instruments, with `label: "Upside"` where the plain pair is listed too (see
"Instrument labels"). Pairs quoted in something other than USD (`USD/JPY`, the Korea Exchange
stocks in KRW) are `quanto: true`: P&L is size x price move, paid in USDC. A pair the
API stops listing, or puts in close-only mode, stays marked `delisted` (no `url`).
`lib/tests/test_veranta.py` fails CI when the committed file differs from what the
fixture gives.

### Hyperliquid

Perpetual instrument IDs use Hyperliquid's `coin` name from the `meta` response. Enumerate perpetual markets with:

```sh
curl -L https://api.hyperliquid.xyz/info \
  -H 'Content-Type: application/json' \
  --data '{"type":"meta"}'
```

For standard perpetuals, add entries to `data/instruments/perpetual/hyperliquid.json` using the `universe[].name` value as the instrument ID, e.g. `HYPE` or `VVV`. In this catalogue, Hyperliquid perpetuals use `quote: "tether"` and `settlement: "usd-coin"` unless the specific venue or market requires a different settlement asset; `quote: "usd-coin"` fails CI unless listed in `scripts/perp_quote_exceptions.json` (see "Perpetual quote is never the settlement by default").

HIP-3 builder-deployed perpetuals use the same API, but Hyperliquid identifies them with a DEX prefix. Use instrument IDs shaped `<DEX>:<COIN>`, e.g. `hyna:SOL` or `flx:XMR`, and set the instrument `exchange` field to the DEX prefix, e.g. `"exchange": "hyna"`. Check the market's collateral/settlement before adding it; HIP-3 examples in this repo include settlement assets such as `ethena-usde` and `hyperliquid-usd`, not only `usd-coin`.

A Hyperliquid perpetual is `delisted` only when its `universe[]` entry in `meta` / `metaAndAssetCtxs` (with `dex`) has `isDelisted: true`. Zero open interest or zero 24h volume is not a delisting on its own. On HIP-3 dexes, `isDelisted: true` can also mean "registered, not yet open": a deployer registers a market before launch, the venue reports it delisted with zero open interest and a frozen mark, and the flag flips when the market opens. A `delisted` flag copied from the venue at that point goes stale on its own: io:NVDA, io:AAPL, io:CRCL and para:ANTH were most likely flagged that way before they opened, and then traded. Treat a HIP-3 delisting as current, not final, and re-check it. `scripts/check_hyperliquid_delisted.py` (read-only, needs the network) lists every disagreement in both directions; when it reports a market that has opened, clear `delisted` and run `scripts/instrument_urls.py` to restore the URL.

`scripts/hyperliquid.py` (needs the network) reports those disagreements and every venue market the catalogue lacks. `--write` sets the flags from `isDelisted`; HIP-3 flags go stale on their own when a registered market opens, so run it regularly and open a PR with the flips. `--add` appends only the missing markets that pass its gates (one catalogue asset with that symbol, no other Hyperliquid market with that coin on a different base, mark within 3% of the Yahoo quote or a listed Hyperliquid market on that base, a translated dex collateral); everything else is listed with the gate it failed and is resolved by hand under the rules above. Run `instrument_urls.py` after either.

Spot instrument IDs use Hyperliquid spot names from the `spotMeta` response. Enumerate spot markets with:

```sh
curl -L https://api.hyperliquid.xyz/info \
  -H 'Content-Type: application/json' \
  --data '{"type":"spotMeta"}'
```

For canonical named spot pairs, use the `universe[].name` value directly, e.g. `PURR/USDC`. For pairs represented as `@<index>` in `spotMeta.universe`, keep the repo convention `<BASE>/<QUOTE>:<index>`, e.g. `UBTC/USDC:142` or `HYPE/USDT0:207`. Hyperliquid spot asset translations in `data/asset_translations/hyperliquid.json` are keyed by the numeric spot token index from `spotMeta.tokens[].index`.

### MEXC

Spot instrument IDs use MEXC's `symbol` from the spot exchange-info endpoint, usually concatenated as `<BASE><QUOTE>`, e.g. `VVVUSDT`. Enumerate all spot markets with:

```sh
curl -L https://api.mexc.com/api/v3/exchangeInfo
```

To check one symbol directly, pass `symbol`:

```sh
curl -L 'https://api.mexc.com/api/v3/exchangeInfo?symbol=VVVUSDT'
```

Add confirmed spot pairs to `data/instruments/spot/mexc.json` and set `"exchange": "spot"`. Use `baseAsset` and `quoteAsset` from the API response to decide the canonical `base` and `quote` assets. If a new MEXC asset symbol is not already translated, add it to `data/asset_translations/mexc.json`, e.g. `"VVV": "venice-token"`.

Perpetual instrument IDs use MEXC contract symbols from the contract detail endpoint, usually shaped `<BASE>_<QUOTE>`, e.g. `VVV_USDT`. Enumerate all perpetual markets with:

```sh
curl -L https://contract.mexc.com/api/v1/contract/detail
```

To check one contract directly, pass `symbol`:

```sh
curl -L 'https://contract.mexc.com/api/v1/contract/detail?symbol=VVV_USDT'
```

Add confirmed perpetuals to `data/instruments/perpetual/mexc.json`. Use `baseCoin`, `quoteCoin`, and `settleCoin` from the API response to map `base`, `quote`, and `settlement`.

## Maintenance checks

`scripts/maintenance/` holds the checks that compare what venues report with the
catalogue (untranslated markets and assets, stale or wrongly delisted listings, wrong
base/quote, bad external IDs). They are pure functions: whoever runs them exports the
venue observations as JSON files (format in `scripts/maintenance/observations.py`) and
runs `scripts/maintain.py`, which writes the findings. Fingerprints read
`<check>:<platform>:<subject>`, the same as catalogue-ops' issues.

A finding that is intentional goes into `maintenance/exceptions.toml` with a `reason`
and a `ref` to the issue or PR that decided it. Do not add an exception to silence a
check that is wrong: fix the check, with a fixture from the evidence, instead. Tests
run on offline fixtures in `scripts/maintenance/fixtures/`.
