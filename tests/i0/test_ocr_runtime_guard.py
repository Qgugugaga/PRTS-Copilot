import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'prototypes/i0'))
import ocr_runtime_guard as guard


class OfflineGuardTests(unittest.TestCase):
    def test_file_boundary_rejects_existing_outside_file(self):
        path = Path(__file__).resolve()
        self.assertEqual(guard.local_file(path, path.parent), path)
        with self.assertRaises(ValueError):
            guard.local_file(path, guard.ROOT / 'private/i0')

    def test_python_socket_access_denied_before_resolution(self):
        with patch.object(guard, 'NETWORK_ATTEMPTS', []):
            with self.assertRaises(PermissionError):
                guard.network_guard('socket.getaddrinfo', ('blocked.invalid',))
            self.assertEqual(guard.NETWORK_ATTEMPTS, ['socket.getaddrinfo'])

    def test_over_budget_stops(self):
        with patch.object(guard, 'ROOT', Path(__file__).resolve().parent), patch.object(guard, 'BUDGET', -1):
            with self.assertRaisesRegex(RuntimeError, 'budget exceeded'):
                guard.budget_bytes()
