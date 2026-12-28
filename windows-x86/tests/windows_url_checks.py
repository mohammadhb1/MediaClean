"""Read and edit Author's URL through Windows' own MP3 property handler."""
import ctypes as c
import sys
import unittest
import uuid
from itertools import product
from pathlib import Path

import engine_checks as fixtures
from engine_checks import ID3, music, rules, silent_mp3
from mutagen.id3 import WOAR, WXXX


class PropVariant(c.Structure):
    _fields_ = [("vt", c.c_ushort), ("reserved", c.c_ushort * 3),
                ("value", c.c_void_p), ("rest", c.c_void_p)]


def check(hr):
    if hr < 0:
        raise OSError(f"Windows property store HRESULT 0x{hr & 0xffffffff:08X}")


def author_url(path, write=None):
    """Read System.Media.AuthorUrl, optionally committing a new value first."""
    props, ole = c.windll.propsys, c.windll.ole32
    iid = (c.c_ubyte * 16).from_buffer_copy(
        uuid.UUID("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99").bytes_le)
    key = (c.c_byte * 20)()
    check(props.PSGetPropertyKeyFromName("System.Media.AuthorUrl", key))
    store = c.c_void_p()
    check(c.windll.shell32.SHGetPropertyStoreFromParsingName(
        str(path.resolve()), None, 2 if write is not None else 0, c.byref(iid), c.byref(store)))

    def method(index, *args):
        table = c.cast(store, c.POINTER(c.POINTER(c.c_void_p)))[0]
        call = c.WINFUNCTYPE(c.c_long, c.c_void_p, *([c.c_void_p] * len(args)))
        return call(table[index])(store, *args)

    try:
        if write is not None:
            buffer = c.create_unicode_buffer(write)
            value = PropVariant(vt=31, value=c.cast(buffer, c.c_void_p))  # VT_LPWSTR
            check(method(6, key, c.byref(value)))  # IPropertyStore.SetValue
            check(method(7))  # Commit
        value = PropVariant()
        check(method(5, key, c.byref(value)))  # GetValue
        try:
            if not value.vt:
                return ""
            result = c.c_void_p()
            check(props.PropVariantToStringAlloc(c.byref(value), c.byref(result)))
            try:
                return c.wstring_at(result)
            finally:
                ole.CoTaskMemFree(result)
        finally:
            ole.PropVariantClear(c.byref(value))
    finally:
        method(2)  # Release


@unittest.skipUnless(sys.platform == "win32", "Windows property handler required")
class WindowsUrlChecks(unittest.TestCase):
    setUp = fixtures.EngineChecks.setUp

    @classmethod
    def setUpClass(cls):
        ole = c.windll.ole32
        check(ole.CoInitializeEx(None, 2))
        cls.addClassCleanup(ole.CoUninitialize)

    def source(self, version, tagged=False, lyrics=""):
        path = self.root / f"test-v2{version}.mp3"
        silent_mp3(path, "Test", lyrics)
        tags = ID3(path)
        if tagged:
            tags.add(WXXX(encoding=3, desc="Channel", url="https://channel.test"))
            tags.add(WOAR(url="https://artist.test"))
        tags.save(path, v2_version=version)
        return path

    def clean(self, source, **options):
        session = fixtures.worker.Session()
        cfg = rules.profile(dict(strict=True, **options))
        session.add([source], cfg)
        session.batch(dict(op="run", out=self.root / "out"), cfg)
        row = session.summaries[1]
        self.assertEqual(row["status"], "verified", row)
        path = Path(row["output"])
        self.assertEqual(music.audioid(path), music.audioid(source))
        return path

    def assert_urls(self, path, version, channel, author):
        self.assertEqual(author_url(path), author)
        tags = ID3(path)
        self.assertEqual(tags.version[:2], (2, version))
        self.assertEqual([(tag.desc, tag.url) for tag in tags.getall("WXXX")],
                         [("Channel", channel)] if channel else [])
        self.assertEqual([tag.url for tag in tags.getall("WOAR")], [author] if author else [])
        values = music.read(path)[0]
        self.assertEqual(values.get("url", []), [channel] if channel else [])
        self.assertEqual(values.get("woar", []), [author] if author else [])

    def test_signature_and_deep(self):
        for version in (3, 4):
            with self.subTest(version=version):
                path = self.source(version)
                signed = self.clean(path, signature=True, sites=True, handles=True)
                self.assert_urls(signed, version, rules.LINK, rules.LINK)
                stripped = self.clean(signed, metadataMode="deep")
                self.assertEqual(author_url(stripped), "")
                self.assertEqual(music.read(stripped)[0], {})
                self.assertEqual(music.frame_range(stripped), (0, stripped.stat().st_size))
                self.assert_urls(signed, version, rules.LINK, rules.LINK)

    def test_independent_signature_destinations(self):
        for version in (3, 4):
            source = self.source(version, tagged=True, lyrics="Verse")
            for channel, author, lyrics in product((False, True), repeat=3):
                settings = dict(signature=True, sites=True, urlTag=channel,
                                authorUrlTag=author, lyricsLink=lyrics)
                with self.subTest(version=version, **settings):
                    if not (channel or author or lyrics):
                        with self.assertRaises(ValueError):
                            rules.profile(settings)
                        continue
                    signed = self.clean(source, **settings)
                    self.assert_urls(signed, version, rules.LINK if channel else "",
                                     rules.LINK if author else "")
                    expected = "Verse\n\n" + rules.LINK if lyrics else "Verse"
                    self.assertEqual(music.read(signed)[0]["lyrics"], [expected])

    def test_legacy_profile_without_author_destination(self):
        for version in (3, 4):
            with self.subTest(version=version):
                source = self.source(version, tagged=True, lyrics="Verse")
                signed = self.clean(source, signature=True, sites=True, urlTag=False, lyricsLink=True)
                self.assert_urls(signed, version, "", "")
                self.assertEqual(music.read(signed)[0]["lyrics"], ["Verse\n\n" + rules.LINK])

    def test_explicit_author_overrides_and_automatic_mirror(self):
        for version in (3, 4):
            source = self.source(version, tagged=True)
            for fields, channel, author in (
                ({"url": "keep", "woar": "=https://example.test"}, "https://channel.test", "https://example.test"),
                ({"url": "=https://new.test", "woar": "keep"}, "https://new.test", "https://artist.test"),
                ({"url": "=https://new.test", "woar": "remove"}, "https://new.test", ""),
                ({"url": "remove", "woar": "keep"}, "", "https://artist.test"),
                ({"url": "=https://new.test"}, "https://new.test", "https://new.test"),
            ):
                with self.subTest(version=version, fields=fields):
                    self.assert_urls(self.clean(source, fields=fields), version, channel, author)
            for action, expected in (("keep", "https://artist.test"), ("remove", ""),
                                     ("=https://example.test", "https://example.test")):
                with self.subTest(version=version, woar=action):
                    signed = self.clean(source, signature=True, sites=True, urlTag=True,
                                        authorUrlTag=True, lyricsLink=False, fields={"woar": action})
                    self.assert_urls(signed, version, rules.LINK, expected)
            manual = self.clean(source, signature=True, link="", signatureText="Only lyrics",
                                authorUrlTag=False, fields={"url": "=https://manual.test"})
            self.assert_urls(manual, version, "https://manual.test", "")
            self.assert_urls(source, version, "https://channel.test", "https://artist.test")

    def test_edit_in_windows_after_signing(self):
        for version in (3, 4):
            with self.subTest(version=version):
                signed = self.clean(self.source(version), signature=True)
                self.assert_urls(signed, version, rules.LINK, rules.LINK)
                url = "https://windows.test/track"
                author_url(signed, write=url)
                self.assertEqual(author_url(signed), url)
                values = music.read(signed)[0]
                self.assertEqual(values["woar"], [url])
                # Some Windows builds corrupt WXXX while updating WOAR. Never
                # show a piece of its descriptor as a link or invent a value.
                self.assertIn(values.get("url", []), ([], [rules.LINK]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
