# 01. Исходная база

Lambda Reframe — проект модернизации Half-Life. Этот снимок предназначен для локальной разработки под Windows x86. Три независимых Git checkout в одном рабочем каталоге, с shallow-историей. Сравнение SDK относится к указанным снимкам, а не к розничной версии игры 1998 года.

| Каталог | Роль | Ревизия |
|---|---|---|
| [engine](../../engine) | Xash3D FWGS, совместимый движок, файловая система, launcher и рендереры | [e9b94dc1a89bcd8867e2d16b37cd6f1cbd4dbd1c](https://github.com/FWGS/xash3d-fwgs/tree/e9b94dc1a89bcd8867e2d16b37cd6f1cbd4dbd1c) |
| [reference/valve-halflife](../../reference/valve-halflife) | Публичный SDK Valve для сверки игровой логики и интерфейсов. GoldSrc и коммерческие игровые данные здесь отсутствуют. | [b1b5cf5892918535619b2937bb927e46cb097ba1](https://github.com/ValveSoftware/halflife/tree/b1b5cf5892918535619b2937bb927e46cb097ba1) |
| [sdk/hlsdk-portable](../../sdk/hlsdk-portable) | Собираемая пара игровых DLL для проверок совместимости и отдельного профиля разработки | [a5049a40ec852ea01d0f38f167e7c3227a850ccf](https://github.com/FWGS/hlsdk-portable/tree/a5049a40ec852ea01d0f38f167e7c3227a850ccf) |

`deps/` содержит официальный SDL2 development package. `.baseline/build/` и `.baseline/logs/` содержат локальную сборку и логи. `run/half-life-x86/` используется как рабочий каталог движка. Содержимое Steam проверялось только на чтение.

## Зависимости и условия использования

Код движка с заголовком FWGS лицензирован под GPL-3.0-or-later. У отдельных компонентов собственные лицензии. Оба SDK содержат Half Life 1 SDK LICENSE. Текст разрешает бесплатное распространение SDK и его модификаций с сохранением файла лицензии и уведомлений. Перед распространением совместного продукта следует отдельно проверить применимость условий всех компонентов, включая границу DLL. Коммерческие ресурсы в checkout и в поставку проекта не входят. [Заголовок FWGS](../../engine/Documentation/gpl_copyright_header.h), [Valve SDK](../../reference/valve-halflife/LICENSE), [Portable SDK](../../sdk/hlsdk-portable/LICENSE).

- Официальный [SDL2 2.32.10 VC development package](https://github.com/libsdl-org/SDL/releases/download/release-2.32.10/SDL2-devel-2.32.10-VC.zip), версия из CI Xash3D. Лицензия zlib. Фактический SHA-256 файла `af347939395a58b365846aaea27391e69f9ec9d4dd650d6ac40802159b418a6e`. [CI](../../engine/.github/workflows/c-cpp.yml), [лицензия SDL2](../../deps/SDL2-2.32.10/LICENSE.txt).
- Windows x86 использует Waf, SDL2 и встроенные варианты зависимостей, включая Ogg/Vorbis/Opus, mpg123, bzip2 и mbedTLS. MainUI и FreeVGUI подключены отдельными submodule. Конфигурация CMake Portable имеет собственный FreeVGUI на другой ревизии. [Waf](../../engine/wscript), [CMake SDK](../../sdk/hlsdk-portable/CMakeLists.txt).
- В Valve SDK gitlinks отсутствуют. У Portable `freevgui` находится на `73bfb4659f3d9eb28b79e5b26baea8c6b888d5eb`. Вложенные gitlinks движка также сверены с HEAD. Пропуски ниже соответствуют `update = none` в конфигурации upstream. [Движок](../../engine/.gitmodules), [Portable](../../sdk/hlsdk-portable/.gitmodules).

## Различия Valve SDK и Portable

| Участок | Наблюдаемое отличие и значение |
|---|---|
| Сборка и DLL | Portable добавляет CMake и Waf, раздельные цели client/server, платформенный экспорт, настройки имени и разрядности. В Windows Win32 режим `GOLDSOURCE_SUPPORT=ON` подключает дополнительные части клиента, включая VGUI. Базовые точки входа `GetEntityAPI2` и `Initialize` сохранены. Одинаковые имена экспортов сами по себе не доказывают совместимость. [CMake клиента](../../sdk/hlsdk-portable/cl_dll/CMakeLists.txt), [серверные экспорты](../../sdk/hlsdk-portable/dlls/cbase.cpp#L106), [клиентские экспорты](../../sdk/hlsdk-portable/cl_dll/cdll_int.cpp#L148). |
| Расширения Xash3D | `HUD_MobilityInterface` принимает версионированную таблицу, `IsXashFWGS` проверяет, была ли она получена. Это способ задействовать расширения и сохранить маршрут обычного `Initialize`. [Portable](../../sdk/hlsdk-portable/cl_dll/cdll_int.cpp#L318). |
| Предсказание | Обе версии используют `PM_Move` на клиенте и сервере, а `HUD_PostRunCmd` обслуживает локальное предсказание оружия. Эти контракты нужны для совместимости. При изменении движения проверять одинаковые команды, seed, hull и результат коррекции на обеих сторонах. [Valve PM](../../reference/valve-halflife/pm_shared/pm_shared.c#L3326), [Portable PM](../../sdk/hlsdk-portable/pm_shared/pm_shared.c#L3376), [Portable prediction](../../sdk/hlsdk-portable/cl_dll/hl/hl_weapons.cpp#L1034). |
| AI | В `SquadRemove` Valve сравнивает членство с `this`, Portable с `pRemove`. Меняется удаление члена отряда. Это влияет на размер группы, от которого зависит атака houndeye. [Valve](../../reference/valve-halflife/dlls/squadmonster.cpp#L168), [Portable](../../sdk/hlsdk-portable/dlls/squadmonster.cpp#L166), [houndeye](../../sdk/hlsdk-portable/dlls/houndeye.cpp). |
| Оружие | Portable с фактическим `CROWBAR_FIX_RAPID_CROWBAR=ON` ставит задержку 0,25 с перед ранним выходом при ударе по мёртвой цели. В исходнике Valve этот выход сразу возвращает управление. `SATCHEL_OLD_BEHAVIOUR=OFF` также входит в профиль Portable. README описывает историю опций, а для сравнения поведения нужны итоговый cache и код каждой ветки. [Опции](../../sdk/hlsdk-portable/mod_options.txt), [Valve crowbar](../../reference/valve-halflife/dlls/crowbar.cpp#L270), [Portable crowbar](../../sdk/hlsdk-portable/dlls/crowbar.cpp#L291), [Portable satchel](../../sdk/hlsdk-portable/dlls/satchel.cpp#L352). |

Для эталонного x86-прогона выбран профиль с исходной парой DLL из локальной установки. Встроенная совместимость с расширенными структурами HL25 проверяется отдельно от совместимости со старыми Win32 DLL. Portable рассматривается как отдельный профиль, поскольку исходники уже показывают разницу поведения. Замена пары DLL не требуется для сборки движка.

## Gitlinks движка

| Каталог относительно engine | Gitlink | Состояние |
|---|---|---|
| `3rdparty/MultiEmulator` | `e369abc23c49310b0f5e58f12fef6f46563b0d21` | HEAD совпадает |
| `3rdparty/bzip2/bzip2` | `66c46b8c9436613fd81bc5d03f63a61933a4dcc3` | HEAD совпадает |
| `3rdparty/extras/xash-extras` | `12190635bb007566cd587a75e31e9e7cdf0574cb` | HEAD совпадает |
| `3rdparty/freevgui` | `410c35cd7ed4271ebc0b49ddb5351a248447c319` | HEAD совпадает |
| `3rdparty/gl-wes-v2` | `5af92b047f3ba5c8a54a3e0b88442c01feb45e1c` | Пропущен upstream |
| `3rdparty/gl4es/gl4es` | `a025615bc79ac43ec911dced8fe5b8eb45a0b72d` | Пропущен upstream |
| `3rdparty/glslang/glslang` | `37b5bd7264c2c4acfa6f11826c29a16ab6a2a699` | Пропущен upstream |
| `3rdparty/libbacktrace/libbacktrace` | `0b9b49cf4a2c9229fc052d6716e1528b2f23e91a` | HEAD совпадает |
| `3rdparty/libogg/libogg` | `7cf42ea17aef7bc1b7b21af70724840a96c2e7d0` | HEAD совпадает |
| `3rdparty/library_suffix` | `0d4aec027312308d60de0f8eb087a68ce09623d6` | HEAD совпадает |
| `3rdparty/maintui` | `81b51637dfea2ee16f96aa2fabb7d5e5e2b8d3ee` | Пропущен upstream |
| `3rdparty/mainui` | `8981066ab977758653751e54e9083f289c0c3503` | HEAD совпадает |
| `3rdparty/mbedtls/mbedtls` | `7238fc3a891a76e186da119e0c21e310c35f83e9` | HEAD совпадает |
| `3rdparty/mpg123/mpg123` | `20c59b07437ea6908a5b7bcb9dc43cb2833c0dcd` | HEAD совпадает |
| `3rdparty/nanogl` | `cf7ccf7173a7b616d29096380c2df2b0f1a0db3c` | Пропущен upstream |
| `3rdparty/opengnm-psbc/Vulkan-Headers` | `c46850864f4661461b0f6cb9922c058ffea4915e` | Пропущен upstream |
| `3rdparty/opengnm-psbc/opengnm-psbc` | `28697f007862427ebec54388ec972ce6e3545912` | Пропущен upstream |
| `3rdparty/opengnm/opengnm` | `4b295ca54c82c83acf308d1c646a2dfa9ae57350` | Пропущен upstream |
| `3rdparty/opus/opus` | `82ac57d9f1aaf575800cf17373348e45b7ce6c0d` | HEAD совпадает |
| `3rdparty/opusfile/opusfile` | `3ecc22aa0a4430f61c2403d57370a089536d197a` | HEAD совпадает |
| `3rdparty/vorbis/vorbis-src` | `bb4047de4c05712bf1fd49b9584c360b8e4e0adf` | HEAD совпадает |
| `3rdparty/bzip2/bzip2/tests/input/bzip2-testfiles` | `35405e1f88802c5c0169c8a61a2ca2881897eecc` | HEAD совпадает |
| `3rdparty/mainui/miniutl` | `048a416f4c54c501dfd728fd792bfdc9f2883f51` | HEAD совпадает |

## Ведомость DP-001 для Windows x86

Три ревизии сверены по HEAD. Сборочные параметры зафиксированы в [02-build-and-run.md](02-build-and-run.md), успешные команды и проверки PE в [06-baseline-verification.md](06-baseline-verification.md). Оба checkout используют Waf 2.1.9. Для Portable сборки включены CLIENT_WEAPONS, CROWBAR_FIX_RAPID_CROWBAR, SPEAKABLE_TARGETS и HD_HUD_DEFAULT. Источник флагов — локальный кэш Waf. Идентификаторы пары DLL записаны в протоколе baseline.

| Группа | Источник и условия включения | Решение для следующего этапа |
| --- | --- | --- |
| SDL 2.32.10 VC x86 | Заголовки и import library из `deps/SDL2-2.32.10`. `xash.dll` импортирует поставляемый SDL2.dll. | Проверить SDL3 отдельной сборкой по DP-003. |
| Ogg, Vorbis, Opus и Opusfile | Vendored gitlinks из таблицы выше. В каталоге Waf есть ogg, vorbis, vorbisfile, opus и opusfile в виде x86 .lib. | Обновлять связанными группами по DP-005. |
| mpg123 и bzip2 | Vendored gitlinks. Обе x86 библиотеки присутствуют в выводе Waf. | Проверить обновления и чтение форматов по DP-005. |
| miniz | Код в составе закреплённого движка. В bundled-профиле собран `miniz.lib`. | Проверить обновление в группе сжатия по DP-005. |
| mbedTLS | Vendored gitlink. Собран `mbedtls.lib`. | Проверить обновление отдельно со сценарием TLS по DP-006. |
| MainUI, FreeVGUI, extras | MainUI и его miniutl, FreeVGUI и xash-extras закреплены gitlinks. Win32 x86 использует menu.dll и vgui.dll. Portable имеет отдельный gitlink FreeVGUI. | Оценить изменения отдельно по DP-006. Системный FreeType не считать импортом данного runtime. |
| MultiEmulator и library_suffix | Vendored gitlinks. Обе статические цели присутствуют в выводе Win32. | Сверить назначение и обновления по DP-006. |
| libbacktrace и YY-Thunks | Waf проходит конфигурацию обёрток. Для текущего MSVC артефакт YY-Thunks отсутствует, поддержка XP отключена. Отдельного libbacktrace в выводе Win32 нет. | Отложить до требования целевой платформы. |
| Остальные gitlinks и вложенные тестовые данные | Восемь пропущенных checkout отмечены в таблице выше. Вложенный набор bzip2 относится к тестовым данным. | Сохранять профильный статус. Новые зависимости Vulkan выбирать по VK-002. |
| Windows, GL и инструменты | DLL системы поставляются ОС. GL контекст проверен через драйвер NVIDIA. Прямые PE-импорты записаны отдельно от динамической загрузки модулей. Python 3.13.13, MSVC 19.51.36260.0 и Windows SDK 10.0.26100.0 зафиксированы в рабочем рецепте. | Сохранить версии для сравнения. CMake 4.3.2 остаётся отдельной проверкой DP-007. |

[Импорты PE](../../.baseline/logs/dp-001-pe-imports.log), [конфигурация движка](../../.baseline/logs/engine-configure-stage.log), [кэш Portable](../../.baseline/build/hlsdk-waf-x86/c4che/_cache.py).

Первое обновление по DP-005 — libogg 1.3.6, тег `v1.3.6`, SHA `be05b13e98b048f0b5a0f5fa8ce514d56db5f822`. Таблица gitlinks выше описывает исходный эталон. Bundled Vorbis имеет версию 1.3.7. [Стабильные версии Xiph](https://xiph.org/downloads/).

Opus обновлён до `v1.6.1`, SHA `22244de5a79bd1d6d623c32e72bf1954b56235be`. В Waf исключены два вспомогательных файла upstream, попадавшие в шаблон исходников библиотеки. Opusfile сохранён на `3ecc22aa0a4430f61c2403d57370a089536d197a` от 2024 года, поскольку опубликованный тег 0.12 старше закреплённой ревизии. [Выпуски Opus](https://opus-codec.org/), [выпуски Opusfile](https://github.com/xiph/opusfile/releases).

mpg123 оставлен на закреплённом релизе 1.33.7. Bundled miniz обновлён до 3.1.2 копированием официальных amalgamation-файлов `miniz.c` и `miniz.h`. SHA-256 архива `f0446d863f9c19926ad9483c523fdc42e42b8d4a6a431d27e09d49c79a140d9a`. bzip2 сохранён на закреплённой ветке 1.1.0-fwgs, которую использует Waf. [Релиз miniz](https://github.com/richgel999/miniz/releases/tag/3.1.2), [релиз mpg123](https://www.mpg123.org/download.shtml), [ветки bzip2](https://sourceware.org/bzip2/downloads.html).

В DP-006 MainUI обновлён до `d99f745f8b7197a5ea7e3085563d0af9c2f9bed0`. Его miniutl остаётся на `048a416f4c54c501dfd728fd792bfdc9f2883f51`. В Win32 MainUI использует платформенный рендеринг шрифтов, системный FreeType в этой конфигурации не подключён. FreeVGUI, MultiEmulator, library_suffix и mbedTLS на дату сверки совпадали с HEAD своих upstream. Исходные SHA сохранены в таблице эталона выше.

### Решения DP-006 для SDL3 Win32

| Компонент | Фиксация и решение | Проверка |
| --- | --- | --- |
| MainUI и miniutl | Обновление MainUI принято. miniutl сохранён на указанном выше SHA, поскольку интерфейс работает с обновлённым меню. Группа откатывается вместе с `menu.dll`. | Собран x86 `menu.dll`. Движок инициализирует расширенный Menu API, журнал фиксирует растеризацию шрифтов. Экран новой игры и список сохранений проверены на этой ревизии MainUI. [Прогон](../../run/tls-test-x86/dp006-final-runtime.log), [новая игра](../../.baseline/logs/dp006-newgame.png), [загрузки](../../.baseline/logs/dp006-loadgame.png). |
| FreeVGUI | Сохранён `410c35cd7ed4271ebc0b49ddb5351a248447c319`. Это отдельный support-модуль для действующего Steam Win32 client. Вернуться к оценке при смене ABI клиента или его поддерживаемой архитектуры. | Собран x86 `vgui.dll`, support-модуль согласовал API 1 с движком, затем загружена Steam client DLL и карта. [Прогон](../../run/tls-test-x86/dp006-final-runtime.log). |
| GDI, FreeType и альтернативный STB | MainUI и FreeVGUI используют Win32 GDI в выбранной сборке. Отдельный FreeType и альтернативный STB backend MainUI здесь не требуются. Повторить проверку шрифтов при выборе другого backend или переносе профиля с Windows. | `dumpbin` подтверждает импорт `GDI32.dll` в обоих UI DLL и отсутствие импорта FreeType. Ветка Win32 MainUI и флаги FreeVGUI сверены с исходниками. [PE](../../.baseline/logs/dp006-final-pe.log), [MainUI](../../engine/3rdparty/mainui/font/FontManager.cpp#L492), [FreeVGUI](../../engine/3rdparty/freevgui/wscript#L42). |
| library_suffix | Сохранён `0d4aec027312308d60de0f8eb087a68ce09623d6`. Профиль сохраняет соглашение об именах игровых библиотек. Пересмотреть при добавлении другой архитектуры или изменении схемы поиска DLL. | Целевая сборка подтянула статическую библиотеку для engine и FS. Прогон нашёл и загрузил обе оригинальные игровые DLL через обычный resolver, затем загрузил карту. [Вызовы resolver](../../engine/engine/common/lib_common.c#L138), [прогон](../../run/tls-test-x86/dp006-final-runtime.log). |
| MultiEmulator | Сохранён `e369abc23c49310b0f5e58f12fef6f46563b0d21` как часть текущей сборки клиента для legacy GoldSrc connect. Сетевые сценарии с внешними серверами относятся к очереди MP. | Собран вместе с engine, целевой `test_sha256` прошёл четыре вектора, включая многоблочные сообщения. [Сборка и тест](../../.baseline/logs/dp006-final-build.log), [тестовые данные](../../engine/3rdparty/MultiEmulator/tests/test_sha256.c). |
| mbedTLS и TF-PSA-Crypto | Сохранён `7238fc3a891a76e186da119e0c21e310c35f83e9`. TF-PSA-Crypto входит в дерево этой ревизии. В локальной конфигурации включён P-521, проверка сертификата при отсутствии CA обязательна. Из 118 сертификатов три с неподдерживаемой подписью SHA-1 остались исключением. Пересмотреть при обновлении набора доверия или требований TLS. | Сборка статической библиотеки и engine прошла. Доверенный loopback-сервер P-521 отдал файл с проверенным содержимым. С набором CA, который не доверял тестовому сертификату, и с повреждённым PEM движок отклонил загрузку до HTTP-запроса. [Разбор CA](../../.baseline/logs/dp006-ca-p521.log), [доверенный сервер](../../run/tls-test-x86/dp006-final-tls-trusted.log), [недоверенный сертификат](../../run/tls-test-x86/dp006-final-tls-untrusted.log), [повреждённый CA](../../run/tls-test-x86/dp006-final-tls-invalid-ca.log), [отсутствующий CA](../../run/tls-test-x86/tls-no-ca.log). |
| xash-extras | Сохранён `12190635bb007566cd587a75e31e9e7cdf0574cb`. Для узкой проверки повторно использован существующий `extras.pk3` контрольного профиля. Пересмотреть при обновлении ресурсов или изменении порядка монтирования. | Движок смонтировал 151 запись и прочитал `gamepad_presets/xbox.cfg` из архива. Контрольный SHA-256 архива записан в журнале. [Поиск ресурса](../../run/tls-test-x86/dp006-final-runtime.log), [хеш](../../.baseline/logs/dp006-final-pe.log). |

SDL и кодеки учтены в DP-003 и DP-005. Libbacktrace для Win32 и отсутствующий объект YY-Thunks в текущую сборку не входят. Проверять их при появлении отдельного требования к платформе или совместимости с XP. Профили GLES-обёрток, TUI и консольные платформы отложены до появления соответствующей цели сборки. Vulkan SDK и шейдерные инструменты учитываются отдельно по VK-002. [Условия Waf](../../engine/wscript#L107), [лог конфигурации Win32](../../.baseline/logs/dp008-clean-configure.log).
