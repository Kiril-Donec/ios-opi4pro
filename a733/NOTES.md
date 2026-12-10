# A733 development handoff — 2026-10-19

Target: Orange Pi 4 Pro (Allwinner A733, 2×Cortex-A76 + 6×Cortex-A55, 4 GiB RAM).

## Confirmed on physical board

- Stage0 phone-shaped portrait HDMI diagnostic screen displayed.
- U-Boot/PSCI `CPU_ON` entered one Cortex-A76, MPIDR `0x600`, and reported MMFR0 `0x0000000000101122`.

## Automated validation on GitHub

- Commit `a8729bc72595ffd12bcfe4cbd48da133896ce096` includes 20 upstream updates and the first A733 source overlay.
- Linux Stage0 Actions run [39293622912](https://github.com/Kiril-Donec/ios-opi4pro/actions/runs/39293622912): **SUCCESS** (cross-compile and host tests).
- macOS XNU Actions run [39293623008](https://github.com/Kiril-Donec/ios-opi4pro/actions/runs/39293623008): **SUCCESS** (XNU compilation, artifacts, static `audit_a733_macho.py`).
- This validates a compiled A733 first-boot Mach-O, **NOT** its ability to execute on Orange Pi hardware.

## NOT confirmed

- No completed XNU bootstrap, kernel scheduler start, or iOS userland on A733.
- GIC timer, storage, IOKit framebuffer, touch and Wi-Fi remain unverified.
- A Qualcomm Xiaomi kernel packed into a payload is NOT adapted and must not be flashed.

## Current source and plans

- `a733/` preserves the verified Stage0 v3 code and the experimental v4 source.
- `a733/xnu-a733-firstboot.patch`: five guarded XNU source changes for MPIDR, A733 identity and early HDMI. It is a preliminary overlay, **not** a full platform port.
- The HDMI mapping at `0xBBF11000` crosses a 32-MiB mapping boundary; the initial XNU console is deliberately restricted to **1024×224** until the full driver exists.
- A733 macOS CI applies the overlay after upstream XNU patches; the final Mach-O must pass `a733/tools/audit_a733_macho.py`.
- Upstream patch series through `0126` has Xiaomi SM6225 modem/Wi-Fi code. `modem=1` and `wifi=1` must remain disabled for A733.
- XNU first execution/panic visible on HDMI is the next milestone; there is no flash-ready candidate yet.

See `a733/V4-XNU.md` for address bounds and safety assumptions. Do not risk the user's sole boot card.

## Successful A733 packaging CI

- `A733XNU1` is a board-tagged payload format, rejected by old Stage0 and rejecting legacy Xiaomi payloads in new Stage0.
- `a733/tools/package_xnu_a733.py` statically audits the Mach-O before it packs the board-tagged payload.
- XNU CI now adds `package-a733`: Linux Stage0 build, complete A733 payload and the actual Stage0 validator. The artifact is **not approved for flashing** until physical memory/boot protocol questions are resolved.

## One-shot test artifact ready (still no hardware XNU execution)

- Commit `e4054fecc069aea6ef07902b2b0e72724d286160` passed both macOS
  XNU build/static audit and Linux Stage0 + real payload validation:
  [run 39298193231](https://github.com/Kiril-Donec/ios-opi4pro/actions/runs/39298193231).
- The next bundle build also includes a compiled
  `a733-xnu-one-shot.scr` alongside `stage0.uimg`, `a733-xnu.payload` and
  the ADT. Script filenames match these exact binaries.
- All existing U-Boot/SD autostart files must stay untouched. The owner has
  only **one** SD card: first confirm `mmc 0:1`, existing device tree and
  interactive U-Boot access. Never flash or overwrite `boot.scr`.
- The static vendor DTB previously reported only 512 MiB; whether U-Boot's
  `bootm` FDT fixup exposes usable A733 high DRAM needs a **board
  observation**, not guesswork. Stage0 will refuse unsafe RAM.
- Follow [TEST-XNU-RU.md](TEST-XNU-RU.md) for the supervised one-shot
  procedure. No claim that real XNU has booted.

- Final **bundle with compiled U-Boot `.scr` passed all CI jobs** on
  [run 39299998464](https://github.com/Kiril-Donec/ios-opi4pro/actions/runs/39299998464),
  commit `3b6131f46785561351a16f77b88e47bc4acc4bef`. Artifact ID
  `12211572340`, `a733-firstboot-EXPERIMENTAL-no-flash` (14-day retention).
  Stage0 source tests, macOS XNU compile/audit, Linux packer/validator and
  `mkimage -l` all passed. Physical XNU execution still unverified.

## Real-board AutoBoot v2 diagnostic and hex fix (2026-10-19)

- The owner flashed a 64-MiB experimental auto-SD image based on the v59
  bootloader. U-Boot on the **physical Orange Pi 4 Pro** displayed:
  `V4 SHIM LOADED` (17000 bytes), `FDT LOADED` (626816 bytes),
  `XNU PAYLOAD LOADED` (17159328 bytes), then
  `Sorry, I could not convert "...d4a0>"` and
  `EXPERIMENTAL BOOT STOPPED`.
- This is **not an XNU crash**. U-Boot's FDT integer parser rejected the bare
  hex output from `setexpr` within an `<...>` cell list. The script now
  explicitly prefixes `0x` for both ${filesize} in arithmetic and
  ${a733_end} in the FDT cell value. A new auto-SD candidate is built with
  this fix, but its physical XNU handoff is still untested.
- The SD/U-Boot/ext4 and artifact paths are confirmed operational. Next
  photo should reveal whether the patched FDT property passes and whether
  Stage0 reaches its A76/XNU diagnostic.

## Physical AutoBoot v3: first XNU code execution (2026-10-19)

- The board displayed the Stage0 portrait HDMI page and `XNU: JUMP`; on the same HDMI display, XNU's early unrotated exception console printed the full AArch64 register dump.
- The photographed values include `PC=0xfffffe00074a925c`, `ESR=0x96000006`, `FAR=0x220`, `x0=0`. Symbolication against the **exact macOS CI kernel artifact** from run `39299998464` locates `PC` in `_current_percpu_base + 0xC`: a load from `current_thread()->machine.pcpu_data_base`, with a null current-thread pointer. This could be either the primary failure or a second fault during early exception handling.
- **XNU instruction execution is now demonstrated, but XNU has not successfully bootstrapped.** This is not an iOS userland boot.
- AutoBoot v4 keeps the working loader and adjusts only XNU's console renderer to show 24 compact lines instead of 12 within the same safe 1024x224 HDMI scanout. Kernel compile and payload packaging passed on [XNU run 39317422418](https://github.com/Kiril-Donec/ios-opi4pro/actions/runs/39317422418); Stage0 tests passed on [run 39317422221](https://github.com/Kiril-Donec/ios-opi4pro/actions/runs/39317422221). Physical v4 still untested.

## Physical v14: successful userspace syscall round-trip (2026-10-20)

- macOS XNU, static PID1, and 8-MiB populated HFSX root compiled and packed on [CI run 39431933051](https://github.com/Kiril-Donec/ios-opi4pro/actions/runs/39431933051), commit `96767d3`.
- Real board HDMI photographs confirm BSD initialization, `hfs: mounted A733PID1 on device b(1, 0)`, and `execve returned errno=0 for /sbin/launchd` (our test binary, **not** Apple's launchd).
- Logs show `syscall enter 20`, `AFTER_SY_CALL syscall=20 errno=0`, `AFTER_AUDIT_EXIT syscall=20`, `syscall exit 20 errno=0 result=1`, then `syscall enter 5`. This **proves a getpid userspace → kernel → userspace round-trip** on the board.
- `open` syscall 5 prints `BEFORE_AUDIT_ENTER` and `BEFORE_SY_CALL` but not `AFTER_SY_CALL`. The stall is in the handler path; `__pthread_testcancel`, allocation, vnode lookup and devfs are not yet distinguished. One A76 core remains enabled. SMP is deferred.
- v15 source adds PID1-only tracepoints through `open`, `openat_internal`, `open1`, `vn_open_auth`, and `namei`, plus a read-only test open of the HFS+ `/sbin/launchd` before `/dev/console`. [CI run 39464210361](https://github.com/Kiril-Donec/ios-opi4pro/actions/runs/39464210361) passed the complete kernel/userspace/payload pipeline. An offline-verified 64-MiB SD IMG was assembled by replacing only the payload in a copy of v14 (SHA-256 `975ad79943b246ddbcbeeee9f574fa33c4cf8a9e433a772eac104353666ecdd5`); **v15 still needs a real-board test**. Preserve the known-working v14 ZIP and the existing SD/U-Boot layout.

## microSD root driver source (2026-10-22, NOT board-tested)

- `a733/xnu-a733-sdmmc.patch` (CI `9999m`): `bsd/dev/a733_sdmmc.c`, read-only polled PIO for SMHC0
  `0x04020000` ("allwinner,sunxi-mmc-v5p3x" per the Orange Pi vendor DT), CCU `0x02002000` read only
  (SMHC0 clock `+0xd00`, BGR `+0xd0c`). Re-identifies the card, CMD17/CMD18, MBR/GPT partition 2 with an
  HFS+ header check, `rd=sdroot0`. Details, expected HDMI lines and the planned card layout:
  [SDMMC-ROOT-RU.md](SDMMC-ROOT-RU.md).
- `mkadt_a733.py --sdmmc` adds `/a733-sdmmc`; `package_xnu_a733.py --sdroot` adds
  `rd=sdroot0 unentitled_ios_sim_launch=1` and refuses RAM disk, `rootrw=1`, missing `cpus=1`, or a
  cmdline that mkpayload would truncate.
- Host checks only: helper/unit tests (gcc + clang), kernel-part `-fsyntax-only -Werror` against
  XNU-signature stubs, `git apply --check` on the exact CI tree. The macOS workflow refuses a kernel
  without the `A733 SD: sdroot0 ready, read-only PIO` marker. v22 (`rd=md0`) is unchanged for rollback.
- Real XNU build with the driver: CI run 39674728308 SUCCESS (commit dfb6b21; the first run 39673536036
  failed on broken `\n` escapes in the IOFindBSDRoot hook, fixed). Branch renamed `topaz` -> `opi4pro`.
- Console log to the card: all console output (ring from boot) is written to a contiguous `A733LOG.TXT`
  on a FAT32 partition every 5 s and twice during a panic; the only write path is bounded to that file.
  PC tool `a733/tools/a733_sdlog.py` (prepare/show/clear). `a733sdlog=1` enables it with `rd=md0` too.
  FAT lookup verified on real mkfs.fat/mtools images; card writes NOT verified on the board.
- Card layout tool `a733/tools/a733_sdcard_layout.py` (plan/apply/write-ios/restore-mbr, Windows, admin):
  keeps MBR (boot loader at sector 16 forbids GPT) and partition 1 (0x80/0x83, sector 65536, **32 MiB**,
  not 64 MiB as written earlier); adds slot 2 HFS+ 0xAF at 196608 (16 GiB) and slot 3 FAT32 0x0C at
  33751040 (256 MiB) with a contiguous 64 MiB A733LOG.TXT; changes only bytes 462-493 of sector 0.
  Tested on a sparse full-card image (sfdisk, fsck.fat, mtools, the driver's FAT lookup) and in dry
  run against the real Disk 1.
- **2026-10-22 10:06, real card laid out by the owner** (`apply`, Disk 1): backup
  `card1-first64MiB-before-sdlayout-20261022-100638.bin` (sha256 e29744f3...addcd, kept locally, not in git);
  Windows now lists partition 2 (offset 96 MiB, 16 GiB, MbrType 175 = 0xAF) and partition 3 (E:, FAT32,
  label A733LOG, Healthy) with `A733LOG.TXT` 67108864 bytes, first line "prepared ... not written yet".
  Partition 1 (D:, 32 MiB) unchanged. iOS image not yet written; board not yet booted with this card.
- **2026-10-22, iOS root written by the owner** (`write-ios`, Disk 1): `ios16-gui-first.img` (16 GiB) in
  partition 2, read-back sha256 4b44e310...906fd.
- Partition 1 of the real card (read from the 10:06 backup, sectors 65536-131071, sha256 a5c418d3...b001)
  is **not** an XNU card: it autostarts **UEFI v59.2** (`/boot.scr` -> `/uefi_stage0.uimg`, 8 MiB), with no
  `/ios-a733`. Booting it does not run the sdroot kernel.
- New tool `a733/tools/a733_bootpart.py` (+ `tests/test_bootpart.py`, 10 tests, WSL Debian):
  `build` edits a copy of partition 1 with debugfs (adds `/ios-a733/stage0.uimg` and `a733-xnu.payload`,
  keeps the UEFI script as `/boot-uefi-v59.scr|.cmd`, installs `tools/sd-boot-xnu-sdroot.cmd` = the
  hardware-proven v22 script with new labels), reads every file back, `e2fsck -fn`; `write` (Windows admin)
  rewrites only partition 1 and only if the card's current partition 1 hashes to `--expect-current`.
- Prepared image `part1-sdroot.img` (local, not in git): sha256 26a5b6c6...1726; payload = CI run
  39738424472 (commit a59ab73) artifact `a733-SDROOT-EXPERIMENTAL-readonly-PIO`, sha256 eccb3d03...bd03;
  stage0 = v22's hardware-proven `stage0.uimg` (sha256 40605aeb...3ef3; stage0 sources unchanged since
  7f0ad30). `uefi_stage0.uimg` and the DTB are byte-identical to the card. **Not yet written to the card.**
- **2026-10-22 11:05, partition 1 switched to XNU sdroot on the real card** (`a733_bootpart.py write`,
  Disk 1, owner confirmed): wrote `part1-sdroot.img` (sha256 26a5b6c6...1726), read-back verified, exit 0.
  The replaced UEFI v59.2 partition is saved as `card1-part1-before-bootpart-20261022-110505.bin`
  (sha256 a5c418d3...b001, local). The card now holds: partition 1 = v22 stage0 + sdroot payload
  (CI 39738424472), partition 2 = iOS 16 root, partition 3 = A733LOG.TXT. **Board not yet booted.**
- **2026-10-22 board test #1 of the sdroot card (photos):** U-Boot loaded `stage0.uimg`, the DTB and the
  17101568-byte payload ("A733 SDROOT: bootm handoff to Cortex-A76"), Stage0 drew its screen and
  "XNU: INSTALLING KERNEL / HIGH RAM 0x100000000", then XNU printed `unexpected
  ../xnu/iokit/Kernel/IODeviceTreeSupport.cpp:579` forever. Cause: `/a733-sdmmc` had `interrupts = 161`
  with no interrupt controller on the parent path (root), so `IODTMapOneInterrupt` never terminates.
  The SD driver never ran (log file untouched). Fix: the node has no `interrupts` (informational `gic-spi`),
  `tests/test_adt.py` now requires an interrupt controller for every `interrupts` property.
- Repacked locally from the same CI kernel (run 39738424472, kernel sha256 e048b718...255f): the old ADT
  reproduces the card payload byte for byte (eccb3d03...bd03); the fixed ADT gives payload 2bd3a5aa...4128
  (differs only inside the ADT: the renamed property and the per-build random-seed). New partition 1 image
  `card1-part1-sdroot-v2-noirq-20261022.img` sha256 93309c82...58f1 (same boot.cmd, stage0 and UEFI files).
- **2026-10-22 11:17, v2 partition 1 written to the real card** (`a733_bootpart.py write`, owner
  confirmed): 93309c82...58f1, read-back verified; previous (v1, 26a5b6c6...) saved locally. Board test #2 pending.
- **2026-10-22 board test #2 (photos): the microSD driver works on the real board.** SMHC0 version
  0x2050530, module clock 100 MHz (CCU SMHC0_CLK 0x81000003), identification div 125, transfer div 2;
  OCR 0xc0ff8000 SDHC/SDXC, CID manufacturer 0x02 "SE064" rev 9.0, 59024 MiB, 4-bit bus;
  `A733 LOG: console saved to A733LOG.TXT on partition 3`; partition 2 found, `HFSX volume v5,
  4194304 x 4096 bytes, cleanly unmounted, journaled`; `sdroot0 ready`; `BSD root: sdroot0`.
  Then vfs_mountroot failed in a loop: `hfs: Initializing the journal (joffset 0x82000 sz 0x800000)`,
  journal header write -> `A733 SD: I/O error 30` (EROFS, read-only driver) -> hfs_mountfs 22 ->
  `cannot mount root, errno = 19`. Cause: the image's lastMountedVersion is 'H+Lx' (last mounted by
  Linux), so HFS runs hfs_late_journal_init, which for MNT_ROOTFS skips the read-only journal_is_clean
  path and recreates the journal. Fix without a kernel rebuild: `a733_sdcard_layout.py hfs-journal off`
  clears kHFSVolumeJournaledBit (attributes 0x80002100 -> 0x80000100) in both volume headers.
- The card's own A733LOG.TXT from test #2 (41748 bytes, 37 mount attempts) was read on the PC:
  **SD writes (CMD24/25, log file only) work on the real board.**
- **2026-10-22 11:53, `hfs-journal off` on the real card** (owner confirmed): sectors 196610 and 33751038,
  attributes 0x80002100 -> 0x80000100, read-back verified, old headers saved locally. Board test #3 pending.
- **2026-10-22 board test #3 (log read from the card, 16769 bytes): the iOS 16 root mounts and Apple
  launchd runs.** `hfs: mounted iOSRoot on device b(1, 0)`, `exec launchd`, libignition
  ("hello from launchd.1"; preboot lookup failed 25, continued), the dyld shared cache segments map
  (`not in trust cache` notices only), `com.apple.xpc.launchd ... Darwin Bootstrapper Version 7.0.0`,
  `entering ondemand mode`, boot task fsck skipped, then mount-phase-1: `mount_hfs: Read-only file
  system`, `mount: / failed with 1`, bindfs lookup of /private/preboot/<hash>/usr/standalone/firmware
  failed (2), `pid 3 exited ... exit 1`. The root must be writable.
- Driver: root writes with boot-arg `sdrw=1` (`sd_write_root`, bounded to partition 2 and never over the
  log file; all CMD24/25 still go through `sd_write_sectors`, which also refuses sector 0).
  `package_xnu_a733.py --sdroot --sdrw` adds `sdrw=1 rootrw=1`; CI packs the sdroot payload that way.
- **2026-10-22 14:49, partition 1 v3 (writable root) on the real card** (owner confirmed): CI run
  39771632443 (commit afd11f8, kernel sha256 6fda4d2d...f790, payload 2dd5f990...2896 with
  `sdrw=1 rootrw=1`, ADT without `interrupts`), v22 stage0 40605aeb...; image 8491aa0b...eab1,
  read-back verified; previous v2 (93309c82...) saved locally. Board test #4 pending.
- **2026-10-22 board test #4 (photo): the writable root works and launchd runs its boot tasks**
  (`prng_seedctl`: Doing boot task ...), then `launchd_cache_loader[22]`: `abort: Unable to find AMFI`
  -> launchd panic `exited -- exit reason namespace 7 subcode 0x1`. Same wall as upstream ios-sweet
  (root NOTES.md, boot 0038e/0039u): `launchd_unsecure_cache=1` skips the launchd.plist signature and
  AMFI checks and lets all boot tasks pass. The screen was flooded by the v14-v17 PID 1 kprintf traces.
- `package_xnu_a733.py --sdroot --sdrw` now also adds the upstream userland boot-args
  `launchd_unsecure_cache=1 ignition_level=1 wdt_test=no_user_checkin wdt=-1` and drops
  `-enable_kprintf_spam` (printf, A733 lines, launchd output and the card log are unaffected).
  Repacked locally from the CI 39771632443 kernel/ADT: the CI cmdline reproduces its payload
  byte for byte (2dd5f990...); the new payload 91c1fa88...92e6 differs only in the cmdline field.
  Partition 1 v4 `card1-part1-sdroot-v4-userland-20261022.img` sha256 b708f443...0ba5.
- Test #4 card log (39084 bytes, `ref` copy local): boot tasks mount-phase-1/2 (bindfs preboot/firmware
  and /private/var/hardware lookups fail, error 2, non-fatal), data-protection (seputil),
  finish-obliteration, detect-installed-roots, commit-boot-mode, restore-datapartition,
  init-with-data-volume, MSUEarlyBootTask, fips, keybag (keybagd), usermanagerd, dirs_cleaner,
  xpcroleaccountd, init_featureflags, auearlyboot, tzinit, finish-restore, finish-demo-restore,
  sysstatuscheck, prng_seedctl, then launchd_cache_loader ("Using default cache paths") -> AMFI abort.
- **2026-10-22 15:30, partition 1 v4 written to the real card** (owner confirmed): b708f443...0ba5,
  read-back verified; previous v3 (8491aa0b...) saved locally. Board test #5 pending.
- **2026-10-22 board test #5 (photos, still booting): iOS daemons run and the first real iOS frame shows.**
  With `launchd_unsecure_cache=1` launchd starts LaunchDaemons: lockdownd, configd, IOMFB_FDR_Loader,
  UserEventAgent, **backboardd**, locationd, runningboardd, powerd, tccd, identityservicesd, ... and the
  owner saw the **Apple logo on HDMI** (first iOS frame through AppleCLCD/IOSurface -> CPU path).
  Root writes work: `A733 SD: 640 MiB read from / 36 MiB written to the card, 0 retried errors`.
  Problems: console text painted over the iOS frame (fbcon draws directly into the scanned framebuffer and
  clears whole rows) and wrapped to the top instead of scrolling.
- `a733/xnu-a733-console-graphics.patch` (CI 9999n): the fbcon keeps a text copy and scrolls (newest line at
  the bottom); after the first real iOS frame (`a733_fbcon_graphics_frame` from a733_cpu_present) text is no
  longer drawn into the frame, only the 8-line log band is composited over its bottom from saved frame pixels
  (no damage, no accumulated darkening); a panic redraws the full text console; `a733fb_console=1` keeps the
  old full console over graphics. Host test `tests/test_console_graphics_patch.py` rebuilds the patched
  console code: scroll order, frame untouched above the band, band = darkened frame + text, panic text.
- **SD speed (driver):** the vendor v5p3x driver runs SDR modes with module clock = 2 x card clock and
  internal divider 0, so the card clock is module/2 (div 0) or module/(4 div). With the U-Boot module
  clock of 100 MHz the old transfer divider 2 gave only **12.5 MHz**. Now: identification div 63
  (397 kHz), Default Speed div 1 (25 MHz), then **High Speed** (CMD6 query/switch group 1 function 1,
  52M-table phases: cmd+data drive 180, sample phase 1) at div 0 = **50 MHz**, kept only if sector 0 reads
  back identical; any failure returns to 25 MHz. `sdhs=0` stays at Default Speed.
- **Second Cortex-A76:** `xnu-a733-smp-a76.patch` (9999o) lets SweetCPU accept MPIDR 0x700 (boot stays 0x600);
  `mkadt_a733.py --a76-pair` adds cpu1 (0x700, state "waiting", same cluster); XNU only uses it with
  `cpus=2` (`package_xnu_a733.py --cpus 2`, refused without the pair ADT). CI packs both
  `a733-xnu-sdroot.payload` (cpus=1) and `a733-xnu-sdroot-2cpu.payload` (cpus=2).
- **2026-10-22 board test #5 card log (2.45 MB, local copy):** backboardd never crashes; SpringBoard ran 57
  times and all 56 crashes are the same abort: `NSInternalInconsistencyException 'Failed to load bounding path
  bitmap data from the asset manager for asset name: BoundingPathBitmap-1125x2436-375x812-3.00x'`. SD: 0 errors.
  Upstream reached the SpringBoard home screen with a `/product` node copied from the real D22AP device tree
  (root NOTES.md, patch 0059); our ADT has the identity, display-scale 3 and home-button-type 2 but no /product.
- **2026-10-22 16:2x, partition 1 v5 (2x A76 cpus=2, SD High Speed, console fix) written to the real card**
  (owner confirmed): CI run 39783367967 (commit d169786), image d0140d68...9a2d, read-back verified;
  previous v4 (b708f443...) saved locally. A cpus=1 twin (d0498bcd...) is ready as fallback. Board test #6 pending.
- **/product from the real iPhone X device tree:** `Firmware/all_flash/DeviceTree.d22ap.im4p` (33719 bytes,
  CRC ok) fetched alone by range request (tools/remotezip.py) from Apple's
  `iPhone10,3,iPhone10,6_16.7.16_20H392_Restore.ipsw` (updates.cdn-apple.com), IM4P payload LZFSE-decoded
  (Debian lzfse) to d22ap.adt (186084 bytes, sha256 9e670987...dbf1; Apple artifact, local only, NOT in git).
  `mkadt_a733.py --product-adt d22ap.adt` copies its /product (61 properties, e.g. artwork-device-subtype 2436,
  artwork-scale-factor 3, artwork-display-gamut P3; iBoot syscfg placeholders and phandle dropped, as upstream).
  Repacked from the CI 39783367967 kernel (CI ADT reproduces its 2cpu payload 34983a0d... byte for byte):
  partition 1 v6 `card1-part1-sdroot-v6-product-2cpu-20261022.img` 576dbdfb...3150 (cpus=2) and
  `-1cpu-` 12603bde...c408 (cpus=1).
- **2026-10-22 16:24, partition 1 v6 (v5 + iPhone X /product, cpus=2) written to the real card** (owner
  confirmed): 576dbdfb...3150, read-back verified; previous v5 (d0140d68...) saved locally. Board test #6 pending.
- **🎉 MILESTONE 2026-10-22 (board test #6, photo): iOS 16.7.16 Setup "hello" screen on the Orange Pi 4 Pro.**
  Partition 1 v6 (kernel CI 39783367967 + ADT with the real iPhone X /product, cpus=2, SD High Speed,
  console overlay). SpringBoard no longer aborts on BoundingPathBitmap; the HDMI panel shows the Setup
  "hello" animation, the status bar battery icon and the home indicator, rendered by backboardd through
  AppleCLCD/IOSurface -> CPU path; the console now only draws the 8-line log band at the bottom without
  damaging the frame. Second-A76 / High Speed confirmation pending the card log.
- Test #6 card log (208 KB): **second Cortex-A76 works** (`cpu=1 CPU_ON target=0x700 ... rc=0`,
  `cpu=1 mpidr=0x700 came alive; SGI1 OK`, `2/2 CPUs initialized`); **SD High Speed works**
  (`4-bit bus, High Speed 50000000 Hz`, 1409 MiB read / 30 MiB written, 0 retried errors).
  SpringBoard exec'd once and stayed up; `SWEET FB: 19000 swaps`; only driverkitd and PosterBoard
  crashed once; no panic.
- **USB touch screen (patch 9999p, `xnu-a733-usbtouch.patch`, ADT `--usb-touch`):** the HDMI display's
  touch is `wch.cn USB2IIC_CTP_CONTROL` 1a86:e5e3 (full speed, HID, interrupt IN 0x82, 64 bytes): report
  ID 1, 6 finger slots of tip/contact-id/X/Y(0..2048)/width, then scan time and contact count (descriptor
  and reports read on a PC, 2026-10-22). X runs along the 1024-pixel side. `bsd/dev/a733_usbtouch.c`
  powers USB1 (vendor sun60iw2 open_clock + passby, PHY tuning skipped), runs its OHCI polled with
  HCCA/ED/TD/buffers in the ADT `dma-reg` window 0x60000000 (OHCI DMA is 32-bit, XNU RAM is above
  4 GiB), enumerates root port 1 directly or behind one hub, re-enumerates after a replug, parses the
  HID descriptor and feeds `sweet_hid_touch()` after Stage0's portrait rotation (raw origin = portrait
  top-right) and the 1125x2436 -> 473x1024 letterbox. Boot-args `a733touch_swap/flipx/flipy=1` fix the
  raw axes, `a733usb=0` turns it off. Log lines start with `A733 TOUCH:`. Not tested on the board yet.
- **2026-10-22 19:32, partition 1 v7 (v6 + USB touch screen, cpus=2) written to the real card** (owner
  confirmed): kernel CI 39794332437 (commit 415dd69; CI ADT reproduces its 2cpu payload 63516538...
  byte for byte), ADT v6 + /a733-usb, image 7d3035ef...9b33, read-back verified; previous v6
  (576dbdfb...) saved locally. cpus=1 twin 62d9851f...3088 ready as fallback. Board test #7 pending.
- **🎉 2026-10-22 board test #7 (owner report): the display's USB touch screen works in iOS** with partition 1
  v7 (patch 9999p, default orientation, no axis boot-args). Card log not read yet (which USB 2.0 port,
  direct or behind a hub).
- Test #7 card log (current boot = first 6884 lines; the rest of the 64 MiB file is older text; local
  copy only): touch path `USB1 OHCI -> hub 1a40:0101 (4 ports, the black USB 2.0 pair) -> port 3 ->
  1a86:e5e3`, 150 touches delivered, default orientation correct. Problems: (1) the root was mounted
  **dirty and non-journaled** (test #6 was powered off by pulling power) and the kernel reported 703x
  `hfs_mark_inconsistent` (BlockMarkFreeInternal frees unallocated blocks) + `MapFileBlockC` - the
  volume needs fsck.hfsplus, and power-off without a journal or a clean shutdown keeps damaging it;
  (2) SpringBoard crash loop during Setup: 7x SIGSEGV pc 0x0, same lr 0x1deba058c (slide 0x4a068000),
  first one right after a tap - to re-check after fsck. SD: 0 errors; 2/2 CPUs; SWEET FB 3000 swaps.
- **Test #8 log (second boot after test #7, local copy):** 4157x `hfs_mark_inconsistent`, SpringBoard
  crash loop right at launch (26x SIGSEGV pc 0, same lr). Root cause of the damage: the HFS journal had
  been switched off (`hfs-journal off`, needed while the driver was read-only) and the board is powered
  off by pulling the plug. **2026-10-22: partition 2 restored from the clean `ios16-gui-first.img`
  (sha256 4b44e310..., read-back verified; owner confirmed) with the journal flag left ON** - with
  sdrw=1 XNU can now write the journal itself. Setup progress was lost with it.
- **Patch 9999q (`xnu-a733-cores-fb-power.patch`):** SweetCPU accepts the six Cortex-A55s (MPIDR
  0x000-0x500, ADT `--a55` after the A76 pair, so cpus=N takes A76s first; packager allows cpus=1..8);
  `a733_cpu_present()` scales in physical row order with sequential 64-bit stores (host test: identical
  pixels to the old loop) and presents at 30 Hz by default (`sweetfb_hz`); `bsd/dev/a733_power.c`
  (ADT `--power`): the board's power button through the PMICs on R_TWI0 (AXP8191 0x36 IRQ_STATUS2 0x49
  bits 5/6, AXP515 0x34 0x4b bits 5/4, polled 50 ms; short press = side button, hold 1.5 s adds volume
  up = "slide to power off"), PE_halt_restart -> PSCI SYSTEM_OFF/RESET after the log flush, CPU PLL
  report + timed loop. `serial=1` stays: XNU never uses the A733 UART; that boot-arg is the screen
  console, which also feeds the card log.
- **2026-10-22 22:22, partition 1 v8 (8 cores, 30 Hz scaler, power button, PSCI off) written to the card**
  (owner confirmed): kernel CI 39835724694 (commit 1e5c0de), ADT v7 + `--a55 --power`, cpus=8, image
  15b33e51...69dc, read-back verified; previous v7 (7d3035ef...) saved locally. Fallbacks: v8 cpus=4
  514c8a49...849d, cpus=2 a6567335...8ad8. iOS partition = clean image, journal on. Board test #9 pending.
- **Board test #9 (v8, cpus=8, photo):** `SWEET CPU: requested=8 selected=8`, then `cpu=2..7 NOT
  registered (IOKit matching timeout)` -> panic `CPU registration timeout` (before root mount, so the
  iOS volume was not touched). Cause: SweetCPU's personality is IONameMatch 'arm,cortex-a76' and the
  A55 nodes only said arm,cortex-a55. Fix in the ADT only (no kernel rebuild): A55 compatible =
  "arm,cortex-a55" "arm,cortex-a76" "ARM,v8". **22:43, partition 1 v8b (cpus=8) written** (owner
  confirmed): 45923d34...8151, read-back verified; cpus=4 twin 246ea5b8...a56f. Board test #10 pending.
- **Board test #10 (v8b, photo):** A55 matching fixed; then `SWEET CPU: cpu=2 NOT alive: PSCI CPU_ON
  rc=-4` (ALREADY_ON) for MPIDR 0x000: Stage0 had parked the boot A55 in WFE after starting the A76.
  Fix: Stage0 calls PSCI CPU_OFF there (WFE only if it fails; CI 39845482621 stage0 a83430df..., body
  dc9052e5..., one extra smc with 0x8400xxxx in the disassembly; the old CI stage0 body equals the card's
  v22 one, 68d2e755...), and mkadt lists 0x000 last so cpus=7 works with any Stage0.
  **23:05, partition 1 v8c (new Stage0, cpus=8) written** (owner confirmed): 7c16bb15...0117,
  read-back verified. Fallback v8c-olds0 cpus=7 (old Stage0): 5658cea6...fd81. Board test #11 pending.
- **Board tests #11 (v8c cpus=8) and #12 (v8c cpus=3), photos:** both froze right after `SWEET CPU:
  requested=N` with no panic - not even the boot-CPU / cpu=1 lines (in test #10 the same kernel had
  started the second A76). The only difference is the new Stage0: after its PSCI CPU_OFF of the boot
  A55, the next CPU_ON hangs inside the firmware with the only running core. **Stage0 CPU_OFF reverted**;
  0x000 stays last in the ADT and is not used. **23:3x, partition 1 v8c-olds0 (old Stage0, cpus=7:
  2x A76 + A55 0x100-0x500) written** (owner confirmed): 5658cea6...fd81. Board test #13 pending.
  The 8th core would need Stage0 to park 0x000 on a mailbox XNU can release (spin table), not CPU_OFF.
- **Board test #13 (v8c-olds0, cpus=7) card log (local copy):** all 7 cores up (`7/7 CPUs initialized`;
  A55 0x100-0x500 rc=0). **CPU clocks: A76 and A55 PLLs both 936 MHz, DSU 720 MHz** (`A733 CPU:`; timed
  loop ~506 iterations/us on the A76) - U-Boot's boot clock, while the vendor OPP table
  (sun60iw2p1-cpu-vf.dtsi) allows A76 1200 MHz / A55 1008 MHz at 800 mV for every chip bin and A76
  1608 MHz at <= 950 mV (DCDC3 = A76, DCDC5 = A55 + DSU; AXP8191 0x14 / 0x16, 0.5 V + 10 mV/code).
  Journal recreated on mount (`hfs: Initializing the journal`), volume clean, no SpringBoard crashes,
  datamigrator ran (no LastSystemVersion -> "iOS updated" screen). Power button works on AXP8191 (AXP515
  does not answer): side button and the volume-up chord reach SpringBoard, the slider appears, but no
  shutdown ever reached the kernel (no reboot/halt lines) - the slide did not complete; the owner used
  the PMIC 6 s hard-off.
- **Patch 9999r (`xnu-a733-cpufreq-setup.patch`):** vendor Linux cpufreq ported into `a733_power.c`:
  speed bin from the efuse (SID+0x24C, dvfs_bak over dvfs_ori, `vf_mapping_table`), the 24 MHz rows of
  `sun60iw2p1-cpu-vf.dtsi` embedded (A76 up to 1992 MHz, A55 up to 1800, DSU up to 1296 depending on the
  bin), AXP8191 DCDC3 (A76) / DCDC5 (A55 + DSU) raised before and lowered after the in-place PLL retune
  (`ccu_nkmp_set_rate`: N, update bit 26, lock bit 28), every step flushed to the card log first
  (`a733_sd_log_sync`); THS (0x02522000, vendor formula + efuse calibration) steps both clusters down above
  90 C, floor at 105 C, back up below 80 C. Boot-arg `a733cpufreq=0|1|2|3` (off / <=800 mV / <=950 mV /
  bin max, default 3). Triple press of the power button = `reboot_kernel(RB_HALT)` (clean unmount, then
  PSCI off). `a733_firstboot.c` (bsd_init hook after the root mount, before launchd): one-time Setup-skip
  preferences as upstream `sweet-root-tweaks.py` (purplebuddy, migration LastSystemVersion, SpringBoard
  watchdogs, cloud config, data ark if the upstream container exists) + Reduce Motion / Transparency,
  marker `/private/var/root/.a733-firstboot-v1`, boot-arg `a733setupskip=0|1|2`. ADT `--activation`:
  /chosen security tuple (0,0,1,1) for Hactivation. Screen 20 Hz.
- **2026-10-23, partition 1 v9 written to the card** (owner confirmed): kernel CI 39864370989 (commit
  ba5e0b9, 9999r; CI ADT reproduces its 2cpu payload 1621c025... byte for byte), ADT v8c + `--activation`
  + /a733-power sid/ths/ccu, old Stage0 (body 68d2e755...), cpus=7, `a733cpufreq=3`: 9a4ee85b...e270,
  read-back verified. Fallbacks: `a733cpufreq=1` (<=800 mV, no voltage raise) 6ad12951...5a42,
  `a733cpufreq=0` 6e51ed59...f5bd. First boot will also write the Setup-skip preferences. Test #14 pending.
- **🎉 Board test #14 (v9) card log (local copy): cpufreq, Setup skip and clean shutdown work.** efuse
  0x593 -> **vf0500**: DCDC3 800 -> 1000 mV, DCDC5 800 -> 950 mV, **A76 936 -> 1992 MHz, A55 936 -> 1800,
  DSU 720 -> 1248** (`A733 CPUFREQ: done`, PLL read-back matches). THS calibrated 5/5, max 62 C, no
  throttling (no fan). First boot wrote the 6 preference files + marker (data ark skipped: the
  mobileactivationd container is not at the upstream UUID); Setup never ran, SpringBoard home screen,
  Settings/Photos/Safari/Phone/Messages opened (224 touches). Triple press -> `syncing disks... Killing all
  processes` -> `CPU halted` -> `power off via PSCI`. Open problems: backboardd finds no AGXAccelerator (no
  GPU / Metal) -> Metal-drawn content (PosterBoard wallpaper, Photos) stays empty; securityd AKS sel 10
  (wrap_key) unsupported x69 -> keychain writes fail; Preferences crashed 3x (one is the same `pc 0x0`,
  lr = slide + 0x194b3858c call through NULL seen in SpringBoard in tests #7/#8); Phone/Messages killed
  0x8badf00d on exit (no CommCenter / modem); mediaserverd abort (no audio).
- **The `pc 0x0` crash symbolized (2026-10-23)** with a read-only HFS+ reader + dyld shared cache parser
  (local `ref/hfsread.py`, `ref/dscsym.py`; the cache files are HFS+ hard links to `iNode<n>`):
  `UIKitCore -> CoreUI +[CUIShapeEffectStack sharedCIContext] (dispatch_once) -> CoreImage
  CI::GLContext::GLContext(ShareContextInfo,...) -> CI::GLContext::init() + 0xcc: blr to a NULL GL
  dispatch entry` (glDisable(GL_DEPTH_TEST)). With no Metal device CoreImage builds an OpenGL ES context;
  EAGLContext creation succeeds without any GL driver (OpenGLES looks for IOAcceleratorES / GLEngine),
  `GetMacroContext` returns an empty dispatch table, and init only logs that and goes on. CoreImage has
  a software renderer (`software_renderer` option, `disable_software_fallback`), so the fix is to make
  the GL path unavailable (EAGL init -> nil) or force CoreUI's context to software. Same root cause as
  the empty wallpaper/Photos: no GPU.
- **Patch 9999s (`xnu-a733-keychain.patch`):** AppleKeyStore selectors 10/11 (wrap/unwrap: 8-byte
  header "SWK"+version+class+len+check, key XOR a fixed pad, n + 8 bytes) and 8/32 as no-op success.
- **2026-10-23, partition 1 v10 (v9 + keychain key wrap) written** (owner confirmed): kernel CI 39944493958
  attempt 2 (attempt 1 lost its macOS runner), commit 66f60d9; CI ADT reproduces its 2cpu payload
  07d87fb5... byte for byte; image 5d13c225...9c23, read-back verified; previous v9 (9a4ee85b...) saved.
  Test #15 pending (look for `securityd sel 10 ... -> 0x0` and sel 11).
- **Board test #15 (v10) card log:** keychain works: `securityd sel 10 in 2/32 out 1/40 -> 0x0` x29 and
  `sel 11 in 2/40 out 0/32 -> 0x0` x10, no AKS errors left except profiled sel 31. launchd did a clean
  shutdown itself this time (`Will be calling reboot(2)`, unmount, `CPU halted`, PSCI off). Settings >
  General > About hangs: the main thread (killed later with 0x8badf00d) waits in
  `SystemConfiguration _SCNetworkInterfaceCopyAllWithPreferences -> dispatch_once(__wait_for_IOKit_to_quiesce)`,
  which waits for configd's InterfaceNamer to post `*InterfaceNamer` once IOKit is quiet ("Waiting for
  IOKit to quiesce (or timeout)"). So some IOService on our kernel never stops being busy (registerService /
  matching / start never finishing): next step is a kernel report of busy services.
- **2026-10-23, partition 1 v11 (v10 + IOKit busy report, 9999t) written** (owner confirmed): kernel CI
  39967286337 (commit 033b3c7), CI ADT reproduces its 2cpu payload af6a7c57... byte for byte, image
  6e376ee3...9d5e, read-back verified; previous v10 (5d13c225...) saved. Test #16: look for
  `A733 IOKIT: LEAF` lines at 60 s / 180 s.
- **Ethernet research:** gmac0 = Synopsys DWMAC 5.20 (`snps,dwmac-5.20`, Linux stmmac/dwmac4 core) at
  0x04500000 (0x8000) + Allwinner glue `allwinner,sunxi-gmac-210` (syscon at 0x04508000: EPIT/ETCS RGMII
  external TX clock `aw,rgmii-clk-ext`, delay chains tx 12 / rx 10 from the board DT, vendor
  bsp/drivers/stmmac/dwmac-sunxi.c), SPI 172 macirq; PHY on MDIO address 1, id 7b74.4412 (JLSemi), reset
  GPIO disabled on this board; rails dc1sw1 (PHY 3.3 V) / dc1sw2 (MAC IO 3.3 V); CCU CLK_GMAC0 / MBUS /
  PHY 25 MHz / PTP, resets GMAC0_AXI / GMAC0.
- **Patch 9999u (`xnu-a733-sched-bigpref.patch`):** `choose_processor()` on SWEET: threads at
  sched_pri >= BASEPRI_USER_INITIATED (37) take an idle A76 (MPIDR >= 0x600, logical 0/1) first, also
  over an idle cache-warm hint on an A55; sched_pri <= BASEPRI_UTILITY (20) prefer an idle A55;
  realtime and the busy-core search unchanged; only with both core kinds online; `a733bigpref=0` off.
  (The idle pick was already lsb_first, i.e. A76 first; this adds the hint override and keeps
  background work off the A76s.)
- **2026-10-23, partition 1 v12 (v11 + 9999u) written** (owner confirmed): kernel CI 39976367590 (commit
  0966c27), CI ADT reproduces its 2cpu payload 830a7148... byte for byte, image 23bc9565...a0e2,
  read-back verified; v11 (6e376ee3...) was never booted. Test #16 pending (IOKit busy report + feel).
- **Board test #16 (v12) card log:** the 9999t report found exactly one busy service at 60 s and 180 s:
  `LEAF busy 1 D22AP <IOPlatformExpertDevice> state 0x1e` (132 / 161 services). Cause: StartIOKitMatching
  adds a root busy count until the IOKit daemon (kernelmanagerd) checks in (IOService::iokitDaemonLaunched);
  the SWEET kernel uses a macOS-derived config where OSKext::iokitDaemonAvailable() is true, but iOS has
  no kernelmanagerd (never exec'd in any log). **Patch 9999v (`xnu-a733-no-iokitd.patch`):** false on
  SWEET unless `a733iokitd=1` (no root busy hold, no deferred-match list).
- **2026-10-25, partition 1 v13 (v12 + 9999v) written** (owner approved): kernel CI 40198052086 (commit
  f466f64), CI ADT reproduces its 2cpu payload c282a6cc... byte for byte, image 369b666f...27bc,
  read-back verified; v12 (23bc9565...) saved. Test #17: Settings > About should open; the 9999t report
  at 60 s should list no busy services.
- **Patch 9999w (`xnu-a733-eth.patch`, not yet on the card):** `bsd/dev/a733_eth.c`, ADT `/a733-eth`
  (`mkadt_a733.py --eth`): AXP8191 DCDC_CTL2 (0x11) DC1SW1|DC1SW2 on from the power thread; PH0-PH15
  function 5, pull-up; CCU gmac0 resets/bus gate, mbus gate bit 11 (vendor key 0x40302), PTP, PHY 25 MHz
  (pll-peri0-150m / 6); syscon 0x11145; DWMAC4 DMA reset, 32 TX / 64 RX descriptors + 2 KiB buffers in
  the 32-bit window 0x60100000 (256 KiB, after the OHCI window), polled every 2 ms from a thread, no
  IRQ; MDIO PHY probe (address 1, else scan) + clause-22 autoneg, MAC speed/duplex from the PHY; BSD
  ifnet `en3` (`a733eth_unit`), MAC 02:xx from the SID chip ID; kernel DHCP client (DISCOVER/REQUEST,
  broadcast replies) sets the address with SIOCAIFADDR so the board answers ping. iOS (configd) does not
  see the interface yet: that needs an IOKit IONetworkInterface. `a733eth=0` off. Log lines `A733 ETH:`.
- **2026-10-25, partition 1 v14 (v13 + 9999w Ethernet) written** (owner approved; v13 was never
  booted): kernel CI 40199401128 (build job success, packaging cancelled by the force-push), CI ADT
  reproduces its 2cpu payload 556d160d... byte for byte, ADT with `--eth`, image 642c8710...ff3b,
  read-back verified; v13 (369b666f...) saved. Test #17: About page, and `A733 ETH:` lines (rails,
  PHY id, link, DHCP OFFER/ACK, address) with the router cable plugged in before power-on.
- **Board test #17 (v14) card log:** 9999v works: `A733 IOKIT: 60 s / 180 s after boot: 0 of 132 / 160
  services busy, IOKit is quiet`; no panic; triple-press shutdown clean. Ethernet: rails 0x17 -> 0x1f,
  clocks/syscon 0x11145 as planned, MAC version 0x2053 (5.20), FIFOs rx 8192 / tx 4096, **PHY id
  4f51:e91b = Motorcomm YT8531** (not JLSemi), link 100 Mbit/s full, RX 352 frames / 0 errors, TX
  descriptors complete (0 drops) but 200 DHCP DISCOVERs never answered. Likely cause: with
  `aw,rgmii-clk-ext` the MAC's RGMII TX reference is the PHY CLK_OUT, which on the YT8531 resets to
  25 MHz (Linux motorcomm.c sets 125 MHz from ext reg 0xA012). **9999w v2:** CLK_OUT 125 MHz (PLL)
  before autoneg, YT8531 ext regs 0xA001/0xA003/0xA012 logged, MAC MMC counters logged, and while
  DISCOVERs stay unanswered the driver rotates TX clock variants every 6 tries (ext/int clock, tx delay
  DT/0, the old 25 MHz setup last), logging which variant got the OFFER. **v3:** checked against
  mainline drivers/net/phy/motorcomm.c (same 0xA012 bits); for phy-mode "rgmii" it also turns the
  PHY internal delays off (0xA001 bit 8 RXC_DLY_EN, 0xA003 RX 13:10 / GE TX 3:0 = 0), now done too.
- **2026-10-25, partition 1 v15 (v14 + 9999w v3) written** (owner approved): kernel CI 40202631886
  (commit 53ce4ed, build + packaging success), CI ADT reproduces its 2cpu payload 9a39d0f4... byte for
  byte, ADT with `--eth`, image 7b9a7007...f64a, read-back verified; v14 (642c8710...) saved. Test #18:
  `A733 ETH: TX clock variant` / `DHCP OFFER with TX clock variant` lines, router cable in before power-on.
- **Board test #18 (v15) card log:** YT8531 straps: chip config 0x8120 (RXC_DLY_EN on), RGMII config
  0x00f1, SyncE 0x00c8; CLK_OUT 125 MHz took (0x00d0). With the PHY delays off (mainline behaviour) RX
  broke: MAC MMC rx 116 frames / 64 CRC errors, none delivered. All five TX clock variants (ext/int,
  tx delay 12/0, CLK_OUT 25/125 MHz) sent good frames per the MAC counters (no underflow/carrier
  errors) and none got a DHCP answer. Link 100 Mbit/s (partner 0x41e1, no 1000BASE-T).
  **9999w v4:** PHY delays back to the straps; before autonegotiation the driver puts the PHY in
  loopback (BMCR bit 14, forced 100 and 1000 Mbit/s) and sweeps the syscon delay chains (tx 0..31 x
  rx 0..31, 11 x 11 points) for the external and internal TX clock, 4 test frames per point
  (EtherType 0x88b5); per-speed best = passing point farthest from any failure, applied on link up.
  The log prints the grids (`#` all back, `+` some, `x` CRC errors only, `.` nothing).
- **2026-10-25, partition 1 v16 (v15 + 9999w v4) written** (owner approved): kernel CI 40205427879
  (commit f68f90c), CI ADT reproduces its 2cpu payload 31ed955a... byte for byte, image
  675bd25f...ea3b, read-back verified; v15 (7b9a7007...) saved. Test #19: loopback grids in the log.
- **Board test #19 (v16): Ethernet works in the kernel.** Loopback grids: 100 Mbit/s passes at every
  point (ext and int clock, 121/121); 1000 Mbit/s passes only at rx 3..13 (tx 0..15) with either
  clock, chosen tx 12 rx 13. Live link 100 Mbit/s with tx 15 rx 16: **DHCP OFFER/ACK 192.168.0.190/24
  from 192.168.0.1 (lease 7200 s)**, no RX CRC errors after calibration, ~20 unicast frames sent by
  the IP stack (ARP replies). So the v15 failure was RX delay (DHCP offers lost to CRC errors), not
  TX. iOS apps still have no network: configd/mDNSResponder run but do not know en3 (no IOKit
  network interface, no default route or DNS). IOKit quiet, clean shutdown.
- **iOS network research (offline, configd-1241.140.6 / bootp-441.140.2 sources = the versions in the
  image):** configd's built-in PreferencesMonitor flattens /Library/Preferences/SystemConfiguration/
  preferences.plist (`/Library/Preferences` -> `/private/var/preferences`) into Setup:; it never
  removes a service for a missing IOKit interface (only "excluded"/"pre-configured" ones), skips the
  upgrade/clean pass when `__VERSION__` = 20191120, and archives the file only if a `Model` key differs.
  IPConfiguration takes any Setup: service with Interface Type + DeviceName, finds the interface by
  getifaddrs, sends the first DHCP packets through BPF and receives on a UDP socket (SO_RECV_ANYIF);
  IPMonitor then sets the default route and DNS. So no IOKit interface is needed. Vendor BSP
  motorcomm.c for id 0x4f51e91b: CLK_OUT 0xa012=0xd0, auto sleep off (ext 0x27 bit 15), LEDs
  0xa00d=0x2600 / 0xa00e=0x2070 / 0xa00f=0x0a; PHY delays untouched.
  **9999w v5:** a733_firstboot.c writes that preferences.plist once (Ethernet service on en3, IPv4 DHCP,
  marker /private/var/root/.a733-netprefs-v1, boot-arg a733netprefs=0/2); a733_eth.c: bpfattach +
  taps, DHCP replies passed to the stack as well, SIOCGIFMEDIA, vendor PHY LED/sleep setup, log lines
  `iOS DHCP request on en3`, `DHCP reply for iOS`, and at 30/60/120/300 s en3's addresses and the route
  to 1.1.1.1 (via en3 = configd took the service).
- **2026-10-25, partition 1 v17 (v16 + 9999w v5) written** (owner approved): kernel CI 40215535045
  (commit 9144be3), CI ADT reproduces its 2cpu payload 9a2764ae... byte for byte, image
  106f4a01...bec1, read-back verified; v16 (675bd25f...) saved. Test #20: `A733 NETPREFS`, `iOS DHCP
  request`, route-to-1.1.1.1 lines; Safari http://neverssl.com (clock may be 1970 for HTTPS).
- **Board test #20 (v17): iOS uses the Ethernet.** `A733 NETPREFS` wrote preferences.plist over
  configd's; configd's IPConfiguration sent its own DHCP (xid 4be4d081) through BPF and got the reply
  via the stack; at 60 s the route to 1.1.1.1 goes via 192.168.0.1 on en3 (IPMonitor default route).
  Traffic afterwards: ~38k frames in / 20k out over ~15 min (softwareupdated, nsurlsessiond, timed,
  mDNSResponder running), 0 RX errors after calibration, 0 TX drops. The YT8531 vendor LED setup works
  (green LED on/blinking, owner). IOKit quiet, clean triple-press shutdown. Not yet checked by the
  owner in an app (Safari); possible next items: watch softwareupdated (OTA download attempts),
  IOKit-visible interface for Settings, gigabit (partner offered only 100 Mbit/s here).
- **2026-11-03, restoring the card after another OS:** the clean iOS root (`ios16-gui-first.img`,
  sha256 4b44e310...) and the original 64 MiB card start (`OrangePi4Pro-UEFI-v59.2-SD-AUTO-2.4.48.571.img`,
  boot loader + partition 1 identical to the card backup) now live in the local `ios-a733\images`
  folder (outside the repo). Procedure: write that 64 MiB image with Rufus/Etcher, then
  `a733_sdcard_layout.py apply`, `write-ios`, and `a733_bootpart.py write` the v17 partition 1
  (`--expect-current a5c418d3...b001`), each with the DISK confirmation (local runbook script).
- **Board test #21 (v17):** the Ethernet link came up ~3 min after boot; configd had read en3 as
  link-inactive (SIOCGIFMEDIA) and, without a KEV_DL_LINK_ON event, never started its DHCP: the kernel
  client got 192.168.0.190 but no default route, so apps (App Store launched 3x, no crash) loaded
  nothing and the clock stayed at 1969. fairplayd.H2 / bluetoothd relaunched ~38x each in 7 min.
  **9999w v6:** `dlil_post_msg(KEV_DL_LINK_ON/OFF)` on link changes (as ios-sweet 0081); first-boot
  code writes /private/var/db/com.apple.xpc.launchd/disabled.plist (fairplayd.H2, bluetoothd,
  softwareupdated, softwareupdateservicesd; marker .a733-launchd-disabled-v1, boot-arg a733disable).
  Image v18 also sets boot-arg sweetfb_hz=30. Memory note: the board has 4 GiB (DT memory
  0x40000000 + 4 GiB, reserved bl31 0x48000000 + 16 MiB); XNU uses only the top 1 GiB (0x100000000).
- **2026-12-04, performance batch 1 (v19, not on a card yet; the only card now holds Debian):**
  - **XNU RAM 2 GiB:** `A733_XNU_RAM_BASE` 0xC0000000, size 0x80000000 (Stage0 `xnu_payload.h`,
    `package_xnu_a733.py`, `mkadt_a733.py` dram-base/size); was 0x100000000 + 1 GiB. Below stay BL31,
    Stage0/payload, the 0x60000000 DMA windows and the 0xBBF11000 HDMI framebuffer; Stage0 has its own
    stack and reads the FDT only before installing, and still checks the range against the live FDT.
    Stage0 sources are unchanged since CI 39835724694 apart from these constants (CPU_OFF was reverted).
  - **9999x `xnu-a733-perf.patch`:** `A733 PERF: N s: iOS frames X/s, shown Y/s, copy Z ms/frame;
    card read/write KB/s, requests, busy %` every 30 s (a733perf=0 off).
  - Also in v19: 9999w v6 (link events, disabled jobs) and sweetfb_hz=30 (v18 content).
  - **Scale 2 dropped:** SpringBoard needs per-model artwork `BoundingPathBitmap-<WxH>-<pt>-<scale>x`
    (board test #5 aborted without it); an iPhone X at 750x1624@2x has none.
  - New info (memory notes): open PowerVR GL/GLES 3.2 (Expej, native Gallium driver, no Zink) runs on
    the board under Debian; makes the GPU path in GPU-PLAN-RU.md shorter (eagl needs GLES).
- **2026-12-04, image v19 built (not on a card):** kernel CI 47340746197 (commit 6577f93, first build on
  macos-15 / Xcode 16 with patch 9999y `xnu-a733-xcode16-iig.patch`: `IORPC.kernelContent` as in
  xnu-10063, set at both kernel IORPC construction sites; macos-14 runners were retired), CI ADT
  reproduces its 2cpu payload b69e2ddf... byte for byte; Stage0 body 41e0027a96972b46 (2 GiB; differs
  from the card's 68d2e755... in 26 bytes: the constants and the screen string); payload phys_base
  0xC0000000 / mem_size 0x80000000, ADT dram-base/size the same; boot-arg sweetfb_hz=30; partition 1
  image `backups\card1-part1-sdroot-v19-cf3-7cpu-20261204.img` 5f4eb3d1...a5d0. Needs a card with iOS:
  the restore runbook (`ref\restore-ios-card.ps1`) still writes v17; write v19 over it afterwards
  (`--expect-current 106f4a01...bec1`). If Stage0 refuses ("LIVE FDT RAM UNSAFE") or the board hangs,
  the 0xC0000000 range is not free under U-Boot: go back to the v17/v18 image.
- **2026-12-04, GPU for iOS, step 1 (9999z `xnu-a733-gpu-probe.patch`, image v20 = v19 + this):**
  `bsd/dev/a733_gpu.c` + ADT `/a733-gpu` (`mkadt_a733.py --gpu`, reg 0x01800000 + 0x90000, ccu-reg).
  5 s after the power thread starts, a733_power.c reads AXP8191 DCDC4 (ctl 0x10 bit 3, voltage 0x15)
  and calls `a733_gpu_probe(mv)`: CCU 0x0B20 gpu0 = pll-peri0-300m /1 + enable + bit 27 update,
  0x0B24 reset bit 16 off then bus gate bit 0 on, read ROGUE_CR_CORE_ID__PBVNC (0x20, 64-bit,
  expect 36.56.104.183), CORE_ID 0x18, CLK_CTRL/STATUS, DVFS ctrl 0x80000; then gate off, reset back,
  clock register restored. Log lines `A733 GPU:`. Boot-arg a733gpu=0 skips it. Risk: if the PPU GPU
  power domains are off on this board (they are on at reset on the Radxa), the register read can
  hang the bus -> board freeze 5 s after the power thread starts; fall back to v19.
- **2026-12-04, image v20 built (not on a card):** kernel CI 47370560056 (commit 476fe1c; first try
  failed on `delay()` without `<kern/clock.h>`, one rerun after a macOS runner capacity cancel).
  Kernel has every marker of v19 plus "A733 GPU: on at 300 MHz"; CI 2cpu payload reproduced
  (add89bc5...7462). ADT `/a733-gpu` reg 0x01800000 + 0x90000, ccu-reg 0x02002000 + 0x2000.
  Payload cf3 72b0f3da...c198, Stage0 2 GiB (body 41e0027a96972b46), partition 1 image
  `backups\card1-part1-sdroot-v20-cf3-7cpu-20261204.img` 1eb5cf90...e66e (fsck clean), built with
  `ref/repack20.sh`. Same card procedure as v19; if it freezes ~5 s into the power thread, boot v19 or
  add `a733gpu=0`. **Superseded by v21, do not use**: v20 assumes ahb-gpu0, mbus-gpu0 and GPU_TOP on.
- **2026-12-05, Debian register dump** (`ref/scripts/gpu_regs.py`, details in GPU-PLAN-RU.md): the
  vendor kernel drops AHB 0x5C0 bit 7, MBUS 0x5E0 bit 16 and PCK-600 GPU_TOP (0x07065000) with GPU
  runtime suspend; GPU_CORE PWSR stays 8; R_CCU 0x1AC bit 0 (bus-r-ppu) on.
- **2026-12-05, image v21 built (not on a card):** probe 9999z now switches on bus-r-ppu, GPU_TOP
  (PWPR = 8, poll PWSR), ahb-gpu0 and mbus-gpu0 if needed, touches GPU registers only when GPU_TOP
  and GPU_CORE report on ("GPU registers not touched" otherwise), and undoes what it switched on.
  ADT `/a733-gpu` + `ppu-reg` 0x07065000 + 0x2000, `rccu-reg` 0x07010000. Commit 0cbfeac, kernel
  CI 47439220518, CI 2cpu payload reproduced (fb8a884a...7152). Payload cf3 c9cb35b0...e524, image
  `backups\card1-part1-sdroot-v21-cf3-7cpu-20261205.img` 1e97ee95...c3c6 (fsck clean), `ref/repack21.sh`.
  Same card procedure as v19; fallback v19 or `a733gpu=0`.
- **2026-12-10, card rewritten for iOS (owner: erase it, it held Android/GPT):** Etcher wrote the UEFI
  v59.2 64 MiB image, `a733_sdcard_layout.py apply`, clean iOS root (read-back verified 4b44e310...),
  then v21 on partition 1. Etcher writes only the used ext4 blocks, so partition 1 hashed 640c27c9...
  instead of a5c418d3... (all 9262 differing sectors are in free ext4 blocks); v21 written with
  `--expect-current 640c27c9...`.
- **Board test #22 (v21, first boot of the clean root), card log local:** first v19+ boot, so 2 GiB at
  0xC0000000 + new Stage0 work (kernel, root mount, first-boot files, `A733 DISABLED` disabled.plist,
  Ethernet + DHCP, CPUFREQ, THS 58-64 C, clean triple-press shutdown). **GPU probe:** R_PPU gate 1,
  GPU_TOP PWSR 8 (on), **GPU_CORE PWSR 0 (off at boot under U-Boot)** -> "power domain not on ... GPU
  registers not touched", nothing changed (Debian shows GPU_CORE 8 only because Linux turned it on).
  Next probe: switch GPU_CORE (0x07066000) PWPR on after GPU_TOP, and off again. **UI stuck on the
  Apple logo:** `A733 PERF` iOS frames 0.2/s at 120 s, otherwise 0 for 450 s; < 1000 swaps (v17:
  3000+); SpringBoard and backboardd exec'd, never crashed, PosterBoard never started (v17: started);
  touches reach HID. Card busy ~100 % for 210 s, idle after 240 s. Suspects: the disabled launchd jobs
  (first boot with them; v18 content never booted) or a one-time first-boot stall; try a second boot,
  then `a733disable=0`.
- **2026-12-10, image v22 built (GPU_CORE bring-up):** commit 976057e, kernel CI 48435304448, CI 2cpu
  payload reproduced (b8692c44...2a41). Payload cf3 d51c7c21...dbe8, image
  `backups\card1-part1-sdroot-v22-cf3-7cpu-20261210.img` 1d180b3b...bb4b1c (fsck clean), `ref/repack22.sh`.
  Write over v21 with `--expect-current 1e97ee95...c3c6`. Look for `A733 GPU: GPU_CORE with clock and
  reset released` and then either `on at 300 MHz ... PBVNC` or `GPU_CORE stayed off`.
- **Board test #23 (v22, second boot of the root), card log local:** GPU_CORE PWPR was already 0x8
  (policy ON) with PWSR 0x0 at boot; clock + reset released, 10 ms, PWPR = 8 again, 10 ms: PWSR stayed
  0 -> "GPU_CORE stayed off: GPU registers not touched", restored, no hang. So the GPU_CORE PPU holds
  an ON request it does not complete. Linux's pck600 probe programs every domain's delays (DCDR0
  0x170 = 0x1f1f1f, DCDR1 0x174 = 0x1f1f, 0xc00 = 0x8080808, 0xc04 = 0x808, 0xc10 = 0x8; A733 has no
  PPU reset/clock in that driver) -> next probe: log the GPU_CORE PPU status/interrupt and delay
  registers, program the delays as Linux does, then re-request OFF -> ON. **UI again stuck on the
  Apple logo** (frames 0.1/s at 90 s, then 0; PosterBoard never started; no SpringBoard crash), so it
  is not a first-boot stall: v19+ content (disabled launchd jobs, 2 GiB, PERF) is next to bisect,
  e.g. v17 vs v21 with the disabled.plist removed.
- **2026-12-10, GPU probe v23 (fresh GPU_CORE request):** the vendor PCK-600 driver (radxa/allwinner-bsp
  `drivers/pm_domain/pck600_domains.c`, local copy `ref/gpu-research/vendor/`) programs the delays only
  for domains that have a DT node, and the vendor sun60iw2p1.dtsi comments out both `pd_gpu_top` and
  `pd_gpu_core`, so Linux never touches GPU_CORE and yet it is 8/8 there. Its set_power writes a NEW
  policy and polls; rewriting PWPR = 8 over 8 (v22) starts no transition. v23: log every GPU_TOP and
  GPU_CORE PPU register (PWPR PMER PWSR DISR MISR STSR PWCR PTCR IMR ISR AISR, delays, IDR0, IIDR) before
  and after; set the sun60iw2 delays on both (kept); after clock + reset, if GPU_CORE is still off,
  request OFF then ON (read back, poll 10 ms each); if still off, PWPR = 0x100 (dynamic mode: the vendor
  A733 GPU glue `gpu-sunxi-platform.c` sunxi_ppu_enable_gpu(), FPGA builds, writes 0x100 to 0x07066000);
  PBVNC only if PWSR = 8; PWPR restored. The User Manual has no PPU registers (only the range and S_PPU gate).
  Bit meanings for reading the log: Arm SCP-firmware `module/ppu_v1/include/ppu_v1.h` (local copy
  `ref/gpu-research/arm-scp/`): PWPR bit 8 DYNAMIC_EN, 12 OFF_LOCK_EN; PWSR bit 8 dynamic accepted, 12 locked;
  ISR bit 0 STA_POLICY_TRN, 1 STA_ACCEPT, 2 STA_DENY, 5 DYN_POLICY_MIN, 7 OTHER, 18:8 DEVACTIVE edges;
  AISR bit 0 UNSPT_POLICY, 1/2 DYN_ACCEPT/DENY; DISR 10:0 DEVACTIVE inputs; PWCR 7:0 DEV_REQ_EN,
  18:8 DEV_ACTIVE_EN (if 0, dynamic mode cannot see the GPU's activity); IDR0 7:4 op modes.
  Arm's own order for a device domain (mod_ppu_v1.c): static ON, then dynamic enable with minimum OFF.
- **2026-12-10, image v23 built:** commit f7fe865, kernel CI 48579329875, CI 2cpu payload reproduced
  (73d00d3d...145e). Payload cf3 e2aaac59...69e3, image `backups\card1-part1-sdroot-v23-cf3-7cpu-20261210.img`
  f8f8e0a9...8031 (fsck clean), `ref/repack23.sh`. Write over v22 with `--expect-current 1d180b3b...bb4b1c`.
  Look for `A733 GPU: GPU_TOP PPU before:`, `PPU delays set`, `GPU_CORE ... OFF -> PWSR`, `after the request`,
  `GPU_CORE dynamic mode` and then `on at 300 MHz ... PBVNC` or `GPU_CORE stayed off`.
- **Board test #24 (v23, third boot of the root), card log local:** **the UI comes up**: frames 0 until
  ~840 s, then installd/MobileInstallationHelper start, PosterBoard exec'd (~850 s), frames 1/s at 900 s and
  4-13/s by 2850-3060 s; the user reached the home screen and opened Settings. So "stuck on the logo" in
  tests #22/#23 was a ~14 min stall (they were stopped at 7.5 min); cause of the wait still open.
  Crashes: mediaserverd x3, PosterBoard x1 (sig 5, relaunched), assetsd, driverkitd. **GPU:** delays were
  ALREADY set before the probe (DCDR0 0x1f1f1f, DCDR1 0x1f1f, LPS 0x08080808: the boot firmware sets them),
  so the delay idea is out. GPU_CORE: PWCR 0x101 (DEV_REQ_EN + DEV_ACTIVE_EN on), DISR 0x1 (the GPU's
  DEVACTIVE 0 is high, it asks for ON), ISR 0 and AISR 0 after static OFF->ON and after PWPR 0x100: no
  transition completed, no DENY, policy supported, dynamic mode never acknowledged (PWSR bit 8 = 0). GPU_TOP
  MISR 0x100, GPU_CORE MISR 0. The PPU never runs a transition at all (PCSM / power switch side?). The vendor
  CPUS firmware (radxa/allwinner-arisc `plat_standby.c` ppu_resume(), local copy ref/gpu-research/vendor/)
  writes ON to all 11 PPUs but for GPU_CORE (i == 6) explicitly "do not care ppu gpu core status": it does
  not wait for its PWSR. Dump lines were cut at the console line limit (OFF2ON/IDR0/IIDR lost): split them.
  Next: v24 dump in shorter lines; optional boot-arg mode that reads PBVNC despite PWSR 0 (bus-hang risk,
  log is flushed every 5 s).
