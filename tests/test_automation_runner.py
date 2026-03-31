from __future__ import annotations

from pathlib import Path
import unittest

from packages.automation.local_cdp_runner import LocalCdpBrowserRunner


class LocalCdpBrowserRunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = LocalCdpBrowserRunner()

    def test_should_not_skip_login_state_directories(self) -> None:
        for name in ('Service Worker', 'Session Storage', 'WebStorage'):
            with self.subTest(name=name):
                self.assertFalse(self.runner._should_skip_path(Path(name)))

    def test_collects_warnings_for_missing_cookie_and_login_state(self) -> None:
        logs = [
            'skip=C:/Chrome/User Data/Default/Service Worker',
            'skip=C:/Chrome/User Data/Default/Session Storage',
            'copy_error=C:/Chrome/User Data/Default/Network/Cookies -> D:/clone/Default/Network/Cookies: [Errno 13] Permission denied',
        ]

        warnings = self.runner._build_clone_warnings(logs)

        self.assertTrue(any('Cookies' in warning for warning in warnings))
        self.assertTrue(any('Service Worker' in warning for warning in warnings))


if __name__ == '__main__':
    unittest.main()
