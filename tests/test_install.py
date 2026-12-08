"""`install.py` against a release written here, which is the only way to reach it without a build.

The installer ships alone and is run by people who never see this repository,
so what it does to their directories is pinned here: where a release unpacks,
what the link on `PATH` points at, what a second release does to the first, and
what an archive that does not check out leaves behind.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import tarfile
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

from lib import layout, manifest
from test_installer_pin import load

TARGET = "x86_64-unknown-linux-gnu"
PROGRAM = "#!/bin/sh\necho tool\n"


def archive(entries: list[tuple[str, str | None, str | None]]) -> bytes:
    """A gzipped tar of `(name, file content, link target)` entries, one of the last two set."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as written:
        for name, content, link in entries:
            info = tarfile.TarInfo(name)
            if link is not None:
                info.type = tarfile.SYMTYPE
                info.linkname = link
                written.addfile(info)
            else:
                data = (content or "").encode()
                info.size = len(data)
                info.mode = 0o755
                written.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


TOOL_ENTRIES: list[tuple[str, str | None, str | None]] = [
    ("libexec/tool", PROGRAM, None),
    ("bin/tool", None, "../libexec/tool"),
]


def write_release(directory: Path, tag: str, entries: list[tuple[str, str | None, str | None]]) -> Path:
    """Write the files of one release, as the packaging step names them, into `directory`."""
    directory.mkdir(parents=True)
    file_name = f"tool-{tag}-{TARGET}.tar.gz"
    content = archive(entries)
    (directory / file_name).write_bytes(content)
    metadata: dict[str, Any] = {
        "tag": tag,
        "target": TARGET,
        "relax_commit": "0" * 40,
        "glibc": "2.34",
        "libraries": ["libc.so.6"],
        "assets": [
            {
                "name": "tool",
                "file": file_name,
                "prefix": "release-directory",
                "summary": "A tool.",
                "programs": ["bin/tool"],
                "size": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        ],
    }
    (directory / manifest.RELEASE_METADATA).write_text(json.dumps(metadata), encoding="utf-8")
    return directory


class Install(unittest.TestCase):
    installer: ModuleType

    @classmethod
    def setUpClass(cls) -> None:
        cls.installer = load(layout.repository_root() / manifest.INSTALLER)

    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.home = self.root / "home"
        # The release these tests write is for the machine CI runs on, so the
        # platform check is taken out of them and tested on its own.
        patch = mock.patch.object(self.installer, "check_platform")
        patch.start()
        self.addCleanup(patch.stop)

    def install(self, release: Path) -> None:
        with redirect_stderr(io.StringIO()):
            self.assertEqual(self.installer.main(["--from-dir", str(release), "--home", str(self.home)]), 0)

    def test_unpacks_into_a_directory_named_after_the_tag_and_links_the_program(self) -> None:
        self.install(write_release(self.root / "first", "20261202.dec2c5b-0", TOOL_ENTRIES))
        link = self.home / "bin" / "tool"
        self.assertEqual(os.readlink(link), str(Path("..") / "20261202.dec2c5b-0" / "bin" / "tool"))
        self.assertEqual(link.resolve(), (self.home / "20261202.dec2c5b-0" / "libexec" / "tool").resolve())
        self.assertEqual(link.read_text(encoding="utf-8"), PROGRAM)

    def test_a_second_release_is_installed_beside_the_first_and_takes_the_link(self) -> None:
        self.install(write_release(self.root / "first", "20261202.dec2c5b-0", TOOL_ENTRIES))
        self.install(write_release(self.root / "second", "20261208.e8cb163-0", TOOL_ENTRIES))
        self.assertTrue((self.home / "20261202.dec2c5b-0" / "libexec" / "tool").is_file())
        self.assertEqual(
            (self.home / "bin" / "tool").resolve(), (self.home / "20261208.e8cb163-0" / "libexec" / "tool").resolve()
        )
        self.assertEqual(self.installer.other_releases(self.home, "20261208.e8cb163-0"), ["20261202.dec2c5b-0"])

    def test_installing_a_release_that_is_there_leaves_its_directory_alone(self) -> None:
        release = write_release(self.root / "first", "20261202.dec2c5b-0", TOOL_ENTRIES)
        self.install(release)
        marker = self.home / "20261202.dec2c5b-0" / "marker"
        marker.write_text("kept", encoding="utf-8")
        self.install(release)
        self.assertEqual(marker.read_text(encoding="utf-8"), "kept")

    def test_an_archive_that_does_not_match_its_checksum_leaves_no_release_behind(self) -> None:
        release = write_release(self.root / "first", "20261202.dec2c5b-0", TOOL_ENTRIES)
        tampered = next(release.glob("*.tar.gz"))
        tampered.write_bytes(archive([("libexec/tool", "#!/bin/sh\necho other\n", None)]))
        with redirect_stderr(io.StringIO()), self.assertRaises(self.installer.InstallError):
            self.installer.main(["--from-dir", str(release), "--home", str(self.home)])
        self.assertFalse((self.home / "20261202.dec2c5b-0").exists())
        self.assertFalse((self.home / "bin" / "tool").exists())

    def test_refuses_a_link_that_points_outside_the_release(self) -> None:
        for target in ("../../outside", "/etc/passwd"):
            with self.subTest(target):
                entries: list[tuple[str, str | None, str | None]] = [("bin/tool", None, target)]
                release = write_release(self.root / target.replace("/", "_"), "20261202.dec2c5b-0", entries)
                with redirect_stderr(io.StringIO()), self.assertRaises(self.installer.InstallError):
                    self.installer.main(["--from-dir", str(release), "--home", str(self.home)])
                self.assertFalse((self.home / "20261202.dec2c5b-0").exists())

    def test_a_dry_run_writes_nothing(self) -> None:
        release = write_release(self.root / "first", "20261202.dec2c5b-0", TOOL_ENTRIES)
        with redirect_stderr(io.StringIO()):
            self.installer.main(["--from-dir", str(release), "--home", str(self.home), "--dry-run"])
        self.assertFalse(self.home.exists())


class CheckPlatform(unittest.TestCase):
    installer: ModuleType

    @classmethod
    def setUpClass(cls) -> None:
        cls.installer = load(layout.repository_root() / manifest.INSTALLER)

    def check(self, system: str, machine: str) -> None:
        with (
            mock.patch.object(self.installer.sys, "platform", system),
            mock.patch.object(self.installer.platform, "machine", return_value=machine),
        ):
            self.installer.check_platform(TARGET)

    def test_accepts_the_machine_the_target_names_under_either_spelling(self) -> None:
        self.check("linux", "x86_64")
        self.check("linux", "AMD64")

    def test_refuses_another_system_or_another_architecture(self) -> None:
        for system, machine in (("darwin", "x86_64"), ("linux", "aarch64"), ("win32", "AMD64")):
            with self.subTest(f"{system} {machine}"), self.assertRaises(self.installer.InstallError):
                self.check(system, machine)


class InstallationDirectory(unittest.TestCase):
    installer: ModuleType

    @classmethod
    def setUpClass(cls) -> None:
        cls.installer = load(layout.repository_root() / manifest.INSTALLER)

    def test_follows_an_absolute_xdg_data_home_and_ignores_a_relative_one(self) -> None:
        name = self.installer.INSTALLATION_NAME
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": "/data"}):
            self.assertEqual(self.installer.installation_directory(None), Path("/data") / name)
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": "relative"}):
            self.assertEqual(self.installer.installation_directory(None), Path.home() / ".local" / "share" / name)

    def test_an_explicit_directory_wins(self) -> None:
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": "/data"}):
            self.assertEqual(self.installer.installation_directory(Path("/x")), Path("/x"))
