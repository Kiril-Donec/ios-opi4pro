# GPU для iOS на Orange Pi 4 Pro (A733): разбор пути

Состояние на 2026-11-27. Ничего из этого ещё не сделано: это план, собранный по открытым
исходникам, без прошивок платы.

## Что за GPU и что для него есть

- **GPU:** Imagination PowerVR **BXM-4-64 MC1**, BVNC **36.56.104.183**: прошивочный процессор MIPS,
  своё MMU, 36-битная шина (видит всю нашу память, в том числе выше 4 ГиБ). Регистры на `0x01800000`,
  размер `0x90000`; блок DVFS Allwinner по смещению `0x80000`; прерывания SPI 63/64; питание с AXP8191
  `dcdc4`; частоты 200–1008 МГц (см. OPP-таблицу в live DT).
- **Драйвер ядра:** `drivers/gpu/drm/imagination` в основном Linux (лицензия **GPL-2.0-only OR MIT**).
  Порт на A733: [bobyshamen-arch/pvr-a733](https://github.com/bobyshamen-arch/pvr-a733). Своего кода
  под A733 там немного: клоки, сброс, напряжение `dcdc4`, бит 27 регистра CCU `0x02002b20`.
- **Прошивка:** `rogue_36.56.104.183_v1.fw`, 128 КиБ, лежит в
  [linux-firmware Imagination](https://gitlab.freedesktop.org/imagination/linux-firmware) (в основном
  linux-firmware её пока нет).
- **Userspace:** Mesa, Vulkan-драйвер `imagination` (`pvr`), лицензия MIT. Наш BVNC 36.56.104.183
  указан в `docs/drivers/powervr.rst` как «в активной разработке», Vulkan 1.2. Сертифицирован он
  на соседнем 36.52.104.182, для нашего нужен флаг `PVR_I_WANT_A_BROKEN_VULKAN_DRIVER=1`.
- **OpenGL поверх Vulkan:** Zink. По `docs/features.txt` в Mesa main у `pvr` есть всё, что Zink
  требует для OpenGL 2.1 (maintenance5, dynamic_rendering, robustness2, custom_border_color,
  provoking_vertex, line_rasterization, border_color_swizzle и т. д.), и даже transform_feedback
  (нужен для GL 3.0). **Zink на открытом `pvr` ещё никто публично не запускал.**

## Как это сделали на Adreno (ios-topaz / HackiOS)

1. В ядре XNU свой драйвер GPU (`RedwoodGPU`, патч около 80 КБ) с IOKit user client.
2. `redwood-drm`: крошечная libdrm (226 строк), которая превращает DRM-ioctl Mesa в вызовы этого
   user client (номер ioctl → селектор).
3. Mesa freedreno, собранная под iOS SDK на Mac, с Darwin-патчем на 365 строк.
4. `eagl.c` (MIT, из HackiOS): подменяет `EAGLContext` в backboardd, так CoreAnimation рисует
   через OpenGL ES; ядро подгружает его через `kern.exec_inject`.
5. IOSurface видны GPU напрямую: экранные поверхности лежат в непрерывной памяти, без копий.

## Наш путь (та же схема, другой GPU)

| Шаг | Что | Проверка | Оценка |
|---|---|---|---|
| 0 | Собрать Mesa main (`imagination` + `zink`) в CI на macOS под iOS arm64; на ПК (WSL) проверить компилятор шейдеров на нашем BVNC через `drm-shim` | сборка, офлайн-тесты | несколько дней, без прошивок |
| 1 | XNU: включить GPU (питание `dcdc4`, клоки, сброс), прочитать BVNC из регистров | в логе `36.56.104.183` | 1–2 дня, 1 прошивка |
| 2 | Порт ядра pvr: MMU, загрузка прошивки MIPS, KCCB/FWCCB | в логе «firmware booted», ответ прошивки | основная часть, недели |
| 3 | Очереди, контексты, free lists, HWRT, синхронизация (вместо dma-fence/syncobj Linux) + IOKit user client + своя libdrm, как у topaz | вычислительный шейдер с iOS, результат в логе | недели |
| 4 | Vulkan-графика вне экрана: треугольник в буфер, контрольная сумма | сумма совпадает с эталоном | дни |
| 5 | Zink + EGL surfaceless + `eagl.c` (новый файл вместо `gl_osmesa.c`: в Mesa main нет OSMesa) + импорт IOSurface в GPU MMU | CoreAnimation рисует через GPU | недели |
| 6 | Отладка: скорость, артефакты, CoreImage через настоящий EAGL | плавный интерфейс | открыто |

Итого реалистично **2–4 месяца** работы, если по пути не упрёмся в баг драйвера Mesa.

## Как переносить ядро pvr в XNU

`drm/imagination` — это около 12 тыс. строк кода (из 1,2 МБ исходников больше половины —
сгенерированные заголовки регистров и интерфейса прошивки, их можно взять как есть). Плюс то,
на что он опирается в Linux:

- `drm_gpuvm`, `drm_exec`, планировщик `drm/scheduler`, `drm_gem_shmem`: их pvr-a733 уже приносит
  с собой (`bundled/`), то есть набор известен;
- `dma_fence`, `drm_syncobj`, workqueue, runtime PM, `request_firmware`, `regulator`/`clk`.

Варианты:
- **Слой совместимости** (как `linuxkpi` во FreeBSD, на котором там работают DRM-драйверы Linux):
  меньше правок в самом драйвере, но сам слой большой.
- **Переписать по образцу**, как сделал topaz для Adreno: свой небольшой драйвер, повторяющий
  протокол прошивки (заголовки `pvr_rogue_fwif*.h` взять как есть). Меньше кода, больше риска
  ошибиться в протоколе.

Лицензии: основные файлы pvr — «GPL-2.0-only OR MIT», значит, их можно брать под MIT. У каждого
вспомогательного файла Linux лицензию нужно проверить отдельно: GPL-only части пишем сами.

## Риски

- Графика на открытом `pvr` для 36.56.104.183 официально не проверена; в pvr-a733 найдены баги
  shared memory и слабый компилятор `pco`.
- Zink на `pvr` не проверен никем.
- Mesa на Darwin: Linux-специфика (dma-buf fd, syncobj fd, mmap по смещению DRM) — для freedreno
  topaz это решил патчем, для `pvr` придётся повторить.
- Отладка GPU без живой консоли: всё через лог на карте, каждая проверка = прошивка карты.

## Что уже переносится как есть

- `eagl.c`, `inject.c` (MIT, HackiOS/topaz): подмена EAGL в backboardd.
- `kern.exec_inject` и пустой `IOAcceleratorES` (патчи topaz 0919, 0138).
- Наш `SweetSurface` и пул непрерывной памяти под экранные поверхности (как 0924/0937 у topaz).
