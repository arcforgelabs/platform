import email.message
import io
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from jinja2 import Environment

SCRIPT = Path(__file__).resolve().parents[1] / "files/platform-leak-guard-read"
probe = runpy.run_path(str(SCRIPT))


class Response(io.BytesIO):
    status = 200

    def __init__(self, data, link=None):
        super().__init__(data)
        self.headers = email.message.Message()
        self.headers["Content-Length"] = str(len(data))
        if link is not None:
            self.headers["Link"] = link


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.shelves = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.release = self.shelves / "releases" / ("a" * 40)
        installed = self.release / "sbin" / SCRIPT.name
        installed.parent.mkdir(parents=True)
        installed.touch()
        self.current = self.shelves / "current"
        self.current.symlink_to(self.release)
        self.fixed = self.shelves / SCRIPT.name
        self.fixed.symlink_to(self.current / "sbin" / SCRIPT.name)
        self.enterContext(patch.dict(probe["check"].__globals__,
                                     SHELVES=self.shelves, __file__=str(self.fixed)))

    def assert_admission_refused(self, args, *, tty, uid=0):
        with patch.object(sys, "argv", [str(SCRIPT), *args]), \
             patch.object(sys.stdin, "isatty", return_value=tty), \
             patch("os.geteuid", return_value=uid), \
             patch("subprocess.run") as mint:
            with self.assertRaisesRegex(SystemExit, "requires the attended gateway route"):
                probe["main"]()
            mint.assert_not_called()

    def test_cli_refuses_no_tty(self):
        self.assert_admission_refused([], tty=False)

    def test_cli_refuses_arguments_even_on_a_root_tty(self):
        self.assert_admission_refused(["unexpected"], tty=True)

    def test_cli_refuses_non_root_even_on_a_tty(self):
        self.assert_admission_refused([], tty=True, uid=1000)

    def test_sudoers_admits_only_samuel_with_no_arguments(self):
        path = SCRIPT.parents[1] / "templates/sudoers-operators.j2"
        template = Environment().from_string(path.read_text())
        for enabled, names in ((True, ["samuel", "arc-operator"]),
                               (True, ["arc-operator"]), (False, ["samuel", "arc-operator"])):
            with self.subTest(enabled=enabled, names=names):
                rendered = template.render(platform_operators=[{"name": name} for name in names],
                                           platform_mint_scripts=[],
                                           platform_selected_inputs={"attended_tool": SCRIPT.name} if enabled else {})
                grants = [line for line in rendered.splitlines() if "platform-leak-guard-read" in line]
                expected = ['samuel ALL=(root) NOPASSWD: /usr/local/sbin/platform-leak-guard-read ""']
                self.assertEqual(grants, expected if enabled and "samuel" in names else [])

    def read(self, data, *, link=None):
        opener = Mock()
        opener.open.return_value = Response(data, link)
        with patch("subprocess.run") as mint, patch("urllib.request.build_opener", return_value=opener):
            mint.return_value.stdout = "synthetic-unit-token\n"
            result = probe["check"]()
        command = mint.call_args.args[0]
        self.assertEqual(command, [str(self.release / "libexec/platform-runner/platform-github-token"),
                                   "platform:actions=read"])
        request = opener.open.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.full_url, "https://api.github.com/repos/arcforgelabs/platform/environments?per_page=100")
        self.assertEqual(request.get_header("Authorization"), "Bearer synthetic-unit-token")
        return result

    def test_refuses_a_shelf_outside_the_release_directory_before_mint(self):
        stray = self.shelves / ("b" * 40)
        installed = stray / "sbin" / SCRIPT.name
        installed.parent.mkdir(parents=True)
        installed.touch()
        self.current.unlink()
        self.current.symlink_to(stray)
        with patch("subprocess.run") as mint, self.assertRaisesRegex(ValueError, "invalid gateway tool shelf"):
            probe["check"]()
        mint.assert_not_called()

    def test_complete_absence(self):
        self.assertTrue(self.read(b'{"total_count":0,"environments":[]}'))

    def assert_main_refuses_response(self, response):
        opener = Mock()
        opener.open.return_value = response
        with patch.object(sys, "argv", [str(SCRIPT)]), \
             patch.object(sys.stdin, "isatty", return_value=True), \
             patch("os.geteuid", return_value=0), \
             patch("subprocess.run") as mint, \
             patch("urllib.request.build_opener", return_value=opener):
            mint.return_value.stdout = "synthetic-unit-token"
            with self.assertRaisesRegex(SystemExit, "could not verify a complete inventory"):
                probe["main"]()

    def test_main_refuses_incomplete_response(self):
        response = Response(b'{"total_count":0,"environments":[]}')
        response.headers.replace_header("Content-Length", str(len(response.getvalue()) + 8))
        self.assert_main_refuses_response(response)

    def test_main_refuses_chunked_response(self):
        response = Response(b'{"total_count":0,"environments":[]}')
        response.headers["Transfer-Encoding"] = "chunked"
        self.assert_main_refuses_response(response)

    def test_main_refuses_multiple_content_lengths(self):
        response = Response(b'{"total_count":0,"environments":[]}')
        response.headers["Content-Length"] = str(len(response.getvalue()))
        self.assert_main_refuses_response(response)

    def test_main_refuses_header_parser_defects_before_read(self):
        response = Response(b'{"total_count":0,"environments":[]}')
        response.headers.defects.append(email.errors.MessageDefect())
        with patch.object(response, "read") as read:
            self.assert_main_refuses_response(response)
            read.assert_not_called()

    def test_case_insensitive_conflict(self):
        self.assertFalse(self.read(b'{"total_count":1,"environments":[{"name":"Leak-Guard"}]}'))

    def test_ambiguous_inventory(self):
        cases = (
            (b'{"total_count":1,"environments":[]}', None),
            (b'{"total_count":false,"environments":[]}', None),
            (b'{"total_count":0,"total_count":0,"environments":[]}', None),
            (b'{"total_count":0,"environments":[]}', '<https://example.test/>; rel="next"'),
            (json.dumps({"total_count": 2, "environments": [{"name": "qa"}, {"name": "QA"}]}).encode(), None),
        )
        for data, link in cases:
            with self.subTest(data=data, link=link), self.assertRaises(ValueError):
                self.read(data, link=link)

    def test_does_not_follow_redirects(self):
        self.assertIsNone(probe["NoRedirect"]().redirect_request(None, None, 302, None, None,
                                                                "https://example.test/"))


if __name__ == "__main__":
    unittest.main()
