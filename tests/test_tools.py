from __future__ import annotations

import unittest
from unittest.mock import patch

from core.tools import ToolRegistry


class ToolRegistryTests(unittest.TestCase):
    def test_unknown_application_is_not_executed_as_a_shell_command(self) -> None:
        with patch("core.tools.subprocess.Popen") as popen:
            response = ToolRegistry().call(
                "open_app", {"name": "notepad & calc"}
            )

        self.assertIn("I can open", response)
        popen.assert_not_called()

    def test_known_application_uses_a_shell_free_process(self) -> None:
        with patch("core.tools.subprocess.Popen") as popen:
            response = ToolRegistry().call("open_app", {"name": "notepad"})

        self.assertEqual(response, "Opening notepad.")
        popen.assert_called_once_with(["notepad"])


if __name__ == "__main__":
    unittest.main()
