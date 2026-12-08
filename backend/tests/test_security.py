import time
import unittest

from app.core import security
from helpers import DatabaseTestCase


class PasswordTests(unittest.TestCase):
    def test_hash_is_salted_and_verifies(self):
        first = security.hash_password("correct horse")
        second = security.hash_password("correct horse")
        self.assertNotEqual(first, second)
        self.assertNotIn("correct horse", first)
        self.assertTrue(security.verify_password("correct horse", first))
        self.assertFalse(security.verify_password("wrong horse", first))

    def test_damaged_hash_never_verifies(self):
        self.assertFalse(security.verify_password("x", "not-a-hash"))
        self.assertFalse(security.verify_password("x", "md5$1$2$3$4$5"))

    def test_validation(self):
        with self.assertRaises(ValueError):
            security.validate_password("short")
        security.validate_password("long enough")
        self.assertEqual(security.validate_email("  Me@Example.COM "), "me@example.com")
        for bad in ("nope", "a@b", "a b@c.com", "@x.com"):
            with self.assertRaises(ValueError):
                security.validate_email(bad)


class TokenTests(DatabaseTestCase):
    def test_round_trip(self):
        token = security.create_token(7, "device-1")
        payload = security.read_token(token)
        self.assertEqual(payload["uid"], 7)
        self.assertEqual(payload["did"], "device-1")

    def test_tampered_token_is_rejected(self):
        body, signature = security.create_token(7).split(".")
        forged = security._b64(b'{"uid":1,"did":null,"exp":9999999999}')
        self.assertIsNone(security.read_token(f"{forged}.{signature}"))
        self.assertIsNone(security.read_token("garbage"))
        self.assertIsNone(security.read_token(""))

    def test_expired_token_is_rejected(self):
        self.assertIsNone(security.read_token(security.create_token(7, days=-1)))


class ThrottleTests(unittest.TestCase):
    def test_blocks_after_repeated_failures(self):
        key = f"test-{time.time()}"
        for _ in range(security.MAX_FAILURES):
            self.assertFalse(security.login_blocked(key))
            security.record_login_failure(key)
        self.assertTrue(security.login_blocked(key))
        security.clear_login_failures(key)
        self.assertFalse(security.login_blocked(key))


if __name__ == "__main__":
    unittest.main()
