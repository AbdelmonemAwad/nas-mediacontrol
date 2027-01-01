# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Suspicious files: what a name gives away and what it does not, and the watch that has each download looked at once and
leaves Transmission in peace."""
import json
import os
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

from mediacontrol import store, stuck, threats
from mediacontrol.desk import Desk, Refused
from mediacontrol.threats import APART, CALM, GONE, HOUR, MAGNET, MANY, PAUSE, WAITS, WRITES
from mediacontrol.torrents import Transmission
from mediacontrol.wire import Silent
from tests import transmission
from tests.library import line
from tests.transmission import OPEN, PRIVATE, torrent

MB, GB = 2**20, 2**30
FILM = ("Some.Film.2019.1080p.WEB-DL.x264-GRP.mkv", 4 * GB)


def sign(name, size=5 * MB, kind="media", beside=(FILM,)):
    """(sign, level) of one file with others beside it, or None."""
    return next(((s["sign"], s["level"]) for s in threats.signs([(name, size), *beside], kind) if s["file"] == name), None)


class Rules(unittest.TestCase):
    def table(self, wanted, rows, **more):
        for row in rows:
            name, size = row if isinstance(row, tuple) else (row, 5 * MB)
            with self.subTest(name=ascii(name)[:120], size=size, **{k: v for k, v in more.items() if k == "kind"}):
                self.assertEqual(sign(name, size, **more), wanted)

    def test_a_program_behind_a_second_ending(self):
        names = ["Film.mkv.exe", "Film.avi .scr", "Film.mkv.com", "FILM.MKV.EXE", "Film.mp4.lnk", "Film.mp4.js", "Song.mp3.exe", "Song.flac.bat", "cover.jpg.exe", "cover.jpeg .pif", "read.txt.vbs", "Book.pdf.exe", "Book.epub.scr", "Film.srt.exe", "Film.ass.hta",
                 "Film.rar.exe", "Film.zip.msi", "Comic.cbr.exe", "Film.mkv (1).exe", "Film.mkv_.exe", "Film.mkv-.exe", "Film.mkv.exe.part", "Film.mkv.exe.!qB", "Film.mkv.exe. ", "Film.mkv.exe...", "Film.mkv. exe", "www.film.mkv.com", "Folder/Film.ts.cmd", "Film.iso.exe",
                 "Film.torrent.exe", "Film.mkv.jar", "Film.mkv.apk", "Film.mkv.sh", "Film.mkv.dmg", "Film.mkv.ps1", "Film.mkv.msc", "Film.mkv.application", "Film.mp4.settings.mkv.exe", "\u0641\u064a\u0644\u0645.mkv.exe", "\u6620\u753b.mp4.scr", "\u05e1\u05e8\u05d8.avi.exe"]
        for kind in ("media", "open"):   # whoever calls a program a film has a reason for it, whatever else is in the download
            self.table(("disguised", "danger"), names, kind=kind)
            self.table(("disguised", "danger"), names, kind=kind, beside=())

    def test_an_ending_that_is_pushed_out_of_sight(self):
        self.table(("disguised", "danger"), ["Film.mkv" + " " * 60 + ".exe", "Film    .exe", "Film.....exe", "Film____.scr", "Film. _ .exe", "Film.mkv        setup.exe", "Film.mkv____________x.bat", "Film\u00a0\u00a0\u00a0\u00a0.exe",
                                            "Film\u3000\u3000\u3000\u3000.exe", "Film\u2800\u2800\u2800\u2800\u2800.exe", "Film\u3164\u3164\u3164\u3164.com", "Film\t\t\t\t.exe", "Season 1/S01E01.mkv" + " " * 200 + ".lnk"])
        self.table(("program", "danger"), ["Film   .exe", "Film...exe", "My    Program.exe", "A____B.exe"])   # three are a slip of the hand, and a row before a word hides nothing
        self.table(None, ["Film      2019.mkv", "Some____Film.srt", "01     Song.mp3"], beside=())   # a row in the name of something harmless

    def test_a_program_with_the_name_of_a_release(self):
        names = ["Show.S01E05.1080p.WEB.exe", "Show S01E05.exe", "show.s1e5.scr", "Some.Film.2019.1080p.WEB-DL.x264-GRP.exe", "Some Film 2019 720p.bat", "Some.Film.2160p.lnk", "Some.Film.BluRay.msi", "Some.Film.WEBRip.exe", "Some.Film.2019.HEVC.com", "Some.Film.2019.h.264.exe", "Some.Film.REMUX.exe", "Some.Film.DVDRip.exe",
                 "Some.Film.BDRip.cmd", "Some.Film.2019.1080p" + " " * 80 + "x.exe", "Some.Film.2019.1080p.Player.exe", "S01E05.ps1", "Folder/Some.Film.2019.x265.vbs", "Some.Film.2019.1080p.py"]
        for kind in ("media", "open"):
            self.table(("disguised", "danger"), names, kind=kind)
            self.table(("disguised", "danger"), names, kind=kind, beside=())
        self.table(("disguised", "danger"), [("Show.S01E05.com", 90), ("Some.Film.2019.1080p.com", 90)])   # a name like this is none of a site
        honest = ["Python-3.11.exe", "Game.v1080.exe", "Game.2019.exe", "x264.exe", "HEVC.Encoder.exe", "Blu-ray.Ripper.exe", "4K.1080p.Video.Converter.exe", "DVDRip.Studio.exe", "WEBDL.Downloader.2019.exe", "Notes1080.exe", "S3E.exe", "Remuxer.exe", "1080.exe"]
        self.table(("program", "odd"), honest, kind="open", beside=())
        self.table(("program", "danger"), honest)

    def test_letters_that_are_turned_round(self):
        for kind in ("media", "open"):
            self.table(("turned", "danger"), ["Film\u202evkm.exe", "Film\u202e4pm.scr", "Film\u202dabc.mkv", "\u202eFolder/film.mkv", "cover\u202egpj.exe"], kind=kind)
        names = ["\u200f\u0641\u064a\u0644\u0645 \u0639\u0631\u0628\u064a.mkv", "\u200e\u05e1\u05e8\u05d8 2019\u200f.mkv", "\u202b\u0641\u064a\u0644\u0645\u202c.mkv", "\u202aFilm\u202c.mkv", "\u2067\u05e1\u05e8\u05d8\u2069.mkv", "\u061c\u0641\u064a\u0644\u0645.srt", "\u200cFilm\u200d.mkv"]
        self.table(None, names)   # what ordinary names in Arabic, Persian and Hebrew carry
        self.assertEqual(sign("a\u202eb.exe", 99), ("turned", "danger"))   # nobody turns the letters of a name by chance, however small the file

    def test_a_program(self):
        names = ["Setup.exe", "Film.scr", "Codec.msi", "Film.bat", "install.cmd", "play.vbs", "Film.lnk", "x/y/z.ps1", "Film.pif", "App.apk", "App.appx", "App.msix", "a.cpl", "a.dll", "a.sys", "a.psm1", "a.vbe", "a.jse", "a.wsf", "a.wsh", "a.hta", "a.jar", "a.reg", "a.scf", "a.msc", "a.msp",
                 "a.gadget", "a.application", "a.app", "a.dmg", "a.pkg", "a.command", "a.deb", "a.rpm", "a.run", "a.sh", "autorun.inf", "AUTORUN.INF", "Player.app/Contents/MacOS/Player", "setup.com", "Film.EXE", "Season 1/Episode 3.exe"]
        names += ["a.ws", "a.wsc", "a.mpkg", "a.scpt", "a.appinstaller", "a.diagcab", "a.settingcontent-ms", "a.library-ms", "a.search-ms", "a.appref-ms"]
        self.table(("program", "danger"), names + ["a.py", "a.pyw"])
        self.table(("program", "danger"), names, beside=())   # a program instead of the episode
        self.table(("program", "odd"), names, kind="open", beside=())   # somebody wanted it
        self.table(("program", "suspect"), names, kind="open")
        self.table(None, ["Course/lesson.py", "a.pyw"], kind="open")   # a lesson has many of these
        self.table(("disguised", "danger"), ["Film.mkv.py", "Film.mkv.settingcontent-ms"], kind="open")

    def test_what_is_no_program(self):
        names = ["Film.mkv", "Film.srt", "Film.nfo", "Film.sfv", "Film.md5", "cover.jpg", "driver.inf", "folder.ico", "Thumbs.db", ".DS_Store", "desktop.ini", "Film.exe.mkv", "exe", ".exe.txt", "Film exe", "The.Com.2019.mkv", "Film.r00", "Film.001", "Film.idx", "Film.sub", "Film.torrent", "Film.mkv.part", "Film.js.map", "Film.\u0435xe"]
        self.table(None, names)
        self.assertIsNone(sign("", 0))
        self.assertIsNone(sign("Folder/", 0))
        self.assertIsNone(sign(".", 0))

    def test_the_parts_of_a_program_are_called_after_what_they_are_for(self):
        self.table(("program", "odd"), ["Ionic.Zip.dll", "commons.zip.jar", "player.mp3.apk", "MP3 Cutter.mp3.apk", "viewer.html.js", "backup.tar.sh", "driver.rar.sys", "YouTube.to.MP3.exe", "PDF.to.JPG.exe", "MP4 Player.exe", "7z.exe", "7-Zip.exe", "unrar.exe", "Python-3.11.exe", "mp3tag.exe", "v1.2.ts.js"], kind="open", beside=())
        self.table(("disguised", "danger"), ["Song.mp3.exe", "Any.mp3.exe", "Song.mp3.apk", "read.txt.js", "Book.pdf.sh", "Manual.doc.sh"], kind="open", beside=())
        large = [(f"lib/{n}.class", 9000) for n in range(30)]
        self.table(("program", "odd"), ["plugins/export.pdf.jar", "web/report.pdf.js", "web/a.txt.js"], kind="open", beside=large)
        self.table(None, ["docs/player.mp4.html", "docs/a.html.py"], kind="open", beside=large)
        self.table(("disguised", "danger"), ["export.pdf.jar", "plugins/export.pdf.exe", "web/report" + " " * 9 + ".js"], kind="open", beside=large)   # at the top, where somebody sees it, and what no program has
        self.table(("disguised", "danger"), ["plugins/export.pdf.jar", "web/report.pdf.js"], kind="open", beside=[*large, FILM])

    def test_a_disc_has_programs_of_its_own(self):
        disc = [("Film/BDMV/STREAM/00000.m2ts", 30 * GB), ("Film/BDMV/index.bdmv", 200), ("Film/CERTIFICATE/id.bdmv", 100)]
        self.table(("disc", "odd"), ["Film/BDMV/a.jar", "Film/AUTORUN/setup.exe", "Film/Player.exe", "Film/CERTIFICATE/BACKUP/a.jar", "Film/lib.dll"], beside=disc)
        self.table(None, ["Film/BDMV/JAR/00000.jar", "Film/BDMV/BACKUP/JAR/00000.jar", "Film/autorun.inf", "Film/AACS/Unit_Key_RO.inf", "Film/AACS/DUPLICATE/MKB_RO.inf"], beside=disc)   # every disc has these
        self.table(("program", "danger"), ["setup.exe", "Other/setup.exe", "Film/BDMV/x.scr", "Film/play.vbs"], beside=disc)   # higher up than the disc, and what no disc has
        self.table(None, ["Film/disc.ico", "Film/BDMV/META/DL/bdmt_eng.xml"], beside=disc)
        self.table(("disc", "odd"), ["VIDEO_TS/x.exe", "DVDPLAYER.EXE"], beside=[("VIDEO_TS/VTS_01_1.VOB", GB), ("VIDEO_TS/VIDEO_TS.IFO", 9000)])
        self.table(("disguised", "danger"), ["Film/BDMV/Film.mkv.exe"], beside=disc)
        self.table(("turned", "danger"), ["Film/BDMV/a\u202eb.jar"], beside=disc)
        self.table(("program", "danger"), ["Film/VIDEO_TS.exe", "a.jar"])   # the name of the folder alone makes no disc
        self.table(("disc", "odd"), ["Film/BDMV/menu.js", "Film/setup.msi", "Film/data.cab", "Film/help.chm", "Film/ADV_OBJ/a.js"], beside=[("Film/HVDVD_TS/FEATURE.EVO", 20 * GB)])
        self.table(None, ["Film/password.html", "Film/about.htm"], beside=disc)   # a page about the film on the disc itself
        self.table(("program", "danger"), ["Film/a.bat", "Film/a.cmd", "Film/a.vbs", "Film/a.scr", "Film/a.lnk"], beside=disc)
        for fake in ([("Film/BDMV/read.txt", 90)], [("Film/BDMV/index.bdmv", 200)], [("Film/BDMV/STREAM/00000.m2ts", 9000)], [("Film/BDMV.m2ts", GB)]):   # nor does a folder without the film
            self.table(("program", "danger"), ["Film/BDMV/setup.exe", "Film/setup.exe"], beside=fake)

    def test_too_small_to_be_a_program(self):
        for kind in ("media", "open"):
            self.table(("stub", "odd"), [("RARBG_DO_NOT_MIRROR.exe", 99), ("RARBG_DO_NOT_MIRROR.exe", 0), ("a.scr", 255), ("a.dll", 30), ("Film.mkv.exe", 99)], kind=kind)
        self.table(("program", "danger"), [("RARBG_DO_NOT_MIRROR.exe", 256), ("RARBG_DO_NOT_MIRROR.exe", None), ("a.bat", 99), ("a.lnk", 99), ("a.js", 20), ("a.com", 40)])   # a line is enough for these, and what nobody knows the size of is not small

    def test_the_address_of_a_site(self):
        names = [("www.site.com", 100), ("Downloaded from www.site.com", 90), ("Downloaded.From.www.site.com", 90), ("WWW.SITE.COM", 1), ("from site.com", 90), ("Torrent downloaded from some-site.com", 300), ("site.com", 50), ("some.site.com", 50), ("www.mkv.com", 20), ("Visit www.a-b.com", 90), ("site.com", 1024),
                 ("hd-movie.com", 90), ("film-streaming.com", 90), ("start.site.com", 90), ("Torrent downloaded from hd-movie.com", 90), ("Visit site.com", 90), ("Uploaded by site.com", 90), ("More films at site.com", 90), ("Downloaded from best-movie-site.com", 90), ("www.1080p-films.com", 90)]
        self.table(("stub", "odd"), names)   # its ending is that of a program, and it is an advert
        self.table(("stub", "odd"), names, kind="open", beside=())
        self.table(("program", "danger"), [("www.site.com", 29_000), ("setup.com", 90), ("play film.com", 90), ("codec.com", 90), ("Film 2019.com", 90), ("install-codec.com", 90), ("a b.com", 90), ("play-movie.com", 90), ("player.2.com", 90)])   # a worm came as the first of these
        self.table(("program", "danger"), [("site.com", None), ("photos.com", 9000), ("www.site.com", 1025), ("hd-movie.com", None)])   # and what loads another one is small
        self.table(("disguised", "danger"), [("Film.mkv.com", 90), ("www.film.mkv.com", 90), ("site    .com", 90)])
        self.table(None, [("www.site.org", 90), ("Downloaded from www.site.net", 90)])   # the endings of these stand for no program

    def test_papers_with_a_program_in_them(self):
        names = ["a.docm", "a.xlsm", "a.pptm", "a.dotm", "a.xltm", "a.xll", "a.iqy", "Film.XLSM", "a.xlsb", "a.xla", "a.ppam", "a.sldm", "a.slk"]
        for kind in ("media", "open"):
            self.table(("macro", "suspect"), names, kind=kind)
            self.table(("macro", "suspect"), names, kind=kind, beside=())
        self.table(("macro", "suspect"), ["a.chm"])
        self.table(("macro", "suspect"), ["a.chm"], kind="open")
        self.table(("macro", "odd"), ["a.chm"], kind="open", beside=[("Program.exe", MB)])   # the help of the program itself
        self.table(("macro", "suspect"), [("Film.iso", 49 * MB), ("x.img", 2 * MB), ("x.vhd", 5 * MB), ("x.vhdx", 5 * MB)])
        self.table(None, [("Film.iso", 50 * MB), ("Film.iso", 40 * GB), ("Film.iso", None), ("a.docx", MB), ("a.xlsx", MB), ("a.pdf", MB)])
        self.table(None, [("Film.iso", 2 * MB)], kind="open")
        self.table(("macro", "suspect"), [("Film.iso", 2 * MB), ("Film.img", 9000)], beside=())   # with a program in it, and nothing else came
        self.table(("macro", "suspect"), ["Film.zipx", "Film.arj", "Film.lzh", "Film.cab", "Film.ace", ("Film.wim", GB)])
        self.table(("macro", "suspect"), ["Film.zipx", "Film.ace"], beside=())
        self.table(None, ["Program.cab", "Old.arj", "a.ace"], kind="open")

    def test_a_text_that_asks_for_something(self):
        names = ["password.txt", "Password.html", "codec.url", "READ ME TO PLAY.html", "How to play.txt", "how.to.open.this.film.txt", "Click_here_to_watch.url", "Need codec.txt", "Get the player.html", "PASSWORD - read this.rtf", "Passwort.txt", "contrase\u00f1a.txt", "mot de passe.txt", "senha.docx",
                 "\u5bc6\u7801.txt", "\u89e3\u538b\u5bc6\u7801\u89c1\u6b64.txt", "\u30d1\u30b9\u30ef\u30fc\u30c9.txt", "\u043f\u0430\u0440\u043e\u043b\u044c.txt", "\u0643\u0644\u0645\u0629 \u0627\u0644\u0633\u0631.txt", "\u05e1\u05d9\u05e1\u05de\u05d4.txt", "Subs/password.txt", "how to unrar.txt", "Instructions to extract.pdf", "Player.webloc",
                 "has\u0142o.txt", "Haslo.txt", "\u015eifre.txt", "S\u0130FRE.txt", "parola.txt", "Kennwort.txt", "clave.txt", "pass.txt", "PW.txt", "rar pass.txt", "zip-pw.txt", "password.mht"]
        for kind in ("media", "open"):
            self.table(("key", "suspect"), names, kind=kind)
        self.table(None, ["RARBG.txt", "readme.txt", "info.txt", "Film.nfo", "password.nfo", "Passwords.srt", "codecs.nfo", "Notes.txt", "how it was made.txt", "playing.txt", "recoding.txt", "passwordless.txt", "Displayer.txt", "to play.txt", "Torrent downloaded from site.txt", "Pass it on.txt", "my pw.txt"])   # by whole words only
        self.table(None, ["password.txt", "codec.txt", "how to play.txt"], kind="open", beside=[("Program/setup.exe", MB)])   # of a game or a program, which has neither film nor archive

    def test_a_password_for_an_archive(self):
        box = [("Film/film.rar", GB), ("Film/film.r00", GB)]
        self.table(("key", "suspect"), ["Film/password.txt", "Film/how to open.txt", "Film/Password.url"], beside=box, kind="open")
        self.table(None, ["Other/password.txt", "Film/how to play.txt", "Film/codec.txt"], beside=box, kind="open")   # beside another one, and what a game says of itself
        self.table(("key", "suspect"), ["Film/password.txt", "password.txt", "Film/codec.txt", "Film/how to play.txt"], beside=box)   # where a film was to come there is one in the archive

    def test_the_words_of_a_title_are_no_sign(self):
        self.table(None, ["Ready.Player.One.2018.txt", "Player.One.rtf"], beside=[("Ready.Player.One.2018.1080p.mkv", 9 * GB)])
        self.table(None, ["How to Watch a Film.txt"], beside=[("How.to.Watch.a.Film.2019.mkv", 9 * GB)])
        self.table(None, ["Password Swordfish 2001.txt"], beside=[("Password.Swordfish.2001.mkv", 9 * GB)])
        self.table(("key", "suspect"), ["Password.txt", "Player codec.txt"], beside=[("Ready.Player.One.2018.1080p.mkv", 9 * GB)])

    def test_an_advert(self):
        names = ["Site.url", "Site.webloc", "Site.desktop", "Visit us.html", "index.htm", "Site.website", "Site.mht", "Site.mhtml", "a.svg", "RARBG.com.html"]
        for kind in ("media", "open"):
            self.table(("link", "odd"), names, kind=kind)
        self.table(None, names, kind="open", beside=())
        self.table(("link", "odd"), names, beside=())   # and nothing else came
        self.table(("link", "odd"), names, beside=[("cover.jpg", MB), ("read.txt", 900)])
        self.table(None, names, beside=[("01 Song.flac", 30 * MB), ("Album.cue", 900), ("Album.log", 9000), ("Album.m3u", 300)])

    def test_a_link_in_the_place_of_the_film(self):
        names = ["Film.mkv.url", "Some.Film.2019.1080p.mp4.html", "Some.Film.mkv.desktop", "Show.S01E05.avi.webloc", "Song.flac.url", "Film.srt.htm", "Film.mkv (1).url"]
        for kind in ("media", "open"):
            self.table(("lure", "suspect"), names, kind=kind)
            self.table(("lure", "suspect"), names, kind=kind, beside=())
        self.table(("lure", "suspect"), ["Show.S01E05.url", "Some.Film.2019.1080p.html"], beside=())
        self.table(("link", "odd"), ["Show.S01E05.url", "Some.Film.2019.1080p.html"])   # beside the film itself

    def test_a_film_with_the_word_trailer_in_its_title(self):
        for films in ([(f"Trailer.Park.Boys.S01/Trailer.Park.Boys.S01E{n:02}.mkv", 300 * MB) for n in range(1, 8)], [("Free.Sample.2012.1080p.mkv", 4 * GB)], [("The.Trailer.2020.mkv", 4 * GB), ("The.Trailer.2020.sample.mkv", 20 * MB)]):
            self.table(("key", "suspect"), ["password.txt"], beside=films)
            self.table(("program", "suspect"), ["setup.exe"], kind="open", beside=films)
        for spare in ([("Sample/film.sample.mkv", MB)], [("Trailers/some trailer.mp4", MB)], [("sample.mkv", MB), ("Trailer 2.mp4", MB)]):
            self.table(("program", "odd"), ["setup.exe"], kind="open", beside=spare)

    def test_a_course_tells_of_players(self):
        course = [(f"Course/{n}. Lesson.mp4", 90 * MB) for n in range(100)] + [(f"Course/{n}. Notes.html", 9000) for n in range(15)]
        names = ["Course/7. Password rules.html", "Course/How to play the Sicilian.pdf", "Course/Famous players.pdf"]
        self.assertEqual({s["sign"] for s in threats.signs([*course, *((n, 9000) for n in names)], "open") if s["level"] != "odd"}, set())
        self.table(("key", "odd"), names[1:], kind="open", beside=course[:10])
        self.table(("key", "suspect"), names, kind="open", beside=course[:2])   # one film or a few
        self.table(("key", "suspect"), ["Show/password.txt"], kind="open", beside=[(f"Show/Show.S01E{n:02}.mkv", GB) for n in range(1, 25)])   # a series that somebody added by hand
        self.table(("key", "suspect"), ["Course/password.txt"], kind="open", beside=[*course, ("Course/files.rar", GB)])

    def test_a_game_with_films_in_it_has_no_film(self):
        game = [(f"Game/data/{n}.pak", 2 * GB) for n in range(25)] + [("Game/movies/intro.mp4", 90 * MB)]
        self.table(("program", "odd"), ["Game/Game.exe", "Game/engine.dll", "Game/data/menu.js"], kind="open", beside=game)
        self.table(None, ["Game/index.html", "Game/how to play.txt"], kind="open", beside=game)
        course = [(f"Course/{n}/lesson.mp4", 200 * MB) for n in range(40)]
        self.table(("program", "suspect"), ["Course/start.exe"], kind="open", beside=course)   # here the films are what it is
        self.table(("program", "odd"), ["a.exe"], kind="open", beside=[("sample.mkv", MB), ("Trailer.mp4", MB)])

    def test_a_saved_page_has_programs_too(self):
        page = [("Page.html", 9000), ("Page_files/style.css", 900)]
        self.table(("program", "odd"), ["Page_files/menu.js"], kind="open", beside=page)
        self.table(("program", "danger"), ["Page_files/menu.js"])

    def test_releases_as_they_are(self):
        """Whole downloads of every kind, and nothing to be said of them."""
        good = {"scene": ["Some.Film.2019.1080p.BluRay.x264-GRP/grp-film.rar", *(f"Some.Film.2019.1080p.BluRay.x264-GRP/grp-film.r{n:02}" for n in range(60)), "Some.Film.2019.1080p.BluRay.x264-GRP/grp-film.sfv", "Some.Film.2019.1080p.BluRay.x264-GRP/grp-film.nfo", "Some.Film.2019.1080p.BluRay.x264-GRP/Sample/grp-film-sample.mkv",
                          "Some.Film.2019.1080p.BluRay.x264-GRP/Proof/grp-proof.jpg", "Some.Film.2019.1080p.BluRay.x264-GRP/Subs/grp-subs.idx"],
                "group": ["Some Film (2019) [1080p]/Some.Film.2019.1080p.mp4", "Some Film (2019) [1080p]/Subs/2_English.srt", "Some Film (2019) [1080p]/RARBG.txt", "Some Film (2019) [1080p]/cover.jpg", "Some Film (2019) [1080p]/info.nfo"],
                "season": [f"Show.S01/Show.S01E{n:02}.mkv" for n in range(1, 13)] + [f"Show.S01/Subs/Show.S01E{n:02}/2_eng.srt" for n in range(1, 13)],
                "music": ["Artist - Album (1999) [FLAC]/01 - Song.flac", "Artist - Album (1999) [FLAC]/Album.cue", "Artist - Album (1999) [FLAC]/Album.log", "Artist - Album (1999) [FLAC]/Album.m3u", "Artist - Album (1999) [FLAC]/folder.jpg", "Artist - Album (1999) [FLAC]/Artwork/back.tif", "Artist - Album (1999) [FLAC]/auCDtect.txt", "Artist - Album (1999) [FLAC]/foo_dr.txt"],
                "comics": ["Comic 001 (2019).cbz", "Comic 002 (2019).cbr", "ComicInfo.xml"], "books": ["Book.epub", "Book.mobi", "Book.pdf", "Book.azw3", "metadata.opf"],
                "subtitles": [f"Subs/{w}.srt" for w in ("English", "Arabic", "Com", "Run", "Sh", "JS")] + ["Subs/Film.ara.srt", "Subs/Film.ass", "Subs/Fonts/font.ttf", "Subs/pack.zip", "Film.mkv"],
                "disc": ["FILM/VIDEO_TS/VIDEO_TS.IFO", "FILM/VIDEO_TS/VTS_01_1.VOB", "FILM/AUDIO_TS/", "FILM/folder.ico"], "blu-ray": ["F/BDMV/index.bdmv", "F/BDMV/STREAM/00001.m2ts", "F/BDMV/PLAYLIST/00001.mpls", "F/BDMV/CLIPINF/00001.clpi", "F/CERTIFICATE/app.discroot.crt"],
                "arabic": ["\u0641\u064a\u0644\u0645 \u0627\u0644\u0631\u0633\u0627\u0644\u0629 1976.mkv", "\u0645\u0633\u0644\u0633\u0644/\u0627\u0644\u062d\u0644\u0642\u0629 1.mp4", "\u0645\u0633\u0644\u0633\u0644/\u062a\u0631\u062c\u0645\u0629.srt"], "hebrew": ["\u05d4\u05e1\u05e8\u05d8 \u05e9\u05dc\u05d9 (2019).mkv", "\u05db\u05ea\u05d5\u05d1\u05d9\u05d5\u05ea.srt"],
                "japanese": ["[\u5b57\u5e55] \u30a2\u30cb\u30e1 - 01\uff081080p\uff09.mkv", "\u6620\u753b\u3000\u540d\u524d.mp4"], "chinese": ["\u7535\u5f71\u5929\u5802www.site.org.\u540d\u5b57.2019.mkv", "\u5b57\u5e55/\u7b80\u4f53.ass"], "others": ["Video.ts", "Film CD1.avi", "Film CD2.avi", "Mr. Robot.S01E01.eps1.0_hellofriend.mov.mkv", "Mr.Robot.S02E01.eps2.0_unm4sk-pt1.tc.mkv", "S.W.A.T..mkv", "1917.mkv"]}
        for name, files in good.items():
            for kind in ("media", "open"):
                with self.subTest(name=name, kind=kind):
                    self.assertEqual(threats.signs([(f, 300 * MB) for f in files], kind), [])

    def test_bad_ones_as_they_are(self):
        """Whole downloads again, with all that is to be said of each."""
        self.assertEqual([(s["file"], s["sign"], s["level"]) for s in threats.signs([("Film.2019/Film.2019.mp4", 2 * GB), ("Film.2019/RARBG_DO_NOT_MIRROR.exe", 99), ("Film.2019/Site.url", 120), ("Film.2019/Codec Pack.exe", 3 * MB), ("Film.2019/RARBG.txt", 30)], "media")],
                         [("Film.2019/RARBG_DO_NOT_MIRROR.exe", "stub", "odd"), ("Film.2019/Site.url", "link", "odd"), ("Film.2019/Codec Pack.exe", "program", "danger")])
        self.assertEqual(threats.signs([("Show.S01E05.1080p.WEB.exe", 900 * MB)], "media"), [{"file": "Show.S01E05.1080p.WEB.exe", "size": 900 * MB, "sign": "disguised", "level": "danger"}])
        self.assertTrue(threats.grave([("Show.S01E05.exe", None)]))
        self.assertFalse(threats.grave([("Show.S01E05.mkv", None), ("Site.url", None), ("www.site.com", 90)]))

    def test_names_that_mean_harm(self):
        """Any bytes, any length and any number. The time is judged by what twice the length costs, not by a clock alone."""
        odd = ["", ".", "..", "/", "//", "\\", "\\.exe\\", "\x00", "\x00.exe", "\ud800\udfff.exe", "\udcff\udcfe.mkv.exe", "a" * 4000 + ".exe", "." * 4000, " " * 4000 + ".exe", "a." * 2000 + "exe", "(" * 2000 + ")" * 2000 + ".com", "www." * 1000 + "com", "/".join(["BDMV"] * 800) + "/a.jar", "a b " * 1000 + ".txt",
               "how to " * 600 + ".txt", "\u0300" * 4000 + ".exe", "-" * 3999 + ".com", "from " * 800 + ".com", "._ " * 1300 + "exe", None, 5]
        for kind in ("media", "open", "", None):
            for size in (0, None, 10 * MB, -5):
                self.assertIsInstance(threats.signs([(n, size) for n in odd], kind), list)
        self.assertEqual(sign("\udcff\udcfe.mkv.exe"), ("disguised", "danger"))
        self.assertEqual(sign("a" * 4000 + ".mkv.exe"), ("disguised", "danger"))
        self.assertEqual(len(threats.signs([(f"{n:04}/" + "x y._" * 800 + ".exe", 9000) for n in range(5000)], "media")), 5000)

    def test_twice_the_length_is_twice_the_work(self):
        """Counted in lines that are run and not in seconds."""
        def steps(name):
            count = [0]

            def tick(frame, event, argument):
                count[0] += 1
                return tick
            before = sys.gettrace()
            sys.settrace(tick)
            try:
                threats.signs([(name, 900), FILM], "media")
            finally:
                sys.settrace(before)
            return count[0]
        for part, end in ((" ._", ".exe"), ("a.", "exe"), ("BDMV/", "a.jar"), ("how to ", ".txt"), ("www.", "com"), ("mkv    ", ".exe"), (".mkv", ".exe"), ("2019 ", ".exe"), ("2019.", ".com"), ("sample ", ".mkv"), ("s1e", ".url")):
            with self.subTest(part=part):
                self.assertLess(steps(part * (4000 // len(part)) + end), 60 * 4000)


NOW = 1_767_700_000


def with_files(number, name, files, **more):
    """A torrent with these files, each (name, size) or (name, size, how much of it is there)."""
    rows = [{"name": f"{name}/{f[0]}", "length": f[1], "bytesCompleted": f[2] if len(f) > 2 else f[1]} for f in files]
    return torrent(number, name, files=rows, fileStats=[{"bytesCompleted": 0, "wanted": True, "priority": 0} for _ in rows], **more)


def waiting(server="radarr", n=1, download="", release="Some.Film.2019-GRP", path="", protocol="usenet", **more):
    """A download that hangs in a server, as the desk keeps it."""
    return {"server": server, "n": n, "of": 5, "season": None, "parts": [], "release": release, "album": "", "artist": "", "indexer": "News (Prowlarr)", "protocol": protocol, "size": 10**9, "left": 0, "rest": None, "state": "stuck", "cause": "other", "said": [], "resolution": 1080,
            "quality": "", "languages": [], "path": path, "download": download or f"SABnzbd_nzo_{n}", **more}


class Place(unittest.TestCase):
    """A desk with a Transmission that is asked without the network, and a clock that the test sets."""

    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.folder, self.now, self.house, self.took = os.path.join(place.name, "data"), NOW, transmission.House([]), 0
        self.disk = os.path.join(place.name, "disk")
        near = mock.patch.object(Transmission, "ask", lambda server, call, body, timeout, order: self.answer(body))
        near.start()
        self.addCleanup(near.stop)
        self.began = mock.patch.object(threats.time, "monotonic", lambda: self.ticks)   # how long an answer takes is said by the test as well
        self.ticks = 0
        self.desk = self.start()

    def answer(self, body):
        self.ticks += self.took
        return self.house.ask(body)

    def start(self, connect=True):
        desk = Desk(self.folder, clock=lambda: self.now)
        if connect and not desk.has("transmission"):
            desk.set_server("transmission", "http://127.0.0.1:9091", transmission.PASSWORD, user=transmission.USER)
        desk.threats.trouble = desk.torrents.trouble = self.said = mock.Mock()
        self.watch, self.keeper = desk.threats, desk.torrents
        return desk

    def turn(self, seconds=5, times=1):
        """The watch comes round so many times."""
        for _ in range(times):
            self.now += seconds
            with self.began:
                self.watch.round()

    def calm(self):
        """The first minutes, in which nothing is asked."""
        self.turn(0)
        self.now += CALM

    def read(self):
        """Somebody opens the page of the torrents."""
        self.keeper.asked = 0
        self.keeper.all(self.now)
        end = time.monotonic() + 20
        while self.keeper.asking and time.monotonic() < end:
            time.sleep(.01)
        self.house.asked.clear()

    def asked(self):
        """The questions for files, each as the numbers that were asked for."""
        return [[int(h[:2], 16) for h in a["ids"]] for m, a in self.house.calls("torrent-get") if "files" in a["fields"]]

    def rows(self, **more):
        return self.watch.page(**more)["rows"]

    def named(self, **more):
        return [(r["file"], r["sign"], r["level"]) for r in self.rows(**more)]

    def refused(self, code, act, *args, **more):
        with self.assertRaises((Refused, Silent)) as said:
            act(*args, **more)
        self.assertEqual(said.exception.code, code)


class Portions(Place):
    """What Transmission is asked, how often, and when not at all."""

    def put(self, many, first=1):
        self.house.torrents.update({n: torrent(n, f"Film.{n}.2019") for n in range(first, first + many)})

    def test_each_torrent_once_and_few_at_a_time(self):
        self.put(100)
        self.read()
        self.turn(0)
        self.turn(5, CALM // 5 - 1)
        self.assertEqual(self.house.asked, [])   # everything starts in the first minutes, and Transmission is asked for nothing then
        self.turn(5)
        self.assertEqual([len(ids) for ids in self.asked()], [MANY])
        self.turn(5, PAUSE // 5 - 1)
        self.assertEqual(len(self.asked()), 1)
        self.turn(5, 20)
        self.assertEqual([len(ids) for ids in self.asked()], [40, 40, 20])
        every = [n for ids in self.asked() for n in ids]
        self.assertEqual(sorted(every), list(range(1, 101)))
        self.assertEqual(every[0], 100)   # the newest first
        self.turn(5, 100)
        self.assertEqual(len(self.house.asked), 3)
        self.assertEqual({tuple(a["fields"]) for _, a in self.house.asked}, {tuple(threats.FILES)})
        self.assertEqual(self.watch.looked()["torrents"], {"known": 100, "looked": 100, "waiting": 0})

    def test_what_was_looked_at_is_known_after_a_restart(self):
        self.put(5)
        self.house.torrents[6] = with_files(6, "Bad.Film.2020", [("Bad.Film.2020.mkv.exe", 5 * MB)])
        self.read()
        self.calm()
        self.turn()
        self.desk.close(self.now)
        self.desk = self.start()
        self.assertEqual(self.named(), [("Bad.Film.2020.mkv.exe", "disguised", "danger")])
        self.put(1, 7)
        self.read()
        self.calm()
        self.turn(5, 50)
        self.assertEqual(self.asked(), [[7]])

    def test_the_cheapest_list_when_nobody_opens_a_page(self):
        self.put(3)
        self.calm()
        self.turn(5, 12)
        self.assertEqual([a for _, a in self.house.asked][0], {"fields": ["hashString"]})
        self.assertEqual([sorted(ids) for ids in self.asked()], [[1, 2, 3]])
        self.turn(60, HOUR // 60 - 5)
        self.assertEqual(len(self.house.asked), 2)
        self.put(1, 4)
        self.turn(60, 8)
        self.assertEqual(len(self.house.asked), 4)   # once an hour, and then the new one
        self.assertEqual(self.asked()[-1], [4])
        self.assertIn("trackers", self.house.asked[-1][1]["fields"])   # whose it is was not read by anybody yet
        self.read()
        self.turn(60, 50)
        self.assertEqual(self.house.asked, [])   # somebody read the list less than an hour ago

    def test_what_a_server_waits_for_comes_first(self):
        self.put(60)
        self.read()
        self.desk.shelf.rows = [waiting(download=self.house.torrents[n]["hashString"].upper(), protocol="torrent", state=state) for n, state in ((3, "active"), (7, "stuck"))]
        self.calm()
        self.turn()
        self.assertEqual(self.asked()[0][:3], [7, 3, 60])   # and of these one that hangs

    def test_a_link_that_does_not_know_its_files(self):
        self.house.torrents[1] = torrent(1, "Magnet", files=[], fileStats=[])
        self.read()
        self.calm()
        self.turn(5, 50)
        self.assertEqual(len(self.asked()), 1)
        self.assertEqual(self.watch.looked()["torrents"], {"known": 1, "looked": 0, "waiting": 1})
        self.turn(MAGNET)
        self.turn(MAGNET)   # the second wait is twice as long
        self.assertEqual(len(self.asked()), 2)
        self.house.torrents[1] = with_files(1, "Film", [("Film.mkv.scr", 5 * MB)])
        self.turn(MAGNET)
        self.assertEqual((len(self.asked()), self.named()), (3, [("Film.mkv.scr", "disguised", "danger")]))

    def test_one_that_is_slow_is_asked_for_less_and_less_often(self):
        self.put(200)
        self.read()
        self.calm()
        self.took = 12
        self.turn()
        self.turn(5, 23)
        self.assertEqual([len(ids) for ids in self.asked()], [40])   # ten times as long as it took
        self.turn(5, 2)
        self.assertEqual([len(ids) for ids in self.asked()], [40, 40])   # a smaller question would not have been answered sooner
        self.took = 40
        self.turn(125)
        self.turn(5, 78)
        self.assertEqual([len(ids) for ids in self.asked()], [40, 40, 40])
        self.took = .1
        self.turn(5, 4)
        self.assertEqual([len(ids) for ids in self.asked()], [40, 40, 40, 20])
        self.turn(PAUSE)
        self.assertEqual([len(ids) for ids in self.asked()], [40, 40, 40, 20, 40])

    def test_one_that_is_silent_is_left_alone(self):
        self.put(10)
        self.read()
        self.calm()
        self.house.mute = 500
        tried = []
        with mock.patch.object(self.house, "ask", side_effect=lambda body: tried.append(self.now) or (_ for _ in ()).throw(Silent("server_silent", "Transmission"))):
            self.turn(5, 4 * 3600 // 5)
        waits = [b - a for a, b in zip(tried, tried[1:])]
        self.assertEqual((waits[0], waits[1], max(waits)), (WAITS, 2 * WAITS, HOUR))
        self.assertIn("silent", self.watch.looked()["not"])
        self.said.assert_not_called()   # that it is away stands in the log already
        self.house.mute = 0
        self.turn(HOUR)
        self.assertEqual(len(self.asked()), 1)
        self.assertEqual(self.watch.looked()["not"], ["content"])

    def test_one_that_cannot_be_told_does_not_keep_the_others(self):
        """Whatever it is about one torrent that Transmission gives no answer for: the next question is about others."""
        self.put(100)
        self.read()
        self.calm()
        bad, tried = torrent(97, "")["hashString"], []

        def ask(body):
            tried.append(body["arguments"].get("ids") or [])
            if bad in tried[-1]:
                raise Silent("server_silent", "Transmission")
            return transmission.House.ask(self.house, body)
        with mock.patch.object(self.house, "ask", side_effect=ask):
            self.turn(5, 3 * 3600 // 5)
        self.assertEqual(self.watch.looked()["torrents"], {"known": 100, "looked": 99, "waiting": 1})
        self.assertEqual([ids for ids in tried if ids][-1], [bad])   # in the end it stands alone

    def test_a_wrong_login_is_not_tried_again_and_again(self):
        """Whoever comes with one too often is shut out by Transmission, with all the other programs of this house."""
        self.put(10)
        for code in ("key_refused", "not_let_in"):
            self.watch.anew()
            self.read()
            self.calm()
            tried = []
            with mock.patch.object(self.house, "ask", side_effect=lambda body: tried.append(self.now) or (_ for _ in ()).throw(Silent(code, "Transmission"))):
                self.turn(60, 250)
            self.assertEqual({b - a for a, b in zip(tried, tried[1:])}, {HOUR})

    def test_nothing_while_it_is_at_something_else_or_rests(self):
        self.put(10)
        self.read()
        self.calm()
        server = self.keeper._server()
        server.at = [{"method": "torrent-remove"}]
        self.turn(5, 20)
        server.at, self.keeper.rest = [], self.now + 100
        self.turn(5, 15)
        self.assertEqual(self.house.asked, [])
        self.turn(50)
        self.assertEqual(len(self.asked()), 1)

    def test_an_answer_of_another_shape_costs_nothing_but_itself(self):
        self.put(3)
        self.house.torrents[2]["files"] = [{"name": 5, "length": "x"}]
        self.read()
        self.calm()
        self.turn(5, 100)
        self.assertEqual(self.said.call_count, 1)   # told once, and not every few seconds
        self.assertLess(len(self.asked()), 6)
        self.assertEqual(self.watch.looked()["torrents"]["waiting"], 1)

    def test_a_fault_in_one_part_leaves_the_others_their_work(self):
        self.put(3)
        self.read()
        self.calm()
        with mock.patch.object(self.watch, "_library", side_effect=ValueError("odd"), __name__="_library"):
            self.turn(5, 10)
        self.assertEqual((self.said.call_count, len(self.asked())), (1, 1))

    def test_a_fault_tells_no_name_of_a_file(self):
        """It may be one of a section that nobody is to see, and the log shows it to everybody."""
        self.calm()
        for fault in (PermissionError(13, "Permission denied", "/downloads/Hidden.Album/01.flac"), UnicodeEncodeError("utf-8", "Hidden.Album\udc80", 12, 13, "surrogates not allowed")):
            with mock.patch.object(self.watch, "_library", side_effect=fault, __name__="_library"):
                self.turn()
            self.assertRegex(self.said.call_args[0][0], rf"^threats: {type(fault).__name__} \(threats\.py:\d+\)$")

    def test_another_transmission(self):
        self.put(3)
        self.read()
        self.calm()
        self.turn()
        self.desk.set_server("transmission", "http://127.0.0.1:9092", transmission.PASSWORD, user=transmission.USER)
        self.put(1, 4)
        self.read()
        self.turn(5, 20)
        self.assertEqual(self.asked(), [[4]])   # a hash is the same everywhere


class Book(Place):
    """What is kept of it, and for how long."""

    def bad(self, number=1, name="Bad.Film.2020", size=5 * MB, **more):
        self.house.torrents[number] = with_files(number, name, [(f"{name}.mkv.exe", size)], **more)

    def look(self):
        self.read()
        self.turn(PAUSE)

    def setUp(self):
        super().setUp()
        self.calm()

    def test_one_finding_with_all_there_is(self):
        self.bad(labels=["films"], host=PRIVATE, private=True, folder="/downloads/films")
        self.look()
        row = self.rows()[0]
        self.assertEqual((row["named"], row["place"], row["in"], row["release"], row["group"], row["state"], row["first"], row["size"], row["more"]), (True, "download", "", "Bad.Film.2020", "", "open", self.now, 5 * MB, 0))
        self.assertEqual(row["source"], line(site="example.org", private=True, guarded=True, kind="torrent", known=True, when=1767000001))
        self.assertEqual(row["torrent"], {"id": 1, "hash": "01" * 20})
        self.assertRegex(row["key"], "^[0-9a-f]{12}$")
        self.assertEqual(self.watch.numbers(), {"threats": 1, "dangers": 1})
        self.assertEqual(self.watch.marks(), {"01" * 20: "danger"})

    def test_what_left_goes_into_the_history(self):
        self.bad()
        self.bad(2, "Other.Film.2021")
        self.look()
        del self.house.torrents[1]
        self.turn(PAUSE)
        self.look()
        self.assertEqual(len(self.rows()), 2)   # missing once says nothing: a program that was just started may not know all of its own
        self.now += APART
        self.look()
        self.assertEqual([r["release"] for r in self.rows()], ["Other.Film.2021"])
        gone = self.rows(state="gone")[0]
        self.assertEqual((gone["release"], gone["state"], gone["gone"], gone["done"], gone["torrent"]), ("Bad.Film.2020", "gone", self.now, [{"at": self.now, "what": "left"}], None))
        self.assertEqual(self.watch.looked()["torrents"]["known"], 1)
        self.bad()
        self.look()
        self.assertEqual((len(self.rows()), self.rows(state="gone")), (2, []))
        self.assertEqual([d["what"] for d in next(r for r in self.rows() if r["release"] == "Bad.Film.2020")["done"]], ["left", "back"])

    def test_what_left_before_it_was_looked_at_again(self):
        self.bad()
        self.bad(2, "Other.Film.2021")
        self.look()
        self.watch.again("", self.now)
        del self.house.torrents[1]
        for _ in range(3):
            self.now += APART
            self.look()
        self.assertEqual(([r["release"] for r in self.rows()], [r["release"] for r in self.rows(state="gone")]), (["Other.Film.2021"], ["Bad.Film.2020"]))

    def test_the_history_has_an_end(self):
        for n in range(1, GONE // 10 + 5):
            self.watch._learn(f"{n:040X}", "download", [self.watch._blank(file=f"{k}.mkv.exe", sign="disguised", levels={"media": "danger", "open": "danger"}) for k in range(10)], self.now)
            self.watch.acted("removed", f"{n:040X}")
        self.assertEqual(self.watch.page(state="gone")["count"], GONE)
        self.assertEqual({f["owner"] for f in self.watch.book["gone"]}, {f"{n:040X}" for n in range(5, GONE // 10 + 5)})

    def test_what_is_trusted(self):
        self.bad()
        self.look()
        key = self.rows()[0]["key"]
        self.assertEqual(self.watch.trust([key, "0" * 12], True, self.now), {"done": 1, "kept": [{"key": "0" * 12, "why": "gone"}]})
        self.assertEqual((self.rows(), self.watch.numbers(), self.watch.marks()), ([], {"threats": 0, "dangers": 0}, {}))
        self.assertEqual([(r["key"], r["state"]) for r in self.rows(state="trusted")], [(key, "trusted")])
        self.watch.again("", self.now)
        self.look()
        self.assertEqual(self.rows(), [])   # the same name, size and torrent
        self.bad(size=5 * MB + 1)
        self.watch.again("", self.now)
        self.turn(PAUSE)
        self.assertEqual(len(self.rows()), 1)   # another size
        self.bad(2, "Bad.Film.2020")
        self.look()
        self.assertEqual(len(self.rows()), 2)   # and the same name from elsewhere
        self.refused("gone", self.watch.trust, ["0" * 12], True, self.now)
        new = self.rows()[0]["key"]
        self.watch.trust([new], True, self.now)
        self.watch.trust([new], False, self.now)
        self.assertEqual([d["what"] for d in self.watch.one(new, self.now)["done"]], ["trusted", "untrusted"])

    def test_very_many_in_one_download(self):
        self.house.torrents[1] = with_files(1, "Page", [("Film.mkv", GB), *((f"files/{n:04}.js", 900) for n in range(3000)), *((f"{n}.url", 90) for n in range(500)), ("Film.mkv.exe", 5 * MB)], labels=["radarr"])
        self.look()
        rows = self.rows()
        self.assertEqual((len(rows), rows[0]["sign"] in ("disguised", "program"), {r["more"] for r in rows}), (threats.TOLD, True, {3501 - threats.TOLD}))
        self.assertIn("disguised", [r["sign"] for r in rows])
        self.watch.trust([r["key"] for r in rows], True, self.now)
        self.watch.again("", self.now)
        self.turn(PAUSE)
        self.assertEqual((len(self.rows()), len(self.rows(state="trusted"))), (threats.TOLD, threats.TOLD))   # the next of them

    def test_whether_it_came_for_the_library_can_turn_out_later(self):
        self.house.torrents[1] = with_files(1, "Tool.v5", [("setup.exe", 5 * MB)])
        self.look()
        self.assertEqual((self.named(), self.named(state="odd")), ([], [("setup.exe", "program", "odd")]))
        self.desk.shelf.whose["01" * 20] = "films"
        self.assertEqual((self.named(), self.named(state="odd")), ([("setup.exe", "program", "danger")], []))
        self.assertEqual(self.rows()[0]["section"], "films")

    def test_the_file_survives(self):
        self.bad(name="Bad.\u202e\U0001f600")
        self.look()
        before = self.rows()
        self.turn(WRITES)
        with open(os.path.join(self.folder, "threats.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["format"], store.FORMAT)
        self.desk = self.start()
        self.assertEqual(self.desk.notes, [])
        self.read()
        self.assertEqual(self.rows(), before)

    def test_it_is_not_written_all_the_time(self):
        self.bad()
        with mock.patch.object(store, "write", wraps=store.write) as wrote:
            self.look()
            for n in range(2, 12):
                self.bad(n, f"Film.{n}")
                self.look()
        self.assertLessEqual(len([c for c in wrote.call_args_list if c[0][0].endswith("threats.json")]), 1 + 11 * PAUSE // WRITES)

    def test_a_full_disk_is_told_once_and_stops_nothing(self):
        self.bad()
        write = store.write
        with mock.patch.object(store, "write", side_effect=lambda path, *more: write(path, *more) if "threats" not in path else (_ for _ in ()).throw(OSError(28, "full"))):
            self.look()
            self.turn(WRITES, 10)
        self.assertEqual((self.said.call_count, len(self.rows())), (1, 1))
        self.turn(WRITES)
        self.assertTrue(os.path.exists(os.path.join(self.folder, "threats.json")))

    def test_a_damaged_file(self):
        self.bad()
        self.look()
        self.desk.close(self.now)
        path = os.path.join(self.folder, "threats.json")
        good = store.read_json(path)
        key = next(iter(good["found"]))
        for change in ({"looked": {"A": "x"}}, {"looked": []}, {"found": {key: {}}}, {"found": {key: {**good["found"][key], "sign": "odd one"}}}, {"found": {key: {**good["found"][key], "levels": {"media": "danger"}}}}, {"found": {key: {**good["found"][key], "levels": {"media": "", "open": ""}}}}, {"found": {key: {**good["found"][key], "labels": 5}}},
                       {"found": {"other": good["found"][key]}}, {"gone": [good["found"][key]]}, {"gone": [None]}, {"downloads": {"radarr:x": 5}}, {"library": {"at": "x"}}, {"found": {key: {**good["found"][key], "done": [{"at": 1, "what": "x"}]}}}, {"told": "x"}, {"format": 99}, {"more": {"a": None}}):
            with self.subTest(change=str(change)[:60]):
                store.write_json(path, {**good, **change})
                desk = self.start()
                self.assertEqual([n["code"] for n in desk.notes], ["damaged"])
                self.assertEqual(self.watch.page()["count"], 0)
        store.write_json(path, good)
        self.start()
        self.assertEqual(self.watch.page()["count"], 1)

    def test_a_new_danger_is_one_line_in_the_log(self):
        self.house.torrents[1] = with_files(1, "Bad.\u202eFilm", [("a.mkv.exe", 5 * MB), ("b.mkv.exe", 5 * MB), ("Film.mkv", GB), ("x.url", 90)])
        self.house.torrents[2] = with_files(2, "Good.Film", [("Film.mkv", GB), ("x.url", 90), ("password.txt", 90)])
        self.look()
        self.watch.again("", self.now)
        self.turn(PAUSE, 3)
        rows = [e for e in self.desk.records.page("deeds")["rows"] if e["what"] == "threat_found"]
        self.assertEqual([(e["title"], e["count"], e["code"], e["by"], e["state"]) for e in rows], [("Bad.\u27e8U+202E\u27e9Film", 2, "threat_disguised", "desk", "odd")])

    def test_a_page_of_them(self):
        for n in range(1, 131):
            self.bad(n, f"Film.{n:03}-GRP" if n % 2 else f"Film.{n:03}-OTHER", host=PRIVATE if n % 3 else OPEN, private=bool(n % 3))
        self.read()
        self.turn(PAUSE, 4)
        page = self.watch.page()
        self.assertEqual((len(page["rows"]), page["count"], page["page"], page["pages"]), (60, 130, 0, 3))
        self.assertEqual(page["counts"], {"open": {"danger": 130, "suspect": 0, "odd": 0}, "trusted": dict.fromkeys(threats.LEVELS, 0), "gone": dict.fromkeys(threats.LEVELS, 0)})
        every = [r["key"] for n in range(3) for r in self.watch.page(number=n)["rows"]]
        self.assertEqual(len(set(every)), 130)
        self.assertEqual(self.watch.page(number=9)["page"], 0)
        self.assertEqual(page["sites"], [{"site": "example.org", "count": 87, "odd": 0, "private": True}, {"site": "example.com", "count": 43, "odd": 0, "private": False}])
        self.assertEqual(page["groups"], [{"group": "GRP", "count": 65, "odd": 0}, {"group": "OTHER", "count": 65, "odd": 0}])
        self.assertEqual(self.watch.page(site="example.com")["count"], 43)
        self.assertEqual(self.watch.page(level="suspect")["count"], 0)
        for wrong in ({"state": "x"}, {"level": "x"}, {"section": "x"}):
            self.refused("no_page", self.watch.page, **wrong)


class Elsewhere(Place):
    """What did not come by a torrent, and a desk without Transmission."""

    def setUp(self):
        super().setUp()
        self.desk = self.start(connect=False)
        self.desk.set_server("transmission", "", "")
        os.makedirs(self.disk)
        self.desk.set_server("radarr", "http://127.0.0.1:7878", "0123456789")
        quiet = mock.patch.object(self.desk.shelf, "queue", lambda now, old=0: self.desk.shelf.rows)
        quiet.start()
        self.addCleanup(quiet.stop)
        self.calm()

    def put(self, name, size=600):
        path = os.path.join(self.disk, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"x" * size)

    def hangs(self, **more):
        self.desk.shelf.rows = [waiting(path=self.disk, **more)]
        self.desk.shelf.heard, self.desk.shelf.told_at = {"radarr": "http://127.0.0.1:7878"}, self.now

    def test_a_download_by_usenet(self):
        self.put("Film.mkv.exe")
        self.put("sub/Site.url")
        with zipfile.ZipFile(os.path.join(self.disk, "film.zip"), "w") as box:
            box.writestr("Film.scr", b"x" * 300)
        self.hangs()
        self.turn()
        self.assertEqual({(r["file"], r["sign"], r["level"], r["place"], r["in"]) for r in self.rows()}, {("Film.mkv.exe", "disguised", "danger", "download", ""), ("Film.scr", "program", "danger", "archive", "film.zip")})
        row = self.rows()[0]
        self.assertEqual((row["source"], row["section"], row["download"], row["torrent"]), (line(site="News", kind="usenet", known=True, group="GRP"), "films", {"server": "radarr", "n": 1}, None))
        with mock.patch.object(threats.crates, "look", side_effect=AssertionError):   # once for each download
            self.turn(5, 50)
        looked = self.watch.looked()
        self.assertEqual((looked["transmission"], looked["downloads"], looked["unseen"], looked["torrents"]), (False, 1, 0, {"known": 0, "looked": 0, "waiting": 0}))
        self.assertEqual(looked["not"], ["no_transmission", "library", "content"])
        one = self.watch.one(next(r["key"] for r in self.rows() if r["place"] == "download"), self.now)
        self.assertEqual(({f["name"] for f in one["files"]["rows"]}, one["torrent"], one["can"]["leave"], one["can"]["trust"]), ({"film.zip", "sub/Site.url"}, None, "no_transmission", ""))

    def test_an_archive_that_lies_about_a_size(self):
        """A program of ninety bytes is none. An archive can say that of any."""
        box = {"name": "film.zip", "files": [{"name": "Setup.exe", "size": 99, "packed": 30_000}, {"name": "DO_NOT_MIRROR.exe", "size": 99}]}
        self.put("read.txt")
        self.hangs()
        with mock.patch.object(threats.crates, "look", return_value=[box]):
            self.turn()
        self.assertEqual((self.named(), self.named(state="odd")), ([("Setup.exe", "program", "danger")], [("DO_NOT_MIRROR.exe", "stub", "odd")]))

    def test_it_goes_away_while_it_is_looked_at(self):
        self.put("Film.mkv.exe")
        self.hangs()
        with mock.patch.object(threats.crates, "look", side_effect=FileNotFoundError(2, "No such file", "/downloads/Film")) as asked:
            self.turn(5, 20)
        self.assertEqual((asked.call_count, self.said.call_count, self.watch.looked()["downloads"]), (1, 0, 0))
        self.turn(WAITS)
        self.assertEqual(len(self.rows()), 1)
        with mock.patch.object(threats.os.path, "isdir", return_value=False), mock.patch.object(threats.os.path, "getsize", side_effect=FileNotFoundError(2, "No such file", "/downloads/Film")):
            one = self.watch.one(self.rows()[0]["key"], self.now)
        self.assertEqual((one["files"]["count"], one["silent"]), (0, []))

    def test_it_left_the_queue(self):
        self.put("Film.mkv.exe")
        self.hangs()
        self.turn()
        self.desk.shelf.rows = []
        self.turn(APART * 2)
        self.assertEqual(len(self.rows()), 1)   # the server has not told its queue since
        self.desk.shelf.told_at = self.now
        self.turn()
        self.desk.shelf.silent = {"radarr": "server_silent"}
        self.desk.shelf.told_at = self.now + APART
        self.turn()
        self.assertEqual(len(self.rows()), 1)
        self.desk.shelf.silent = {}
        self.turn()
        self.assertEqual((self.rows(), [r["release"] for r in self.rows(state="gone")]), ([], ["Some.Film.2019-GRP"]))

    def test_nobody_can_see_it(self):
        self.desk.shelf.rows = [waiting(path="/nowhere/film")]
        with mock.patch("mediacontrol.stuck._listed", return_value=[]):
            self.turn()
        self.assertEqual((self.watch.looked()["downloads"], self.watch.looked()["unseen"]), (1, 1))
        self.desk.shelf.rows = [waiting(path="/nowhere/film", n=2)]
        with mock.patch("mediacontrol.stuck._listed", return_value=[("Film.exe", 0)]):   # the server tells the names and no size
            self.turn()
        self.assertEqual(self.named(), [("Film.exe", "program", "danger")])

    def test_one_that_cannot_be_opened_does_not_keep_the_others(self):
        self.put("Film.mkv.exe")
        self.hangs()
        self.desk.shelf.rows = [waiting(path="/nowhere/a", n=n) for n in range(2, 6)] + self.desk.shelf.rows
        with mock.patch("mediacontrol.stuck._listed", side_effect=Silent("server_silent", "Radarr")) as asked:
            self.turn(5, 20)
            self.assertEqual((asked.call_count, len(self.rows())), (4, 1))
            self.turn(WAITS, 1)
            self.assertEqual(asked.call_count, 5)   # each is tried again after a while

    def test_the_names_of_the_library(self):
        def library(taken, *files):
            store.write_json(self.desk.shelf.path, {"format": 1, "taken": taken, "films": [], "series": [], "names": {"count": 900, "found": [{"server": "radarr", "title": "Film", **s, "group": "GRP", "added": 5} for s in threats.judged(files)]}})
        library(self.now, ("Film\u202e.mkv", GB), ("Other.mkv", GB))
        self.turn()
        row = self.rows()[0]
        self.assertEqual((row["file"], row["sign"], row["place"], row["release"], row["group"], row["added"]), ("Film\u202e.mkv", "turned", "library", "Film", "GRP", 5))
        self.assertEqual((self.watch.looked()["library"], self.watch.looked()["not"]), (900, ["no_transmission", "content"]))
        self.assertEqual(set(self.watch.one(row["key"], self.now)["can"].values()), {"", "in_library"})
        library(self.now + 1)
        self.turn()
        self.assertEqual((self.rows(), len(self.rows(state="gone"))), ([], 1))

    def test_a_server_that_was_taken_out(self):
        self.put("Film.mkv.exe")
        self.hangs()
        self.turn()
        self.desk.set_server("radarr", "", "")
        self.turn()
        self.assertEqual(len(self.rows(state="gone")), 1)


class Acts(Place):
    """What can be done with one goes by the ways there were before, and with their guards."""

    def setUp(self):
        super().setUp()
        self.house.torrents = {1: with_files(1, "Kept.Film", [("Film.mkv", GB), ("setup.exe", 5 * MB)], host=PRIVATE, private=True, labels=["radarr"]), 2: with_files(2, "Free.Film", [("Film.mkv", GB, 0), ("setup.exe", 5 * MB, 0), ("Site.url", 90, 90)], left=GB, status=4, labels=["radarr"]),
                               3: with_files(3, "Kept.Film", [("Film.mkv", GB), ("setup.exe", 5 * MB)], labels=["radarr"])}
        self.calm()
        self.read()
        self.turn(PAUSE)
        self.keys = {r["torrent"]["id"]: r["key"] for r in self.rows()}

    def can(self, number):
        return self.watch.one(self.keys[number], self.now)["can"]

    def test_what_can_be_done_and_why_not(self):
        self.assertEqual(self.can(1), {"drop": "not_queued", "leave": "guarded", "remove": "guarded", "trust": ""})
        self.assertEqual(self.can(2), {"drop": "not_queued", "leave": "", "remove": "", "trust": ""})
        self.assertEqual(self.can(3), {"drop": "not_queued", "leave": "shared_guarded", "remove": "shared_guarded", "trust": ""})
        self.house.torrents[2]["files"][1]["bytesCompleted"] = 5 * MB
        self.assertEqual(self.can(2)["leave"], "loaded")
        self.house.torrents[2]["files"][1]["bytesCompleted"] = 9
        self.house.torrents[2]["fileStats"][1]["wanted"] = False
        self.assertEqual(self.can(2)["leave"], "left_out")
        self.desk.shelf.rows = [waiting(n=7, download="01" * 20, protocol="torrent"), waiting(n=8, download="02" * 20, protocol="torrent")]
        self.assertEqual((self.can(1)["drop"], self.can(2)["drop"]), ("guarded", ""))

    def test_while_a_server_is_silent(self):
        """Then nobody can say whether it lies in the library, and neither of the two buttons is there."""
        self.desk.shelf.rows = [waiting(n=8, download="02" * 20, protocol="torrent", path="/downloads/Free.Film")]
        for answer, word in ((lambda desk: ([], Silent("server_silent", "Sonarr")), "server_silent"), (lambda desk: ([("radarr", "/films")], None), ""), (lambda desk: ([("radarr", stuck._spot(desk, "/downloads/Free.Film"))], None), "in_library"), (mock.Mock(side_effect=ValueError("odd")), "server_slow")):
            with mock.patch("mediacontrol.stuck._libraries", answer):
                can = self.can(2)
            self.assertEqual((can["drop"], can["remove"], can["leave"]), (word, word, ""))

    def test_one_of_very_many_files(self):
        """Only the first two thousand are told. What is known of a later one is what was seen of it when it was found."""
        many = [(f"{n}.srt", 90) for n in range(2000)]
        for have, word in ((0, ""), (5 * MB, "loaded")):
            self.house.torrents[2] = with_files(2, "Free.Film", [*many, ("setup.exe", 5 * MB, have)], left=GB)
            self.watch.again("", self.now)
            self.turn(PAUSE, 3)
            one = self.watch.one(self.keys[2], self.now)
            self.assertEqual((one["n"], one["can"]["leave"], one["files"]["count"]), (2000, word, 2000))

    def test_the_guards_hold_whatever_the_page_asks_for(self):
        for what, value in (("remove", {"files": True}), ("remove", {"files": False}), ("files", {"unwanted": [1]})):
            said = self.keeper.act(what, ["01" * 20], value, True)
            self.assertEqual((said["done"], said["kept"][0]["why"]), (0, "guarded"))
        self.assertEqual((self.house.changes(), len(self.rows()), self.rows(state="gone")), ([], 3, []))

    def test_everything_about_one(self):
        one = self.watch.one(self.keys[2], self.now)
        self.assertEqual([(f["name"], f["sign"], f["n"]) for f in one["files"]["rows"]], [("Site.url", "link", 2), ("Film.mkv", "", 0)])
        self.assertEqual((one["torrent"]["id"], one["torrent"]["seeds"], one["torrent"]["guarded"], one["torrent"]["site"], one["silent"]), (2, 12, False, "example.com", []))
        self.assertEqual((one["n"], self.watch.one(self.keys[3], self.now)["n"]), (1, 1))   # by this number it is left out
        self.assertNotIn(transmission.KEY, json.dumps(one))
        self.assertLess(len(json.dumps(one)), 5000)
        self.house.torrents[2] = with_files(2, "Free.Film", [("setup.exe", 5 * MB, 0), *((f"{n}.srt", 90) for n in range(300))], left=GB)
        self.assertEqual((len((one := self.watch.one(self.keys[2], self.now))["files"]["rows"]), one["files"]["count"]), (threats.OTHERS, 300))

    def test_a_name_that_is_very_long(self):
        """It is shortened in the middle, and the file is found again all the same."""
        self.house.torrents[4] = with_files(4, "Long.Film", [("Film.mkv", GB), ("a" * 3000 + "\ud800.mkv.exe", 5 * MB, 0)], left=5 * MB)
        self.read()
        self.turn(PAUSE)
        row = next(r for r in self.rows() if r["release"] == "Long.Film")
        one = self.watch.one(row["key"], self.now)
        self.assertEqual((len(one["file"]), one["file"][-9:], one["n"], one["can"]["leave"], one["files"]["count"]), (threats.LONGEST + 1, "?.mkv.exe", 1, "", 1))
        json.dumps(one, ensure_ascii=False).encode()

    def test_no_whole_list_for_one_finding(self):
        self.house.asked.clear()
        self.watch.one(self.keys[2], self.now)
        self.assertEqual([a["ids"] for _, a in self.house.asked], [[2]])
        self.keeper.anew()   # as after a start: nobody has read the list
        self.house.asked.clear()
        self.assertEqual(self.can(2)["leave"], "")
        self.assertEqual([a["ids"] for _, a in self.house.asked], [["02" * 20], [2]])
        self.house.mute = 500
        self.assertEqual(self.can(2), {"drop": "not_queued", "leave": "source_unknown", "remove": "source_unknown", "trust": ""})

    def test_a_torrent_that_was_deleted(self):
        self.assertEqual(self.keeper.act("remove", [2], {"files": True}, True)["done"], 1)
        gone = self.rows(state="gone")
        self.assertEqual({(r["release"], r["done"][-1]["what"]) for r in gone}, {("Free.Film", "removed_data")})
        self.assertNotIn(2, [r["torrent"]["id"] for r in self.rows()])
        self.refused("gone", self.watch.trust, [self.keys[2]], True, self.now)
        self.assertEqual(set(self.can(2).values()), {"gone"})

    def test_a_file_that_was_left_out(self):
        self.assertEqual(self.keeper.act("files", [2], {"unwanted": [1]})["done"], 1)
        self.assertEqual([(r["file"], r["done"][-1]["what"]) for r in self.rows(state="gone")], [("setup.exe", "left_out")])
        self.turn(PAUSE, 2)   # it is looked at once more, and it is as it was said
        self.assertEqual([r["file"] for r in self.rows(state="gone")], ["setup.exe"])
        self.assertEqual(self.keeper.act("files", [2], {"wanted": [1]})["done"], 1)
        self.turn(PAUSE, 2)
        self.assertEqual((self.rows(state="gone"), sorted(r["torrent"]["id"] for r in self.rows())), ([], [1, 2, 3]))

    def test_a_download_that_was_deleted(self):
        self.watch.acted("blocked", self.watch.owner(waiting(download="02" * 20, protocol="torrent")))
        self.assertEqual({r["done"][-1]["what"] for r in self.rows(state="gone")}, {"blocked"})

    def test_looking_again(self):
        self.house.asked.clear()
        self.house.torrents[2] = with_files(2, "Free.Film", [("Film.mkv", GB, 0)], left=GB, labels=["radarr"])
        self.assertEqual(self.watch.again(self.keys[2], self.now), {"looked": True, "waiting": 0})
        self.assertEqual((len(self.rows()), len(self.asked())), (2, 1))
        self.keeper._server().at = [{}]   # it is at something else, and this one comes first after that
        self.assertEqual(self.watch.again(self.keys[1], self.now), {"looked": False, "waiting": 1})
        self.keeper._server().at = []
        self.turn(PAUSE)
        self.assertEqual(self.asked()[-1], [1])
        self.assertEqual(self.watch.again("", self.now), {"looked": False, "waiting": 3})
        self.assertEqual(len(self.rows()), 2)   # what is known stays until then
        self.turn(PAUSE)
        self.assertEqual(sorted(self.asked()[-1]), [1, 2, 3])
        self.refused("gone", self.watch.again, "0" * 12, self.now)

    def test_a_torrent_that_is_left_out_has_no_name(self):
        """It is counted, and nothing that is told of it leads to it."""
        self.desk.settings["veil"] = ["radarr"]
        page = self.watch.page()
        self.assertEqual({tuple(sorted(r)) for r in page["rows"]}, {("hidden", "level", "named", "section", "sign", "state")})
        self.assertEqual((page["count"], page["sites"], page["groups"], {r["hidden"] for r in page["rows"]}, self.watch.numbers()["threats"]), (3, [], [], {"veil"}, 3))
        self.assertEqual(self.watch.page(site="example.com")["count"], 0)
        for act in (lambda: self.watch.one(self.keys[2], self.now), lambda: self.watch.trust([self.keys[2]], True, self.now), lambda: self.watch.again(self.keys[2], self.now)):
            self.refused("section_off", act)
        self.assertEqual(self.watch.of_torrent("02" * 20), [])

    def test_a_label_that_came_later_hides_it_in_the_history_too(self):
        self.desk.settings["veil"] = ["private"]
        self.house.torrents[2]["labels"] = ["private"]
        self.read()
        self.turn(PAUSE)
        del self.house.torrents[2]
        for _ in range(2):
            self.now += APART
            self.read()
            self.turn(PAUSE)
        self.assertEqual({r["named"] for r in self.rows(state="gone")}, {False})
        self.assertNotIn("Free", json.dumps(self.watch.page(state="gone")))

    def test_the_morning(self):
        self.assertEqual(self.watch.morning(), (3, True))
        self.watch.said(self.now)
        self.assertEqual(self.watch.morning(), (3, False))
        self.now += 86400
        self.house.torrents[4] = with_files(4, "New.Film", [("New.Film.mkv.exe", 5 * MB)])
        self.read()
        self.turn(PAUSE)
        self.assertEqual(self.watch.morning(), (4, True))


class Words(unittest.TestCase):
    def test_every_code_has_its_word(self):
        here = os.path.join(os.path.dirname(os.path.abspath(threats.__file__)), "i18n", "en.json")
        table = store.read_json(here)
        self.assertEqual(set(table["threat_levels"]), set(threats.LEVELS))
        self.assertEqual(set(table["threat_signs"]), set(threats.SIGNS))
        self.assertEqual(set(table["threat_states"]), set(threats.STATES))
        self.assertEqual(set(table["threat_done"]), set(threats.DONE))
        self.assertEqual(set(table["threat_places"]), {"download", "archive", "library"})
        self.assertEqual(set(table["threat_lacks"]), {"no_transmission", "silent", "library", "music", "content"})
        self.assertLessEqual({f"threat_{s}" for s in ("turned", "disguised", "program")}, set(table["log_reasons"]))
        self.assertLessEqual({"not_queued", "in_archive", "loaded", "left_out", "gone", "guarded", "shared", "shared_guarded", "in_library", "busy", "source_unknown", "no_transmission"}, set(table["cannot"]))


if __name__ == "__main__":
    unittest.main()
