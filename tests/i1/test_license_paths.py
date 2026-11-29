import io
from pathlib import Path
import sys
import tarfile
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from audit_i1_registries import inspect
from i1_license_paths import is_notice_path


class LicensePathsTest(unittest.TestCase):
    def test_variants(self):
        variants = ['LICENSE', 'LICENCE', 'Licence.MIT', 'COPYRIGHT.rst',
                    'NOTICE-THIRD-PARTY', 'docs/copying.txt']
        self.assertTrue(all(is_notice_path(name) for name in variants))
        self.assertFalse(is_notice_path('licences/index.md'))

    def test_registry_inspector_includes_british_spelling(self):
        archive = io.BytesIO()
        entries = {
            'demo-1.0.0/Cargo.toml': b'[package]\nname="demo"\nversion="1.0.0"\nlicense="MIT"\n',
            'demo-1.0.0/LICENCE': b'example notice',
        }
        with tarfile.open(fileobj=archive, mode='w:gz') as writer:
            for name, raw in entries.items():
                member = tarfile.TarInfo(name)
                member.size = len(raw)
                writer.addfile(member, io.BytesIO(raw))
        archive.seek(0)
        with tarfile.open(fileobj=archive, mode='r:gz') as reader, patch('audit_i1_registries.tarfile.open',
                                                                         return_value=reader):
            self.assertIn('demo-1.0.0/LICENCE', inspect('unused', 'cargo')['notices'])


if __name__ == '__main__':
    unittest.main()
