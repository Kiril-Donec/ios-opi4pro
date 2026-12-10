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
        # CCU: the gpu0 clock, its bus gate/reset register and the ahb-gpu0/mbus-gpu0 gates; R_CCU: the
        # PPU bus gate; PPU: only the GPU_TOP and GPU_CORE policy registers. The GPU itself is only read.
        self.assertEqual(sorted(set(re.findall(r"wr32\(ccu, (\w+),", self.code))),
                         ["GPU_CCU_AHB_GATES", "GPU_CCU_BGR", "GPU_CCU_CLK", "GPU_CCU_MBUS_GATES"])
        self.assertEqual(sorted(set(re.findall(r"wr32\(rccu, (\w+),", self.code))), ["GPU_RCCU_PPU_BGR"])
        # PPU: policy registers of GPU_TOP/GPU_CORE and the five sun60iw2 delay registers, nothing else.
        self.assertEqual(sorted(set(re.findall(r"wr32\(ppu, ([\w +]+),", self.code))),
                         ["PPU_GPU_CORE + PPU_PWPR", "PPU_PWPR", "dom + PPU_DCDR0", "dom + PPU_DCDR1",
                          "dom + PPU_LPS0_DELAY", "dom + PPU_LPS1_DELAY", "dom + PPU_OFF2ON_DELAY", "dom + PPU_PWPR"])
        for name, value in [("PPU_DCDR0", "0x170"), ("PPU_DCDR1", "0x174"), ("PPU_LPS0_DELAY", "0xc00"),
                            ("PPU_LPS1_DELAY", "0xc04"), ("PPU_OFF2ON_DELAY", "0xc10"), ("PPU_ISR", "0x038"),
                            ("PPU_AISR", "0x03c"), ("PPU_STSR", "0x018"), ("PPU_IDR0", "0xfb0"),
                            ("A733_PPU_DCDR0", "0x1f1f1fu"), ("A733_PPU_DCDR1", "0x1f1fu"),
                            ("A733_PPU_LPS0", "0x8080808u"), ("A733_PPU_LPS1", "0x808u"), ("A733_PPU_OFF2ON", "0x8u")]:
            self.assertRegex(self.code, rf"#define {name}\s+{value}\s")
        # The domain helpers only ever get GPU_TOP (0) or GPU_CORE, and the map must cover GPU_CORE's 4 KiB.
        self.assertEqual(sorted(set(re.findall(r"gpu_ppu_(?:delays|dump|set)\(ppu, (\w+)", self.code))),
                         ["0", "PPU_GPU_CORE"])
        self.assertIn("ppu_reg[1] < PPU_GPU_CORE + PPU_DOMAIN_SIZE", self.code)
        self.assertNotIn("wr32(gpu", self.code)
        self.assertRegex(self.code, r"#define GPU_CCU_CLK\s+0x0b20")
        self.assertRegex(self.code, r"#define GPU_CCU_BGR\s+0x0b24")
        self.assertRegex(self.code, r"#define GPU_CCU_MUX_PERI0_300M\s+4u")
        self.assertRegex(self.code, r"#define GPU_CCU_AHB_GATES\s+0x05c0")
        self.assertRegex(self.code, r"#define GPU_CCU_AHB_GPU0\s+\(1u << 7\)")
        self.assertRegex(self.code, r"#define GPU_CCU_MBUS_GATES\s+0x05e0")
        self.assertRegex(self.code, r"#define GPU_CCU_MBUS_GPU0\s+\(1u << 16\)")
        self.assertRegex(self.code, r"#define GPU_RCCU_PPU_BGR\s+0x01ac")
        self.assertRegex(self.code, r"#define PPU_GPU_CORE\s+0x1000")
        self.assertRegex(self.code, r"#define ROGUE_CR_CORE_ID_PBVNC\s+0x0020")
        # GPU registers are read only when both power domains report on.
        top_guard = self.code.index('if (!gpu_ppu_on(top_pwsr)) {\n\t\tprintf("A733 GPU: GPU_TOP not on')
        core_guard = self.code.index('if (!gpu_ppu_on(core_pwsr)) {\n\t\t\tprintf("A733 GPU: GPU_CORE stayed off')
        first_gpu_read = self.code.index("rd32(gpu,")
        self.assertLess(top_guard, core_guard)
        self.assertLess(core_guard, first_gpu_read)
        self.assertLess(self.code.index("wr32(ppu, PPU_PWPR, gpu_ppu_policy(top_pwpr, true))"), top_guard)
        # Registers logged and delays set before any power request.
        delays = self.code.index("gpu_ppu_delays(ppu, PPU_GPU_CORE);")
        self.assertLess(self.code.index('gpu_ppu_dump(ppu, PPU_GPU_CORE, "GPU_CORE", "before");'), delays)
        self.assertLess(self.code.index("gpu_ppu_delays(ppu, 0);"), delays)
        self.assertLess(delays, self.code.index("wr32(ppu, PPU_PWPR, gpu_ppu_policy(top_pwpr, true))"))
        # GPU_CORE: clock and reset first, then a fresh request OFF -> ON, both before the guard; restored.
        core_off = self.code.index("core_off = gpu_ppu_set(ppu, PPU_GPU_CORE, false);")
        core_on = self.code.index("(void)gpu_ppu_set(ppu, PPU_GPU_CORE, true);")
        self.assertLess(self.code.index("| GPU_CCU_BGR_GATE);"), core_off)
        self.assertLess(core_off, core_on)
        self.assertLess(core_on, self.code.index('gpu_ppu_dump(ppu, PPU_GPU_CORE, "GPU_CORE", "after the request");'))
        self.assertLess(core_on, core_guard)
        # Second try, vendor GPU glue: dynamic mode (PWPR = 0x100) after the OFF -> ON request, before the guard.
        self.assertRegex(self.code, r"#define PPU_DYNAMIC_EN\s+\(1u << 8\)")
        dynamic = self.code.index("wr32(ppu, PPU_GPU_CORE + PPU_PWPR, PPU_DYNAMIC_EN);")
        self.assertLess(core_on, dynamic)
        self.assertLess(dynamic, core_guard)
        second = re.search(r"if \(!gpu_ppu_on\(core_pwsr\)\) \{\s+set_core = true;\s+wr32\(ppu, PPU_GPU_CORE \+ PPU_PWPR, "
                           r"PPU_DYNAMIC_EN\);", self.code)
        self.assertIsNotNone(second)
        self.assertLess(core_on, second.start())
        # The helper as in the vendor driver: write, read back, poll the status (1000 x 10 us).
        self.assertRegex(self.code, r"wr32\(ppu, dom \+ PPU_PWPR, gpu_ppu_policy\(rd32\(ppu, dom \+ PPU_PWPR\), on\)\);\s+"
                                    r"\(void\)rd32\(ppu, dom \+ PPU_PWPR\);\s+"
                                    r"for \(int i = 0; i < 1000 && gpu_ppu_on\(rd32\(ppu, dom \+ PPU_PWSR\)\) != on; i\+\+\)")
        self.assertRegex(self.code, r"if \(set_core\) \{\s+wr32\(ppu, PPU_GPU_CORE \+ PPU_PWPR, core_pwpr0\);\s+\}\s+"
                                    r"wr32\(ccu, GPU_CCU_BGR, rd32\(ccu, GPU_CCU_BGR\) & ~GPU_CCU_BGR_GATE\);")
        # Restored afterwards, the power domain only if this probe switched it on.
        self.assertRegex(self.code, r"wr32\(ccu, GPU_CCU_BGR, bgr0\);\s+wr32\(ccu, GPU_CCU_CLK, clk0 \| GPU_CCU_CLK_UPD\);")
        self.assertRegex(self.code, r"if \(set_top\) \{\s+wr32\(ppu, PPU_PWPR, gpu_ppu_policy\(rd32\(ppu, PPU_PWPR\), false\)\)")
        self.assertIn("& ~GPU_CCU_AHB_GPU0", self.code)
        self.assertIn("& ~GPU_CCU_MBUS_GPU0", self.code)
        self.assertIn("& ~GPU_RCCU_PPU_GATE", self.code)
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
        self.assertIn("GPU_PPU_BASE = 0x07065000", tool)
        self.assertIn("GPU_PPU_SIZE = 0x2000", tool)
        self.assertIn('("ppu-reg", u64(GPU_PPU_BASE, GPU_PPU_SIZE))', tool)
        self.assertIn('("rccu-reg", u64(R_CCU_BASE, 0x1000))', tool)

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
