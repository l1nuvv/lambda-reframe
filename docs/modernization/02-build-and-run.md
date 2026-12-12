# 02. Сборка и запуск

Команды выполняются из корня `E:/Code/ModernHalfLife` в PowerShell. Перед запуском выставить TEMP, TMP и TMPDIR в
существующий `.baseline/tmp` на E:. Старые пути на C: в журналах исторические. Системные инструменты читаются по месту
установки. Окружение исходного baseline — Windows 11 x64 build 26200, Visual Studio Community 18, MSVC 19.51.36260.0
(`HostX64/x86`, toolset 14.51.36231), Windows SDK 10.0.26100.0, Python 3.13.13, Git 2.54.0.windows.1, CMake 4.3.2. Для
успешной сборки обеих частей использовался Waf из каждого checkout.

В [проверке 13 декабря](06-baseline-verification.md#audit-20261213) использовался MSVC 19.52.37029 (toolset
14.52.37025). Для текущего дерева начать с [инвентаря](01-foundation.md#checkout-audit)
и [фактических возможностей MCP](09-mcp-server-design.md#implemented). Все новые игровые проверки выполнять в выделенной
копии без личных cfg и сохранений, по умолчанию с `-nosound`. Исторические команды ниже фиксируют прежние прогоны,
включая отдельные проверки звука на минимальной громкости.

## Восстановление AR-008

В новом клоне с коммитом AR-008 и пустыми путями компонентов после подготовки TEMP на E:
выполнить `python sources/restore.py . --sdl`, затем `python sources/restore.py . --check`.
Для чистой базы в отдельном клоне к обеим командам добавить `--base`. Существующую рабочую копию
сверять только через `--check`. После каждого ненулевого кода остановиться.
[Порядок получения и узкие цели](../../sources/README.md#получение-на-другом-пк) и
[актуальные версии](../../sources/lock.json) имеют приоритет над историческими рецептами ниже.
Для SHA-1 не наследовать формат корня. Применять патчи с `--index` перед получением submodules.
Для Portable проверять `git -C sdk/hlsdk-portable rev-parse HEAD` отдельно от MCP.

## Источники и SDL2

В существующем проекте checkout уже подготовлены. Следующий блок применим только в пустом каталоге для воспроизведения
исходной базы. Он не восстанавливает локальную реализацию SDL3/Vulkan. Он фиксирует SHA перед загрузкой gitlinks. В
среде с ограниченным сетевым доступом Git и curl требуют доступа к GitHub, а вложенные зависимости bzip2 — к GitLab.

```powershell
function Get-PinnedSource($Url, $Directory, $Commit) {
    git init $Directory
    if ($LASTEXITCODE -ne 0) { throw "git init failed for $Directory" }
    git -C $Directory remote add origin $Url
    if ($LASTEXITCODE -ne 0) { throw "git remote add failed for $Directory" }
    git -C $Directory fetch --depth 1 origin $Commit
    if ($LASTEXITCODE -ne 0) { throw "git fetch failed for $Directory" }
    git -C $Directory checkout --detach $Commit
    if ($LASTEXITCODE -ne 0) { throw "git checkout failed for $Directory" }
    git -C $Directory submodule update --init --recursive --depth 1
    if ($LASTEXITCODE -ne 0) { throw "Submodule checkout failed for $Directory" }
}

Get-PinnedSource https://github.com/FWGS/xash3d-fwgs.git engine e9b94dc1a89bcd8867e2d16b37cd6f1cbd4dbd1c
Get-PinnedSource https://github.com/FWGS/hlsdk-portable.git sdk/hlsdk-portable a5049a40ec852ea01d0f38f167e7c3227a850ccf
Get-PinnedSource https://github.com/ValveSoftware/halflife.git reference/valve-halflife b1b5cf5892918535619b2937bb927e46cb097ba1

New-Item -ItemType Directory -Force deps | Out-Null
$zip = 'deps/SDL2-devel-2.32.10-VC.zip'
curl.exe --fail --location --output $zip 'https://github.com/libsdl-org/SDL/releases/download/release-2.32.10/SDL2-devel-2.32.10-VC.zip'
if ($LASTEXITCODE -ne 0) { throw 'SDL2 download failed' }
if ((Get-FileHash $zip).Hash -ne 'AF347939395A58B365846AAEA27391E69F9EC9D4DD650D6AC40802159B418A6E') {
    throw 'SDL2 SHA-256 mismatch'
}
Expand-Archive -LiteralPath $zip -DestinationPath deps
```

Фактическое получение сделано через `git clone --depth 1 --recurse-submodules --shallow-submodules` с последующей
сверкой SHA и gitlinks. Блок выше показывает вариант восстановления по конкретным SHA после обновления веток
upstream. [Ревизии](01-foundation.md).

## Движок и тесты

```powershell
$root = (Get-Location).Path
New-Item -ItemType Directory -Force .baseline/build, run/half-life-x86 | Out-Null
Push-Location engine
try {
    python waf configure "--out=$root/.baseline/build/xash-win32" `
        "--sdl2=$root/deps/SDL2-2.32.10" -T release --enable-tests --enable-bundled-deps
    if ($LASTEXITCODE -ne 0) { throw 'Engine configure failed' }

    python waf build --alltests -j4
    if ($LASTEXITCODE -ne 0) { throw 'Engine build or tests failed' }

    python waf install "--destdir=$root/run/half-life-x86" -j4
    if ($LASTEXITCODE -ne 0) { throw 'Engine install failed' }
} finally {
    Pop-Location
}

Copy-Item deps/SDL2-2.32.10/lib/x86/SDL2.dll run/half-life-x86
```

Waf выбрал `HostX64/x86` и указатели 4 байта по умолчанию. `-8` для этого профиля не применяется.
`--enable-bundled-deps` фиксирует выбор библиотек и обходит наблюдаемый конфликт с MSYS2 `pkg-config`. Waf требует явный
`--destdir` для локальной установки, здесь используется стандартный `prefix=/`. При проверенной установке также был
передан `--alltests`, итог
18/18. [Исходные инструкции](../../engine/README.md#build-instructions), [локальная проверка](06-baseline-verification.md).

## Профиль SDL3 Windows x86

Для DP-003 используется SDL 3.4.18 VC. SHA-256 архива `SDL3-devel-3.4.18-VC.zip` —
`78d84602ae616cfe26b33a73b7d3b9b6b56e8a6650e53d92c9c6ca938f747acd`. Распаковать SDK в
`deps/SDL3-3.4.18`. [Релиз SDL](https://github.com/libsdl-org/SDL/releases/expanded_assets/release-3.4.18).

В окружении MSVC HostX64/x86 из каталога `engine` выполнить:

```powershell
python waf configure --out=../.baseline/build/xash-sdl3-x86 --use-sdl3 --sdl2=../deps/SDL3-3.4.18 -T release --enable-tests --enable-bundled-deps
python waf build --alltests -j4
$runtime = Join-Path (Split-Path -Parent (Get-Location).Path) 'run/sdl3-x86'
python waf install "--destdir=$runtime" -j4
Copy-Item ../deps/SDL3-3.4.18/lib/x86/SDL3.dll -Destination $runtime
```

Флаг `--use-sdl3` выбирает SDL3. Параметр `--sdl2` исторически называется так и задаёт путь к выбранному SDK. Для
игрового прогона подготовить `valve` отдельно от Steam SDL2 runtime. Проверять прямые импорты движка и клиентской DLL
раздельно.

Для обновлённого профиля используются gitlink libogg `be05b13e98b048f0b5a0f5fa8ce514d56db5f822`, Opus
`22244de5a79bd1d6d623c32e72bf1954b56235be` и MainUI `d99f745f8b7197a5ea7e3085563d0af9c2f9bed0`. Вложенный miniutl
остаётся на `048a416f4c54c501dfd728fd792bfdc9f2883f51`. mbedTLS `7238fc3a891a76e186da119e0c21e310c35f83e9` включает
каталог tf-psa-crypto в своём Git-дереве. С AR-008 изменения gitlinks и файлов входят в [проверенную серию](../../sources/README.md). Таблица в документе 01 описывает исходный эталон.

Steam `client.dll` импортирует SDL2.dll. Для Steam-прогона на SDL3 использован `sdl2-compat-2.32.74-win32-x86.zip` с
SHA-256 `538ea7ad3d155970c8efd4b1e282565753426815c28080a1255cd22102dde698`. Его SDL2.dll ставится рядом с SDL3.dll в
SDL3 runtime. Эталонный SDL2 runtime использует собственную SDL2.dll версии 2.32.10. Xash3D предупреждает об
экспериментальном статусе комбинации SDL3 с sdl2-compat. Сценарии игрового ввода и переключения окна проверены в
DP-004. [Релиз sdl2-compat](https://github.com/libsdl-org/sdl2-compat/releases/expanded_assets/release-2.32.74), [первый игровой прогон](../../run/sdl3-x86/sdl3-steam-compat.log).

### Сборка экспериментального Vulkan-модуля

`VULKAN_SDK` должен указывать на SDK с заголовками Vulkan **1.4.363** и `VK_KHR_swapchain_maintenance1`. Waf берёт
`glslc` (shaderc **v2026.4**) и `spirv-val` (SPIRV-Tools **v2026.4**) из того же SDK. При конфигурации проверяются пути
и версии. Инструменты нужны на машине сборки. Игровой модуль получает Vulkan loader через SDL3.

Из каталога `engine` в окружении MSVC HostX64/x86:

```powershell
if (-not $env:VULKAN_SDK) { throw "Set VULKAN_SDK to the installed SDK root" }
$out = '../.baseline/build/xash-vulkan-vk002'
python waf configure "--out=$out" --use-sdl3 --sdl2=../deps/SDL3-3.4.18 -T release --enable-bundled-deps --enable-vulkan
python waf build --targets=xash,ref_vulkan -j4
$stage = Join-Path (Resolve-Path $out).Path 'install-check'
python waf install --targets=xash,ref_vulkan "--destdir=$stage" -j4
```

Для чистого повтора выберите новый `--out`. Цель `ref_vulkan` компилирует `*.vert` и `*.frag` в SPIR-V для Vulkan 1.4 и
проверяет их через `spirv-val`. Установка кладёт DLL рядом с каталогом `ref_vulkan/shaders` для SPIR-V. Пара `probe`
проверяет цепочку сборки и установки. В пробном режиме используется очистка цвета. Для предпросмотра мира требуются
дополнительные
параметры. [Конфигурация](../../.baseline/logs/vk002-configure.log), [сборка](../../.baseline/logs/vk002-build.log), [установка](../../.baseline/logs/vk002-install.log), [PE](../../.baseline/logs/vk002-pe.log), [хеши SDK и артефактов](../../.baseline/logs/vk002-artifacts.log).

Для игрового прогона используйте отдельную копию существующего SDL3 runtime. Поместите совместимые `xash.dll`,
`ref_vulkan.dll` и каталог `ref_vulkan/shaders` одной сборки рядом с `xash3d.exe`. Сверьте фактический renderer в логе.
Модуль Win32 экспортирует `GetRefAPI` и импортирует SDL3.dll. Запуск установленного модуля вывел диагностический кадр,
затем перешёл на OpenGL и загрузил `c1a0`. [Журнал запуска](../../run/tls-test-x86/vk002-runtime.log).

Конфигурация завершается с указанием требуемого SDK, если `VULKAN_SDK` отсутствует, и с точным путём, если в SDK нет
компилятора. Ошибка GLSL останавливает сборку и оставляет предыдущий проверенный SPIR-V на месте. После восстановления
исходника Waf повторно собрал затронутый
шейдер. [Нет SDK](../../.baseline/logs/vk002-no-sdk.log), [нет компилятора](../../.baseline/logs/vk002-missing-glslc.log), [ошибка GLSL](../../.baseline/logs/vk002-invalid-shader.log), [повторная сборка](../../.baseline/logs/vk002-incremental.log).

- `-ref vulkan` без preview выполняет пробу и возвращает управление штатному выбору рендерера.
- `-ref vulkan -vk-preview` оставляет диагностическое окно. Для мира добавить `-vk-world-preview +map c1a0`. Для
  проверки геометрии Studio добавить `-vk-studio-preview`, для однократного BMP — `-vk-texture-preview-capture`. Полные
  параметры изолированных запусков с `-nosound` и результаты приведены
  в [сверке](06-baseline-verification.md#audit-20261213).
- `-ref gl` выбирает рабочий OpenGL напрямую.

Предпросмотр требует Vulkan 1.4 и KHR surface/swapchain maintenance1. [Журнал](../../.baseline/logs/vk14-preview.log).

### Контрольный профиль DP-008

Профиль Win32 x86 использует OpenGL, SDL 3.4.18 VC, sdl2-compat 2.32.74 и встроенные зависимости. Инструменты прогона —
Python 3.13.13, Waf 2.1.9, MSVC HostX64/x86 19.51.36260 и Windows SDK 10.0.26100.0. Исходная ревизия движка, актуальные
gitlinks и хеши изменённых исходников перечислены в паспорте. Vulkan выключен для контрольной
сборки. [Паспорт](../../.baseline/logs/dp008-final-profile.log), [конфигурация](../../.baseline/logs/dp008-final-configure.log).

Из каталога `engine` в окружении MSVC HostX64/x86:

```powershell
python waf configure --out=../.baseline/build/xash-sdl3-dp008 --use-sdl3 --sdl2=../deps/SDL3-3.4.18 -T release --enable-tests --enable-bundled-deps
$targets = 'xash3d,xash,filesystem_stdio,ref_gl,menu,vgui,test_interface,test_caseinsensitive,test_no-init,test_strings,test_build,test_filebase,test_fileext,test_efp,test_atoi,test_parsefile,test_atlas,test_swapstruct,test_siphash,test_hullsize,test_utflib,test_sha256,test_filecopy,xash_tests'
python waf build "--targets=$targets" --alltests -j4
```

Для чистого повтора задать новый каталог `--out`. Явный набор целей включает игровые бинарники и все 18 тестовых целей
профиля. Для прогона используется существующий `extras.pk3`. Сборка прошла с кодом 0, тесты 18/18. Прямой запуск
`xash_tests.exe -dev 2 -runtests -log dp008-final-embedded-run.log` из каталога `engine` внутри build output с SDL3.dll
в PATH вернул 0 и 8 287 успешных
проверок. [Waf](../../.baseline/logs/dp008-final-build.log), [встроенные тесты](../../.baseline/logs/dp008-final-embedded.log).

В существующем изолированном `run/tls-test-x86` на время проверки подставлены шесть бинарников из build output:
`game_launch/xash3d.exe`, `engine/xash.dll`, `filesystem/filesystem_stdio.dll`, `ref/gl/ref_gl.dll`,
`3rdparty/mainui/menu.dll`, `3rdparty/freevgui/vgui.dll`. Файлы тестового runtime восстановлены после прогона. Хеши
Steam DLL и карт `c0a0`, `c0a0a` совпали с SDL2-эталоном. Снимок процесса подтвердил загрузку всех десяти ожидаемых
модулей из тестового runtime, включая обе SDL DLL. PE показывает прямой импорт SDL3 у движка и SDL2 у Steam
client. [PE и SHA-256](../../.baseline/logs/dp008-final-pe.log), [загруженные модули и SHA-256](../../.baseline/logs/dp008-final-loaded.log).

| Сценарий              | Воспроизведение и результат                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
|-----------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Меню                  | `xash3d.exe -ref gl -game valve -windowed -width 1024 -height 768 -nointro -nowriteconfig -dev 2 -log dp008-final-menu.log +fps_max 0 +gl_vsync 0 +wait 240 +vid_info +quit`. Инициализация MainUI и GL, WASAPI 44100 Гц, штатный выход. [Журнал](../../run/tls-test-x86/dp008-final-menu.log).                                                                                                                                                                                                                                                                 |
| Save/load             | С теми же аргументами видео и новым логом запустить `+map c0a0 +exec codex-dp008-final.cfg`. В cfg по отдельной строке: `wait 2400`, `viewpos`, `save codex_dp008_final`, `wait 180`, `load codex_dp008_final`, `wait 350`, `echo DP008_SAVE_DONE`, `viewpos`, `quit`. Подтверждены запись, повторная загрузка `c0a0` и дальнейшая обработка команд. [Журнал](../../run/tls-test-x86/dp008-final-save.log).                                                                                                                                                     |
| Вступительный маршрут | С теми же аргументами видео и новым логом запустить `+host_framerate 0.02 +map c0a0 +wait 16000 +echo DP008_ROUTE_DONE +quit`. При фиксированном шаге проверены титры, триггеры объявлений и естественный переход `c0a0 → c0a0a [c0a0toa]`, затем `c0a0b [c0a0tob]`. [Журнал SDL3](../../run/tls-test-x86/dp008-final-route.log), [эталонный порядок SDL2](../../run/half-life-x86/baseline-route-repeat.log).                                                                                                                                                  |
| Возврат к SDL2        | Запустить тот же сценарий запуска `c0a0` из `run/half-life-x86` с `-ref gl -game valve -windowed -width 1024 -height 768 -nointro -nowriteconfig -dev 2 -log dp008-final-sdl2-rollback.log +fps_max 0 +gl_vsync 0 +map c0a0 +wait 2500 +quit`. Используется эталонный `xash.dll` SHA-256 `BC6A9CBE07863DCACF085743C285C576334290239A569DA1471EA88D20AC2C69`. Проверены загрузка SDL2 2.32.10 из этого runtime, GL, `c0a0` и код 0. [Журнал](../../run/half-life-x86/dp008-final-sdl2-rollback.log), [модули](../../.baseline/logs/dp008-final-sdl2-loaded.log). |

В контрольном профиле остаются предупреждение Xash3D о sdl2-compat, предупреждения MSVC C4333/C5287 и сообщения об
отсутствующих файлах состояния соседних карт при первом посещении. Последние встречались в исходном маршруте SDL2. Оба
проверенных перехода SDL3 завершились `Game started`. Сравнение длительности кадров относится к PF-003, повторное
использование процесса после повреждённой карты к задачам SE, альтернативная сборка CMake к DP-007. Результаты приёмки
устройств и окна записаны ниже по DP-004.

### Сравнение SDL2 и SDL3 по DP-004

На одном ПК проверены исходный Steam SDL2/OpenGL и текущий SDL3/OpenGL через sdl2-compat. SHA-256 `hl.dll` и
`client.dll` совпали между runtime. Оба запуска прошли меню, `c0a0`, запись и чтение сохранения и переход командой
`changelevel c0a0a`. Исходный SDL2 открыл DirectSound на 44100
Гц. [SDL2](../../run/half-life-x86/dp004-route-sdl2.log), [первый маршрут SDL3](../../run/tls-test-x86/dp004-route-sdl3.log).

В SDL3 начальный и повторный fullscreen используют один путь. Borderless выбирает desktop fullscreen SDL, а при отказе
эксклюзивного режима движок повторяет запрос с borderless. В ограниченном прогоне проверена обработка
`DISP_CHANGE_FAILED`, на рабочем столе Windows подтверждён эксклюзивный fullscreen. В обеих проверках SDL3 вернула окно
1024×768 после desktop fullscreen 2560×1440. Значение `fullscreen` отражает фактически применённый режим. Логические
размеры и размеры drawable совпали на проверенном дисплее. Проверены запуск сразу в borderless и сохранение окна при
переходе Vulkan →
OpenGL. [Рабочий стол SDL2](../../run/half-life-x86/dp004-desktop-sdl2-modes.log), [рабочий стол SDL3](../../run/tls-test-x86/dp004-desktop-sdl3-modes.log), [fallback SDL3](../../run/tls-test-x86/dp004-paired-sdl3-modes.log), [запуск borderless](../../run/tls-test-x86/dp004-startup-borderless.log), [переход Vulkan → GL](../../run/tls-test-x86/dp004-vk-window-fallback.log).

На физическом GameSir G7 Pro 8K SDL3 увидела устройство как `XInput Controller`. Временная трасса SDL событий
подтвердила четыре оси стиков, триггеры и кнопки. Отдельный прогон зафиксировал отключение, повторное обнаружение и
дальнейшие события стика и кнопок. В SDL2-прогоне этот контроллер не был обнаружен, что зафиксировано отдельно от
работоспособности SDL3. Временные метки удалены, обычная узкая сборка `xash`
прошла. [SDL3 ввод](../../run/tls-test-x86/dp004-sdl3-pad-repeat.log), [SDL3 hot-plug](../../run/tls-test-x86/dp004-sdl3-pad-hotplug.log), [SDL2](../../run/half-life-x86/dp004-sdl2-pad.log), [сборка](../../.baseline/logs/dp004-clean-build.log).

В окне SDL3 с оригинальной Steam client DLL проверены управление камерой после возврата в игру, ненулевые смещения мыши
в relative mode и ввод символа с русской раскладки в консоли. Трасса фиксирует пары focus lost/gained при переключении
окон. [Камера](../../run/tls-test-x86/dp004-sdl3-interactive.log), [relative mode](../../run/tls-test-x86/dp004-sdl3-mouse.log), [символ в консоли](../../run/tls-test-x86/dp004-sdl3-io.log), [фокус](../../run/tls-test-x86/dp004-sdl3-wasapi-desktop.log).

С принудительным DirectSound после смены системного выхода поток остался на прежнем endpoint, а позиция буфера
остановилась. С WASAPI тот же логический stream на 44100 Гц переходил с HDMI на FiiO KA11 и обратно, позиция буфера
продолжила обновляться. SDL3 теперь выбирает аудиобэкенд по умолчанию самостоятельно. В чистой сборке выбран WASAPI,
маршрут с сохранением, восстановлением и переходом прошёл. Для совместимых модов сохраняется явное задание
`SDL_AUDIO_DRIVER=directsound`. Прежнее имя `SDL_AUDIODRIVER=directsound` проверено отдельным
запуском. [DirectSound](../../run/tls-test-x86/dp004-sdl3-audio-switch.log), [переключение WASAPI](../../run/tls-test-x86/dp004-sdl3-wasapi-desktop.log), [итоговый маршрут](../../run/tls-test-x86/dp004-final-wasapi-route.log), [legacy override](../../run/tls-test-x86/dp004-legacy-audio-override.log).

При `fps_max 60` и выключенном VSync одинаковый интервал командного буфера `wait 1200` занял 10,009 с на SDL2 и 10,015 с
на SDL3 по внешним монотонным часам. Это контроль продвижения игрового цикла и ограничения частоты. Распределение
длительности отдельных кадров измеряется в
PF-003. [Таймер SDL2](../../run/half-life-x86/dp004-timer-sdl2.log), [таймер SDL3](../../run/tls-test-x86/dp004-timer-sdl3.log).

## Portable SDK x86

Для штатного x86 запуска с парой DLL из локальной установки этот шаг необязателен. Собранная пара нужна для отдельного
профиля с исходниками игры.

```powershell
$root = (Get-Location).Path
Push-Location sdk/hlsdk-portable
try {
    python waf configure "--out=$root/.baseline/build/hlsdk-waf-x86" -T release
    if ($LASTEXITCODE -ne 0) { throw 'SDK configure failed' }
    python waf build -j4
    if ($LASTEXITCODE -ne 0) { throw 'SDK build failed' }
} finally {
    Pop-Location
}
```

Выходы — `.baseline/build/hlsdk-waf-x86/dlls/hl.dll` и `.baseline/build/hlsdk-waf-x86/cl_dll/client.dll`. Успешный
маршрут выбран после попыток CMake с генераторами Visual Studio и Ninja. Профиль опций взят из upstream
`mod_options.txt`. [Фактический cache](../../.baseline/build/hlsdk-waf-x86/c4che/_cache.py), [результаты попыток](06-baseline-verification.md).

## Локальный запуск с установленной игрой

Задать путь к легально установленной Half-Life 1, у которой есть `valve/liblist.gam` и собственные x86 DLL. В новой
изолированной копии бинарников SDL2 скопировать игровые данные `valve` без личных файлов, чтобы сохранить WAD, карты,
модели, звук, ресурсы интерфейса и зависимости, включая данные в PAK при их наличии. Команда ниже сохраняет
установленный FWGS `valve/extras.pk3` в runtime и не пишет в Steam.

```powershell
$halfLife = 'E:/Games/Steam/steamapps/common/Half-Life'
$runtime = Join-Path (Resolve-Path .baseline/tmp).Path ("steam-gl-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $runtime | Out-Null
Copy-Item -Path run/half-life-x86/*.dll,run/half-life-x86/*.exe -Destination $runtime
New-Item -ItemType Directory -Path (Join-Path $runtime 'valve') | Out-Null
Copy-Item -LiteralPath run/half-life-x86/valve/extras.pk3 -Destination (Join-Path $runtime 'valve') -ErrorAction Stop
$valve = Join-Path $halfLife 'valve'
foreach ($file in @('liblist.gam', 'cl_dlls/client.dll', 'dlls/hl.dll')) {
    if (-not (Test-Path -LiteralPath (Join-Path $valve $file) -PathType Leaf)) {
        throw "Required game file not found: $file"
    }
}

robocopy $valve (Join-Path $runtime 'valve') /E /R:1 /W:1 /XJ /XD save /XF extras.pk3 config.cfg config.cfg.bak userconfig.cfg autoexec.cfg
if ($LASTEXITCODE -ge 8) { throw 'Half-Life asset copy failed' }

Push-Location $runtime
try {
    .\xash3d.exe -nosound -noip -noip6 -nowriteconfig -ref gl -game valve -console -dev 2 -log smoke.log +map c0a0
} finally {
    Pop-Location
}
```

Исходные проверки вступления и записи/чтения описаны в [06](06-baseline-verification.md). В этом примере звук выключен.
Для Portable создавать отдельную копию, заменять в ней обе DLL и записывать их хеши. Не смешивать с профилем Steam.
