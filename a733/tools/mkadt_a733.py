#!/usr/bin/env python3
"""Create an early-boot Apple Device Tree for the Allwinner A733.

This is a *bring-up hypothesis*, not a working iOS ADT. It intentionally
includes only the boot CPU (Cortex-A76 MPIDR 0x600). The microSD controller
node used by bsd/dev/a733_sdmmc.c (a733/xnu-a733-sdmmc.patch, rd=sdroot0) is
opt-in with --sdmmc. The shim must hand off to that core with PSCI before
this tree is usable.
"""
import argparse
import hashlib
import os
import struct
from dataclasses import dataclass, field
from pathlib import Path

SOC_BASE = 0x02000000
GIC_DISTRIBUTOR = 0x03400000
GIC_REDISTRIBUTORS = 0x03460000
VIRTUAL_TIMER_INTID = 27
CNTFRQ = 24_000_000
BOOT_CPU_MPIDR = 0x600
SECOND_A76_MPIDR = 0x700

# XNU RAM: the top 2 GiB of the 4-GiB bank (0x40000000-0x13FFFFFFF). Below it stay
# BL31 (0x48000000), Stage0/payload (0x41000000-0x5xxxxxxx), the touch/Ethernet DMA
# windows (0x60000000) and the U-Boot HDMI framebuffer (0xBBF11000) the display engine
# keeps scanning. Stage0 checks the range against the live FDT before the hand-off.
# (Was 0x100000000 + 1 GiB until v19.)
XNU_RAM_BASE = 0xC0000000
XNU_RAM_SIZE = 0x80000000
FRAMEBUFFER = 0xBBF11000
FRAMEBUFFER_SIZE = 1024 * 600 * 4

# Orange Pi vendor DT (sun60iw2p1.dtsi): sdc0 = sdmmc@4020000,
# "allwinner,sunxi-mmc-v5p3x", GIC SPI 161; ccu@2002000 (ccu-sun60iw2.c:
# SMHC0 clock at +0xd00, bus gate/reset at +0xd0c). The XNU driver only
# reads the CCU.
SMHC0_BASE = 0x04020000
SMHC0_SIZE = 0x1000
SMHC0_SPI = 161
CCU_BASE = 0x02002000
CCU_SIZE = 0x2000

# USB1 host block (sun60iw2p1.dtsi: ehci1@4200000, ohci1@4200400, the
# sunxi glue/PHY registers at +0x800). bsd/dev/a733_usbtouch.c drives its
# OHCI for the HDMI display's USB touch screen. OHCI DMA is 32-bit and
# XNU's RAM starts at 4 GiB, so the driver gets a low-memory window that
# XNU never uses as RAM: above BL31 (0x48000000-0x49000000) and the boot
# payload (loaded at 0x52000000, dead after the jump), below the framebuffer.
# Platform power (bsd/dev/a733_power.c): R_TWI0 with the AXP8191/AXP515
# PMICs (power button), R_CCU (its gate), the CPU PLL block (read only).
R_TWI0_BASE = 0x07083000
R_CCU_BASE = 0x07010000
CPUPLL_BASE = 0x08870000
# cpufreq / thermal (ported vendor Linux): SID efuse (speed bin, THS
# calibration), the THS sensor block, the main CCU (THS / GPADC clocks).
SID_BASE = 0x03006000
THS_BASE = 0x02522000
# The six Cortex-A55 cores (vendor DT cpu@0..cpu@500), one core per Aff1.
# 0x000 is the core the board boots on: Stage0 starts the A76 from it and
# parks it in WFE, so CPU_ON answers ALREADY_ON (board test #10). Powering it
# off with PSCI CPU_OFF instead made every later CPU_ON hang inside the
# firmware (tests #11/#12). It is listed last: use cpus=7.
A55_MPIDRS = (0x100, 0x200, 0x300, 0x400, 0x500, 0x000)

USB1_BASE = 0x04200000
USB1_SIZE = 0x1000
USB_DMA_BASE = 0x60000000
USB_DMA_SIZE = 0x10000
# gmac0 (Synopsys DWMAC 5.20 + Allwinner sunxi-gmac-210 glue), board DT of the vendor Linux.
GMAC0_BASE = 0x04500000
GMAC0_SIZE = 0x8000
GMAC0_SYSCON = 0x04508000
PIO_BASE = 0x02000000
GPU_BASE = 0x01800000      # PowerVR BXM-4-64 MC1 (img,gpu), incl. the DVFS block at +0x80000
GPU_SIZE = 0x90000
GPU_PPU_BASE = 0x07065000  # PCK-600 PPU of GPU_TOP (domain 5); GPU_CORE's follows at +0x1000
GPU_PPU_SIZE = 0x2000
ETH_DMA_BASE = 0x60100000      # 32-bit DMA window after the USB one: descriptors + buffers
ETH_DMA_SIZE = 0x40000
ETH_PHY_ADDR = 1
ETH_TX_DELAY = 12              # aw,tx-delay / aw,rx-delay of the board DT
ETH_RX_DELAY = 10


def u32(*values: int) -> bytes:
    return struct.pack("<" + "I" * len(values), *values)


def u64(*values: int) -> bytes:
    return struct.pack("<" + "Q" * len(values), *values)


def cstr(value: str) -> bytes:
    return value.encode("ascii") + b"\0"


@dataclass
class Node:
    name: str
    props: list[tuple[str, bytes]] = field(default_factory=list)
    children: list["Node"] = field(default_factory=list)

    def serialize(self) -> bytes:
        props = [("name", cstr(self.name)), *self.props]
        out = bytearray(u32(len(props), len(self.children)))
        for name, value in props:
            if len(name.encode()) > 32:
                raise ValueError("ADT property name is longer than 32 bytes")
            out.extend(name.encode().ljust(32, b"\0"))
            out.extend(u32(len(value)))
            out.extend(value)
            out.extend(bytes((-len(value)) & 3))
        for child in self.children:
            out.extend(child.serialize())
        return bytes(out)


def read_product(path: Path) -> list[tuple[str, bytes]]:
    """
    /product properties of the real iPhone X (D22AP) device tree, which
    MobileGestalt uses for the device class and per-model artwork (SpringBoard
    aborted on the missing BoundingPathBitmap-1125x2436 asset without it,
    board test #5). The tree is an Apple artifact, kept out of git: extract
    Firmware/all_flash/DeviceTree.d22ap.im4p from the IPSW (tools/remotezip.py)
    and LZFSE-decode its payload. Drops iBoot placeholders (size bit 31, e.g.
    syscfg/...) and node bookkeeping, as upstream tools/mkadt.py does.
    """
    buf = path.read_bytes()

    def walk(off):
        nprops, nchildren = struct.unpack_from("<II", buf, off)
        off += 8
        props = []
        for _ in range(nprops):
            name = buf[off:off + 32].split(b"\0")[0].decode()
            size = struct.unpack_from("<I", buf, off + 32)[0]
            length = size & 0x7fffffff
            props.append((name, size >> 31, buf[off + 36:off + 36 + length]))
            off += 36 + ((length + 3) & ~3)
        children = []
        for _ in range(nchildren):
            child, off = walk(off)
            children.append(child)
        return (props, children), off

    (root_props, children), end = walk(0)
    if end != len(buf):
        raise ValueError(f"{path}: trailing data after the device tree")
    if not dict((n, v) for n, _, v in root_props).get("compatible", b"").startswith(b"D22AP\0"):
        raise ValueError(f"{path}: not the D22AP (iPhone X) device tree")
    for props, _ in children:
        if dict((n, v) for n, _, v in props).get("name") == b"product\0":
            return [(n, v) for n, flag, v in props if not flag and n not in ("name", "AAPL,phandle")]
    raise ValueError(f"{path}: no /product node")


def build(*, ios_display: bool = False, sdmmc: bool = False, a76_pair: bool = False,
          usb_touch: bool = False, a55: bool = False, power: bool = False, eth: bool = False, gpu: bool = False,
          activation: bool = False, product: list[tuple[str, bytes]] | None = None) -> Node:
    # Opt-in ONLY: never expose an iOS display nub to the legacy Qualcomm
    # AppleCLCD driver unless the A733 CPU scanout overlay is installed.
    chosen = Node("chosen", [
        ("dram-base", u64(XNU_RAM_BASE)),
        ("dram-size", u64(XNU_RAM_SIZE)),
        ("random-seed", os.urandom(64)),
        ("debug-enabled", u32(1)),
        ("display-scale", u32(3)),
        ("firmware-version", cstr("ios-a733-stage0")),
        ("system-firmware-version", cstr("ios-a733-stage0")),
        ("boot-manifest-hash", hashlib.sha384(b"A733 experimental boot").digest()),
        ("crypto-hash-method", cstr("sha2-384")),
        ("unique-chip-id", u64(0x4137330000000001)),
        ("chip-id", u32(0x8015)),
        # Upstream tools/mkadt.py: security status of a dev-fused, undemoted
        # board (0, 0, 1, 1); MobileGestalt reads it from /chosen and
        # mobileactivationd then takes its native "Hactivation" branch
        # (Activated without an activation record, no SEP, no baseband).
        *([("certificate-production-status", u32(0)),
           ("effective-production-status-ap", u32(0)),
           ("certificate-security-mode", u32(1)),
           ("effective-security-mode-sep", u32(1))] if activation else []),
    ], [
        Node("memory-map"),
        Node("asmb", [("lp-sip0", u64(0x6F)), ("lp-sip1", u32(1))]),
    ])

    cpu = Node("cpu0", [
        ("device_type", cstr("cpu")),
        ("compatible", cstr("arm,cortex-a76") + cstr("ARM,v8")),
        ("reg", u32(BOOT_CPU_MPIDR)),
        ("cpu-id", u32(0)),
        ("cluster-id", u32(0)),
        ("cluster-type", u32(0)),
        ("die-cluster-id", u32(0)),
        ("cluster-core-id", u32(0)),
        ("state", cstr("running")),
        ("timebase-frequency", u32(CNTFRQ)),
        ("fixed-frequency", u32(CNTFRQ)),
        ("peripheral-frequency", u32(CNTFRQ)),
        ("clock-frequency", u32(2_000_000_000)),
    ])
    cpu_nodes = [cpu]
    if a76_pair:
        # Second Cortex-A76 (vendor DT cpu@700). XNU only uses it with boot-arg
        # cpus=2 (SweetCPU starts it with PSCI CPU_ON); with cpus=1 the node is
        # ignored. Same cluster as cpu0 (no HAS_CLUSTER on this target).
        cpu_nodes.append(Node("cpu1", [
            ("device_type", cstr("cpu")),
            ("compatible", cstr("arm,cortex-a76") + cstr("ARM,v8")),
            ("reg", u32(SECOND_A76_MPIDR)),
            ("cpu-id", u32(1)),
            ("cluster-id", u32(0)),
            ("cluster-type", u32(0)),
            ("die-cluster-id", u32(0)),
            ("cluster-core-id", u32(1)),
            ("state", cstr("waiting")),
            ("timebase-frequency", u32(CNTFRQ)),
            ("fixed-frequency", u32(CNTFRQ)),
            ("peripheral-frequency", u32(CNTFRQ)),
            ("clock-frequency", u32(2_000_000_000)),
        ]))
    if a55:
        # After both A76s, so cpus=N takes the A76s first (cpus=4: 2 A76 +
        # 2 A55). One XNU cluster for all eight (MAX_CPU_CLUSTERS 1 on SWEET,
        # no AMP scheduler); SweetCPU accepts MPIDR 0x000-0x700.
        if not a76_pair:
            raise ValueError("--a55 needs --a76-pair (the A76s come first)")
        for i, mpidr in enumerate(A55_MPIDRS):
            cpu_nodes.append(Node(f"cpu{2 + i}", [
                ("device_type", cstr("cpu")),
                # SweetCPU's personality is IONameMatch 'arm,cortex-a76'
                # (KernelConfigTables.cpp); without that entry IOKit never
                # matches the A55 nubs (board test #9: "cpu=2..7 NOT
                # registered (IOKit matching timeout)"). SweetCPU tells the
                # core type from the MPIDR.
                ("compatible", cstr("arm,cortex-a55") + cstr("arm,cortex-a76") + cstr("ARM,v8")),
                ("reg", u32(mpidr)),
                ("cpu-id", u32(2 + i)),
                ("cluster-id", u32(0)),
                ("cluster-type", u32(0)),
                ("die-cluster-id", u32(0)),
                ("cluster-core-id", u32(2 + i)),
                ("state", cstr("waiting")),
                ("timebase-frequency", u32(CNTFRQ)),
                ("fixed-frequency", u32(CNTFRQ)),
                ("peripheral-frequency", u32(CNTFRQ)),
                ("clock-frequency", u32(1_800_000_000)),
            ]))
    cpus = Node("cpus", [
        ("#address-cells", u32(1)),
        ("#size-cells", u32(0)),
    ], cpu_nodes)

    gic = Node("gic", [
        ("compatible", cstr("arm,gic-v3")),
        ("interrupt-controller", b""),
        ("virtual-timer-intid", u32(VIRTUAL_TIMER_INTID)),
        ("reg", u64(GIC_DISTRIBUTOR - SOC_BASE, 0x10000,
                    GIC_REDISTRIBUTORS - SOC_BASE, 0x100000)),
    ])
    display_children = [gic]
    if ios_display:
        # IOSurface/IOMobileFramebuffer APIs remain Apple's real userland ABI.
        # 'sweet,display' matches AppleCLCD's built-in IOKit personality.
        # Actual pixels are presented via A733's existing HDMI framebuffer,
        # never Qualcomm MDP/DSI register space.
        display_children.append(Node("disp0", [
            ("device_type", cstr("display-subsystem")),
            ("compatible", cstr("sweet,display")),
            ("canvas-width", u32(1125)),
            ("canvas-height", u32(2436)),
        ]))
    arm_io = Node("arm-io", [
        ("device_type", cstr("sweet-io")),
        ("compatible", cstr("sweet-io") + cstr("arm-io")),
        ("#address-cells", u32(2)),
        ("#size-cells", u32(2)),
        ("ranges", u64(0, SOC_BASE, 0x100000000 - SOC_BASE)),
    ], display_children)

    # With ios_display=False the v19 device tree remains unchanged.
    # With ios_display=True the new A733 display adapter must be built into
    # XNU, otherwise the upstream AppleCLCD would access Qualcomm MMIO.

    extra = []
    if sdmmc:
        # Absolute physical addresses, like /sweet-ufs: the driver maps
        # "reg" and "ccu-reg" itself with ml_io_map(). NO "interrupts": the
        # driver polls, and IOKit would walk up to the root looking for an
        # interrupt controller and loop forever in IODTMapOneInterrupt
        # ("unexpected IODeviceTreeSupport.cpp:579", board test 2026-10-22).
        extra.append(Node("a733-sdmmc", [
            ("compatible", cstr("allwinner,sunxi-mmc-v5p3x")),
            ("reg", u64(SMHC0_BASE, SMHC0_SIZE)),
            ("ccu-reg", u64(CCU_BASE, CCU_SIZE)),
            ("gic-spi", u32(SMHC0_SPI)),       # informational only
            ("bus-width", u32(4)),
        ]))
    if power:
        extra.append(Node("a733-power", [
            ("compatible", cstr("allwinner,sun60iw2-power")),
            ("twi-reg", u64(R_TWI0_BASE, 0x400)),
            ("rccu-reg", u64(R_CCU_BASE, 0x400)),
            ("cpupll-reg", u64(CPUPLL_BASE, 0x4000)),
            ("sid-reg", u64(SID_BASE, 0x1000)),
            ("ths-reg", u64(THS_BASE, 0x500)),
            ("ccu-reg", u64(CCU_BASE, CCU_SIZE)),
        ]))
    if usb_touch:
        # Polled too: no "interrupts" for the same reason as /a733-sdmmc.
        extra.append(Node("a733-usb", [
            ("compatible", cstr("allwinner,sunxi-ohci")),
            ("reg", u64(USB1_BASE, USB1_SIZE)),
            ("ccu-reg", u64(CCU_BASE, CCU_SIZE)),
            ("dma-reg", u64(USB_DMA_BASE, USB_DMA_SIZE)),
        ]))
    if gpu:
        # GPU ID probe only (a733_gpu.c); no "interrupts" (see /a733-sdmmc).
        extra.append(Node("a733-gpu", [
            ("compatible", cstr("img,gpu")),
            ("reg", u64(GPU_BASE, GPU_SIZE)),
            ("ccu-reg", u64(CCU_BASE, CCU_SIZE)),
            ("ppu-reg", u64(GPU_PPU_BASE, GPU_PPU_SIZE)),
            ("rccu-reg", u64(R_CCU_BASE, 0x1000)),
        ]))
    if eth:
        # Polled, no "interrupts" (see /a733-sdmmc).
        extra.append(Node("a733-eth", [
            ("compatible", cstr("allwinner,sunxi-gmac-210") + cstr("snps,dwmac-5.20")),
            ("reg", u64(GMAC0_BASE, GMAC0_SIZE)),
            ("syscon-reg", u64(GMAC0_SYSCON, 0x1000)),
            ("ccu-reg", u64(CCU_BASE, CCU_SIZE)),
            ("pio-reg", u64(PIO_BASE, 0x1000)),
            ("sid-reg", u64(SID_BASE, 0x1000)),
            ("dma-reg", u64(ETH_DMA_BASE, ETH_DMA_SIZE)),
            ("phy-addr", u32(ETH_PHY_ADDR)),
            ("tx-delay", u32(ETH_TX_DELAY)),
            ("rx-delay", u32(ETH_RX_DELAY)),
        ]))

    return Node("device-tree", [
        ("compatible", cstr("D22AP") + cstr("iPhone10,3") +
         cstr("allwinner,a733") + cstr("AppleARM")),
        ("model", cstr("iPhone10,3")),
        ("target-type", cstr("D22")),
        ("target-sub-type", cstr("D22AP")),
        ("manufacturer", cstr("Apple Inc.")),
        ("#address-cells", u32(2)),
        ("#size-cells", u32(2)),
    ], [
        chosen,
        Node("defaults", [("no-effaceable-storage", u32(1))]),
        cpus,
        arm_io,
        Node("sweet-fbcon", [
            ("reg", u64(FRAMEBUFFER, FRAMEBUFFER_SIZE)),
            ("width", u32(1024)),
            ("height", u32(600)),
            ("stride", u32(4096)),
        ]),
        Node("buttons", [
            ("home-button-type", u32(2)),
            ("opposed-power-vol-buttons", u32(1)),
        ]),
        *extra,
        *([Node("product", product)] if product else []),
    ])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--ios-display", action="store_true",
                        help="opt in to experimental AppleCLCD A733 HDMI path")
    parser.add_argument("--product-adt", type=Path,
                        help="real D22AP device tree (LZFSE-decoded DeviceTree.d22ap.im4p): copy its /product")
    parser.add_argument("--a76-pair", action="store_true",
                        help="add the second Cortex-A76 (MPIDR 0x700); used only with boot-arg cpus=2")
    parser.add_argument("--sdmmc", action="store_true",
                        help="add /a733-sdmmc for the SMHC0 microSD root driver (rd=sdroot0)")
    parser.add_argument("--a55", action="store_true",
                        help="add the six Cortex-A55 cores after the A76 pair (cpus=3..8 to use)")
    parser.add_argument("--power", action="store_true",
                        help="add /a733-power: power button on the PMIC, PSCI power-off, CPU clock report")
    parser.add_argument("--activation", action="store_true",
                        help="/chosen security status of a dev-fused board (upstream Hactivation, Setup skip)")
    parser.add_argument("--usb-touch", action="store_true",
                        help="add /a733-usb for the USB1 OHCI touch screen driver")
    parser.add_argument("--gpu", action="store_true",
                        help="add /a733-gpu for the PowerVR ID probe (power on, read BVNC, power off)")
    parser.add_argument("--eth", action="store_true",
                        help="add /a733-eth for the gmac0 Ethernet driver (polled, kernel DHCP)")
    args = parser.parse_args()
    product = read_product(args.product_adt) if args.product_adt else None
    data = build(ios_display=args.ios_display, sdmmc=args.sdmmc, a76_pair=args.a76_pair,
                 usb_touch=args.usb_touch, a55=args.a55, power=args.power, eth=args.eth, gpu=args.gpu,
                 activation=args.activation, product=product).serialize()
    args.output.write_bytes(data)
    print(f"A733 early ADT: {len(data)} bytes -> {args.output}")
    print("MPIDR 0x600 / GICD 0x03400000 / GICR 0x03460000 / vtimer 27")
    print("iOS AppleCLCD display nub:", "ENABLED (A733 overlay required)" if args.ios_display else "OFF (v19 safe)")
    print("/product (iPhone X):", f"{len(product)} properties from {args.product_adt}" if product else "OFF")
    print("Second Cortex-A76 (0x700):", "IN ADT (cpus=2 to use)" if args.a76_pair else "OFF")
    print("microSD SMHC0 node:", "ENABLED (/a733-sdmmc, rd=sdroot0)" if args.sdmmc else "OFF")
    print("Cortex-A55 x6:", "IN ADT (cpus=3..8 to use)" if args.a55 else "OFF")
    print("Activation security status in /chosen:", "ON (Hactivation)" if args.activation else "OFF")
    print("Power button / PSCI off node:", "ENABLED (/a733-power)" if args.power else "OFF")
    print("USB1 touch screen node:", "ENABLED (/a733-usb)" if args.usb_touch else "OFF")
    print("Ethernet gmac0 node:", "ENABLED (/a733-eth)" if args.eth else "OFF")
    print("GPU probe node:", "ENABLED (/a733-gpu)" if args.gpu else "OFF")
    print("EXPERIMENTAL: A76 PSCI verified; A733 XNU source rebuild still required")


if __name__ == "__main__":
    main()
