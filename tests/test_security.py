import unittest

from stockroom.security import hash_password, verify_password


class PasswordHashTests(unittest.TestCase):
    def test_password_hash_is_database_parameter_safe(self):
        encoded = hash_password("a sufficiently long password")

        self.assertNotIn("$", encoded)
        self.assertTrue(verify_password("a sufficiently long password", encoded))
        self.assertFalse(verify_password("incorrect password", encoded))
        self.assertFalse(verify_password("password", "malformed"))
