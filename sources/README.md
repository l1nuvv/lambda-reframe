# Lambda Reframe · AR-008 · исходники и восстановление

13 декабря 2026 · Windows x86 · [критерии и протокол](#proof)

**Версия проекта — commit корня.** Он хранит [lock.json](lock.json), серию `NN-*.patch` для Xash3D,
отдельный [патч VVL](vvl.patch) и [restore.py](restore.py). В lock находятся URL и исходные SHA, контрольная
сумма изменений, проверенные архивы и инструменты. Gitlinks принадлежат деревьям этих SHA с поправками из
серии. Таблицы старых прогонов в документации описывают прошлое. Для обновления не нужно править их SHA.

**После работы Codex сначала проверяйте `python sources/restore.py . --check`.** Корневой `git status`
не видит вложенные изменения. Не пересоздавайте рабочий каталог, пока новая версия не проверена по коммиту
из другой копии. Локальный коммит защищает от потери отдельных рабочих файлов. От потери диска защищает
отдельная разрешённая копия репозитория.

## Получение на другом ПК

Нужны Git for Windows, Python без дополнительных пакетов, VS с C++ x86, Windows SDK и для Vulkan
переменная `VULKAN_SDK`. Сверьте версии в lock. На 13 декабря доступная на GitHub старая версия корня
не содержит эту серию. До разрешённой публикации клонируйте полный локальный корень с другого диска
или из доступной частной копии с нужным коммитом. После публикации источником может быть
`https://github.com/l1nuvv/lambda-reframe.git`. Нужен доступ к GitHub и GitLab для исходников.

```powershell
# Из каталога на E:, в котором ещё нет LR. $source указывает на репозиторий с нужным коммитом.
$source = 'E:\Code\ModernHalfLife'
git clone --no-hardlinks $source E:\LR
if ($LASTEXITCODE) { throw 'clone' }
Set-Location E:\LR
git rev-parse HEAD
# Для конкретной старой версии в этом новом клоне сначала git switch --detach <commit-корня>
New-Item -ItemType Directory .baseline/tmp -Force | Out-Null
$env:TEMP = $env:TMP = $env:TMPDIR = (Resolve-Path .baseline/tmp).Path
python sources/restore.py . --sdl
if ($LASTEXITCODE) { throw 'restore' }
python sources/restore.py . --check
if ($LASTEXITCODE) { throw 'check' }
```

Для исходного SDL2/GL используйте отдельный пустой путь и добавьте `--base` к обеим командам Python.
Без `--sdl` загружаются только исходники. `--sdl` проверяет скачанный в память VC SDK до распаковки в
новый `deps`. `--check` проверяет исходники, версии архивов и компиляторов проверяйте отдельно.
Повторное развёртывание поверх существующего дерева запрещает сам скрипт. При обрыве сохраните журнал,
проверьте причину и повторите в новом каталоге. Вся серия применяется в индекс **до** рекурсивной
инициализации submodules. Ожидаемый результат для движка — detached HEAD базы, 40 staged-путей.
У старого рабочего дерева те же байты ещё без индексации. Portable и Valve остаются отдельными.

### Минимальный повтор сборки

В PowerShell из восстановленного корня. На чистом пути Waf сам нашёл HostX64/x86. Удалите из окружения
унаследованные INCLUDE, LIB, LIBPATH, CL, LINK, CFLAGS и CXXFLAGS с локальными путями. Используйте новый выход.
Укажите `$base = $true` только для `--base`. После каждой ошибки остановитесь.

```powershell
$root = (Get-Location).Path
$base = $false
$env:WAFLOCK = '.lock-waf-ar008'
$flags = @('--enable-tests','--enable-bundled-deps','-T','release')
$targets = 'xash,ref_gl,filesystem_stdio,xash_tests,test_strings,test_atlas,test_sha256'
if ($base) {
    $flags += "--sdl2=$root/deps/SDL2-2.32.10"
} else {
    $flags += @('--use-sdl3','--enable-vulkan',"--sdl2=$root/deps/SDL3-3.4.18")
    $targets += ',ref_vulkan'
}
Push-Location engine
try {
    python waf configure "--out=$root/.baseline/build/engine" @flags
    if ($LASTEXITCODE) { throw 'configure' }
    python waf build "--targets=$targets" --alltests -j6
    if ($LASTEXITCODE) { throw 'engine' }
} finally { Pop-Location }
Push-Location sdk/hlsdk-portable
try {
    python waf configure "--out=$root/.baseline/build/portable" -T release
    if ($LASTEXITCODE) { throw 'SDK configure' }
    python waf build --targets=server,client -j6
    if ($LASTEXITCODE) { throw 'SDK build' }
} finally { Pop-Location }
```

Waf движка должен показать четыре успешных теста. Для VK дополнительно ожидаются девять заданий
`glslc` с `spirv-val --target-env vulkan1.4`. Три отдельных CPU-теста из `engine`, с инструментами GCC из MSYS2
и выходом в каталог проекта, запускаются так.

```powershell
foreach ($name in 'lightmap','mipmap','texture') {
    $files = @("ref/vulkan/tests/test_vk_$name.c","ref/vulkan/vk_$name.c")
    if ($name -eq 'texture') { $files += 'ref/vulkan/vk_mipmap.c' }
    $exe = "$root/.baseline/test_vk_$name.exe"
    gcc -std=gnu11 -Icommon -Ipublic -Iengine -Ifilesystem -I. -Ipm_shared -Iref/vulkan -I3rdparty/library_suffix/include @files -lm -o $exe
    if ($LASTEXITCODE) { throw "compile $name" }
    & $exe
    if ($LASTEXITCODE) { throw "test $name" }
}
```

Для игровой проверки отдельно нужны легальные локальные данные и изолированный runtime. Архив
sdl2-compat из lock нужен для Steam client на SDL3. miniz уже входит в серию. Эти два архива скрипт
не устанавливает. Правила запуска и загрузки парных DLL остаются в [02](../docs/modernization/02-build-and-run.md).

## Как сохранять работу Codex

1. Перед задачей проверьте `--check`, `git status -suall` в корне и `git -C engine status -suall`.
   Запишите цель, базу, профиль и проверку. Если есть чужие изменения, отделите их. Не включайте их автоматически.
2. В **новом восстановленном** дереве с уже применённой серией проверьте `git -C engine diff` и
   `git -C engine ls-files --others --exclude-standard`. До работы оба вывода пусты.
   Сохраните `$before = git -C engine write-tree`. Это снимок индекса, который ещё не является коммитом.
   В исходном старом дереве индекс пуст относительно базы. Там сначала выделите новую работу относительно
   восстановленной копии. Удобнее вести следующую задачу сразу в проверенном клоне.
3. После правок с разрешением на Git добавьте в индекс движка **только выбранные пути**, включая новые файлы.
   Для изменения внутри submodule сначала отдельно сохраните его содержимое и доступный pin. Изменённый
   каталог с незаписанными файлами не переносится gitlink. При первой собственной правке SDK подготовьте
   отдельную серию SDK или согласованный форк и расширьте проверку его дерева, до этого SDK должен быть чистым.
4. Пример следующего небольшого изменения в восстановленном дереве, где `$before` уже сохранён.
   Укажите реальные пути, свободный номер патча и осмысленное имя. Вывод записывает сам Git без перекодировки.

```powershell
git -C engine add -- <выбранные-пути>
git -C engine diff --cached --stat $before
git -C engine diff --cached --binary --full-index --submodule=short --output=../sources/06-topic.patch $before
python sources/restore.py . --check
```

5. Последняя команда остановится на новом отпечатке. Разберите все отличия, включая `git -C engine diff`,
   неотслеживаемые и игнорируемые пути. После проверки обновите `engine_delta_sha256` в lock.
   Повторите `--check` и развёртывание в пустом каталоге, сравните `git -C engine write-tree` обеих
   версий новой работы, выполните профильные тесты. Никогда не меняйте отпечаток просто для прохождения проверки.
6. В корне используйте `git add -- sources/06-topic.patch sources/lock.json`, проверьте `git diff --cached`,
   затем `git commit --only -m "Описание задачи" -- sources/06-topic.patch sources/lock.json`.
   Для изменений собственных корневых файлов достаточно обычного точечного коммита. Подтвердите восстановление
   из нового локального клона этого коммита. Корневой commit и есть номер всей версии.
7. До отправки проверьте права на **всю** исходящую историю, видимость origin, `git fetch origin`,
   `git log --oneline origin/master..HEAD` и `git diff --stat origin/master HEAD`. После разрешения
   владельца и проверки состава используйте `git push origin master` из master. При расхождении остановитесь
   для разбора. Сверьте `git ls-remote origin refs/heads/master` с локальным HEAD и проверьте отдельный клон.
   Сейчас отправка не выполнялась. Не заменяйте проверку `git add .` из корня.

Скрипт не меняет исходную структуру, remotes или checkout при `--check`. При восстановлении он создаёт только
новые каталоги. Git-операции агента требуют согласования по правилам проекта.

## Почему серия в корне

У проекта один автор и два формата Git. Критичны единая точка сохранения и возможность обойтись без
публикации исходников. Патчи переносятся как данные. Вложенные gitlinks обрабатывает родной SHA-1 Git.
Хранение всего Vulkan в одном начальном импорте отражает фактическое состояние без выдуманной истории.
Последующая серия должна расти по задачам. Для активно расходящихся долгоживущих веток выгоднее
отдельный собственный SHA-1 fork с merge и bisect, как только есть разрешённое долговечное хранилище.
До перехода периодически объединять принятые патчи по подсистемам в **новом** корневом коммите,
сравнивать итоговые деревья. Старые состояния остаются в истории.

| Модель | Сохранность, запуск и ручные действия | Разработка, Codex, конфликты и история | GitHub, форматы и текущая структура | Права, размер, переход и сопровождение |
|---|---|---|---|---|
| A. Раздельные форки + lock | Высокая после push каждого fork и обновления pin. Для нового ПК нужны обе истории | Лучший вариант для частых merge, blame и bisect. Агент должен проверять несколько репозиториев | Независимые SHA-1 и SHA-256 совместимы через lock. Сохраняются пути | Требует разрешений, доступности fork и проверки прав на весь код. Малый корень, умеренный переход |
| B. Корневые submodules | Рекурсивный clone удобен после фиксации детей и родителя. Грязный ребёнок теряется | Конфликт двух SHA разрешают в дочерней истории. Detached HEAD требует дисциплины | Корень SHA-256 не индексирует SHA-1. Нативные submodules внутри engine и SDK работают | Малый корень. Потребовалась бы отдельная однородная иерархия, дорогая миграция и те же права на fork |
| C. Monorepo | Одно сохранение и один clone при полном импорте всех детей | Удобен агенту. Снимок лишается blame, импорт истории меняет ID. Большие обновления требуют отдельной сверки | GitHub принимает единый формат. При переносе нужны перекодировка истории или снимки, разворачивание gitlinks | Максимальный объём и повторная выдача всего стороннего кода. Особенно спорно для SDK. Сложный переход |
| D. Subtree | Один clone. Для обновления отдельные pull/split и карта префиксов | Merge конфликтует в префиксе. Squash сокращает историю. Дочерние gitlinks требуют отдельного решения | Прямой fetch SHA-1 в SHA-256 не проходит. Нужен промежуточный импорт | Полный код и лицензии переходят в корень. Высокая стоимость поддержки импорта |
| E. Только патчи | Один корневой commit, но без фиксации баз и зависимостей серия недостаточна | Хороший обзор малых задач, больше ручной работы при частых конфликтах. История по патчам | Форматы независимы. Простого diff недостаточно для новых файлов и gitlinks | Малый размер, простой старт, проверка прав на фрагменты. Цена перебазирования растёт |
| **F. Выбрано** | Lock, номерные патчи, нативные вложенные submodules и контроль байтов. Один restore после clone | Проверяемый отпечаток для агента, раздельное обновление. История своей линии в корне, upstream в исходных деревьях | Проверено на текущих путях и GitHub без конверсии. Нет зависимости от стороннего сервиса для собственных изменений после клонирования корня | В корне только дельты и рецепт. Можно перейти на A без смены формата корня, сохранив старые коммиты |

### Форматы Git

[Git init](https://git-scm.com/docs/git-init.html) и [GitHub](https://docs.github.com/en/repositories/creating-and-managing-repositories/about-repositories#about-sha-256-repositories)
описывают разделение форматов. На дату сверки поддержка SHA-256 на GitHub в public preview, fork и clone
наследуют формат, конвертации на месте нет. CLI Git 2.54 клонировал фактический GitHub master как SHA-256.
GitHub CLI и Desktop не предлагают создание SHA-256 через интерфейс. Формат проверять
`git rev-parse --show-object-format`, в автоматизации не обрезать ID до 40 символов.

[Эксперимент](../.baseline/ar008/format.log) в изоляции дал отказ обоих направлений fetch, локального
push SHA-1 → SHA-256, записи 40-значного gitlink, submodule add и subtree add. Первая отправка SHA-256
в пустой локальный bare была отклонена из-за shallow-границы. [Полная история](../.baseline/ar008/format-full.log)
прошла push и fetch SHA-256 → SHA-256. Внешнего push не было. [Gitlink](https://git-scm.com/docs/gitsubmodules.html)
содержит ID дочернего коммита. При [git apply](https://git-scm.com/docs/git-apply.html) обязателен
`--index`, затем требуется обновление самих детей. Патч не переносит исходные подписи коммитов.
[Fast-export/import](https://git-scm.com/docs/git-fast-export) для отдельной миграции потребует карты старых
и новых ID, обработки gitlinks, тегов и подписей. Сохранять оригиналы и проверять деревья до согласования
переключения. Оснований менять формат этого проекта сейчас нет.

## Что найдено и где это хранится

[До работы](../.baseline/ar008/before.json) и [после](../.baseline/ar008/after.json) — локальные ведомости
абсолютных путей, Git-форматов, HEAD, веток, локальных refs, tracking, remotes, shallow, stash, status,
индекса, игнорируемых групп, gitlinks и хешей. Обход всего корня без собственных тестовых копий нашёл
28 Git-каталогов, 26 с HEAD. Также найдены сохранённые отдельно метаданные прежнего корня.
[План и страховочная копия](../.baseline/ar008/plan.txt) подготовлены до экспорта.

- Корень `E:/Code/ModernHalfLife`, полный SHA-256, master = origin/master `8b28a7018e50` до работы,
  23 отслеживаемых файла. 10 изменённых — AGENTS.md и документы 01–09. Два навыка и .idea/editor.xml
  не отслеживались. Индексы и stash пусты. Новая фиксация ограничена `sources/`.
- Три верхних checkout из lock — shallow SHA-1, master = локальному origin/master, без собственных коммитов.
  У движка 21 прямой gitlink, 13 развёрнуто плюс miniutl и bzip2-testfiles. Остальные восемь отмечены
  `update = none`. Отдельный FreeVGUI Portable даёт шестнадцатое дочернее дерево. Все 16 чистые,
  shallow и detached. Сохранены их локальные ветки. Головы без достижимого remote-tracking ref
  при shallow не доказывают авторство. Все необходимые объекты получены заново с серверов.
- Движок до экспорта имел 18 unstaged и 22 новых пути. [01](01-libraries.patch) фиксирует замены
  libogg, Opus, MainUI, Waf Opus и miniz. [02](02-tls.patch) сохраняет TLS и PSA.
  [03](03-loaders.patch) сохраняет BSP, SE-001 и Studio. [04](04-sdl3.patch) содержит три файла
  платформы и Waf тестов SDL3. [05](05-vulkan.patch) содержит контекст, ref API, Waf,
  девять шейдеров, три теста и десять остальных файлов VK. Первые три блока проверять в обоих
  движковых профилях, 04 в SDL3, 05 с парными xash и ref, включая GL. До эквивалентной замены upstream
  переносить все блоки. [Ведомость путей](../.baseline/ar008/compare.log) включает каждый SHA-256 и HEAD.
- У Portable исходных правок нет. Valve используется для сверки. Все 16 пометок `M utils/**/*.dsp`
  вызваны `text eol=crlf` при CRLF в самих blobs. Проверяется `hash-object --no-filters` против HEAD.
  У трёх шейдеров смешанные окончания строк. [Атрибуты](.gitattributes) отключают преобразование патчей,
  новые checkout используют `core.autocrlf=false`, атрибуты upstream сохраняются.
- В `deps` четыре проверенных архива и распаковки, в tools код MCP и кэш Python. Вложенных Git в них нет.
  Игры, конфиги, сохранения, Waf lock, распакованный Waf, сборки, следы тестирования и локальные окружения
  не входят в серию. `.baseline/git-sha1-backup` — старый полный Git SHA-1 master `2d24630d8222` без
  движка. `git-sha256-check` не отдельный Git. Архив старых метаданных не служит источником проекта.
- **Отдельно от сборки игры** в `.baseline/vvl-x86-1.4.350` есть собственная правка Checkout в
  `scripts/update_deps.py`. Зафиксированы её байты, исходный SHA и пять shallow detached деревьев
  `external/e-win32` без remote. URL берутся из `scripts/known_good.json`. Два следа Vulkan-Headers
  в Debug/32 и Release/32 без HEAD не использовать. Для повтора в новом полном пути клонировать VVL
  с `--no-checkout`, выполнить `git -c core.autocrlf=true checkout --detach <optional_vvl.base>` и
  `git apply --no-index <абсолютный-путь-к-vvl.patch>` в каталоге VVL. Сверить SHA-256 скрипта с lock.
  [Сверка патча](../.baseline/ar008/vvl-check.log) пройдена. Для отдельной сборки слоя исторические
  настройки — CMake VS 18 2026, `-A Win32 -DUPDATE_DEPS=ON -DUPDATE_DEPS_DIR=<новый-путь>/external/e-win32
  -DBUILD_TESTS=OFF -DBUILD_WERROR=OFF`, конфигурация Release. Сверить полученные HEAD до использования.
  Слой заново не собирался. Проверка SPIR-V в Waf использует инструменты установленного SDK.

Структура `engine/`, `sdk/hlsdk-portable/`, `reference/valve-halflife/` остаётся прежней. AGENTS.md, Skills,
Codex, runtime и пути Waf не требуют перестройки. Сценарий независимых каталогов выходит за профили
MCP. В [server.py](../tools/xash-mcp/server.py) и [project.py](../tools/xash-mcp/project.py) опрос `sdk`
может показать HEAD родителя. Источник проверки — `git -C sdk/hlsdk-portable rev-parse HEAD`.
MCP не менялся. Два локальных Skill и свежие редакции рабочих инструкций требуют отдельного сохранения.

## Обновление и возврат

1. Мониторить URL из lock и `.gitmodules`, а также релизы SDL, sdl2-compat, miniz и Vulkan SDK.
   `git ls-remote <url> HEAD refs/heads/master refs/heads/main` показывает кандидатов без изменения refs.
   Для тегов сверять также разыменованный объект. Выбирать ревизию по исправлению, совместимости и области
   риска. Менять по одной связанной группе. Фиксировать причину, профиль и критерий отказа.
2. Зафиксировать известный рабочий корень. Для эксперимента создать новый каталог на E: и отдельный Git SHA-1.
   В нём получить старую базу и кандидата. Если `git merge-base` не видит общего предка, углублять
   `git fetch --deepen=100 origin <ветка>` или `--unshallow`. Проверить `git merge-base --is-ancestor`,
   `git log --oneline OLD..NEW`, `git diff --submodule=log OLD NEW` и отдельно изменения `.gitmodules`.
   Для полной истории submodule при необходимости углублять и сам submodule. Недоступный pin блокирует смену.
3. Сначала собрать OLD и OLD с серией. В проверочном каталоге на NEW применять каждый блок по порядку
   `git apply --check --index <patch>` и `git apply --index <patch>`. При конфликте сравнить исходный
   фрагмент, локальную версию и NEW. Выяснить, что уже исправлено upstream. При наличии старых blobs
   допустимо `git apply --3way --index` в отдельной копии. Разобрать конфликт, зафиксировать принятое
   поведение и заново выгрузить блок от дерева перед ним через `git diff --cached --binary --full-index`.
   Сверить историю отличий каждого пути. Сдвиг gitlink требует явного выбора версии, просмотра её
   вложенных ссылок, затем `git submodule update --init --recursive` и проверки HEAD и чистоты детей.
4. Проверить NEW с серией на тех же входах. Для ABI сверить `GetRefAPI`, версию и поля обеих таблиц,
   пересобрать вместе xash и затронутые ref. Для SDL проверить GL, создание окна, ввод и совместимость
   Steam client. Для VK — шейдеры, CPU-тесты, фактический renderer без fallback. Для игровых DLL —
   парную сборку, handshake, карту и сохранение отдельно по профилям. Для BSP/Studio — корректные
   и ошибочные случаи и повторный вход. Прогоны с игрой только в изолированной копии на E: с `-nosound`.
   Это матрица для будущего принятия обновления. Здесь проверен перенос без принятия кандидата.
5. При расхождении сравнить OLD и NEW без патчей, затем применять префиксы серии.
   Для upstream в отдельном полном Git запустить `git bisect start BAD GOOD`. На каждом шаге развернуть
   текущий SHA в свежем каталоге, применить одну и ту же серию, синхронизировать детей и повторить
   минимальный тест. Отмечать `good`, `bad`, `skip` для несобираемой точки. Сохранить `git bisect log`
   и завершить `git bisect reset` только в тестовом репозитории. Для собственной линии аналогично делить
   историю корня, восстанавливая каждую версию её собственным рецептом. Несколько кандидатов после skip
   не считать однозначным ответом.
6. После приёмки изменить только нужные входы lock и серию, проверить из нового клона, записать свидетельства
   и сохранить одним согласованным коммитом. Для возврата взять предыдущий root SHA в новом клоне и
   повторить восстановление в чистом пути. Старый рабочий каталог с незавершённой работой остаётся целым.
   Возврат опубликованной версии оформлять новым согласованным коммитом отмены.

## Лицензии и граница публикации

Восстановление использует полные исходные деревья с оригинальными уведомлениями, патчи сохраняют их.
Это локальная разработка. До передачи патчей, форка или бинарников сверить авторство каждого включённого
файла, приложить требуемые тексты, сведения об изменениях и датах. Отсутствие отдельного LICENSE
не разрешает переиздание. Приведённые выводы о проверенном составе не заменяют правовую экспертизу.

| Компонент и первичный текст | Что учитывать |
|---|---|
| [Xash3D FWGS](../engine/Documentation/gpl_copyright_header.h), [GPLv3](https://gcc.gnu.org/onlinedocs/libstdc++/manual/appendix_gpl.html), [MainUI](../engine/3rdparty/mainui/BaseMenu.cpp) | У файлов FWGS с таким заголовком GPL-3.0-or-later, у проверенного MainUI GPL-2.0-or-later. Модификация допустима в пределах лицензий. Для передачи производного кода проверить все заголовки, notices и условия GPL, для бинарников обеспечить соответствующий исходный код, включая сценарии сборки. |
| [Valve](https://github.com/ValveSoftware/halflife/blob/master/LICENSE), [Portable](https://github.com/FWGS/hlsdk-portable/blob/master/LICENSE) | Half Life 1 SDK LICENSE ограничивает назначение, требует бесплатной выдачи, LICENSE, copyright и disclaimer. Применимость с Xash3D, совместимость с GPL и условия передачи DLL остаются открытыми. SDK только по URL и SHA. |
| [SDL3](https://github.com/libsdl-org/SDL/blob/main/LICENSE.txt), [SDL2](../deps/SDL2-2.32.10/LICENSE.txt), [compat](https://github.com/libsdl-org/sdl2-compat/blob/main/LICENSE.txt) | zlib допускает использование и модификацию. Сохранять уведомления в исходниках, отметить изменения и не искажать происхождение. |
| [FreeVGUI](https://github.com/FWGS/freevgui/blob/master/LICENSE), [miniutl](../engine/3rdparty/mainui/miniutl/LICENSE), [Ogg](../engine/3rdparty/libogg/libogg/COPYING), [Vorbis](../engine/3rdparty/vorbis/vorbis-src/COPYING), [Opus](../engine/3rdparty/opus/opus/COPYING), [Opusfile](../engine/3rdparty/opusfile/opusfile/COPYING), [libbacktrace](../engine/3rdparty/libbacktrace/libbacktrace/LICENSE) | BSD-условия по файлам. Сохранять copyright, условия и disclaimer также в документации бинарников. Учитывать запреты на endorsement, сторонний код и патентные уведомления Opus. |
| [mpg123](../engine/3rdparty/mpg123/mpg123/COPYING), [bzip2](../engine/3rdparty/bzip2/bzip2/COPYING), [miniz](../engine/3rdparty/miniz/miniz.c) | LGPL 2.1 с исключениями по файлам у mpg123. Для bundled статической линковки проверить способ перелинковки получателем. У bzip2 собственные условия о происхождении и модификациях, у miniz сохранить MIT-уведомление. |
| [mbedTLS](../engine/3rdparty/mbedtls/mbedtls/LICENSE), [TF-PSA](../engine/3rdparty/mbedtls/mbedtls/tf-psa-crypto/LICENSE), [MultiEmulator](../engine/3rdparty/MultiEmulator/LICENSE), [library_suffix](../engine/3rdparty/library_suffix/include/build.h) | У первых двух Apache-2.0 или GPL-2.0-or-later, отдельно проверить вложенные исключения. MultiEmulator MIT, сохранить notice. У проверенного заголовка library_suffix Unlicense. Для шрифтов и данных xash-extras, тестовых файлов bzip2 и каждого внешнего набора отдельно установить происхождение. |
| [Vulkan-Headers](https://github.com/KhronosGroup/Vulkan-Headers/blob/main/LICENSE.md), [VVL](https://github.com/KhronosGroup/Vulkan-ValidationLayers/blob/main/LICENSE.txt), [SPIRV-Tools](https://github.com/KhronosGroup/SPIRV-Tools/blob/main/LICENSE), [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) | Проверять SPDX конкретного файла. У заголовков встречаются Apache/MIT, у VVL преимущественно Apache с исключениями, у изменённого update_deps.py и SPIRV-Tools Apache 2.0. При выдаче приложить лицензию, notices и отметить изменения. SDK, shaderc и инструменты сборки не включены. Для новых VK-исходников уточнить лицензионное решение автора до публикации. |

В корне хранятся только текстовые дельты и рецепт. Не переносить Steam runtime, retail DLL, игровые данные,
сохранения, конфиги, секреты, IDE, логи, build или deps. Наличие публичного upstream не решает вопрос
о допустимости выдачи конкретной комбинации.

<a id="proof"></a>

## Приёмка AR-008

Полные локальные журналы находятся в `E:/Code/ModernHalfLife/.baseline/ar008/`. Локальные ссылки на них
в другом клоне заработают только после воспроизведения свидетельств. Команды и условия выше. Для точного
повтора см. локальные [сборку](../.baseline/ar008/build.py) и [проверку VK](../.baseline/ar008/verify-vk.py).
Для сборок распакованы проверенные VC SDK из архивов. Выходы Waf новые, все указатели по кэшу 4 байта,
все проверенные PE имеют Machine 0x14c. Проверены пять сборок, без запуска игры.

| Проверка | Свидетельство |
|---|---|
| Выбор модели, разделение собственных и сторонних исходников | Таблица выше, [lock](lock.json), [экспорт](../.baseline/ar008/plan.txt). |
| Все необходимые источники и закреплённые версии | Сеть [движок](../.baseline/ar008/engine-remote.log), [Portable](../.baseline/ar008/hlsdk-portable-remote.log), [Valve](../.baseline/ar008/valve-halflife-remote.log), [4/4 архива по SHA-256](../.baseline/ar008/archives.log). |
| Сохранность исходных изменений и новых файлов | [Сравнение](../.baseline/ar008/compare.log) 821 запись базы, 843 собственной версии с режимами и OID. 15 правок + 22 новых VK побайтово, три HEAD отдельно. Старый отпечаток из аудита до SE-001 заменять в истории нельзя. |
| Изменённые gitlinks и рекурсия | [Получение](../.baseline/ar008/own-remote.log) и [проверка](../.baseline/ar008/own-check.log). Фактические 15 дочерних деревьев движка и отдельный FreeVGUI SDK. Первое получение сообщило об отличии Valve, проверка после учёта исходных CRLF пройдена. [Негативные случаи](../.baseline/ar008/negative.log). |
| Форматы, GitHub и история | [Тест двух форматов](../.baseline/ar008/format.log), [контроль без shallow](../.baseline/ar008/format-full.log). |
| Исходный профиль и чистый каталог | [Восстановление с SDL2](../.baseline/ar008/fresh-base.log), [контроль](../.baseline/ar008/original-check.log), [configure](../.baseline/ar008/original-configure.log), [GL, xash и 4/4](../.baseline/ar008/original-build.log). |
| Собственная версия из чистого пути | [Текущее дерево](../.baseline/ar008/live-check.log) и восстановленное дают одинаковый отпечаток. [Configure](../.baseline/ar008/own-configure.log), [xash, GL, VK и 4/4](../.baseline/ar008/own-build.log), [PE](../.baseline/ar008/own-pe.log), [SPIR-V 9/9 и CPU 3/3](../.baseline/ar008/own-vk.log). |
| SDK | [Configure](../.baseline/ar008/sdk-configure.log), [server и client](../.baseline/ar008/sdk-build.log), [hl.dll и client.dll x86](../.baseline/ar008/sdk-pe.log). |
| Перенос и регрессии | [История upstream](../.baseline/ar008/control-fetch.log), [прямой потомок 707596f4905689ec224e993fcaa4d4ad66aa67d6](../.baseline/ar008/control-replay.log) меняет 17 путей public. Серия перенеслась целиком, дерево `e118e6240cb6558f213a369956c663602813ded8`. [Сборка 4/4](../.baseline/ar008/control-build.log), [VK 9/9 и 3/3](../.baseline/ar008/control-vk.log). Для регрессии предусмотрены поиск по блокам и bisect. Реальной регрессии для bisect не обнаружено. |
| Возврат | [Изолированный возврат](../.baseline/ar008/rollback-replay.log) из объектов Git восстановил исходное собственное дерево `d2f4659518f54bfb9d6db17a61e0e2f46bd8a2cc`. [Повтор 4/4](../.baseline/ar008/rollback-build.log), [VK 9/9 и 3/3](../.baseline/ar008/rollback-vk.log). Для переноса и возврата использованы локальные объекты независимо полученных зависимостей. |
| Документация, состав и старые изменения | [Состав](../.baseline/ar008/scope.log), [после](../.baseline/ar008/after.json), 01, 02, 03, 04, 06 и 07 в рабочем дереве. Фиксация ограничена новыми файлами восстановления и этим отчётом. |

Формула отпечатка — SHA-256 строк, отсортированных по пути, каждая содержит SHA-256 байтов или полный
HEAD gitlink, два пробела, путь относительно engine с `/` и LF. Результат в lock. При смене базы
тот же отпечаток дельты возможен для другого полного дерева, поэтому проверяются также HEAD и индекс.

В первом [запуске Portable](../.baseline/ar008/sdk-unsupported-alltests.log) Waf отверг `--alltests`.
Первый [ручной тест текстур](../.baseline/ar008/own-vk-missing-include.log) показал нехватку локального
include filesystem. Оба рецепта исправлены. На каждую сборку движка приходится 4 C4333 в img_png и
7 C5287, на SDK один C4530. Предупреждения сохранены. [Сравнение](../.baseline/ar008/compare.log)
показывает одинаковые SPIR-V и разные COFF TimeDateStamp и пути в xash.dll. Подтверждены повторяемые
исходники и сборка в пределах тестов. Бинарная идентичность PE, игровая и визуальная приёмка, выдача
продукта, сохранность удалённого коммита проекта и доступность upstream в будущем не подтверждались.
