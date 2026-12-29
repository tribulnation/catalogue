"""`label`: a short tag that tells apart twin perpetuals of one platform."""

import json
from pathlib import Path
import tempfile
import unittest

from tribulnation.catalogue.data import load, validate
from tribulnation.catalogue.data.schema import Perpetual

DATA = Path(__file__).resolve().parents[2] / 'data'
CATALOGUE = load.all(DATA)

SOL: Perpetual = {'exchange': 'arbitrum-usdc', 'base': 'solana', 'quote': 'usd', 'settlement': 'usd-coin'}


def errors(instruments: dict[str, Perpetual]) -> list[str]:
  return validate.perpetual_instruments({'gmx': instruments}, CATALOGUE.assets)


class LabelValidationTest(unittest.TestCase):
  def test_labelled_twin_accepted(self):
    self.assertEqual(errors({'a': SOL, 'b': {**SOL, 'label': 'BTC-backed'}}), [])

  def test_lone_label_rejected(self):
    """A label without a twin is decoration: rejected."""
    self.assertEqual(len(errors({'a': {**SOL, 'label': 'BTC-backed'}})), 1)

  def test_other_settlement_is_no_twin(self):
    self.assertEqual(len(errors({'a': SOL, 'b': {**SOL, 'settlement': 'tether', 'label': 'X'}})), 1)

  def test_other_multiplier_is_no_twin(self):
    self.assertEqual(len(errors({'a': SOL, 'b': {**SOL, 'multiplier': 1000, 'label': 'X'}})), 1)  # type: ignore[typeddict-item]

  def test_duplicate_label_rejected(self):
    self.assertEqual(len(errors({'a': SOL, 'b': {**SOL, 'label': 'X'}, 'c': {**SOL, 'label': 'X'}})), 1)

  def test_two_unlabelled_beside_a_label_rejected(self):
    self.assertEqual(len(errors({'a': SOL, 'b': SOL, 'c': {**SOL, 'label': 'X'}})), 1)

  def test_unlabelled_twins_not_enforced(self):
    """Twins without any label are not (yet) an error."""
    self.assertEqual(errors({'a': SOL, 'b': SOL}), [])

  def test_delisted_twin_does_not_count_for_a_listed_label(self):
    """A re-keyed venue leaves every old id delisted beside its new one: that is no twin."""
    self.assertEqual(len(errors({'a': {**SOL, 'delisted': True}, 'b': {**SOL, 'label': 'X'}})), 1)

  def test_delisted_label_beside_any_twin(self):
    self.assertEqual(errors({'a': SOL, 'b': {**SOL, 'label': 'X', 'delisted': True}}), [])

  def test_delisted_twins_need_no_label(self):
    """A re-keyed venue leaves its old ids delisted beside the new ones; only listed twins must differ."""
    old: Perpetual = {**SOL, 'delisted': True}
    self.assertEqual(errors({'old1': old, 'old2': old, 'a': SOL, 'b': {**SOL, 'label': 'X'}}), [])

  def test_shape(self):
    for bad in ('', ' X', 'X ', 'A\tB', 'x' * 17):
      with self.subTest(label=bad):
        self.assertEqual(len(errors({'a': SOL, 'b': {**SOL, 'label': bad}})), 1)
    self.assertEqual(errors({'a': SOL, 'b': {**SOL, 'label': 'x' * 16}}), [])


class LabelLookupTest(unittest.TestCase):
  def test_perpetual_for_exposes_label(self):
    catalogue = load.all(DATA)
    catalogue.perpetual_instruments['gmx'] = {'a': SOL, 'b': {**SOL, 'label': 'BTC-backed'}}
    perp = catalogue.perpetual_for('gmx', 'b')
    assert perp is not None
    self.assertEqual(perp.label, 'BTC-backed')
    self.assertIsNone(catalogue.perpetual_for('gmx', 'a').label)  # type: ignore[union-attr]

  def test_strict_load_reads_label(self):
    """The strict loader (validation) accepts the field."""
    with tempfile.TemporaryDirectory() as folder:
      (Path(folder) / 'gmx.json').write_text(json.dumps({'b': {**SOL, 'label': 'X'}}))
      self.assertEqual(load.perpetual_instruments(Path(folder), strict=True)['gmx']['b'].get('label'), 'X')

if __name__ == '__main__':
  unittest.main()
