/*
 * Host test of the pure parts of bsd/dev/a733_gpu.c (a733/xnu-a733-gpu-probe.patch),
 * built with -DA733_GPU_HOST_TEST -include a733_gpu.c.
 */
#include <stdio.h>

static int failures;
#define CHECK(c) do { if (!(c)) { printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); failures++; } } while (0)

int
main(void)
{
	struct gpu_bvnc id;
	/* 36.56.104.183 = BXM-4-64 MC1 of the A733 (Mesa powervr.rst, pvr-a733). */
	uint64_t pbvnc = (36ull << 48) | (56ull << 32) | (104ull << 16) | 183ull;
	CHECK(gpu_bvnc_decode(pbvnc, &id));
	CHECK(id.b == 36 && id.v == 56 && id.n == 104 && id.c == 183);
	CHECK(!gpu_bvnc_decode(0, &id));                /* older core / clock off */
	CHECK(!gpu_bvnc_decode(~0ull, &id));            /* bus returns all ones */
	CHECK(!gpu_bvnc_decode(0x0000ffffffffffffull, &id));

	/* CCU gpu0: keep unrelated bits, mux 4 (pll-peri0-300m), divider 0, enable + update. */
	CHECK(gpu_ccu_clk(0x00000000u, GPU_CCU_MUX_PERI0_300M) == 0x8c000000u);
	CHECK(gpu_ccu_clk(0x8300000cu, GPU_CCU_MUX_PERI0_300M) == 0x8c000000u);
	CHECK(gpu_ccu_clk(0x00400000u, 0) == 0x88400000u);
	/* The board's own register: Linux had gpu0 at 0x80000000 (pll-gpu, enabled). */
	CHECK(gpu_ccu_clk(0x80000000u, GPU_CCU_MUX_PERI0_300M) == 0x8c000000u);

	/* PCK-600 PPU: bits 3:0 = 8 on, 0 off (Debian dump: GPU_TOP 8 active, 0 suspended). */
	CHECK(gpu_ppu_on(0x00000008u));
	CHECK(!gpu_ppu_on(0x00000000u));
	CHECK(!gpu_ppu_on(0x00000002u));
	CHECK(gpu_ppu_on(0x00000108u));
	CHECK(gpu_ppu_policy(0x00000000u, true) == 0x00000008u);
	CHECK(gpu_ppu_policy(0x00000108u, false) == 0x00000100u);
	CHECK(gpu_ppu_policy(0x0000010fu, true) == 0x00000108u);
	if (failures) {
		printf("%d failures\n", failures);
		return 1;
	}
	printf("PASS\n");
	return 0;
}
