#!/usr/bin/env python3
"""a733/xnu-a733-perf.patch (dxb 9999x, after 9999w): an "A733 PERF" line every 30 s.

Counters: SwapEnd calls and frames shown on HDMI with the CPU time of the scaling copy
(SweetFramebuffer.cpp), root-partition bytes, requests and busy time (a733_sdmmc.c); the
report runs in the power-button thread (a733_power.c), boot-arg a733perf=0 turns it off.
Static checks only: the kernel compile happens in the macOS workflow.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

from test_sdmmc_patch import check_hunk_counts, files_in_patch

A733 = Path(__file__).resolve().parents[1]
PATCH = A733 / "xnu-a733-perf.patch"


class PerfPatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.text = PATCH.read_text()
        cls.sections = files_in_patch(cls.text)
        cls.added = {p: "\n".join(l[1:] for l in s if l.startswith("+") and not l.startswith("+++"))
                     for p, s in cls.sections.items()}

    def test_shape(self) -> None:
        self.assertEqual(set(self.sections), {"bsd/dev/a733_power.c", "bsd/dev/a733_sdmmc.c",
                                              "iokit/Kernel/arm/SweetFramebuffer.cpp"})
        for path, section in self.sections.items():
            check_hunk_counts(section)
            self.assertEqual([l for l in section if l.startswith("-") and not l.startswith("---")], [], path)
        self.assertNotIn("\r", self.text)

    def test_counters(self) -> None:
        fb = self.added["iokit/Kernel/arm/SweetFramebuffer.cpp"]
        self.assertIn('extern "C" {\nuint64_t a733_fb_swaps, a733_fb_shown, a733_fb_present_abs;\n}', fb)
        self.assertIn("a733_fb_swaps++;", fb)
        self.assertIn("a733_fb_present_abs += mach_absolute_time() - t0;\n\t\ta733_fb_shown++;", fb)
        sd = self.added["bsd/dev/a733_sdmmc.c"]
        self.assertIn("uint64_t io_t0 = mach_absolute_time();", sd)
        self.assertIn("a733_sd_busy_abs += mach_absolute_time() - io_t0;\n\ta733_sd_ops++;", sd)
        # Updated under the same lock as the transfer itself.
        sdsec = "\n".join(self.sections["bsd/dev/a733_sdmmc.c"])
        self.assertRegex(sdsec, r"\+\ta733_sd_ops\+\+;\n \tlck_mtx_unlock\(&a733_sd_lock\);")

    def test_report(self) -> None:
        pw = self.added["bsd/dev/a733_power.c"]
        self.assertIn("if (tick % 600 == 0) {\n\t\t\ta733_perf_report(tick / 20);", pw)
        self.assertIn('PE_parse_boot_argn("a733perf", &on, sizeof(on));', pw)
        fmt = re.search(r'printf\("(A733 PERF: [^"]*)"\s*\n\s*"([^"]*)"', pw)
        self.assertIsNotNone(fmt)
        conv = re.findall(r"%(?:llu|u|%)", fmt.group(1) + fmt.group(2))
        self.assertEqual(conv, ["%u"] + ["%llu"] * 10 + ["%%"])
        self.assertIn("if (!on || secs <= last_secs) {", pw)      # no division by zero


if __name__ == "__main__":
    unittest.main()
