import unittest
from src.app import health


class TestApp(unittest.TestCase):
    def test_health(self):
        self.assertEqual(health()["status"], "ok")


if __name__ == "__main__":
    unittest.main()
