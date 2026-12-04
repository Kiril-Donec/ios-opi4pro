#!/usr/bin/env python3
"""a733/xnu-a733-gpu-probe.patch (dxb 9999z, after 9999y): GPU ID probe, step 1 of a733/GPU-PLAN-RU.md.

bsd/dev/a733_gpu.c powers the PowerVR core on at 300 MHz (pll-peri0-300m, below every OPP, so the
always-on DCDC4 boot voltage suffices), reads ROGUE_CR_CORE_ID__PBVNC and powers it off again;
a733_power.c calls it 5 s after the power-button thread starts, with the DCDC4 voltage. Host
checks: BVNC/CCU logic, a kernel syntax check with stubs, the register whitelist, the ADT node.
"""
from __future__ import annotations

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_sdmmc_patch import CC, KERNEL_HEADERS, check_hunk_counts, files_in_patch, new_file_source

A733 = Path(__file__).resolve().parents[1]
PATCH = A733 / "xnu-a733-gpu-probe.patch"
TESTS = A733 / "tests"


class GpuProbePatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.text = PATCH.read_text()
        cls.sections = files_in_patch(cls.text)
        cls.gpu = new_file_source(cls.sections["bsd/dev/a733_gpu.c"])
        cls.code = re.sub(r"/\*.*?\*/", "", cls.gpu, flags=re.S)
        cls.power = "\n".join(l[1:] for l in cls.sections["bsd/dev/a733_power.c"] if l.startswith("+"))

    def test_shape(self) -> None:
        self.assertEqual(set(self.sections), {"bsd/conf/files", "bsd/dev/a733_gpu.c", "bsd/dev/a733_power.c"})
        for path, section in self.sections.items():
            check_hunk_counts(section)
            self.assertEqual([l for l in section if l.startswith("-") and not l.startswith("---")], [], path)
        self.assertNotIn("\r", self.text)
        self.assertIn("+bsd/dev/a733_gpu.c\t\t\tstandard", "\n".join(self.sections["bsd/conf/files"]))

    def test_register_writes(self) -> None:
        # CCU: only the gpu0 clock and its bus gate/reset register; the GPU itself is only read.
        self.assertEqual(sorted(set(re.findall(r"wr32\(ccu, (\w+),", self.code))), ["GPU_CCU_BGR", "GPU_CCU_CLK"])
        self.assertNotIn("wr32(gpu", self.code)
        self.assertRegex(self.code, r"#define GPU_CCU_CLK\s+0x0b20")
        self.assertRegex(self.code, r"#define GPU_CCU_BGR\s+0x0b24")
        self.assertRegex(self.code, r"#define GPU_CCU_MUX_PERI0_300M\s+4u")
        self.assertRegex(self.code, r"#define ROGUE_CR_CORE_ID_PBVNC\s+0x0020")
        # Restored afterwards.
        self.assertIn("wr32(ccu, GPU_CCU_BGR, bgr0);\n\twr32(ccu, GPU_CCU_CLK, clk0 | GPU_CCU_CLK_UPD);", self.code)
        self.assertIn('PE_parse_boot_argn("a733gpu", &on, sizeof(on));', self.code)
        # delay() is declared in kern/clock.h; the host stubs declare it too, so check the include itself.
        self.assertIn("#include <kern/clock.h>", self.code)
        # No PMIC writes: the voltage is only read.
        self.assertNotIn("twi_write", self.power)
        self.assertIn("a733_gpu_probe(mv);", self.power)

    def test_adt_node(self) -> None:
        tool = (A733 / "tools" / "mkadt_a733.py").read_text()
        self.assertIn('extra.append(Node("a733-gpu", [', tool)
        self.assertIn("GPU_BASE = 0x01800000", tool)
        self.assertIn("GPU_SIZE = 0x90000", tool)

    @unittest.skipUnless(CC, "no host C compiler")
    def test_logic_host(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp, "a733_gpu.c")
            src.write_text(self.gpu)
            exe = Path(tmp, "test_gpu_logic")
            subprocess.run([CC, "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                            "-DA733_GPU_HOST_TEST", "-include", str(src), str(TESTS / "test_gpu_logic.c"),
                            "-o", str(exe)], check=True)
            out = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    @unittest.skipUnless(CC, "no host C compiler")
    def test_kernel_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inc = Path(tmp, "inc")
            for header in KERNEL_HEADERS:
                path = inc / header
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("/* stub */\n")
            src = Path(tmp, "a733_gpu.c")
            src.write_text(self.gpu)
            subprocess.run([CC, "-std=gnu11", "-fsyntax-only", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                            "-DARM64_BOARD_CONFIG_SWEET", "-I" + str(inc),
                            "-include", str(TESTS / "sdmmc_kernel_stubs.h"), str(src)], check=True)


if __name__ == "__main__":
    unittest.main()
