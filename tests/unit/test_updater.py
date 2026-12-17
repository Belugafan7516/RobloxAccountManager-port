import unittest
from unittest.mock import Mock, patch

import requests

from features import updater


def release(tag, assets=()):
    return {"tag_name": tag, "html_url": f"https://example.test/{tag}", "assets": list(assets)}


def asset(name):
    return {"name": name, "browser_download_url": f"https://example.test/dl/{name}"}


class VersionTests(unittest.TestCase):
    def test_newer_versions_compare_numerically(self):
        self.assertTrue(updater.is_newer("2.7.5", "2.7.10"))
        self.assertFalse(updater.is_newer("2.7.10", "2.7.9"))
        self.assertFalse(updater.is_newer("2.7.5", "2.7.5"))

    def test_prerelease_suffixes_and_v_prefix_are_ignored(self):
        self.assertTrue(updater.is_newer("2.7.5", "v2.8.0-beta.1"))

    def test_unparseable_versions_are_never_newer(self):
        self.assertFalse(updater.is_newer("2.7.5", "latest"))
        self.assertFalse(updater.is_newer("", "2.8.0"))


class AssetSelectionTests(unittest.TestCase):
    ASSETS = [
        asset("Evanovar-RAM-2.8.0-macos-arm64.zip"),
        asset("evanovar-ram_2.8.0_amd64.deb"),
        asset("Source code.zip"),
    ]

    def test_macos_selects_the_zip(self):
        with patch.object(updater.sys, "platform", "darwin"):
            self.assertEqual(updater.select_asset(self.ASSETS)["name"], "Evanovar-RAM-2.8.0-macos-arm64.zip")

    def test_linux_selects_the_deb(self):
        with patch.object(updater.sys, "platform", "linux"):
            self.assertEqual(updater.select_asset(self.ASSETS)["name"], "evanovar-ram_2.8.0_amd64.deb")

    def test_other_platforms_and_missing_assets_select_nothing(self):
        with patch.object(updater.sys, "platform", "win32"):
            self.assertIsNone(updater.select_asset(self.ASSETS))
        with patch.object(updater.sys, "platform", "linux"):
            self.assertIsNone(updater.select_asset([asset("Source code.zip")]))


class CheckForUpdateTests(unittest.TestCase):
    def fetch(self, response=None, error=None, platform="linux"):
        with patch.object(updater.sys, "platform", platform), patch.object(
            updater.requests, "get", return_value=response, side_effect=error
        ) as get:
            result = updater.check_for_update(current="2.7.5")
        return result, get

    def test_reports_an_available_update_with_its_asset(self):
        response = Mock(status_code=200)
        response.json.return_value = release("v2.8.0", [asset("evanovar-ram_2.8.0_amd64.deb")])
        result, get = self.fetch(response)
        self.assertTrue(result)
        self.assertTrue(result.data["update_available"])
        self.assertEqual(result.data["latest"], "2.8.0")
        self.assertEqual(result.data["asset_url"], "https://example.test/dl/evanovar-ram_2.8.0_amd64.deb")
        self.assertIn(updater.REPO, get.call_args.args[0])

    def test_same_version_is_not_an_update(self):
        response = Mock(status_code=200)
        response.json.return_value = release("v2.7.5")
        result, _ = self.fetch(response)
        self.assertFalse(result.data["update_available"])

    def test_missing_asset_still_reports_the_release_page(self):
        response = Mock(status_code=200)
        response.json.return_value = release("v2.8.0", [])
        result, _ = self.fetch(response)
        self.assertTrue(result.data["update_available"])
        self.assertEqual(result.data["asset_url"], "")
        self.assertEqual(result.data["url"], "https://example.test/v2.8.0")

    def test_network_and_http_errors_are_reported(self):
        result, _ = self.fetch(error=requests.ConnectionError("offline"))
        self.assertEqual(result.code, "UPDATE_CHECK_FAILED")
        result, _ = self.fetch(Mock(status_code=403))
        self.assertEqual(result.code, "UPDATE_CHECK_FAILED")
        self.assertIn("HTTP 403", result.detail)

    def test_release_without_a_tag_fails(self):
        response = Mock(status_code=200)
        response.json.return_value = {"tag_name": ""}
        result, _ = self.fetch(response)
        self.assertEqual(result.code, "UPDATE_CHECK_FAILED")


if __name__ == "__main__":
    unittest.main()
