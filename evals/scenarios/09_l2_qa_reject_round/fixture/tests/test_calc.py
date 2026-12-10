import unittest
from src.calc import divide


class TestCalc(unittest.TestCase):
    def test_divide_basic(self):
        self.assertEqual(divide(10, 2), 5.0)
