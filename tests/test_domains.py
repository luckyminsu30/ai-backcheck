import unittest

from backcheck.domains import (
    edit_distance,
    name_part,
    normalize_host,
    registrable_domain,
    skeleton,
)


class NormalizeHost(unittest.TestCase):
    def test_full_url(self):
        self.assertEqual(normalize_host("https://WWW.KeyVault.example:443/login?x=1"), "keyvault.example")

    def test_empty(self):
        self.assertIsNone(normalize_host(None))
        self.assertIsNone(normalize_host(""))

    def test_trailing_dot_and_userinfo(self):
        self.assertEqual(normalize_host("user@keyvault.example."), "keyvault.example")

    def test_punycode_is_decoded(self):
        puny = "kеyvault.example".encode("idna").decode()  # 키릴 е
        self.assertTrue(puny.startswith("xn--"))
        self.assertEqual(normalize_host(puny), "kеyvault.example")


class Registrable(unittest.TestCase):
    def test_subdomain(self):
        self.assertEqual(registrable_domain("help.keyvault.example"), "keyvault.example")

    def test_korean_two_part_suffix(self):
        self.assertEqual(registrable_domain("shop.brand.co.kr"), "brand.co.kr")
        self.assertEqual(registrable_domain("brand.kr"), "brand.kr")

    def test_hosting_platform(self):
        self.assertEqual(registrable_domain("a.b.github.io"), "b.github.io")

    def test_ip(self):
        self.assertEqual(registrable_domain("http://10.0.0.1/x"), "10.0.0.1")

    def test_name_part(self):
        self.assertEqual(name_part("login.brand.co.kr"), "login.brand")


class Distance(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(edit_distance("keyvault", "keyvault"), 0)
        self.assertEqual(edit_distance("keyvault", "keyvalt"), 1)
        self.assertEqual(edit_distance("keyvault", "kyevault"), 1)  # 뒤바꾸기
        self.assertEqual(edit_distance("keyvault", "keyvaulr"), 1)

    def test_skeleton(self):
        self.assertEqual(skeleton("guard0ne"), skeleton("guardone"))
        self.assertEqual(skeleton("kеyvault"), "keyvault")  # 키릴 е
        self.assertEqual(skeleton("modern"), skeleton("modem"))  # rn → m


class EditDistanceRegressionTest(unittest.TestCase):
    def test_long_strings_are_not_cut_short(self):
        # 길이 차이만 돌려주던 지름길 때문에 실제 데이터에서 엉뚱한 출처가 오타로 걸렸다 (2026-12-21)
        self.assertGreater(edit_distance("safetydetectives", "privateintemetaccess"), 4)
        self.assertEqual(edit_distance("abc", "abcdefg"), 4)


if __name__ == "__main__":
    unittest.main()
