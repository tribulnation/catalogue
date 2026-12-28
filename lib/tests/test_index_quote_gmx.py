"""GMX perpetuals are quoted in USD, the currency their oracle prices."""

from pathlib import Path
import unittest

from tribulnation.catalogue.data import load

CATALOGUE = load.all(Path(__file__).resolve().parents[2] / 'data')


class GmxQuoteTest(unittest.TestCase):

  def test_quote_is_usd(self):
    """A GMX pool is quoted in USD and settles in its short token."""
    sol = CATALOGUE.perpetual_for('gmx', 'arbitrum-usdc:0x09400D9DB990D5ed3f35D7be61DfAEB900Af03C9')  # SOL/USD [SOL-USDC]
    assert sol is not None
    self.assertEqual((sol.base, sol.quote, sol.settlement), ('solana', 'usd', 'usd-coin'))

  def test_index_ids_are_retired(self):
    """The index-keyed `perp` ids stay, delisted: the pool ids replace them."""
    sol = CATALOGUE.perpetual_for('gmx', 'SOL/USD')
    assert sol is not None
    self.assertTrue(sol.delisted)


if __name__ == '__main__':
  unittest.main()
