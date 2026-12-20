import unittest
from unittest import mock

from backcheck import config
from backcheck.lookalike import (
    LOOKALIKE,
    NAME_IN_DOMAIN,
    NO_WEBSITE,
    OFFICIAL,
    OTHER,
    SAME_NAME_OTHER_TLD,
    SIMILAR_CHARS,
    TYPO,
    UNKNOWN,
    judge,
    judge_against,
    make_profile,
)

KEYVAULT = make_profile(
    {"id": "b1", "slug": "keyvault", "name": "KeyVault", "website": "https://www.keyvault.example/"}
)
ONEPASS = make_profile({"id": "b2", "slug": "onepass", "name": "1Pass", "website": "https://1pass.example"})
ZEN = make_profile({"id": "b3", "slug": "zen", "name": "Zen", "website": "https://zen.example"})
NOSITE = make_profile({"id": "b4", "slug": "vaultit", "name": "VaultIt", "website": None})


class Judge(unittest.TestCase):
    def test_official_and_subdomain(self):
        self.assertEqual(judge("keyvault.example", KEYVAULT), (OFFICIAL, "same_domain"))
        self.assertEqual(judge("help.keyvault.example", KEYVAULT)[0], OFFICIAL)

    def test_name_in_domain(self):
        self.assertEqual(judge("keyvault-login.example", KEYVAULT), (LOOKALIKE, NAME_IN_DOMAIN))
        # 브랜드 이름을 하위 도메인에 넣은 경우도 잡는다
        self.assertEqual(judge("keyvault.example.other.example", KEYVAULT), (LOOKALIKE, NAME_IN_DOMAIN))

    def test_same_name_other_tld(self):
        self.assertEqual(judge("keyvault.co.kr", KEYVAULT), (LOOKALIKE, SAME_NAME_OTHER_TLD))

    def test_similar_chars(self):
        self.assertEqual(judge("keyvau1t.example", KEYVAULT), (LOOKALIKE, SIMILAR_CHARS))
        puny = "kеyvault.example".encode("idna").decode()  # 키릴 е
        self.assertEqual(judge(puny, KEYVAULT), (LOOKALIKE, SIMILAR_CHARS))

    def test_digit_in_real_name_is_not_similar_chars(self):
        # 이름에 원래 숫자가 있는 브랜드: 원래 이름이 그대로 들어 있으면 '이름이 들어 있음'
        self.assertEqual(judge("1pass-deals.example", ONEPASS), (LOOKALIKE, NAME_IN_DOMAIN))
        self.assertEqual(judge("lpass.example", ONEPASS), (LOOKALIKE, SIMILAR_CHARS))

    def test_typo(self):
        self.assertEqual(judge("keyvalt.example", KEYVAULT), (LOOKALIKE, TYPO))
        self.assertEqual(judge("kyevault.example", KEYVAULT), (LOOKALIKE, TYPO))

    def test_unrelated(self):
        self.assertEqual(judge("techreview.example", KEYVAULT), (OTHER, None))

    def test_short_name_matches_only_whole_parts(self):
        # 짧은 이름은 낱말 속 글자열로 보지 않는다
        self.assertEqual(judge("zenith-news.example", ZEN), (OTHER, None))
        self.assertEqual(judge("citizen.example", ZEN), (OTHER, None))
        # 하이픈 · 점으로 나뉜 온전한 토막이면 닮은꼴
        self.assertEqual(judge("zen-login.example", ZEN), (LOOKALIKE, NAME_IN_DOMAIN))
        self.assertEqual(judge("zen.pages-host.example", ZEN), (LOOKALIKE, NAME_IN_DOMAIN))
        self.assertEqual(judge("zen.net", ZEN), (LOOKALIKE, SAME_NAME_OTHER_TLD))
        cyr = "zеn-login.example".encode("idna").decode()  # 키릴 е
        self.assertEqual(judge(cyr, ZEN), (LOOKALIKE, SIMILAR_CHARS))
        self.assertEqual(judge("zen.example", ZEN)[0], OFFICIAL)

    def test_hangul_name(self):
        p = make_profile({"id": "k", "slug": "kkotbit", "name": "꽃빛", "website": "https://www.kkotbit.co.kr"})
        self.assertEqual(judge("꽃빛.kr".encode("idna").decode(), p), (LOOKALIKE, NAME_IN_DOMAIN))
        self.assertEqual(judge("꽃빛나라.kr".encode("idna").decode(), p), (OTHER, None))  # 두 글자는 통째로만
        long = make_profile({"id": "h", "slug": "haneulsup", "name": "하늘숲", "website": None})
        self.assertEqual(judge("하늘숲캠핑.kr".encode("idna").decode(), long), (UNKNOWN, NO_WEBSITE))

    def test_names_with_digits(self):
        p = make_profile({"id": "o", "slug": "orbix9", "name": "Orbix9", "website": "https://orbix9.example"})
        self.assertEqual(judge("orbixnine.example", p), (LOOKALIKE, NAME_IN_DOMAIN))
        self.assertEqual(judge("orbix-free.example", p), (LOOKALIKE, NAME_IN_DOMAIN))
        # 숫자를 빼서 너무 짧아지면 (1pass → pass) 쓰지 않는다
        self.assertEqual(judge("passport.example", ONEPASS), (OTHER, None))
        self.assertEqual(judge("onepass-login.example", ONEPASS), (LOOKALIKE, NAME_IN_DOMAIN))

    def test_no_website(self):
        self.assertEqual(judge("vaultit-app.example", NOSITE), (UNKNOWN, NO_WEBSITE))
        self.assertEqual(judge("techreview.example", NOSITE), (OTHER, None))

    def test_generic_words_are_ignored(self):
        p = make_profile({"id": "b5", "slug": "safe-vpn", "name": "Safe VPN", "website": "https://safevpn.example"})
        self.assertEqual(judge("vpn-compare.example", p), (OTHER, None))
        self.assertEqual(judge("safevpn-download.example", p), (LOOKALIKE, NAME_IN_DOMAIN))

    def test_extra_official_domain(self):
        with mock.patch.dict(config.EXTRA_OFFICIAL_DOMAINS, {"keyvault": ["keyvault-cdn.example"]}):
            p = make_profile(
                {"id": "b1", "slug": "keyvault", "name": "KeyVault", "website": "https://keyvault.example"}
            )
        self.assertEqual(judge("static.keyvault-cdn.example", p)[0], OFFICIAL)


class JudgeAgainst(unittest.TestCase):
    profiles = (KEYVAULT, ONEPASS, ZEN, NOSITE)

    def test_official_wins(self):
        r = judge_against("keyvault.example", self.profiles)
        self.assertEqual(r["verdict"], OFFICIAL)
        self.assertEqual([b["id"] for b in r["brands"]], ["b1"])

    def test_lookalike_lists_brand(self):
        r = judge_against("keyvau1t.example", self.profiles)
        self.assertEqual(r["verdict"], LOOKALIKE)
        self.assertEqual(r["brands"][0]["name"], "KeyVault")

    def test_unknown_when_only_nosite_brand_matches(self):
        self.assertEqual(judge_against("vaultit-app.example", self.profiles)["verdict"], UNKNOWN)

    def test_other(self):
        self.assertEqual(judge_against("news.example", self.profiles), {"verdict": OTHER, "brands": []})


if __name__ == "__main__":
    unittest.main()
