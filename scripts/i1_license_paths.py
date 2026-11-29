"""Recognize conventional third-party notice filenames in package archives."""
from pathlib import PurePosixPath


def is_notice_path(name: str) -> bool:
    leaf = PurePosixPath(name).name.casefold()
    return leaf.startswith(('license', 'licence', 'notice', 'copying', 'copyright'))
